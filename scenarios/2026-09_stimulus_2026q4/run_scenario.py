"""FRB/US scenario: $1.2 trillion one-time stimulus check in 2026Q4 (VAR + MCE).

Replicates the September 2026 stimulus check exercise from frbus_python on the
October 2026 Fed data vintage (HISTDATA through 2026Q2; START=2026Q3).

Usage:
    .venv/bin/python scenarios/2026-09_stimulus_2026q4/run_scenario.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lib.frbus_helpers import (
    annual_summary_table,
    apply_fiscal_closure,
    apply_mce_rstar,
    check_baseline_tracking,
    check_elb,
    load_longbase,
    load_vintage,
    make_model,
)

SCENARIO_DIR = Path(__file__).resolve().parent
DATA_OUT = SCENARIO_DIR / "data"
DATA_OUT.mkdir(parents=True, exist_ok=True)

SHOCK_QUARTER = pd.Period("2026Q4", freq="Q")
STIMULUS_TOTAL_BLN = 1200.0
GTN_SHOCK_SAAR = STIMULUS_TOTAL_BLN * 4.0  # NIPA flows are SAAR

START = pd.Period("2026Q3", freq="Q")
END_VAR = pd.Period("2032Q1", freq="Q")
END_MCE = START + 60 * 4  # 60-year horizon for MCE terminal condition
REPORT = pd.period_range(pd.Period("2024Q1", freq="Q"), pd.Period("2031Q4", freq="Q"), freq="Q")
EVAL_IDX = pd.period_range(pd.Period("2026Q3", freq="Q"), pd.Period("2030Q4", freq="Q"), freq="Q")

# Prior July 2026 vintage benchmark (from frbus_python/analysis/stimulus_2026q4[_mce])
JULY_2026_BENCHMARK = {
    "VAR": {
        "base_xgdp_growth_2026q4": 2.23,
        "base_lur_2026q4": 4.30,
        "base_rff_2026q4": 3.80,
        "peak_gdp_level_pct": 3.27,
        "same_qtr_multiplier": 0.23,
        "cum_8q_multiplier": 0.27,
        "lur_peak_drop_rule_pp": -1.40,
        "lur_peak_drop_hold_pp": -1.40,
        "core_pce_4q_peak_rule_pp": 0.03,
        "rff_peak_hike_pp": 0.49,
    },
    "MCE": {
        "base_xgdp_growth_2026q4": 2.23,
        "base_lur_2026q4": 4.30,
        "base_rff_2026q4": 3.80,
        "peak_gdp_level_pct": 3.27,
        "same_qtr_multiplier": 0.23,
        "cum_8q_multiplier": 0.29,
        "lur_peak_drop_rule_pp": -1.40,
        "lur_peak_drop_hold_pp": -1.41,
        "core_pce_4q_peak_rule_pp": 0.00,
        "rff_peak_hike_pp": 0.49,
    },
}


def run_mode(raw: pd.DataFrame, mode: str) -> dict[str, pd.DataFrame]:
    t0 = time.time()
    is_mce = mode == "MCE"
    end = END_MCE if is_mce else END_VAR

    df = apply_fiscal_closure(raw, START, end, mode="dfpsrp")
    if is_mce:
        df = apply_mce_rstar(df, START, end, rstar_after_quarters=39)

    m_rule = make_model(mce="mcap+wp" if is_mce else None)
    m_hold = make_model(mce="mcap+wp" if is_mce else None, exogenize=["rff"])

    base_rule = m_rule.init_trac(START, end, df)
    base_hold = m_hold.init_trac(START, end, df)
    check_baseline_tracking(base_rule, raw, START, end, label=f"{mode}_rule")
    check_baseline_tracking(base_hold, raw, START, end, label=f"{mode}_hold")

    shock_rule = base_rule.copy()
    shock_rule.loc[SHOCK_QUARTER, "gtn_aerr"] += GTN_SHOCK_SAAR
    sim_rule = m_rule.solve(START, end, shock_rule)

    shock_hold = base_hold.copy()
    shock_hold.loc[SHOCK_QUARTER, "gtn_aerr"] += GTN_SHOCK_SAAR
    sim_hold = m_hold.solve(START, end, shock_hold)

    # Mandatory SAAR & ELB sanity checks
    aerr_q0 = float(shock_rule.loc[SHOCK_QUARTER, "gtn_aerr"] - base_rule.loc[SHOCK_QUARTER, "gtn_aerr"])
    aerr_q1 = float(shock_rule.loc[SHOCK_QUARTER + 1, "gtn_aerr"] - base_rule.loc[SHOCK_QUARTER + 1, "gtn_aerr"])
    gtn_q0 = float(sim_rule.loc[SHOCK_QUARTER, "gtn"] - base_rule.loc[SHOCK_QUARTER, "gtn"])
    gtn_q1 = float(sim_rule.loc[SHOCK_QUARTER + 1, "gtn"] - base_rule.loc[SHOCK_QUARTER + 1, "gtn"])
    print(
        f"[sanity:{mode}] Ex-ante gtn_aerr 2026Q4: +${aerr_q0:,.2f}B SAAR (2027Q1: ${aerr_q1:+.2f}B) | "
        f"Realized GTN (incl. auto-stabilizers): +${gtn_q0:,.2f}B (2027Q1: ${gtn_q1:+.2f}B)"
    )
    assert abs(aerr_q0 - GTN_SHOCK_SAAR) < 1e-6, f"gtn_aerr shock mismatch: {aerr_q0}"
    assert abs(aerr_q1) < 1e-6, f"gtn_aerr did not revert in 2027Q1: {aerr_q1}"
    assert abs(gtn_q0 - GTN_SHOCK_SAAR) < 100.0, f"Realized GTN far from SAAR target: {gtn_q0}"

    check_elb(sim_rule, START, pd.Period("2031Q4", freq="Q"), label=f"{mode}_rule")
    check_elb(sim_hold, START, pd.Period("2031Q4", freq="Q"), label=f"{mode}_hold")
    print(f"[{mode}] Completed in {time.time() - t0:.1f}s")

    return {
        "base_rule": base_rule.loc[REPORT],
        "sim_rule": sim_rule.loc[REPORT],
        "base_hold": base_hold.loc[REPORT],
        "sim_hold": sim_hold.loc[REPORT],
    }


def compute_metrics(res: dict[str, pd.DataFrame], mode: str) -> dict:
    br, sr = res["base_rule"], res["sim_rule"]
    bh, sh = res["base_hold"], res["sim_hold"]

    g_base = br["xgdp"].pct_change(4) * 100
    g_rule = sr["xgdp"].pct_change(4) * 100
    g_hold = sh["xgdp"].pct_change(4) * 100

    pi_base = br["pcxfe"].pct_change(4) * 100
    pi_rule = sr["pcxfe"].pct_change(4) * 100
    pi_hold = sh["pcxfe"].pct_change(4) * 100

    gdp_pct = ((sr["xgdp"] / br["xgdp"]) - 1.0) * 100.0
    lur_dev_rule = (sr["lur"] - br["lur"]).reindex(EVAL_IDX)
    lur_dev_hold = (sh["lur"] - bh["lur"]).reindex(EVAL_IDX)
    pi_dev_rule = (pi_rule - pi_base).reindex(EVAL_IDX)
    pi_dev_hold = (pi_hold - pi_base).reindex(EVAL_IDX)
    rff_dev_rule = (sr["rff"] - br["rff"]).reindex(EVAL_IDX)
    xgap_dev_rule = (sr["xgap2"] - br["xgap2"]).reindex(EVAL_IDX)

    pgdp_q4 = float(br.loc[SHOCK_QUARTER, "pgdp"])
    real_stim = STIMULUS_TOTAL_BLN / (pgdp_q4 / 100.0)
    q0_real_gdp = float((sr.loc[SHOCK_QUARTER, "xgdp"] - br.loc[SHOCK_QUARTER, "xgdp"]) / 4.0)
    horizon_8q = pd.period_range(SHOCK_QUARTER, SHOCK_QUARTER + 7, freq="Q")
    cum_8q_real_gdp = float(((sr["xgdp"] - br["xgdp"]) / 4.0).reindex(horizon_8q).sum())

    return {
        "mode": mode,
        "base_gdp_4q_2026q4": round(float(g_base.loc["2026Q4"]), 2),
        "rule_gdp_4q_2026q4": round(float(g_rule.loc["2026Q4"]), 2),
        "rule_gdp_4q_2027q4": round(float(g_rule.loc["2027Q4"]), 2),
        "hold_gdp_4q_2026q4": round(float(g_hold.loc["2026Q4"]), 2),
        "base_lur_2026q4": round(float(br.loc["2026Q4", "lur"]), 2),
        "rule_lur_2026q4": round(float(sr.loc["2026Q4", "lur"]), 2),
        "base_rff_2026q4": round(float(br.loc["2026Q4", "rff"]), 2),
        "rule_rff_2026q4": round(float(sr.loc["2026Q4", "rff"]), 2),
        "peak_gdp_level_pct": round(float(gdp_pct.reindex(EVAL_IDX).max()), 2),
        "peak_gdp_level_q": str(gdp_pct.reindex(EVAL_IDX).idxmax()),
        "peak_output_gap_pp": round(float(xgap_dev_rule.max()), 2),
        "lur_peak_drop_rule_pp": round(float(lur_dev_rule.min()), 2),
        "lur_peak_drop_hold_pp": round(float(lur_dev_hold.min()), 2),
        "lur_dev_2028q4_rule_pp": round(float(lur_dev_rule.loc["2028Q4"]), 2),
        "lur_dev_2028q4_hold_pp": round(float(lur_dev_hold.loc["2028Q4"]), 2),
        "lur_dev_2029q4_rule_pp": round(float(lur_dev_rule.loc["2029Q4"]), 2),
        "lur_dev_2029q4_hold_pp": round(float(lur_dev_hold.loc["2029Q4"]), 2),
        "core_pce_4q_peak_rule_pp": round(float(pi_dev_rule.max()), 2),
        "core_pce_4q_peak_q": str(pi_dev_rule.idxmax()),
        "core_pce_4q_peak_hold_pp": round(float(pi_dev_hold.max()), 2),
        "rff_peak_hike_pp": round(float(rff_dev_rule.max()), 2),
        "rff_peak_hike_q": str(rff_dev_rule.idxmax()),
        "pgdp_2026q4": round(pgdp_q4, 2),
        "real_stimulus_bln": round(real_stim, 1),
        "same_qtr_real_gdp_bln": round(q0_real_gdp, 1),
        "same_qtr_multiplier": round(q0_real_gdp / real_stim, 2),
        "cum_8q_real_gdp_bln": round(cum_8q_real_gdp, 1),
        "cum_8q_multiplier": round(cum_8q_real_gdp / real_stim, 2),
    }


def main() -> None:
    raw = load_longbase()
    vintage = load_vintage()
    results = {mode: run_mode(raw, mode) for mode in ("VAR", "MCE")}

    # Cache pickles (gitignored) for build_memo.py
    pd.to_pickle(results, SCENARIO_DIR / "results_cache.pkl")

    # 1. Summary table CSV & JSON
    metrics = [compute_metrics(results[m], m) for m in ("VAR", "MCE")]
    summary_df = pd.DataFrame(metrics)
    summary_df.to_csv(DATA_OUT / "summary_table.csv", index=False)
    (DATA_OUT / "summary_numbers.json").write_text(
        json.dumps({"vintage": vintage["vintage_label"], "modes": metrics}, indent=2) + "\n"
    )

    # 2. Vintage comparison CSV (Oct 2026 vs Jul 2026)
    comp_rows = []
    metric_labels = [
        ("base_gdp_4q_2026q4", "base_xgdp_growth_2026q4", "Baseline 4-qtr GDP growth, 2026Q4 (%)"),
        ("base_lur_2026q4", "base_lur_2026q4", "Baseline unemployment rate, 2026Q4 (%)"),
        ("base_rff_2026q4", "base_rff_2026q4", "Baseline federal funds rate, 2026Q4 (%)"),
        ("peak_gdp_level_pct", "peak_gdp_level_pct", "Peak real GDP level effect (% dev.)"),
        ("same_qtr_multiplier", "same_qtr_multiplier", "Same-quarter fiscal multiplier"),
        ("cum_8q_multiplier", "cum_8q_multiplier", "8-quarter cumulative fiscal multiplier"),
        ("lur_peak_drop_rule_pp", "lur_peak_drop_rule_pp", "Peak unemployment drop, Taylor rule (pp)"),
        ("lur_peak_drop_hold_pp", "lur_peak_drop_hold_pp", "Peak unemployment drop, Fed holds (pp)"),
        ("core_pce_4q_peak_rule_pp", "core_pce_4q_peak_rule_pp", "Peak 4-qtr core PCE dev., Taylor rule (pp)"),
        ("rff_peak_hike_pp", "rff_peak_hike_pp", "Peak federal funds rate hike, rule (pp)"),
    ]
    m_by_mode = {m["mode"]: m for m in metrics}
    for new_k, old_k, desc in metric_labels:
        for mode in ("VAR", "MCE"):
            v_new = m_by_mode[mode][new_k]
            v_old = JULY_2026_BENCHMARK[mode][old_k]
            comp_rows.append(
                {
                    "Mode": mode,
                    "Metric": desc,
                    "Jul 2026 Vintage": v_old,
                    "Oct 2026 Vintage": v_new,
                    "Diff (Oct - Jul)": round(v_new - v_old, 2),
                }
            )
    pd.DataFrame(comp_rows).to_csv(DATA_OUT / "vintage_comparison.csv", index=False)

    # 3. Wage-price expectations mechanism table (2026Q3..2028Q1)
    wp_qs = pd.period_range("2026Q3", "2028Q1", freq="Q")
    wp_rows = []
    vr, vb = results["VAR"]["sim_rule"], results["VAR"]["base_rule"]
    mr, mb = results["MCE"]["sim_rule"], results["MCE"]["base_rule"]
    for q in wp_qs:
        wp_rows.append(
            {
                "Quarter": str(q),
                "Unemp gap VAR (pp)": round(float((vr.loc[q, "lur"] - vr.loc[q, "lurnat"]) - (vb.loc[q, "lur"] - vb.loc[q, "lurnat"])), 2),
                "Unemp gap MCE (pp)": round(float((mr.loc[q, "lur"] - mr.loc[q, "lurnat"]) - (mb.loc[q, "lur"] - mb.loc[q, "lurnat"])), 2),
                "Wage infl. dev. VAR (PIECI, pp)": round(float(vr.loc[q, "pieci"] - vb.loc[q, "pieci"]), 2),
                "Wage infl. dev. MCE (PIECI, pp)": round(float(mr.loc[q, "pieci"] - mb.loc[q, "pieci"]), 2),
                "Core PCE dev. VAR (PICXFE, pp)": round(float(vr.loc[q, "picxfe"] - vb.loc[q, "picxfe"]), 2),
                "Core PCE dev. MCE (PICXFE, pp)": round(float(mr.loc[q, "picxfe"] - mb.loc[q, "picxfe"]), 2),
            }
        )
    pd.DataFrame(wp_rows).to_csv(DATA_OUT / "wage_price_mechanism.csv", index=False)

    # 4. Annual summary table (VAR Rule vs MCE Rule, 2026-2030)
    spec = [
        {"col": "xgdp", "name": "Real GDP (% dev.)", "kind": "pct_dev", "agg": "mean"},
        {"col": "lur", "name": "Unemployment (pp dev.)", "kind": "diff", "agg": "mean"},
        {"col": "leh", "name": "Employment (k jobs)", "kind": "k_diff", "agg": "mean"},
        {"col": "pcxfe", "name": "Core PCE 4-qtr (pp dev.)", "kind": "pct_chg4_diff", "agg": "q4"},
        {"col": "rff", "name": "Fed funds Q4 (pp dev.)", "kind": "diff", "agg": "q4"},
        {"col": "rg10", "name": "10-yr Treasury Q4 (bp dev.)", "kind": "bp_diff", "agg": "q4"},
    ]
    ann_parts = []
    for mode in ("VAR", "MCE"):
        a = annual_summary_table(results[mode]["sim_rule"], results[mode]["base_rule"], [2026, 2027, 2028, 2029, 2030], spec)
        a.insert(0, "Mode", mode)
        ann_parts.append(a)
    pd.concat(ann_parts, ignore_index=True).to_csv(DATA_OUT / "annual_summary.csv", index=False, float_format="%.3f")

    # 5. Full quarterly paths CSV
    q_idx = pd.period_range("2025Q1", "2031Q4", freq="Q")
    q_df = pd.DataFrame({"quarter": [str(q) for q in q_idx]})
    for mode in ("VAR", "MCE"):
        for scen in ("base_rule", "sim_rule", "base_hold", "sim_hold"):
            df_s = results[mode][scen].reindex(q_idx)
            for col in ("xgdp", "xgap2", "lur", "leh", "pcxfe", "picxfe", "pieci", "rff", "rg10", "gtn", "gfdbtnp", "xgdpn"):
                q_df[f"{mode.lower()}_{scen}_{col}"] = df_s[col].values
            q_df[f"{mode.lower()}_{scen}_gdp_4q"] = (results[mode][scen]["xgdp"].pct_change(4) * 100).reindex(q_idx).values
            q_df[f"{mode.lower()}_{scen}_core_pce_4q"] = (results[mode][scen]["pcxfe"].pct_change(4) * 100).reindex(q_idx).values
    q_df.to_csv(DATA_OUT / "quarterly_paths.csv", index=False, float_format="%.4f")

    print("\n=== Summary Table ===")
    print(summary_df.to_string(index=False))


if __name__ == "__main__":
    main()
