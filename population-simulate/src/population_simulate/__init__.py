"""population_simulate: 半田市（愛知県）の在宅患者数 将来予測シミュレーション。

コーホート要因法による人口投影と、患者調査の年齢別在宅医療受療率を
組み合わせて、2030 / 2040 / 2050 年の在宅患者数を推計する。
"""

from .model import (
    YearResult,
    home_care_patients,
    project_population,
    run_simulation,
    step_5_years,
)

__all__ = [
    "YearResult",
    "home_care_patients",
    "project_population",
    "run_simulation",
    "step_5_years",
]

__version__ = "0.1.0"
