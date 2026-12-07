"""FRB/US scenario: $2 trillion, 10-year federal deficit reduction plan (2027Q1-2036Q4).

Replicates the November 2026 deficit-reduction exercise from frbus_python on the
October 2026 Fed data vintage (HISTDATA through 2026Q2; START=2026Q3).
Runs all 9 scenarios in both VAR and MCE (mcap+wp, 60-yr horizon), plus the VAR
r* learning sensitivity, 10-year Treasury noise benchmark, and literature comparison.

Usage:
    .venv/bin/python scenarios/2026-11_deficit_reduction_2027/run_scenario.py
"""

from __future__ import annotations

import glob
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lib.frbus_helpers import (
    annual_summary_table,
    apply_fiscal_closure,
    apply_mce_rstar,
    apply_rff_hold,
    check_baseline_tracking,
    check_elb,
    load_longbase,
    load_vintage,
    make_model,
)

SCENARIO_DIR = Path(__file__).resolve().parent
DATA_OUT = SCENARIO_DIR / "data"
DATA_OUT.mkdir(parents=True, exist_ok=True)

TOTAL_BLN = 2000.0
POL_START = pd.Period("2027Q1", freq="Q")
WINDOW = pd.period_range(POL_START, pd.Period("2036Q4", freq="Q"), freq="Q")  # 40 quarters
START = pd.Period("2026Q3", freq="Q")
HOLD_Q = pd.period_range(POL_START, pd.Period("2028Q4", freq="Q"), freq="Q")
REPORT = pd.period_range(pd.Period("2024Q1", freq="Q"), pd.Period("2040Q4", freq="Q"), freq="Q")

k = np.arange(40)
PACING = {
    "even": np.ones(40),
    "phase3": np.minimum(1.0, (k + 1) / 12.0),
    "backload": (k + 1) / 40.0,
    "frontload": 1.5 - k / 39.0,
}

COMP = {
    "split": {"purch": 0.5, "ptax": 0.5},
    "allspend": {"purch": 1.0},
    "alltax": {"ptax": 1.0},
    "transfers": {"transfer": 0.5, "ptax": 0.5},
    "corp": {"purch": 0.5, "ctax": 0.5},
}

SCENARIOS = {
    "main": ("split", "even", "rule"),
    "main_hold": ("split", "even", "hold"),
    "phase3": ("split", "phase3", "rule"),
    "backload": ("split", "backload", "rule"),
    "frontload": ("split", "frontload", "rule"),
    "allspend": ("allspend", "even", "rule"),
    "alltax": ("alltax", "even", "rule"),
    "transfers": ("transfers", "even", "rule"),
    "corp": ("corp", "even", "rule"),
}

LABELS = {
    "main": "Main: 50/50 purchases & personal tax, even",
    "main_hold": "Main, Fed holds rate through 2028",
    "phase3": "3-year phase-in",
    "backload": "Back-loaded (10-yr ramp)",
    "frontload": "Front-loaded",
    "allspend": "All spending (purchases)",
    "alltax": "All personal income tax",
    "transfers": "50/50 transfer cuts & personal tax",
    "corp": "50/50 purchases & corporate tax",
    "main_rstar": "Main, Fed's r* learns (VAR only)",
}

# Prior July 2026 benchmark (from frbus_python/analysis/deficit_reduction_2027/summary_table.csv)
JULY_2026_BENCHMARK = {
    ("VAR", "main"): {"gdp_trough_pct": -0.294, "lur_peak_pp": 0.152, "emp_trough_k": -328.240, "core_pce_min_pp": -0.032, "rff_trough_pp": -0.227, "rg10_2027Q4_bp": -2.531, "rg10_2036Q4_bp": -14.324, "debt_gdp_2036Q4_pp": -4.138},
    ("MCE", "main"): {"gdp_trough_pct": -0.183, "lur_peak_pp": 0.083, "emp_trough_k": -165.716, "core_pce_min_pp": -0.078, "rff_trough_pp": -0.157, "rg10_2027Q4_bp": -14.463, "rg10_2036Q4_bp": -23.517, "debt_gdp_2036Q4_pp": -4.834},
    ("VAR", "main_hold"): {"gdp_trough_pct": -0.453, "lur_peak_pp": 0.251, "emp_trough_k": -542.653, "core_pce_min_pp": -0.038, "rff_trough_pp": -0.301, "rg10_2027Q4_bp": 1.950, "rg10_2036Q4_bp": -13.821, "debt_gdp_2036Q4_pp": -3.638},
    ("MCE", "main_hold"): {"gdp_trough_pct": -0.231, "lur_peak_pp": 0.105, "emp_trough_k": -219.344, "core_pce_min_pp": -0.078, "rff_trough_pp": -0.149, "rg10_2027Q4_bp": -10.747, "rg10_2036Q4_bp": -22.925, "debt_gdp_2036Q4_pp": -4.483},
    ("VAR", "main_rstar"): {"gdp_trough_pct": -0.293, "lur_peak_pp": 0.149, "emp_trough_k": -319.068, "core_pce_min_pp": -0.016, "rff_trough_pp": -0.271, "rg10_2027Q4_bp": -2.673, "rg10_2036Q4_bp": -18.343, "debt_gdp_2036Q4_pp": -5.038},
    ("VAR", "phase3"): {"gdp_trough_pct": -0.304, "lur_peak_pp": 0.170, "emp_trough_k": -371.155, "core_pce_min_pp": -0.034, "rff_trough_pp": -0.247, "rg10_2027Q4_bp": -1.198, "rg10_2036Q4_bp": -15.264, "debt_gdp_2036Q4_pp": -3.932},
    ("MCE", "phase3"): {"gdp_trough_pct": -0.059, "lur_peak_pp": 0.033, "emp_trough_k": -70.968, "core_pce_min_pp": -0.080, "rff_trough_pp": -0.164, "rg10_2027Q4_bp": -13.036, "rg10_2036Q4_bp": -25.106, "debt_gdp_2036Q4_pp": -4.782},
    ("VAR", "backload"): {"gdp_trough_pct": -0.358, "lur_peak_pp": 0.251, "emp_trough_k": -566.602, "core_pce_min_pp": -0.036, "rff_trough_pp": -0.353, "rg10_2027Q4_bp": -0.579, "rg10_2036Q4_bp": -19.025, "debt_gdp_2036Q4_pp": -3.378},
    ("MCE", "backload"): {"gdp_trough_pct": -0.008, "lur_peak_pp": 0.058, "emp_trough_k": -126.156, "core_pce_min_pp": -0.088, "rff_trough_pp": -0.173, "rg10_2027Q4_bp": -12.105, "rg10_2036Q4_bp": -33.932, "debt_gdp_2036Q4_pp": -4.919},
    ("VAR", "frontload"): {"gdp_trough_pct": -0.448, "lur_peak_pp": 0.214, "emp_trough_k": -458.239, "core_pce_min_pp": -0.031, "rff_trough_pp": -0.311, "rg10_2027Q4_bp": -3.694, "rg10_2036Q4_bp": -11.675, "debt_gdp_2036Q4_pp": -4.570},
    ("MCE", "frontload"): {"gdp_trough_pct": -0.372, "lur_peak_pp": 0.167, "emp_trough_k": -335.144, "core_pce_min_pp": -0.083, "rff_trough_pp": -0.280, "rg10_2027Q4_bp": -16.021, "rg10_2036Q4_bp": -17.844, "debt_gdp_2036Q4_pp": -4.786},
    ("VAR", "allspend"): {"gdp_trough_pct": -0.480, "lur_peak_pp": 0.228, "emp_trough_k": -488.232, "core_pce_min_pp": -0.041, "rff_trough_pp": -0.333, "rg10_2027Q4_bp": -3.906, "rg10_2036Q4_bp": -17.730, "debt_gdp_2036Q4_pp": -4.077},
    ("MCE", "allspend"): {"gdp_trough_pct": -0.353, "lur_peak_pp": 0.160, "emp_trough_k": -321.419, "core_pce_min_pp": -0.099, "rff_trough_pp": -0.247, "rg10_2027Q4_bp": -19.689, "rg10_2036Q4_bp": -28.429, "debt_gdp_2036Q4_pp": -4.773},
    ("VAR", "alltax"): {"gdp_trough_pct": -0.166, "lur_peak_pp": 0.110, "emp_trough_k": -248.948, "core_pce_min_pp": -0.025, "rff_trough_pp": -0.173, "rg10_2027Q4_bp": -1.273, "rg10_2036Q4_bp": -11.404, "debt_gdp_2036Q4_pp": -4.183},
    ("MCE", "alltax"): {"gdp_trough_pct": -0.023, "lur_peak_pp": 0.020, "emp_trough_k": -44.599, "core_pce_min_pp": -0.059, "rff_trough_pp": -0.112, "rg10_2027Q4_bp": -9.787, "rg10_2036Q4_bp": -19.348, "debt_gdp_2036Q4_pp": -4.890},
    ("VAR", "transfers"): {"gdp_trough_pct": -0.184, "lur_peak_pp": 0.119, "emp_trough_k": -269.818, "core_pce_min_pp": -0.027, "rff_trough_pp": -0.189, "rg10_2027Q4_bp": -1.441, "rg10_2036Q4_bp": -12.541, "debt_gdp_2036Q4_pp": -4.136},
    ("MCE", "transfers"): {"gdp_trough_pct": -0.040, "lur_peak_pp": 0.024, "emp_trough_k": -53.701, "core_pce_min_pp": -0.065, "rff_trough_pp": -0.127, "rg10_2027Q4_bp": -10.906, "rg10_2036Q4_bp": -21.064, "debt_gdp_2036Q4_pp": -4.886},
    ("VAR", "corp"): {"gdp_trough_pct": -0.285, "lur_peak_pp": 0.151, "emp_trough_k": -325.168, "core_pce_min_pp": -0.030, "rff_trough_pp": -0.224, "rg10_2027Q4_bp": -2.536, "rg10_2036Q4_bp": -13.275, "debt_gdp_2036Q4_pp": -4.016},
    ("MCE", "corp"): {"gdp_trough_pct": -0.175, "lur_peak_pp": 0.079, "emp_trough_k": -158.455, "core_pce_min_pp": -0.071, "rff_trough_pp": -0.147, "rg10_2027Q4_bp": -13.426, "rg10_2036Q4_bp": -20.858, "debt_gdp_2036Q4_pp": -4.601},
}


def dollar_path(profile: np.ndarray, gdpn: pd.Series, start: pd.Period, end: pd.Period) -> pd.Series:
    """SAAR $B path over start..end: c*f_q*xgdpn_q, normalized to $2T over WINDOW."""
    f = pd.Series(profile[-1], index=pd.period_range(start, end, freq="Q"))
    f.loc[: POL_START - 1] = 0.0
    f.loc[WINDOW] = profile
    raw_path = f * gdpn.loc[start:end]
    c = TOTAL_BLN / (raw_path.loc[WINDOW].sum() / 4.0)
    return c * raw_path


def run_suite(
    raw: pd.DataFrame,
    mode: str,
    *,
    scenarios: dict[str, tuple[str, str, str]],
    rstar_full: bool = False,
    log_lines: list[str],
) -> dict[str, pd.DataFrame]:
    t0 = time.time()
    is_mce = mode == "MCE"
    end = START + 60 * 4 if is_mce else pd.Period("2042Q4", freq="Q")

    df = apply_fiscal_closure(raw, START, end, mode="dfpex")
    if rstar_full:
        df.loc[START:end, "drstar"] = 1
    elif is_mce:
        df = apply_mce_rstar(df, START, end, rstar_after_quarters=39)
    df["egfe_aerr"] = 0.0
    df_hold = apply_rff_hold(df, HOLD_Q)

    model = make_model(mce="mcap+wp" if is_mce else None, exogenize=["egfe"])
    base = {
        "rule": model.init_trac(START, end, df),
        "hold": model.init_trac(START, end, df_hold),
    }
    tag = f"{mode}_rstar" if rstar_full else mode
    check_baseline_tracking(base["rule"], raw, START, end, label=f"{tag}_rule")
    check_baseline_tracking(base["hold"], raw, START, end, label=f"{tag}_hold")

    out: dict[str, pd.DataFrame] = {}
    for name, (comp, pace, pol) in scenarios.items():
        t1 = time.time()
        b = base[pol]
        s = b.copy()
        path = dollar_path(PACING[pace], b["xgdpn"], START, end)
        for inst, share in COMP[comp].items():
            x = share * path
            if inst == "purch":
                s.loc[START:end, "egfe"] -= x / (0.01 * b.loc[START:end, "pegfr"] * b.loc[START:end, "pxp"])
            elif inst == "transfer":
                s.loc[START:end, "gtn_aerr"] -= x
            elif inst == "ptax":
                s.loc[START:end, "tpn_aerr"] += x
            elif inst == "ctax":
                s.loc[START:end, "trcit"] += x / b.loc[START:end, "ynicpn"]

        sim = model.solve(START, end, s)
        exante = float(path.loc[WINDOW].sum() / 4.0)
        assert abs(exante - TOTAL_BLN) < 1e-4, f"Ex-ante score mismatch: {exante}"

        d = (sim - b).loc[WINDOW]
        prim = float((d["tpn"] + d["tcin"] - d["egfen"] - d["egfln"] - d["gtn"]).sum() / 4.0)
        total = float(d["gfsrpn"].sum() / 4.0)
        dbt = float((sim["gfdbtnp"] / sim["xgdpn"] - b["gfdbtnp"] / b["xgdpn"]).loc["2036Q4"] * 100.0)
        elb = check_elb(sim, START, pd.Period("2036Q4", freq="Q"), label=f"{tag}:{name}")

        line = (
            f"[{tag}] {name:10s} {time.time() - t1:5.1f}s | ex-ante ${exante:,.0f}B | "
            f"ex-post primary ${prim:,.0f}B | ex-post total ${total:,.0f}B | "
            f"debt/GDP 2036Q4 {dbt:+.2f}pp | min rff {elb['min_rff']:.2f}% ({elb['min_quarter']}) | "
            f"path 2027Q1 ${path.loc[POL_START]:.0f}B, 2036Q4 ${path.loc['2036Q4']:.0f}B"
        )
        print(line)
        log_lines.append(line)
        out[name] = sim.loc[REPORT]

    out["base_rule"] = base["rule"].loc[REPORT]
    out["base_hold"] = base["hold"].loc[REPORT]
    print(f"[{tag}] Finished suite in {time.time() - t0:.1f}s")
    return out


def compute_effects(sim: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "gdp_pct": (sim.xgdp / base.xgdp - 1.0) * 100.0,
            "lur_pp": sim.lur - base.lur,
            "emp_k": (sim.leh - base.leh) * 1000.0,
            "core_pce_pp": (sim.pcxfe.pct_change(4) - base.pcxfe.pct_change(4)) * 100.0,
            "rff_pp": sim.rff - base.rff,
            "rg10_bp": (sim.rg10 - base.rg10) * 100.0,
            "rg10p_bp": (sim.rg10p - base.rg10p) * 100.0,
            "def_gdp_pp": -(sim.gfsrpn / sim.xgdpn - base.gfsrpn / base.xgdpn) * 100.0,
            "debt_gdp_pp": (sim.gfdbtnp / sim.xgdpn - base.gfdbtnp / base.xgdpn) * 100.0,
        }
    )


def compute_ten_year_noise() -> dict:
    files = sorted(glob.glob(str(SCENARIO_DIR / "data_ust_20261115" / "ust_*.csv")))
    d = pd.concat([pd.read_csv(f, usecols=["Date", "10 Yr"]) for f in files])
    d["Date"] = pd.to_datetime(d["Date"], format="%m/%d/%Y")
    y = d.set_index("Date")["10 Yr"].sort_index().dropna()
    y = y[~y.index.duplicated()]
    last = y.index[-1]

    wk = y.resample("W-FRI").last().dropna()
    dw = wk.diff().dropna() * 100.0  # bp

    stats: dict[str, object] = {"latest_date": str(last.date()), "latest_10y": float(y.iloc[-1])}
    for label, yrs in [("1y", 1), ("2y", 2), ("10y", 10)]:
        w = dw[dw.index > last - pd.DateOffset(years=yrs)]
        lv = y[y.index > last - pd.DateOffset(years=yrs)]
        m13 = wk.diff(13).dropna() * 100.0
        m13 = m13[m13.index > last - pd.DateOffset(years=yrs)]
        stats[label] = {
            "weeks": int(len(w)),
            "sd_weekly_change_bp": round(float(w.std()), 1),
            "mean_abs_weekly_change_bp": round(float(w.abs().mean()), 1),
            "share_weeks_abs_gt_14bp": round(float((w.abs() > 14).mean()), 3),
            "sd_13wk_change_bp": round(float(m13.std()), 1),
            "level_high": float(lv.max()),
            "level_low": float(lv.min()),
            "range_bp": round(float((lv.max() - lv.min()) * 100.0), 0),
        }
    (DATA_OUT / "ten_year_noise.json").write_text(json.dumps(stats, indent=2) + "\n")
    return stats


def main() -> None:
    raw = load_longbase()
    vintage = load_vintage()
    log_lines: list[str] = [f"Vintage: {vintage['vintage_label']} ({vintage['histdata_end']})"]

    res_var = run_suite(raw, "VAR", scenarios=SCENARIOS, log_lines=log_lines)
    res_mce = run_suite(raw, "MCE", scenarios=SCENARIOS, log_lines=log_lines)
    res_rstar = run_suite(raw, "VAR", scenarios={"main": SCENARIOS["main"]}, rstar_full=True, log_lines=log_lines)

    res_var["main_rstar"] = res_rstar["main"]
    res_var["base_rstar"] = res_rstar["base_rule"]

    results = {"VAR": res_var, "MCE": res_mce}
    pd.to_pickle(results, SCENARIO_DIR / "results_cache.pkl")
    (DATA_OUT / "run_log.txt").write_text("\n".join(log_lines) + "\n")

    # Build summary_table.csv and lit_compare_frbus.csv
    def base_of(name: str) -> str:
        return {"main_hold": "base_hold", "main_rstar": "base_rstar"}.get(name, "base_rule")

    summary_rows = []
    lit_rows = []
    for mode in ("VAR", "MCE"):
        for name in LABELS:
            if name not in results[mode]:
                continue
            s = results[mode][name]
            b = results[mode][base_of(name)]
            e = compute_effects(s, b)
            w = e.loc[WINDOW]
            def_red_2036 = float(((s.gfsrpn / s.xgdpn - b.gfsrpn / b.xgdpn) * 100.0).loc["2036Q1":"2036Q4"].mean())
            rg10_2036 = float(w.rg10_bp.loc["2036Q4"])
            debt_2036 = float(w.debt_gdp_pp.loc["2036Q4"])

            row = {
                "mode": mode,
                "scenario": name,
                "label": LABELS[name],
                "gdp_trough_pct": float(w.gdp_pct.min()),
                "gdp_trough_q": str(w.gdp_pct.idxmin()),
                "gdp_2036Q4_pct": float(w.gdp_pct.loc["2036Q4"]),
                "lur_peak_pp": float(w.lur_pp.max()),
                "emp_trough_k": float(w.emp_k.min()),
                "core_pce_min_pp": float(w.core_pce_pp.min()),
                "core_pce_avg27_30_pp": float(w.core_pce_pp.loc["2027Q1":"2030Q4"].mean()),
                "rff_trough_pp": float(w.rff_pp.min()),
                "rff_2028Q4_pp": float(w.rff_pp.loc["2028Q4"]),
                "rg10_2027Q4_bp": float(w.rg10_bp.loc["2027Q4"]),
                "rg10_2030Q4_bp": float(w.rg10_bp.loc["2030Q4"]),
                "rg10_2036Q4_bp": rg10_2036,
                "rg10_min_bp": float(w.rg10_bp.min()),
                "rg10p_2036Q4_bp": float(w.rg10p_bp.loc["2036Q4"]),
                "debt_gdp_2036Q4_pp": debt_2036,
            }
            summary_rows.append(row)
            lit_rows.append(
                {
                    **row,
                    "def_red_2036_pp": def_red_2036,
                    "bp_per_pp_debt": rg10_2036 / debt_2036,
                    "bp_per_pp_def": -rg10_2036 / def_red_2036,
                }
            )

    summary_df = pd.DataFrame(summary_rows).sort_values(["scenario", "mode"])
    summary_df.to_csv(DATA_OUT / "summary_table.csv", index=False, float_format="%.3f")

    lit_df = pd.DataFrame(lit_rows).sort_values(["scenario", "mode"])
    lit_df.to_csv(DATA_OUT / "lit_compare_frbus.csv", index=False, float_format="%.3f")

    lit_ref = [
        ("CBO: Gamber & Seliski (2019)", 2.0, 3.0, None, None),
        ("CBO: Neveu & Schafer (2024)", 2.0, 2.0, None, None),
        ("Laubach (2009)", 3.0, 4.0, 20.0, 29.0),
        ("Engen & Hubbard (2004)", 3.0, 3.0, None, None),
        ("Gale & Orszag (2004)", None, None, 25.0, 35.0),
    ]
    pd.DataFrame(lit_ref, columns=["source", "debt_lo", "debt_hi", "def_lo", "def_hi"]).to_csv(
        DATA_OUT / "lit_compare_reference.csv", index=False
    )

    # Vintage comparison CSV (Oct 2026 vs Jul 2026)
    vc_rows = []
    for _, r in summary_df.iterrows():
        key = (r["mode"], r["scenario"])
        old = JULY_2026_BENCHMARK.get(key)
        if not old:
            continue
        vc_rows.append(
            {
                "mode": r["mode"],
                "scenario": r["scenario"],
                "gdp_trough_jul": old["gdp_trough_pct"],
                "gdp_trough_oct": round(r["gdp_trough_pct"], 3),
                "gdp_diff": round(r["gdp_trough_pct"] - old["gdp_trough_pct"], 3),
                "lur_peak_jul": old["lur_peak_pp"],
                "lur_peak_oct": round(r["lur_peak_pp"], 3),
                "rg10_2027Q4_jul": old["rg10_2027Q4_bp"],
                "rg10_2027Q4_oct": round(r["rg10_2027Q4_bp"], 1),
                "rg10_2036Q4_jul": old["rg10_2036Q4_bp"],
                "rg10_2036Q4_oct": round(r["rg10_2036Q4_bp"], 1),
                "rg10_2036_diff_bp": round(r["rg10_2036Q4_bp"] - old["rg10_2036Q4_bp"], 1),
                "debt_gdp_2036_jul": old["debt_gdp_2036Q4_pp"],
                "debt_gdp_2036_oct": round(r["debt_gdp_2036Q4_pp"], 2),
            }
        )
    vc_df = pd.DataFrame(vc_rows)
    vc_df.to_csv(DATA_OUT / "vintage_comparison.csv", index=False)

    # Annual summary table for main scenario (2027-2036)
    spec = [
        {"col": "xgdp", "name": "Real GDP (% dev.)", "kind": "pct_dev", "agg": "mean"},
        {"col": "lur", "name": "Unemployment (pp dev.)", "kind": "diff", "agg": "mean"},
        {"col": "leh", "name": "Employment (k jobs)", "kind": "k_diff", "agg": "mean"},
        {"col": "pcxfe", "name": "Core PCE 4-qtr (pp dev.)", "kind": "pct_chg4_diff", "agg": "q4"},
        {"col": "rff", "name": "Fed funds Q4 (pp dev.)", "kind": "diff", "agg": "q4"},
        {"col": "rg10", "name": "10-yr Treasury Q4 (bp dev.)", "kind": "bp_diff", "agg": "q4"},
        {"col": "gfsrpn", "name": "Deficit/GDP (pp dev.)", "kind": "neg_ratio_gdp_pp", "agg": "mean"},
        {"col": "gfdbtnp", "name": "Debt/GDP Q4 (pp dev.)", "kind": "ratio_gdp_pp", "agg": "q4"},
    ]
    ann_parts = []
    for mode in ("VAR", "MCE"):
        a = annual_summary_table(results[mode]["main"], results[mode]["base_rule"], list(range(2027, 2037)), spec)
        a.insert(0, "Mode", mode)
        ann_parts.append(a)
    pd.concat(ann_parts, ignore_index=True).to_csv(DATA_OUT / "annual_summary_main.csv", index=False, float_format="%.3f")

    # Quarterly paths CSV for main & main_hold (2026Q1-2036Q4)
    q_idx = pd.period_range("2026Q1", "2036Q4", freq="Q")
    q_df = pd.DataFrame({"quarter": [str(q) for q in q_idx]})
    for mode in ("VAR", "MCE"):
        for scen in ("main", "main_hold"):
            e = compute_effects(results[mode][scen], results[mode][base_of(scen)]).reindex(q_idx)
            for col in e.columns:
                q_df[f"{mode.lower()}_{scen}_{col}"] = e[col].values
    q_df.to_csv(DATA_OUT / "quarterly_paths_main.csv", index=False, float_format="%.4f")

    # 10-yr Treasury noise JSON
    compute_ten_year_noise()

    print("\n=== Vintage Comparison Max Abs Diffs (Oct 2026 vs Jul 2026) ===")
    print(f"Max |GDP trough diff|: {vc_df['gdp_diff'].abs().max():.3f} pp")
    print(f"Max |2036Q4 10-yr diff|: {vc_df['rg10_2036_diff_bp'].abs().max():.1f} bp")


if __name__ == "__main__":
    main()
