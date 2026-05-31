"""コマンドラインインターフェース。

使い方:
    python -m population_simulate                # 既定（基準受療率一定）
    python -m population_simulate --rate-growth 0.01   # 受療率 年+1% シナリオ
    python -m population_simulate --years 2030 2040 2050
    python -m population_simulate --csv out.csv  # 結果をCSV出力
    python -m population_simulate --plot fig.png # グラフ出力（matplotlib必要）
"""

from __future__ import annotations

import argparse
import csv
import sys

from . import data
from .model import YearResult, run_simulation


def _format_table(results: dict[int, YearResult], base_year: int) -> str:
    base = results[base_year]
    header = (
        f"{'年':>6} | {'総人口':>9} | {'65歳以上':>9} | {'高齢化率':>7} | "
        f"{'75歳以上':>9} | {'在宅患者数':>9} | {'人口千対':>7} | {'2025比':>7}"
    )
    sep = "-" * len(header)
    lines = [header, sep]
    for year in sorted(results):
        r = results[year]
        ratio = r.home_care_total / base.home_care_total if base.home_care_total else 0.0
        lines.append(
            f"{r.year:>6} | {r.total_population:>9,.0f} | {r.pop_65_plus:>9,.0f} | "
            f"{r.aging_rate*100:>6.1f}% | {r.pop_75_plus:>9,.0f} | "
            f"{r.home_care_total:>9,.0f} | {r.home_care_per_1000:>7.1f} | {ratio:>6.2f}x"
        )
    return "\n".join(lines)


def _write_csv(results: dict[int, YearResult], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["year", "total_population", "pop_65_plus", "aging_rate",
             "pop_75_plus", "home_care_total", "home_care_75_plus", "home_care_per_1000"]
        )
        for year in sorted(results):
            r = results[year]
            writer.writerow([
                r.year, round(r.total_population), round(r.pop_65_plus),
                round(r.aging_rate, 4), round(r.pop_75_plus),
                round(r.home_care_total, 1), round(r.home_care_75_plus, 1),
                round(r.home_care_per_1000, 2),
            ])


def _plot(results: dict[int, YearResult], path: str) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except ImportError:
        print("matplotlib が見つかりません。`pip install matplotlib` してください。", file=sys.stderr)
        raise SystemExit(2)

    # 日本語フォントが利用可能なら設定（無ければ既定のまま）
    for candidate in ("IPAGothic", "IPAexGothic", "Noto Sans CJK JP", "TakaoGothic"):
        try:
            font_manager.findfont(candidate, fallback_to_default=False)
            plt.rcParams["font.family"] = candidate
            break
        except Exception:
            continue
    plt.rcParams["axes.unicode_minus"] = False

    years = sorted(results)
    home_care = [results[y].home_care_total for y in years]
    pop75 = [results[y].pop_75_plus for y in years]

    fig, ax1 = plt.subplots(figsize=(8, 5))
    ax1.bar([str(y) for y in years], home_care, color="#4C72B0", label="在宅患者数（推計）")
    ax1.set_ylabel("在宅患者数（人）")
    ax1.set_xlabel("年")
    ax2 = ax1.twinx()
    ax2.plot([str(y) for y in years], pop75, color="#C44E52", marker="o", label="75歳以上人口")
    ax2.set_ylabel("75歳以上人口（人）")
    fig.suptitle("半田市 在宅患者数の将来推計")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    print(f"グラフを保存しました: {path}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="population_simulate",
        description="半田市（愛知県）の在宅患者数 将来予測シミュレーション",
    )
    p.add_argument("--years", type=int, nargs="+", default=[2030, 2040, 2050],
                   help="推計対象年（5年刻み, 既定: 2030 2040 2050）")
    p.add_argument("--rate-growth", type=float, default=data.DEFAULT_RATE_ANNUAL_GROWTH,
                   help="在宅医療受療率の年あたり上昇率（既定: 0.0）")
    p.add_argument("--csv", metavar="PATH", help="結果をCSVに出力")
    p.add_argument("--plot", metavar="PATH", help="結果をグラフ画像に出力（matplotlib必要）")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    target_years = tuple(args.years)

    results = run_simulation(target_years=target_years, rate_annual_growth=args.rate_growth)

    print("=" * 78)
    print(" 半田市（愛知県）在宅患者数 将来予測シミュレーション")
    print(f" 基準年: {data.BASE_YEAR}年 / 受療率年上昇率: {args.rate_growth:+.1%}")
    print("=" * 78)
    print(_format_table(results, data.BASE_YEAR))
    print()
    base = results[data.BASE_YEAR]
    for year in target_years:
        if year in results:
            r = results[year]
            growth = (r.home_care_total / base.home_care_total - 1) * 100 if base.home_care_total else 0
            print(f"  {year}年: 在宅患者 約{r.home_care_total:,.0f}人 "
                  f"（2025年比 {growth:+.0f}%, うち75歳以上 約{r.home_care_75_plus:,.0f}人）")
    print()
    print("※ 数値は公的統計に基づく概算です。詳細は README.md の前提・出典を参照。")

    if args.csv:
        _write_csv(results, args.csv)
        print(f"CSVを保存しました: {args.csv}")
    if args.plot:
        _plot(results, args.plot)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
