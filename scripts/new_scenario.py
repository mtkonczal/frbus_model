#!/usr/bin/env python3
"""Scaffold a new FRB/US scenario directory under scenarios/YYYY-MM_<slug>/.

Usage:
    .venv/bin/python scripts/new_scenario.py my_policy_shock [--date 2026-12]
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

RUN_TEMPLATE = '''"""FRB/US scenario: {title}."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lib.frbus_helpers import (
    apply_fiscal_closure,
    apply_mce_rstar,
    apply_rff_hold,
    check_baseline_tracking,
    check_elb,
    load_longbase,
    make_model,
)

SCENARIO_DIR = Path(__file__).resolve().parent
DATA_OUT = SCENARIO_DIR / "data"
DATA_OUT.mkdir(parents=True, exist_ok=True)


def main() -> None:
    raw = load_longbase()
    start = pd.Period("2026Q4", freq="Q")
    end_var = pd.Period("2036Q4", freq="Q")
    end_mce = start + 60 * 4

    # TODO: Configure fiscal closure ("dfpex" for fiscal plans, "dfpsrp" for non-fiscal/one-off)
    df_var = apply_fiscal_closure(raw, start, end_var, mode="dfpex")
    df_mce = apply_mce_rstar(apply_fiscal_closure(raw, start, end_mce, mode="dfpex"), start, end_mce)

    m_var = make_model()
    base_var = m_var.init_trac(start, end_var, df_var)
    check_baseline_tracking(base_var, raw, start, end_var, label="VAR")

    m_mce = make_model(mce="mcap+wp")
    base_mce = m_mce.init_trac(start, end_mce, df_mce)
    check_baseline_tracking(base_mce, raw, start, end_mce, label="MCE")

    # TODO: Apply shocks, solve Rule + Hold scenarios, verify ELB & budget identities, save CSVs.


if __name__ == "__main__":
    main()
'''

BUILD_TEMPLATE = '''"""Generate Working Questions charts and standalone HTML memo for {title}."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lib.frbus_helpers import load_vintage
from lib.memo_html import data_manifest_html, df_to_booktabs_html, render_memo_html, write_memo_html
from lib.style import WQ_COLORS, apply_wq_style

SCENARIO_DIR = Path(__file__).resolve().parent
FIG_DIR = SCENARIO_DIR / "figures"
DATA_OUT = SCENARIO_DIR / "data"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    apply_wq_style()
    vintage = load_vintage()
    # TODO: Build charts in FIG_DIR and render memo.html
    print("Loaded vintage:", vintage["vintage_label"])


if __name__ == "__main__":
    main()
'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a new FRB/US scenario folder.")
    parser.add_argument("slug", help="Short lowercase scenario identifier (e.g. tariff_2027)")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m"), help="YYYY-MM prefix")
    args = parser.parse_args()

    clean_slug = args.slug.strip().lower().replace("-", "_")
    folder_name = f"{args.date}_{clean_slug}"
    scen_dir = REPO_ROOT / "scenarios" / folder_name
    if scen_dir.exists():
        raise SystemExit(f"Scenario directory already exists: {scen_dir}")

    (scen_dir / "figures").mkdir(parents=True, exist_ok=True)
    (scen_dir / "data").mkdir(parents=True, exist_ok=True)
    title = clean_slug.replace("_", " ").title()
    (scen_dir / "run_scenario.py").write_text(RUN_TEMPLATE.format(title=title))
    (scen_dir / "build_memo.py").write_text(BUILD_TEMPLATE.format(title=title))
    print(f"Created scenario scaffold: {scen_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
