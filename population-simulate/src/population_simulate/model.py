"""コーホート要因法による人口投影と、年齢別受療率による在宅患者数推計。

設計方針
--------
- 純粋なPython（標準ライブラリのみ）で動作する。
- パラメータはすべて :mod:`population_simulate.data` から注入でき、
  関数は副作用なく辞書を返す（テスト容易）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import data


def _childbearing_births_over_5y(
    population: dict[str, int],
    asfr: dict[str, float],
    female_share: float,
) -> float:
    """5年間の出生数を年齢別出生率から推計する。"""
    births = 0.0
    for band, rate in asfr.items():
        women = population.get(band, 0) * female_share
        births += women * rate * 5.0  # 5年分
    return births


def step_5_years(
    population: dict[str, int],
    *,
    survival_ratios: dict[str, float] | None = None,
    survival_90_plus: float | None = None,
    asfr: dict[str, float] | None = None,
    female_share: float | None = None,
    birth_survival: float | None = None,
    net_migration_rate: dict[str, float] | None = None,
) -> dict[str, float]:
    """人口を5年分だけ前進させる（コーホート要因法の1ステップ）。

    手順: ①コーホートを5歳ずつ加齢させ生残率を掛ける ②出生を0-4階級に加える
          ③純移動率を各階級に適用する。
    """
    survival_ratios = survival_ratios or data.SURVIVAL_RATIOS
    survival_90_plus = survival_90_plus if survival_90_plus is not None else data.SURVIVAL_90_PLUS
    asfr = asfr or data.ASFR
    female_share = female_share if female_share is not None else data.FEMALE_SHARE
    birth_survival = birth_survival if birth_survival is not None else data.BIRTH_SURVIVAL
    net_migration_rate = net_migration_rate or data.NET_MIGRATION_RATE

    bands = data.AGE_BANDS
    new_pop: dict[str, float] = {b: 0.0 for b in bands}

    # ① 加齢 + 生残
    for i in range(1, len(bands)):
        src = bands[i - 1]
        dst = bands[i]
        if dst == "90+":
            # 85-89 からの流入 + 既存90+の残存
            new_pop["90+"] = (
                population.get("85-89", 0) * survival_ratios["85-89"]
                + population.get("90+", 0) * survival_90_plus
            )
        else:
            new_pop[dst] = population.get(src, 0) * survival_ratios[src]

    # ② 出生 -> 0-4
    births = _childbearing_births_over_5y(population, asfr, female_share)
    new_pop["0-4"] = births * birth_survival

    # ③ 純移動
    for band in bands:
        new_pop[band] *= 1.0 + net_migration_rate.get(band, 0.0)

    return new_pop


def project_population(
    base_population: dict[str, int] | None = None,
    base_year: int = data.BASE_YEAR,
    target_years: tuple[int, ...] = (2030, 2035, 2040, 2045, 2050),
    **step_kwargs,
) -> dict[int, dict[str, float]]:
    """基準年から5年刻みで人口を投影し、各年の年齢別人口を返す。

    target_years は5年刻みであることを前提とする。基準年も結果に含める。
    """
    base_population = base_population or data.BASE_POPULATION_2025
    result: dict[int, dict[str, float]] = {base_year: dict(base_population)}

    last_year = max(target_years)
    current = dict(base_population)
    year = base_year
    while year < last_year:
        current = step_5_years(current, **step_kwargs)
        year += 5
        result[year] = current

    # base_year と要求された年だけ残す
    wanted = {base_year, *target_years}
    return {y: pop for y, pop in result.items() if y in wanted}


def home_care_patients(
    population: dict[str, float],
    *,
    rates_per_100k: dict[str, float] | None = None,
    rate_multiplier: float = 1.0,
) -> dict[str, float]:
    """年齢別人口から在宅患者数を推計する。

    戻り値は {"total": 合計, "by_band": {band: 患者数}, "p75_plus": 75歳以上患者数}。
    """
    rates_per_100k = rates_per_100k or data.HOME_CARE_RATE_PER_100K
    by_band: dict[str, float] = {}
    for band in data.AGE_BANDS:
        pop = population.get(band, 0.0)
        rate = rates_per_100k.get(band, 0.0) * rate_multiplier
        by_band[band] = pop * rate / 100_000.0

    p75_bands = ("75-79", "80-84", "85-89", "90+")
    return {
        "total": sum(by_band.values()),
        "by_band": by_band,
        "p75_plus": sum(by_band[b] for b in p75_bands),
    }


@dataclass
class YearResult:
    year: int
    total_population: float
    pop_65_plus: float
    pop_75_plus: float
    home_care_total: float
    home_care_75_plus: float
    by_band_population: dict[str, float] = field(default_factory=dict)
    by_band_home_care: dict[str, float] = field(default_factory=dict)

    @property
    def aging_rate(self) -> float:
        """高齢化率（65歳以上人口割合）。"""
        return self.pop_65_plus / self.total_population if self.total_population else 0.0

    @property
    def home_care_per_1000(self) -> float:
        """人口千対の在宅患者数。"""
        return self.home_care_total / self.total_population * 1000 if self.total_population else 0.0


def _sum_bands(pop: dict[str, float], bands: tuple[str, ...]) -> float:
    return sum(pop.get(b, 0.0) for b in bands)


def run_simulation(
    target_years: tuple[int, ...] = (2030, 2040, 2050),
    *,
    base_population: dict[str, int] | None = None,
    base_year: int = data.BASE_YEAR,
    rates_per_100k: dict[str, float] | None = None,
    rate_annual_growth: float = data.DEFAULT_RATE_ANNUAL_GROWTH,
    **step_kwargs,
) -> dict[int, YearResult]:
    """シミュレーション本体。基準年＋指定年の結果を返す。"""
    # 投影には5年刻みの中間年も必要なので、最大年まで5年刻みで埋める
    full_years = tuple(range(base_year + 5, max(target_years) + 1, 5))
    projected = project_population(
        base_population=base_population,
        base_year=base_year,
        target_years=full_years,
        **step_kwargs,
    )

    p65 = ("65-69", "70-74", "75-79", "80-84", "85-89", "90+")
    p75 = ("75-79", "80-84", "85-89", "90+")

    results: dict[int, YearResult] = {}
    wanted = {base_year, *target_years}
    for year, pop in sorted(projected.items()):
        if year not in wanted:
            continue
        years_elapsed = year - base_year
        rate_multiplier = (1.0 + rate_annual_growth) ** years_elapsed
        hc = home_care_patients(
            pop, rates_per_100k=rates_per_100k, rate_multiplier=rate_multiplier
        )
        results[year] = YearResult(
            year=year,
            total_population=sum(pop.values()),
            pop_65_plus=_sum_bands(pop, p65),
            pop_75_plus=_sum_bands(pop, p75),
            home_care_total=hc["total"],
            home_care_75_plus=hc["p75_plus"],
            by_band_population=dict(pop),
            by_band_home_care=hc["by_band"],
        )
    return results
