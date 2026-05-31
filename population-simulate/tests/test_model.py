"""population_simulate のテスト（標準ライブラリ unittest）。"""

import unittest

from population_simulate import data
from population_simulate.model import (
    home_care_patients,
    project_population,
    run_simulation,
    step_5_years,
)


class TestStep(unittest.TestCase):
    def test_step_preserves_all_bands(self):
        pop = step_5_years(data.BASE_POPULATION_2025)
        self.assertEqual(set(pop), set(data.AGE_BANDS))
        self.assertTrue(all(v >= 0 for v in pop.values()))

    def test_aging_shifts_cohorts_forward(self):
        # 単純な人口で 65-69 -> 70-74 へ移動することを確認
        base = {b: 0 for b in data.AGE_BANDS}
        base["65-69"] = 1000
        pop = step_5_years(base)
        # 70-74 は 65-69 の生残＋移動分
        expected = 1000 * data.SURVIVAL_RATIOS["65-69"] * (1 + data.NET_MIGRATION_RATE["70-74"])
        self.assertAlmostEqual(pop["70-74"], expected, places=3)

    def test_90_plus_accumulates(self):
        base = {b: 0 for b in data.AGE_BANDS}
        base["85-89"] = 1000
        base["90+"] = 500
        pop = step_5_years(base)
        expected = (
            1000 * data.SURVIVAL_RATIOS["85-89"] + 500 * data.SURVIVAL_90_PLUS
        ) * (1 + data.NET_MIGRATION_RATE["90+"])
        self.assertAlmostEqual(pop["90+"], expected, places=3)


class TestHomeCare(unittest.TestCase):
    def test_rate_zero_gives_zero(self):
        rates = {b: 0 for b in data.AGE_BANDS}
        hc = home_care_patients(data.BASE_POPULATION_2025, rates_per_100k=rates)
        self.assertEqual(hc["total"], 0)

    def test_known_value(self):
        pop = {b: 0 for b in data.AGE_BANDS}
        pop["90+"] = 100_000
        rates = {b: 0 for b in data.AGE_BANDS}
        rates["90+"] = 3200
        hc = home_care_patients(pop, rates_per_100k=rates)
        self.assertAlmostEqual(hc["total"], 3200, places=6)
        self.assertAlmostEqual(hc["p75_plus"], 3200, places=6)

    def test_multiplier_scales(self):
        hc1 = home_care_patients(data.BASE_POPULATION_2025)
        hc2 = home_care_patients(data.BASE_POPULATION_2025, rate_multiplier=2.0)
        self.assertAlmostEqual(hc2["total"], hc1["total"] * 2.0, places=3)


class TestProjection(unittest.TestCase):
    def test_projection_years(self):
        proj = project_population(target_years=(2030, 2040, 2050))
        self.assertEqual(set(proj), {2025, 2030, 2040, 2050})

    def test_population_declines(self):
        # 前提値の下で半田市人口は減少傾向になるはず
        res = run_simulation(target_years=(2050,))
        self.assertLess(res[2050].total_population, res[2025].total_population)

    def test_home_care_increases_with_aging(self):
        # 高齢化により在宅患者数は増加するはず
        res = run_simulation(target_years=(2030, 2040, 2050))
        self.assertGreater(res[2040].home_care_total, res[2025].home_care_total)

    def test_aging_rate_in_range(self):
        res = run_simulation(target_years=(2050,))
        self.assertTrue(0.0 < res[2050].aging_rate < 1.0)


if __name__ == "__main__":
    unittest.main()
