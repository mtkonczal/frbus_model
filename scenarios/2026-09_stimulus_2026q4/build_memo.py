"""Build Working Questions charts and standalone HTML memo for the 2026Q4 $1.2T stimulus check."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lib.frbus_helpers import load_vintage
from lib.memo_html import (
    data_manifest_html,
    df_to_booktabs_html,
    render_memo_html,
    write_memo_html,
)
from lib.style import BG, INK, MUTED, RULE, WQ_COLORS, add_source_note, apply_wq_style, style_axes

SCENARIO_DIR = Path(__file__).resolve().parent
DATA_DIR = SCENARIO_DIR / "data"
FIG_DIR = SCENARIO_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

SHOCK_Q = pd.Period("2026Q4", freq="Q")
PLOT_IDX = pd.period_range("2026Q1", "2030Q4", freq="Q")
WP_IDX = pd.period_range("2026Q3", "2028Q4", freq="Q")


def make_charts(res: dict[str, dict[str, pd.DataFrame]], vintage: dict) -> list[dict[str, str]]:
    apply_wq_style()
    x_pos = list(range(len(PLOT_IDX)))
    shock_i = list(PLOT_IDX).index(SHOCK_Q)
    tick_idx = [i for i, p in enumerate(PLOT_IDX) if p.quarter == 1]
    tick_lbl = [str(PLOT_IDX[i].year) for i in tick_idx]

    # ---- Chart 1: 4x2 VAR vs MCE Dashboard ----------------------------------
    rows_spec = [
        ("Real GDP growth (4-qtr %)", "4-qtr %", lambda df: (df["xgdp"].pct_change(4) * 100).reindex(PLOT_IDX)),
        ("Unemployment rate (%)", "Percent", lambda df: df["lur"].reindex(PLOT_IDX)),
        ("Core PCE inflation (4-qtr %)", "4-qtr %", lambda df: (df["pcxfe"].pct_change(4) * 100).reindex(PLOT_IDX)),
        ("Federal funds rate (%)", "Percent", lambda df: df["rff"].reindex(PLOT_IDX)),
    ]
    fig, axes = plt.subplots(4, 2, figsize=(8.4, 9.8), sharey="row", sharex=True)
    for r_i, (r_title, yl, fn) in enumerate(rows_spec):
        for c_i, mode in enumerate(["VAR", "MCE"]):
            ax = axes[r_i, c_i]
            b_s = fn(res[mode]["base_rule"])
            r_s = fn(res[mode]["sim_rule"])
            h_s = fn(res[mode]["sim_hold"])
            ax.axvspan(shock_i - 0.5, shock_i + 0.5, color=WQ_COLORS["teal"], alpha=0.07, lw=0)
            ax.plot(x_pos, b_s.values, color=WQ_COLORS["muted"], lw=1.7, label="Baseline (no stimulus)")
            ax.plot(x_pos, r_s.values, color=WQ_COLORS["teal"], lw=2.0, label="Stimulus, Taylor rule")
            ax.plot(x_pos, h_s.values, color=WQ_COLORS["amber"], lw=1.8, ls="--", label="Stimulus, Fed holds rate")
            mode_lbl = "VAR expectations" if mode == "VAR" else "Model-consistent (MCE)"
            style_axes(ax, title=f"{r_title} ({mode_lbl})" if r_i == 0 else f"{r_title}", ylabel=yl if c_i == 0 else None, zero_line=False)
            ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.1f%%"))
            if r_i == 3:
                ax.set_xticks(tick_idx)
                ax.set_xticklabels(tick_lbl)
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.5, 0.025))
    fig.suptitle("$1.2T Stimulus Check in 2026Q4: Macro Paths by Expectations Regime", x=0.02, ha="left", fontweight="bold", fontsize=12.5)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage, history through {vintage['histdata_end']}). Shaded band marks 2026Q4 disbursement.", y=0.005)
    fig.tight_layout(rect=(0, 0.05, 1, 0.965))
    fig.savefig(FIG_DIR / "01_main_dashboard_var_mce.png")
    plt.close(fig)

    # ---- Chart 2: Wage-Price Mechanism (PIECI & PICXFE) ----------------------
    wp_x = list(range(len(WP_IDX)))
    wp_ticks = [i for i in range(0, len(WP_IDX), 2)]
    wp_lbls = [str(WP_IDX[i]) for i in wp_ticks]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6))
    for ax, (col, title) in zip(
        axes,
        [("pieci", "Wage inflation deviation (PIECI)"), ("picxfe", "Core PCE inflation deviation (PICXFE)")],
    ):
        v_dev = (res["VAR"]["sim_rule"][col] - res["VAR"]["base_rule"][col]).reindex(WP_IDX)
        m_dev = (res["MCE"]["sim_rule"][col] - res["MCE"]["base_rule"][col]).reindex(WP_IDX)
        ax.axvspan(1 - 0.5, 1 + 0.5, color=WQ_COLORS["teal"], alpha=0.07, lw=0)
        ax.plot(wp_x, v_dev.values, color=WQ_COLORS["teal"], lw=2.1, marker="o", ms=4, label="VAR (adaptive)")
        ax.plot(wp_x, m_dev.values, color=WQ_COLORS["amber"], lw=2.1, marker="s", ms=4, label="MCE (forward-looking)")
        style_axes(ax, title=title, ylabel="pp, quarterly annualized", zero_line=True)
        ax.set_xticks(wp_ticks)
        ax.set_xticklabels(wp_lbls, fontsize=8.5)
    axes[0].legend(loc="upper right", frameon=False, fontsize=8.5)
    fig.suptitle("Why Inflation Barely Moves: Delayed VAR Spike vs. Smoothed MCE Anticipation", x=0.02, ha="left", fontweight="bold", fontsize=12)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). Taylor-rule scenarios relative to baseline.", y=0.01)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(FIG_DIR / "02_wage_price_expectations.png")
    plt.close(fig)

    # ---- Chart 3: Unemployment Policy Gap (Rule vs Hold) ---------------------
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6), sharey=True)
    for ax, mode, sub in zip(axes, ["VAR", "MCE"], ["VAR expectations", "Model-consistent (MCE)"]):
        r_dev = (res[mode]["sim_rule"]["lur"] - res[mode]["base_rule"]["lur"]).reindex(PLOT_IDX)
        h_dev = (res[mode]["sim_hold"]["lur"] - res[mode]["base_hold"]["lur"]).reindex(PLOT_IDX)
        ax.axvspan(shock_i - 0.5, shock_i + 0.5, color=WQ_COLORS["teal"], alpha=0.07, lw=0)
        ax.plot(x_pos, r_dev.values, color=WQ_COLORS["teal"], lw=2.0, label="Fed follows Taylor rule")
        ax.plot(x_pos, h_dev.values, color=WQ_COLORS["amber"], lw=2.0, ls="--", label="Fed holds rate at baseline")
        style_axes(ax, title=f"Unemployment deviation ({sub})", ylabel="pp vs. baseline" if mode == "VAR" else None, zero_line=True)
        ax.set_xticks(tick_idx)
        ax.set_xticklabels(tick_lbl)
    axes[0].legend(loc="lower right", frameon=False, fontsize=8.5)
    fig.suptitle("Monetary Offset Effect: Persistent Labor Tightness Under VAR Vanishes Under MCE", x=0.02, ha="left", fontweight="bold", fontsize=12)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). Negative values indicate unemployment below baseline.", y=0.01)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(FIG_DIR / "03_unemployment_policy_gap.png")
    plt.close(fig)

    # ---- Chart 4: GTN Fiscal Impulse -----------------------------------------
    fig, ax = plt.subplots(figsize=(8.4, 3.3))
    b_gtn = res["VAR"]["base_rule"]["gtn"].reindex(PLOT_IDX)
    s_gtn = res["VAR"]["sim_rule"]["gtn"].reindex(PLOT_IDX)
    ax.plot(x_pos, b_gtn.values, color=WQ_COLORS["muted"], lw=1.8, label="Baseline federal transfers (GTN)")
    ax.plot(x_pos, s_gtn.values, color=WQ_COLORS["teal"], lw=2.2, label="With $1.2T check (+$4,800B SAAR in 2026Q4)")
    peak_val = float(s_gtn.loc[SHOCK_Q])
    ax.annotate(
        f"2026Q4 pulse:\n${peak_val:,.0f}B SAAR",
        xy=(shock_i, peak_val),
        xytext=(shock_i + 1.8, peak_val * 0.93),
        arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.9),
        fontsize=8.5,
        color=INK,
    )
    style_axes(ax, title="Federal Government Net Transfer Payments (GTN)", ylabel="$ billions, SAAR", zero_line=False)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(tick_lbl)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("${x:,.0f}B"))
    ax.legend(loc="upper right", frameon=False, fontsize=8.8)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). NIPA quarterly flows are expressed at seasonally adjusted annual rates.", y=0.01)
    fig.tight_layout(rect=(0, 0.05, 1, 0.98))
    fig.savefig(FIG_DIR / "04_fiscal_impulse_gtn.png")
    plt.close(fig)

    return [
        {
            "src": "figures/01_main_dashboard_var_mce.png",
            "caption": "Macroeconomic paths under VAR (left) and model-consistent expectations (right), comparing baseline, inertial Taylor rule, and a fixed policy rate.",
            "wide": True,
        },
        {
            "src": "figures/02_wage_price_expectations.png",
            "caption": "Quarterly annualized wage (PIECI) and core PCE (PICXFE) deviations. Forward-looking agents anticipate the reversal in 2026Q3 and smooth through the blip.",
            "wide": True,
        },
        {
            "src": "figures/03_unemployment_policy_gap.png",
            "caption": "Unemployment gap between the Taylor rule and an unaccommodated hold path. The persistent 2028 tightness under VAR nearly disappears under MCE.",
            "wide": True,
        },
        {
            "src": "figures/04_fiscal_impulse_gtn.png",
            "caption": "Exogenous one-quarter transfer pulse ($1.2T disbursed in 2026Q4 = +$4,800B SAAR) net of minor automatic UI stabilizer offsets.",
            "wide": True,
        },
    ]


def main() -> None:
    res = pd.read_pickle(SCENARIO_DIR / "results_cache.pkl")
    vintage = load_vintage()
    summary = pd.read_csv(DATA_DIR / "summary_table.csv").set_index("mode")
    vcomp = pd.read_csv(DATA_DIR / "vintage_comparison.csv")
    wp_df = pd.read_csv(DATA_DIR / "wage_price_mechanism.csv")
    ann_df = pd.read_csv(DATA_DIR / "annual_summary.csv")

    charts = make_charts(res, vintage)

    v = summary.loc["VAR"]
    m = summary.loc["MCE"]

    # Compact headline table for Part 1
    headline_df = pd.DataFrame(
        [
            {"Metric": "Real GDP growth, 2026Q4 (4-qtr %)", "Baseline": f"{v['base_gdp_4q_2026q4']:.2f}%", "VAR (Rule)": f"{v['rule_gdp_4q_2026q4']:.2f}%", "MCE (Rule)": f"{m['rule_gdp_4q_2026q4']:.2f}%"},
            {"Metric": "Real GDP growth payback, 2027Q4 (4-qtr %)", "Baseline": "—", "VAR (Rule)": f"{v['rule_gdp_4q_2027q4']:.2f}%", "MCE (Rule)": f"{m['rule_gdp_4q_2027q4']:.2f}%"},
            {"Metric": "Peak real GDP level deviation (%)", "Baseline": "0.00%", "VAR (Rule)": f"+{v['peak_gdp_level_pct']:.2f}%", "MCE (Rule)": f"+{m['peak_gdp_level_pct']:.2f}%"},
            {"Metric": "Same-quarter / 8-qtr cumulative multiplier", "Baseline": "—", "VAR (Rule)": f"{v['same_qtr_multiplier']:.2f} / {v['cum_8q_multiplier']:.2f}", "MCE (Rule)": f"{m['same_qtr_multiplier']:.2f} / {m['cum_8q_multiplier']:.2f}"},
            {"Metric": "Unemployment rate, 2026Q4 level (drop)", "Baseline": f"{v['base_lur_2026q4']:.2f}%", "VAR (Rule)": f"{v['rule_lur_2026q4']:.2f}% ({v['lur_peak_drop_rule_pp']:+.2f}pp)", "MCE (Rule)": f"{m['rule_lur_2026q4']:.2f}% ({m['lur_peak_drop_rule_pp']:+.2f}pp)"},
            {"Metric": "Unemployment dev. at 2028Q4, Rule vs. Hold (pp)", "Baseline": "0.00", "VAR (Rule)": f"{v['lur_dev_2028q4_rule_pp']:+.2f} vs. {v['lur_dev_2028q4_hold_pp']:+.2f}", "MCE (Rule)": f"{m['lur_dev_2028q4_rule_pp']:+.2f} vs. {m['lur_dev_2028q4_hold_pp']:+.2f}"},
            {"Metric": "Peak 4-qtr core PCE deviation (pp)", "Baseline": "0.00", "VAR (Rule)": f"{v['core_pce_4q_peak_rule_pp']:+.2f}", "MCE (Rule)": f"{m['core_pce_4q_peak_rule_pp']:+.2f}"},
            {"Metric": "Federal funds rate, 2026Q4 level (hike)", "Baseline": f"{v['base_rff_2026q4']:.2f}%", "VAR (Rule)": f"{v['rule_rff_2026q4']:.2f}% (+{v['rff_peak_hike_pp']*100:.0f}bp)", "MCE (Rule)": f"{m['rule_rff_2026q4']:.2f}% (+{m['rff_peak_hike_pp']*100:.0f}bp)"},
        ]
    )

    headline_html = df_to_booktabs_html(
        headline_df,
        caption="Headline Macroeconomic Effects: $1.2T Stimulus Check in 2026Q4",
        subtitle="FRB/US (October 2026 vintage, history through 2026Q2); fiscal closure dfpsrp=1",
        right_align_cols=["Baseline", "VAR (Rule)", "MCE (Rule)"],
    )

    # Compact vintage comparison table (VAR & MCE key rows)
    vcomp_fmt = vcomp.copy()
    for col in ("Jul 2026 Vintage", "Oct 2026 Vintage", "Diff (Oct - Jul)"):
        vcomp_fmt[col] = vcomp_fmt[col].map(lambda x: f"{x:+.2f}" if col.startswith("Diff") else f"{x:.2f}")
    vcomp_html = df_to_booktabs_html(
        vcomp_fmt,
        caption="Vintage Replication Check: July 2026 (frbus_python) vs. October 2026 (frbus_model)",
        subtitle="Baseline levels shifted toward tighter unemployment and higher rates; deviation multipliers and inflation channels replicate cleanly",
        highlight_rows=[2, 3, 4, 5, 10, 11],
        right_align_cols=["Jul 2026 Vintage", "Oct 2026 Vintage", "Diff (Oct - Jul)"],
    )

    memo_body = f"""
    <div class="measure">
      <div class="callout">
        <strong>Bottom line.</strong> A one-time $1.2 trillion transfer disbursed in 2026Q4 produces a sharp, single-quarter demand spike: real GDP jumps {v['peak_gdp_level_pct']:.2f}% above baseline (same-quarter multiplier {v['same_qtr_multiplier']:.2f}) and unemployment drops {abs(v['lur_peak_drop_rule_pp']):.2f}pp to {v['rule_lur_2026q4']:.2f}%, followed by rapid mean reversion in 2027. Core PCE inflation barely moves (+{v['core_pce_4q_peak_rule_pp']:.2f}pp under VAR expectations; {m['core_pce_4q_peak_rule_pp']:+.2f}pp under MCE). The inertial Taylor rule raises the funds rate by {v['rff_peak_hike_pp']*100:.0f}bp on impact (from {v['base_rff_2026q4']:.2f}% to {v['rule_rff_2026q4']:.2f}%) and unwinds the tightening over 2027–2028.
      </div>

      <p><strong>Policy specification and closure.</strong> We model a $5,000 payment to roughly 240 million adults totaling $1.2 trillion ($884.7 billion in constant chained dollars at the 2026Q4 GDP deflator of {v['pgdp_2026q4']:.2f}), delivered entirely in 2026Q4 via federal transfer payments (<code>gtn_aerr</code>). Because NIPA flows are seasonally adjusted annual rates (SAAR), a $1.2T single-quarter payment enters <code>gtn_aerr</code> at +$4,800B SAAR in 2026Q4 and returns to zero in 2027Q1. Endogenous unemployment-insurance stabilizers shave about $12B–$14B SAAR off realized <code>gtn</code> in 2026Q4. Fiscal closure uses surplus-ratio targeting (<code>dfpsrp=1</code>), matching the prior <code>frbus_python</code> specification; tax rates adjust only gradually over decades and do not alter 2026–2030 dynamics. We solve both backward-looking VAR expectations and forward-looking model-consistent expectations (<code>mce="mcap+wp"</code>, 60-year horizon, <code>drstar=1</code> after 10 years) starting in 2026Q3 so MCE agents anticipate the enacted 2026Q4 check one quarter ahead.</p>

      <p><strong>Real activity and multipliers.</strong> Under both expectation regimes, 4-quarter real GDP growth accelerates from {v['base_gdp_4q_2026q4']:.2f}% to {v['rule_gdp_4q_2026q4']:.2f}% in 2026Q4 before paying back to {v['rule_gdp_4q_2027q4']:.2f}% (VAR) or {m['rule_gdp_4q_2027q4']:.2f}% (MCE) in 2027Q4 as the one-time impulse exits the base. The eight-quarter cumulative fiscal multiplier is {v['cum_8q_multiplier']:.2f} under VAR and {m['cum_8q_multiplier']:.2f} under MCE. Why is the near-term real side insensitive to rational expectations? In FRB/US, <code>mce="mcap+wp"</code> switches asset pricing and wage-price setting to forward-looking optimization, but household consumption retains a large share of rule-of-thumb spenders who consume out of current disposable income regardless of the expectations regime.</p>

      <p><strong>Inflation mechanics: why $1.2 trillion moves prices so little.</strong> Core PCE (<code>picxfe</code>) has no direct output-gap or unemployment term in FRB/US. Tighter labor markets reach prices exclusively through ECI wage inflation (<code>pieci</code>), where the estimated coefficient on the lagged unemployment gap is flat (<code>y_pieci(2) = -0.0167</code>), and long-run inflation expectations (<code>ptr</code>, <code>pitarg</code>) remain anchored by construction. Under VAR expectations, the single-quarter labor crunch in 2026Q4 pushes quarterly annualized wage inflation up +0.44pp in 2027Q1 (+0.08pp on quarterly annualized core PCE) before reversing the next quarter, netting to just +0.03pp on a 4-quarter basis. Under MCE, wage- and price-setters foresee the immediate reversal: wage inflation nudges +0.03pp early in 2026Q3 and +0.04pp in 2026Q4 without any delayed overshoot, leaving 4-quarter core PCE inflation effectively flat (0.00pp).</p>

      <p><strong>Monetary policy recommendation: look through the spike, or lean modestly.</strong> The inertial Taylor rule prescribes a textbook response: a {v['rff_peak_hike_pp']*100:.0f}bp hike in 2026Q4 followed by gradual easing back toward baseline, which avoids compounding the 2027Q4 payback slowdown. Holding the funds rate fixed at baseline leaves unemployment {v['lur_dev_2028q4_hold_pp']:+.2f}pp below baseline by 2028Q4 under VAR expectations (versus {v['lur_dev_2028q4_rule_pp']:+.2f}pp under the rule), which had offered a durability argument for modest tightening. Under MCE, however, forward-looking wage-price adjustment closes that gap on its own: by 2028Q4 the hold scenario leaves unemployment only {m['lur_dev_2028q4_hold_pp']:+.2f}pp below baseline. The policy case therefore rests on avoiding expectation drift and acknowledging that real-world price-setting sits between pure VAR and pure MCE, not on fighting sustained model-implied inflation.</p>

      <p><strong>Vintage comparison and caveats.</strong> Updating from the July 2026 to the October 2026 Fed data package moved 2026Q2 into history and tightened the starting macro baseline: 2026Q4 baseline unemployment is 0.20pp lower (4.10% vs. 4.30%), baseline 4-quarter GDP growth is 0.07pp firmer (2.30% vs. 2.23%), and the baseline funds rate is 25bp higher (4.05% vs. 3.80%). Because FRB/US is nearly linear away from the effective lower bound (minimum funds rate stays above 3.18%), every deviation metric (multipliers, unemployment drop, core PCE response, and policy rate hike) replicates within 0.01pp of the July 2026 runs. Three caveats apply: (1) a single-quarter shock equal to 3.3% of GDP exceeds normal historical variance, so linear labor-market coefficients likely overstate how fast firms can adjust payrolls in one quarter; (2) anchored <code>ptr</code> and <code>pitarg</code> exclude fiscal-dominance or de-anchoring channels by assumption; and (3) starting unemployment of 4.10% leaves less real-resource slack than the July baseline, raising the risk of nonlinear supply bottlenecks not captured in FRB/US.</p>
    </div>

    <div class="breakout">
      {headline_html}
    </div>
    """

    # Part 3: Data package tables + downloadable CSV manifest
    wp_fmt = wp_df.copy()
    for c in wp_fmt.columns:
        if c != "Quarter":
            wp_fmt[c] = wp_fmt[c].map(lambda x: "0.00" if abs(x) < 0.005 else f"{x:+.2f}")
    wp_html = df_to_booktabs_html(
        wp_fmt,
        caption="Wage and Core Price Response Around Disbursement (Taylor Rule Scenarios)",
        subtitle="Quarterly annualized deviations from baseline (pp); illustrates MCE anticipation in 2026Q3 vs. VAR delayed spike in 2027Q1",
        highlight_rows=[1, 2],
        right_align_cols=[c for c in wp_fmt.columns if c != "Quarter"],
    )

    ann_fmt = ann_df.copy()
    for c in ann_fmt.columns:
        if c not in ("Mode", "Year"):
            if "bp" in c or "jobs" in c:
                ann_fmt[c] = ann_fmt[c].map(lambda x: "0.0" if abs(x) < 0.05 else f"{x:+.1f}")
            else:
                ann_fmt[c] = ann_fmt[c].map(lambda x: "0.00" if abs(x) < 0.005 else f"{x:+.2f}")
    ann_html = df_to_booktabs_html(
        ann_fmt,
        caption="Annual Scenario Summary (Taylor Rule Deviations from Baseline, 2026–2030)",
        subtitle="Annual averages for GDP, unemployment, and employment; Q4 levels for core PCE, funds rate, and 10-year Treasury",
        right_align_cols=[c for c in ann_fmt.columns if c not in ("Mode",)],
    )

    manifest_html = data_manifest_html(
        [
            {"path": "data/summary_table.csv", "description": "Headline macro metrics, multipliers, and peak effects for VAR and MCE", "format": "CSV"},
            {"path": "data/vintage_comparison.csv", "description": "October 2026 vs. July 2026 baseline and scenario comparison", "format": "CSV"},
            {"path": "data/wage_price_mechanism.csv", "description": "Quarterly unemployment gap, PIECI, and PICXFE deviations (2026Q3–2028Q1)", "format": "CSV"},
            {"path": "data/annual_summary.csv", "description": "Annual macro deviations (2026–2030) for VAR and MCE Taylor-rule paths", "format": "CSV"},
            {"path": "data/quarterly_paths.csv", "description": "Full quarterly levels and growth/inflation paths (2025Q1–2031Q4)", "format": "CSV"},
            {"path": "data/summary_numbers.json", "description": "Structured JSON summary with data vintage tag", "format": "JSON"},
        ]
    )

    data_package_html = "\n".join(
        [
            f'<div class="breakout">{vcomp_html}</div>',
            f'<div class="breakout">{wp_html}</div>',
            f'<div class="breakout">{ann_html}</div>',
            f'<div class="breakout">{manifest_html}</div>',
        ]
    )

    html_doc = render_memo_html(
        title="FRB/US Scenario: A $1.2 Trillion Stimulus Check in 2026Q4",
        subtitle="Output, labor-market, inflation, and policy-rate effects under VAR and model-consistent expectations",
        date_str="2026-12-06 (replicated from 2026-09)",
        vintage_label=f"{vintage['vintage_label']} (history through {vintage['histdata_end']})",
        model_spec="pyfrbus 1.1.1; VAR & MCE (mcap+wp, 60-yr); dfpsrp=1",
        scenario_path="scenarios/2026-09_stimulus_2026q4",
        memo_body_html=memo_body,
        charts=charts,
        data_package_html=data_package_html,
        footer_note=f"FRB/US Policy Simulation Memorandum | Data vintage {vintage['vintage_label']} | Replicated in frbus_model",
    )
    out_path = write_memo_html(SCENARIO_DIR / "memo.html", html_doc)
    print(f"Wrote {out_path} and 4 charts in {FIG_DIR}")


if __name__ == "__main__":
    main()
