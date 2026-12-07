"""Build Working Questions charts and standalone HTML memo for the 2027-2036 $2T deficit reduction plan."""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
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
from lib.style import (
    BG,
    INK,
    MUTED,
    RULE,
    WQ_COLORS,
    WQ_PALETTE,
    add_source_note,
    apply_wq_style,
    style_axes,
)

SCENARIO_DIR = Path(__file__).resolve().parent
DATA_DIR = SCENARIO_DIR / "data"
FIG_DIR = SCENARIO_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

PLOT_IDX = pd.period_range("2026Q1", "2036Q4", freq="Q")

LABEL = {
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

SHORT_LABEL = {
    "main": "Main (50/50, even)",
    "main_hold": "Main, Fed holds thru 2028",
    "main_rstar": "Main, r* learns",
    "phase3": "3-yr phase-in",
    "backload": "Back-loaded",
    "frontload": "Front-loaded",
    "allspend": "All purchases",
    "alltax": "All personal tax",
    "transfers": "Transfers + personal tax",
    "corp": "Purchases + corp. tax",
}


def compute_effects(sim: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "gdp_pct": (sim.xgdp / base.xgdp - 1.0) * 100.0,
            "lur_pp": sim.lur - base.lur,
            "emp_k": (sim.leh - base.leh) * 1000.0,
            "core_pce_pp": (sim.pcxfe.pct_change(4) - base.pcxfe.pct_change(4)) * 100.0,
            "rff_pp": sim.rff - base.rff,
            "rg10_bp": (sim.rg10 - base.rg10) * 100.0,
            "def_gdp_pp": -(sim.gfsrpn / sim.xgdpn - base.gfsrpn / base.xgdpn) * 100.0,
            "debt_gdp_pp": (sim.gfdbtnp / sim.xgdpn - base.gfdbtnp / base.xgdpn) * 100.0,
        }
    )


def format_xaxis(ax: plt.Axes) -> None:
    ax.set_xlim(PLOT_IDX[0].ordinal, PLOT_IDX[-1].ordinal)
    yrs = [p for p in PLOT_IDX if p.quarter == 1 and p.year % 2 == 0]
    ax.set_xticks([p.ordinal for p in yrs])
    ax.set_xticklabels([str(p.year) for p in yrs], fontsize=8.5)
    ax.axvline(pd.Period("2027Q1", freq="Q").ordinal - 0.5, color=RULE, lw=1.0, ls=":")


def plot_ser(ax: plt.Axes, ser: pd.Series, **kw) -> None:
    s = ser.reindex(PLOT_IDX)
    kw.setdefault("lw", 1.9)
    ax.plot([p.ordinal for p in PLOT_IDX], s.values, **kw)


def make_charts(
    E: dict[tuple[str, str], pd.DataFrame],
    T: pd.DataFrame,
    F: pd.DataFrame,
    Lit: pd.DataFrame,
    N: dict,
    vintage: dict,
) -> list[dict[str, str]]:
    apply_wq_style()
    c_var = WQ_COLORS["teal"]
    c_mce = WQ_COLORS["amber"]
    c_hold = WQ_COLORS["gold"]
    c_hold_mce = WQ_COLORS["steel"]

    # ---- Fig 1: Main Scenario Dashboard (3x2) --------------------------------
    panels = [
        ("gdp_pct", "Real GDP", "% deviation from baseline"),
        ("lur_pp", "Unemployment rate", "pp deviation"),
        ("emp_k", "Civilian employment", "thousands of jobs"),
        ("core_pce_pp", "Core PCE inflation (4-qtr)", "pp deviation"),
        ("rff_pp", "Federal funds rate", "pp deviation"),
        ("rg10_bp", "10-year Treasury yield", "bp deviation (model channel)"),
    ]
    fig, axes = plt.subplots(3, 2, figsize=(8.4, 8.6))
    for ax, (v, title, yl) in zip(axes.flat, panels):
        plot_ser(ax, E[("VAR", "main")][v], color=c_var, label="VAR expectations")
        plot_ser(ax, E[("MCE", "main")][v], color=c_mce, label="Model-consistent (MCE)")
        plot_ser(ax, E[("VAR", "main_hold")][v], color=c_hold, ls="--", lw=1.5, label="VAR, Fed holds thru 2028")
        plot_ser(ax, E[("MCE", "main_hold")][v], color=c_hold_mce, ls=":", lw=1.6, label="MCE, Fed holds thru 2028")
        style_axes(ax, title=title, ylabel=yl, zero_line=True)
        format_xaxis(ax)
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, frameon=False, fontsize=8.8, bbox_to_anchor=(0.5, 0.025))
    fig.suptitle("$2T Deficit Reduction from 2027Q1: Main Scenario Paths", x=0.02, ha="left", fontweight="bold", fontsize=12.5)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). 50/50 federal purchases and personal income tax, even pacing; dfpex=1 closure.", y=0.005)
    fig.tight_layout(rect=(0, 0.06, 1, 0.96))
    fig.savefig(FIG_DIR / "01_main_dashboard.png")
    plt.close(fig)

    # ---- Fig 2 & 3: Pacing and Composition Comparisons -----------------------
    def make_compare(fname: str, names: list[str], title: str) -> None:
        fig, axes = plt.subplots(2, 2, figsize=(8.4, 6.2), sharey="row")
        for j, mode in enumerate(["VAR", "MCE"]):
            for n, c in zip(names, WQ_PALETTE):
                plot_ser(axes[0, j], E[(mode, n)]["gdp_pct"], color=c, label=SHORT_LABEL[n])
                plot_ser(axes[1, j], E[(mode, n)]["rg10_bp"], color=c, label=SHORT_LABEL[n])
            style_axes(axes[0, j], title=f"Real GDP, % dev. ({mode})", ylabel="% deviation" if j == 0 else None, zero_line=True)
            style_axes(axes[1, j], title=f"10-yr Treasury, bp dev. ({mode})", ylabel="bp deviation" if j == 0 else None, zero_line=True)
            format_xaxis(axes[0, j])
            format_xaxis(axes[1, j])
        h, l = axes[0, 0].get_legend_handles_labels()
        fig.legend(h, l, loc="lower center", ncol=3, frameon=False, fontsize=8.5, bbox_to_anchor=(0.5, 0.03))
        fig.suptitle(title, x=0.02, ha="left", fontweight="bold", fontsize=12.2)
        add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). All plans scaled to $2T ex-ante over 2027–2036.", y=0.005)
        fig.tight_layout(rect=(0, 0.08, 1, 0.95))
        fig.savefig(FIG_DIR / fname)
        plt.close(fig)

    make_compare("02_pacing.png", ["main", "phase3", "backload", "frontload"], "Pacing Variants: Same $2T Total, Different Phase-In (50/50 Mix)")
    make_compare("03_composition.png", ["main", "allspend", "alltax", "transfers", "corp"], "Composition Variants: Same $2T Total, Even Pacing, Different Instruments")

    # ---- Fig 4: Fiscal Paths (Deficit & Debt/GDP) ----------------------------
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.4))
    for ax, (v, t) in zip(axes, [("def_gdp_pp", "Deficit, % of GDP (deviation)"), ("debt_gdp_pp", "Debt held by public, % of GDP (deviation)")]):
        plot_ser(ax, E[("VAR", "main")][v], color=c_var, label="VAR expectations")
        plot_ser(ax, E[("MCE", "main")][v], color=c_mce, label="Model-consistent (MCE)")
        style_axes(ax, title=t, ylabel="pp of GDP", zero_line=True)
        format_xaxis(ax)
    axes[0].legend(frameon=False, fontsize=8.8)
    fig.suptitle("Ex-Post Budget Effect: Lower Debt Service Amplifies Savings Under MCE", x=0.02, ha="left", fontweight="bold", fontsize=12)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). Main scenario (50/50 purchases & personal tax, inertial Taylor rule).", y=0.01)
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    fig.savefig(FIG_DIR / "04_fiscal_paths.png")
    plt.close(fig)

    # ---- Fig 5: 10-Year Yield Dumbbell Across Scenarios ----------------------
    order = list(LABEL)
    fig, ax = plt.subplots(figsize=(8.4, 5.2))
    for i, n in enumerate(order):
        for mode, c, dy in [("VAR", c_var, -0.15), ("MCE", c_mce, 0.15)]:
            r = T[(T.scenario == n) & (T["mode"] == mode)]
            if r.empty:
                continue
            r = r.iloc[0]
            y = len(order) - 1 - i + dy
            ax.plot([r.rg10_2027Q4_bp, r.rg10_2036Q4_bp], [y, y], color=c, lw=1.4, alpha=0.65)
            ax.plot(r.rg10_2027Q4_bp, y, "o", mfc=BG, mec=c, ms=5.8, label=f"{mode}: 2027Q4" if i == 0 else None)
            ax.plot(r.rg10_2036Q4_bp, y, "o", color=c, ms=5.8, label=f"{mode}: 2036Q4" if i == 0 else None)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([SHORT_LABEL[n] for n in reversed(order)], fontsize=8.8)
    style_axes(ax, title="10-Year Treasury Yield Deviation by Scenario (bp)", ylabel=None, zero_line=False)
    ax.axvline(0, color=INK, lw=0.8)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#e6eeee", lw=0.7)
    ax.set_xlabel("Basis points vs. baseline", fontsize=8.8, color=MUTED)
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(0.45, -0.12), ncol=4)
    add_source_note(fig, f"Source: FRB/US ({vintage['vintage_label']} vintage). Open circles = 2027Q4; filled circles = 2036Q4.", y=0.01)
    fig.tight_layout(rect=(0, 0.04, 1, 0.98))
    fig.savefig(FIG_DIR / "05_ten_year_range.png")
    plt.close(fig)

    # ---- Fig 6: 10-Year Yield Effect vs Actual Weekly Market Noise -----------
    files = sorted(glob.glob(str(SCENARIO_DIR / "data_ust_20261115" / "ust_*.csv")))
    d = pd.concat([pd.read_csv(f, usecols=["Date", "10 Yr"]) for f in files])
    d["Date"] = pd.to_datetime(d["Date"], format="%m/%d/%Y")
    y_ser = d.set_index("Date")["10 Yr"].sort_index().dropna()
    y_ser = y_ser[~y_ser.index.duplicated()]
    last = y_ser.index[-1]
    wk = y_ser.resample("W-FRI").last().dropna()
    dw = wk.diff().dropna() * 100.0
    w2 = dw[dw.index > last - pd.DateOffset(years=2)]
    sd2 = w2.std()

    mn = T[T.scenario == "main"].set_index("mode")
    var_27 = float(mn.loc["VAR", "rg10_2027Q4_bp"])
    mce_27 = float(mn.loc["MCE", "rg10_2027Q4_bp"])
    mce_36 = float(mn.loc["MCE", "rg10_2036Q4_bp"])

    fig, ax = plt.subplots(figsize=(8.4, 3.8))
    ax.bar(w2.index, w2.values, width=5, color=WQ_COLORS["muted"], alpha=0.65, label="Actual weekly change in 10-yr yield")
    ax.axhspan(-sd2, sd2, color=RULE, alpha=0.35, lw=0)
    ax.text(w2.index[2], sd2 + 1.2, f"±1 s.d. of weekly changes ({sd2:.1f}bp)", color=MUTED, fontsize=8)
    for v, c, lab in [
        (var_27, c_var, f"Plan, 2027Q4 (VAR): {var_27:+.1f}bp"),
        (mce_27, c_mce, f"Plan, 2027Q4 (MCE): {mce_27:+.1f}bp"),
        (mce_36, c_hold, f"Plan, 2036Q4 (MCE): {mce_36:+.1f}bp"),
    ]:
        ax.axhline(v, color=c, lw=1.7, ls="--", label=lab)
    style_axes(ax, title="Plan's 10-Year Yield Effect vs. Ordinary Weekly Treasury Volatility (Past 2 Years)", ylabel="Basis points", zero_line=True)
    ax.legend(frameon=False, fontsize=8.3, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    add_source_note(fig, f"Source: U.S. Treasury daily par yield curve (thru {N['latest_date']}) and FRB/US ({vintage['vintage_label']} vintage).", y=0.01)
    fig.tight_layout(rect=(0, 0.05, 1, 0.98))
    fig.savefig(FIG_DIR / "06_ten_year_vs_noise.png")
    plt.close(fig)

    # ---- Fig 7: Literature Comparison ----------------------------------------
    frb = {
        "debt_lo": float(F.bp_per_pp_debt.min()),
        "debt_hi": float(F.bp_per_pp_debt.max()),
        "def_lo": float(F.bp_per_pp_def.min()),
        "def_hi": float(F.bp_per_pp_def.max()),
        "debt_main": (float(F[(F.scenario == "main") & (F["mode"] == "VAR")].iloc[0].bp_per_pp_debt), float(F[(F.scenario == "main") & (F["mode"] == "MCE")].iloc[0].bp_per_pp_debt)),
        "def_main": (float(F[(F.scenario == "main") & (F["mode"] == "VAR")].iloc[0].bp_per_pp_def), float(F[(F.scenario == "main") & (F["mode"] == "MCE")].iloc[0].bp_per_pp_def)),
    }
    lit_rows = list(Lit.itertuples(index=False))
    rows = ["FRB/US (this memo)"] + [r.source for r in lit_rows]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.2), sharey=True)
    for ax, (lo_k, hi_k, main_k, col_lo, col_hi, title) in zip(
        axes,
        [
            ("debt_lo", "debt_hi", "debt_main", "debt_lo", "debt_hi", "bp per 1pp of debt/GDP"),
            ("def_lo", "def_hi", "def_main", "def_lo", "def_hi", "bp per 1pp of deficit/GDP"),
        ],
    ):
        ax.axvspan(frb[lo_k], frb[hi_k], color=c_var, alpha=0.10, lw=0)
        y0 = len(rows) - 1
        ax.plot([frb[lo_k], frb[hi_k]], [y0, y0], color=c_var, lw=6.5, alpha=0.45, solid_capstyle="butt")
        ax.plot(frb[main_k], [y0, y0], "o", color=c_var, ms=5.5)
        for i, r in enumerate(lit_rows):
            lo, hi = getattr(r, col_lo), getattr(r, col_hi)
            y = len(rows) - 2 - i
            if pd.isna(lo):
                ax.text(0.98, y, "n/a", transform=ax.get_yaxis_transform(), ha="right", va="center", color=WQ_COLORS["muted"], fontsize=8)
                continue
            if lo == hi:
                ax.plot(lo, y, "D", color=c_mce, ms=5.5)
            else:
                ax.plot([lo, hi], [y, y], color=c_mce, lw=6.5, alpha=0.55, solid_capstyle="butt")
        style_axes(ax, title=title, ylabel=None, zero_line=False)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color="#e6eeee", lw=0.7)
        ax.set_xlim(0, None)
    axes[0].set_yticks(range(len(rows)))
    axes[0].set_yticklabels(list(reversed(rows)), fontsize=8.5)
    fig.suptitle("FRB/US 2036 Rate Elasticities vs. Published Estimates", x=0.02, ha="left", fontweight="bold", fontsize=12)
    add_source_note(fig, "Shaded band: FRB/US range across all scenarios and VAR/MCE (2036). Dots: main case (VAR, MCE). Literature ranges are standard summary benchmarks.", y=0.01)
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    fig.savefig(FIG_DIR / "07_lit_compare.png")
    plt.close(fig)

    return [
        {"src": "figures/01_main_dashboard.png", "caption": "Main scenario (50/50 purchases and personal tax, even pacing) under VAR and MCE, plus Fed-holds-through-2028 counterfactuals.", "wide": True},
        {"src": "figures/02_pacing.png", "caption": "Pacing sensitivity across identical $2T 10-year totals under VAR (left) and MCE (right).", "wide": True},
        {"src": "figures/03_composition.png", "caption": "Composition sensitivity across spending, transfers, personal tax, and corporate tax mixes.", "wide": True},
        {"src": "figures/04_fiscal_paths.png", "caption": "Ex-post federal deficit and debt held by the public relative to baseline (% of GDP).", "wide": True},
        {"src": "figures/05_ten_year_range.png", "caption": "10-year Treasury yield deviation in 2027Q4 (open) and 2036Q4 (filled) across all scenarios.", "wide": True},
        {"src": "figures/06_ten_year_vs_noise.png", "caption": "Modeled 10-year yield reductions compared against observed Friday-to-Friday Treasury yield moves over the prior two years.", "wide": True},
        {"src": "figures/07_lit_compare.png", "caption": "2036 FRB/US rate elasticities per 1pp of debt/GDP and deficit/GDP against commonly cited empirical literature ranges.", "wide": True},
    ]


def main() -> None:
    res = pd.read_pickle(SCENARIO_DIR / "results_cache.pkl")
    vintage = load_vintage()
    T = pd.read_csv(DATA_DIR / "summary_table.csv")
    F = pd.read_csv(DATA_DIR / "lit_compare_frbus.csv")
    Lit = pd.read_csv(DATA_DIR / "lit_compare_reference.csv")
    N = json.loads((DATA_DIR / "ten_year_noise.json").read_text())
    vc = pd.read_csv(DATA_DIR / "vintage_comparison.csv")
    ann_df = pd.read_csv(DATA_DIR / "annual_summary_main.csv")
    log_text = (DATA_DIR / "run_log.txt").read_text()

    def base_of(name: str) -> str:
        return {"main_hold": "base_hold", "main_rstar": "base_rstar"}.get(name, "base_rule")

    E = {}
    for m in ("VAR", "MCE"):
        for n in LABEL:
            if n in res[m]:
                E[(m, n)] = compute_effects(res[m][n], res[m][base_of(n)])

    charts = make_charts(E, T, F, Lit, N, vintage)

    # Pull dynamic headline numbers
    T_core = T[T.scenario != "main_rstar"]
    v_main = T[(T["mode"] == "VAR") & (T.scenario == "main")].iloc[0]
    m_main = T[(T["mode"] == "MCE") & (T.scenario == "main")].iloc[0]
    v_hold = T[(T["mode"] == "VAR") & (T.scenario == "main_hold")].iloc[0]
    v_rstar = T[(T["mode"] == "VAR") & (T.scenario == "main_rstar")].iloc[0]
    v_allsp = T[(T["mode"] == "VAR") & (T.scenario == "allspend")].iloc[0]
    v_alltx = T[(T["mode"] == "VAR") & (T.scenario == "alltax")].iloc[0]
    v_trf = T[(T["mode"] == "VAR") & (T.scenario == "transfers")].iloc[0]
    v_front = T[(T["mode"] == "VAR") & (T.scenario == "frontload")].iloc[0]

    # Headline range table (Part 1)
    spec_rows = [
        ("Real GDP, trough (%)", "gdp_trough_pct", 1.0, "{:.2f}"),
        ("Unemployment rate, peak (pp)", "lur_peak_pp", 1.0, "{:+.2f}"),
        ("Civilian employment, trough (k jobs)", "emp_trough_k", 1.0, "{:,.0f}"),
        ("Core PCE inflation (4-qtr), max drop (pp)", "core_pce_min_pp", 1.0, "{:.2f}"),
        ("Federal funds rate, trough (bp)", "rff_trough_pp", 100.0, "{:.0f}"),
        ("10-year Treasury yield, 2027Q4 (bp)", "rg10_2027Q4_bp", 1.0, "{:.0f}"),
        ("10-year Treasury yield, 2036Q4 (bp)", "rg10_2036Q4_bp", 1.0, "{:.0f}"),
        ("Debt held by public, 2036Q4 (pp of GDP)", "debt_gdp_2036Q4_pp", 1.0, "{:.2f}"),
    ]
    hl_records = []
    for label, col, k, fmt in spec_rows:
        vx = T_core[T_core["mode"] == "VAR"]
        mx = T_core[T_core["mode"] == "MCE"]
        hl_records.append(
            {
                "Metric": label,
                "VAR Main": fmt.format(vx.loc[vx.scenario == "main", col].iloc[0] * k),
                "VAR Range": f"{fmt.format(vx[col].min() * k)} to {fmt.format(vx[col].max() * k)}",
                "MCE Main": fmt.format(mx.loc[mx.scenario == "main", col].iloc[0] * k),
                "MCE Range": f"{fmt.format(mx[col].min() * k)} to {fmt.format(mx[col].max() * k)}",
            }
        )
    headline_html = df_to_booktabs_html(
        pd.DataFrame(hl_records),
        caption="Headline Macroeconomic Effects Across Nine Scenarios (2027–2036)",
        subtitle="Deviations from baseline; range spans pacing, composition, and Fed-hold variants",
        right_align_cols=["VAR Main", "VAR Range", "MCE Main", "MCE Range"],
    )

    # Extract ex-post totals from run_log for prose accuracy
    def get_expost(tag: str, scen: str) -> str:
        for line in log_text.splitlines():
            if f"[{tag}] {scen}" in line:
                part = line.split("ex-post total ")[1].split("|")[0].strip()
                return part
        return "n/a"

    var_tot_main = get_expost("VAR", "main")
    mce_tot_main = get_expost("MCE", "main")

    # Early MCE backload peak
    m_back_peak = float(E[("MCE", "backload")]["gdp_pct"].loc["2027Q1":"2030Q4"].max())

    # 10-yr range across core scenarios
    rg10_27_min = float(T_core["rg10_2027Q4_bp"].min())
    rg10_27_max = float(T_core["rg10_2027Q4_bp"].max())
    rg10_30_min = float(T_core["rg10_2030Q4_bp"].min())
    rg10_30_max = float(T_core["rg10_2030Q4_bp"].max())
    rg10_36_min = float(T_core["rg10_2036Q4_bp"].min())
    rg10_36_max = float(T_core["rg10_2036Q4_bp"].max())

    # Literature summary values
    f_main = F[F.scenario == "main"].set_index("mode")

    # Minimum funds rate level across all scenarios (2027Q1-2036Q4)
    min_rff_all = min(
        float(res[m][n].loc["2027Q1":"2036Q4", "rff"].min())
        for m in ("VAR", "MCE")
        for n in LABEL
        if n in res[m]
    )

    memo_body = f"""
    <div class="measure">
      <div class="callout">
        <strong>Bottom line.</strong> A permanent $2 trillion ex-ante deficit reduction over 2027–2036 acts as a mild, manageable drag that monetary policy largely offsets. In the main case (50/50 purchases and personal taxes, even pacing), real GDP troughs at {v_main['gdp_trough_pct']:.2f}% (VAR) to {m_main['gdp_trough_pct']:.2f}% (MCE) below baseline in 2027, unemployment peaks +{v_main['lur_peak_pp']:.2f}pp (VAR) to +{m_main['lur_peak_pp']:.2f}pp (MCE) higher ({round(abs(v_main['emp_trough_k']))*1000:,.0f} to {round(abs(m_main['emp_trough_k']))*1000:,.0f} fewer jobs), and core PCE inflation dips at most {abs(v_main['core_pce_min_pp']):.2f}–{abs(m_main['core_pce_min_pp']):.2f}pp. The Taylor rule cuts the funds rate {abs(v_main['rff_trough_pp'])*100:.0f}bp (VAR) to {abs(m_main['rff_trough_pp'])*100:.0f}bp (MCE), lowering 2036 debt/GDP by {abs(v_main['debt_gdp_2036Q4_pp']):.1f}–{abs(m_main['debt_gdp_2036Q4_pp']):.1f}pp.
      </div>

      <p><strong>The plan and fiscal closure.</strong> We score $2 trillion of static deficit reduction over 2027Q1–2036Q4, scaled to nominal baseline GDP (roughly 0.5% of GDP per year under even pacing, $164B SAAR in 2027Q1 rising to $240B SAAR in 2036Q4) and held permanent at its 2036Q4 GDP share thereafter. The baseline <code>LONGBASE</code> database embeds a debt-stabilizing personal tax rule (<code>dfpdbt=1</code>) that would automatically cut taxes to offset deficit reduction. We replace it with exogenous personal tax rates pinned to the baseline path (<code>dfpex=1</code>, <code>trptx=trpt</code>) so fiscal tightening sticks. Under MCE (<code>mce="mcap+wp"</code>, 60-year horizon, <code>drstar=1</code> after 10 years), agents observe the enacted policy in 2026Q3 ahead of its 2027Q1 start.</p>

      <p><strong>Output, employment, and the monetary offset.</strong> Near-term drag is front-loaded because federal purchases hit aggregate demand dollar-for-dollar. Under VAR expectations, output bottoms out at {v_main['gdp_trough_pct']:.2f}% in {v_main['gdp_trough_q']}; under MCE, lower expected short rates lift equity and bond prices upon enactment, shrinking the trough by nearly 40% to {m_main['gdp_trough_pct']:.2f}% and returning GDP to baseline by 2031. Under VAR with fixed <code>r*</code>, a {v_main['gdp_2036Q4_pct']:.2f}% output gap lingers in 2036; enabling <code>r*</code> learning (<code>drstar=1</code>) closes that long-run gap (+{v_rstar['gdp_2036Q4_pct']:.2f}% by 2036Q4). Inflation effects are negligible throughout because FRB/US combines a flat wage Phillips curve with anchored long-run expectations. The decisive swing factor is monetary policy: when the Fed holds the funds rate at baseline through 2028, the VAR trough deepens to {v_hold['gdp_trough_pct']:.2f}% of GDP with +{v_hold['lur_peak_pp']:.2f}pp higher unemployment ({round(abs(v_hold['emp_trough_k']))*1000:,.0f} jobs lost).</p>

      <p><strong>Design matters more than headline size.</strong> Tax- and transfer-heavy mixes cost roughly one-third as much output as spending cuts: VAR troughs are {v_alltx['gdp_trough_pct']:.2f}% for all personal taxes and {v_trf['gdp_trough_pct']:.2f}% for transfers plus taxes, versus {v_allsp['gdp_trough_pct']:.2f}% for all federal purchases. Front-loading the $2T deepens the 2027 VAR trough to {v_front['gdp_trough_pct']:.2f}%. Under MCE, a 10-year back-loaded ramp is mildly expansionary early (+{m_back_peak:.2f}% peak GDP before 2031), because anticipated future rate cuts lower long yields before the fiscal tightening arrives.</p>

      <p><strong>The 10-year Treasury yield: model channel, market noise, and literature.</strong> In FRB/US, long rates fall through lower expected policy rates rather than direct debt-supply crowding out. In the main case, the 10-year yield drops {abs(v_main['rg10_2027Q4_bp']):.0f}bp (VAR) to {abs(m_main['rg10_2027Q4_bp']):.0f}bp (MCE) in 2027Q4, {abs(v_main['rg10_2030Q4_bp']):.0f}–{abs(m_main['rg10_2030Q4_bp']):.0f}bp in 2030Q4, and {abs(v_main['rg10_2036Q4_bp']):.0f}–{abs(m_main['rg10_2036Q4_bp']):.0f}bp by 2036Q4; across all core scenarios the 2036Q4 decline spans {abs(rg10_36_max):.0f}–{abs(rg10_36_min):.0f}bp (and {rg10_27_min:+.0f}bp to {rg10_27_max:+.0f}bp in 2027Q4). Against Treasury market volatility (weekly Friday changes have an {N['10y']['sd_weekly_change_bp']:.1f}bp standard deviation over the past decade and {100*N['10y']['share_weeks_abs_gt_14bp']:.0f}% of weeks move more than 14bp), the near-term impact sits inside ordinary weekly noise. Still, lower borrowing costs on a smaller debt stock help lift ex-post 10-year savings (including interest) to {var_tot_main} (VAR) and {mce_tot_main} (MCE). Expressed per 1pp of 2036 debt/GDP, the main case delivers {f_main.loc['VAR', 'bp_per_pp_debt']:.1f}–{f_main.loc['MCE', 'bp_per_pp_debt']:.1f}bp (full range {F.bp_per_pp_debt.min():.1f}–{F.bp_per_pp_debt.max():.1f}bp), matching Laubach (2009) and Engen &amp; Hubbard (2004) and sitting modestly above CBO's ~2–3bp rule, though through monetary offset rather than crowding out.</p>

      <p><strong>Vintage check (October 2026 vs. July 2026) and caveats.</strong> Re-running all 19 simulations on the October 2026 vintage shifts the baseline funds rate up +25bp to +49bp in 2026–2027 and trims baseline unemployment by 0.20pp, yet scenario deviations replicate tightly: max absolute difference across all 19 scenarios is {vc['gdp_diff'].abs().max():.3f}pp on trough GDP and {vc['rg10_2036_diff_bp'].abs().max():.1f}bp on 2036Q4 10-year yields. Key caveats: (1) <code>LONGBASE</code> is not CBO current law; (2) personal tax hikes act strictly via average tax rates with no marginal labor-supply distortion; (3) the simulated funds rate stays above {min_rff_all:.2f}% in every scenario so the ELB never binds; and (4) FRB/US has no independent sovereign term-premium channel from debt supply beyond the expected output gap.</p>
    </div>

    <div class="breakout">
      {headline_html}
    </div>
    """

    # Part 3: Data Package Tables
    # 1. 10-year scenario matrix
    order = list(LABEL)
    tenyr_rows = []
    for n in order:
        row = {"Scenario": SHORT_LABEL[n]}
        for m in ("VAR", "MCE"):
            sub = T[(T.scenario == n) & (T["mode"] == m)]
            if sub.empty:
                row[f"{m} 2027Q4"] = "—"
                row[f"{m} 2030Q4"] = "—"
                row[f"{m} 2036Q4"] = "—"
            else:
                r = sub.iloc[0]
                row[f"{m} 2027Q4"] = f"{r.rg10_2027Q4_bp:+.1f}"
                row[f"{m} 2030Q4"] = f"{r.rg10_2030Q4_bp:+.1f}"
                row[f"{m} 2036Q4"] = f"{r.rg10_2036Q4_bp:+.1f}"
        tenyr_rows.append(row)
    tenyr_html = df_to_booktabs_html(
        pd.DataFrame(tenyr_rows),
        caption="10-Year Treasury Yield Effects Across All Variants (bp, Deviation from Baseline)",
        subtitle=f"Compared against U.S. Treasury daily par curve (thru {N['latest_date']}): 1-yr weekly s.d. = {N['1y']['sd_weekly_change_bp']:.1f}bp; 13-wk s.d. = {N['1y']['sd_13wk_change_bp']:.0f}bp",
        highlight_rows=[0],
        right_align_cols=["VAR 2027Q4", "VAR 2030Q4", "VAR 2036Q4", "MCE 2027Q4", "MCE 2030Q4", "MCE 2036Q4"],
    )

    # 2. Literature elasticity comparison table
    lit_tbl_rows = [
        {
            "Source": "FRB/US (this memo): full range",
            "bp / 1pp debt/GDP": f"{F.bp_per_pp_debt.min():.1f}–{F.bp_per_pp_debt.max():.1f}",
            "bp / 1pp deficit/GDP": f"{F.bp_per_pp_def.min():.0f}–{F.bp_per_pp_def.max():.0f}",
            "Notes": "All scenarios, VAR and MCE, 2036",
        },
        {
            "Source": "FRB/US (this memo): main (VAR / MCE)",
            "bp / 1pp debt/GDP": f"{f_main.loc['VAR', 'bp_per_pp_debt']:.1f} / {f_main.loc['MCE', 'bp_per_pp_debt']:.1f}",
            "bp / 1pp deficit/GDP": f"{f_main.loc['VAR', 'bp_per_pp_def']:.0f} / {f_main.loc['MCE', 'bp_per_pp_def']:.0f}",
            "Notes": "50/50 split, even pacing",
        },
    ]
    notes_map = {
        "CBO: Gamber & Seliski (2019)": "Basis for CBO rule of thumb",
        "CBO: Neveu & Schafer (2024)": "CBO updated estimate",
        "Laubach (2009)": "Projected debt; 5-yr-ahead forward rates",
        "Engen & Hubbard (2004)": "Debt and long-term rates",
        "Gale & Orszag (2004)": "Projected-deficit effect",
    }
    def rng_str(lo, hi):
        if pd.isna(lo):
            return "n/a"
        return f"{lo:.0f}" if lo == hi else f"{lo:.0f}–{hi:.0f}"
    for _, r in Lit.iterrows():
        lit_tbl_rows.append(
            {
                "Source": r.source,
                "bp / 1pp debt/GDP": rng_str(r.debt_lo, r.debt_hi),
                "bp / 1pp deficit/GDP": rng_str(r.def_lo, r.def_hi),
                "Notes": notes_map.get(r.source, ""),
            }
        )
    lit_html = df_to_booktabs_html(
        pd.DataFrame(lit_tbl_rows),
        caption="2036 10-Year Yield Elasticities vs. Published Literature",
        subtitle="Literature ranges are standard summary benchmarks; verify against original papers before formal citation",
        highlight_rows=[0, 1],
        right_align_cols=["bp / 1pp debt/GDP", "bp / 1pp deficit/GDP"],
    )

    # 3. Vintage comparison subset (main, main_hold, allspend, alltax, backload, frontload, main_rstar)
    vc_sub = vc[vc.scenario.isin(["main", "main_hold", "main_rstar", "allspend", "alltax", "backload", "frontload"])].copy()
    vc_fmt = pd.DataFrame(
        {
            "Mode": vc_sub["mode"],
            "Scenario": vc_sub["scenario"],
            "GDP Trough Jul (%)": vc_sub["gdp_trough_jul"].map(lambda x: f"{x:.2f}"),
            "GDP Trough Oct (%)": vc_sub["gdp_trough_oct"].map(lambda x: f"{x:.2f}"),
            "Diff (pp)": vc_sub["gdp_diff"].map(lambda x: f"{x:+.3f}"),
            "10-yr 2036 Jul (bp)": vc_sub["rg10_2036Q4_jul"].map(lambda x: f"{x:+.1f}"),
            "10-yr 2036 Oct (bp)": vc_sub["rg10_2036Q4_oct"].map(lambda x: f"{x:+.1f}"),
            "Diff (bp)": vc_sub["rg10_2036_diff_bp"].map(lambda x: f"{x:+.1f}"),
        }
    )
    vc_html = df_to_booktabs_html(
        vc_fmt,
        caption="Vintage Replication Check: July 2026 (frbus_python) vs. October 2026 (frbus_model)",
        subtitle=f"Max deviation across all 19 runs: {vc['gdp_diff'].abs().max():.3f}pp on trough GDP and {vc['rg10_2036_diff_bp'].abs().max():.1f}bp on 2036Q4 10-year yield",
        right_align_cols=[c for c in vc_fmt.columns if c not in ("Mode", "Scenario")],
    )

    # 4. Annual main scenario path (2027-2036)
    ann_fmt = ann_df.copy()
    for c in ann_fmt.columns:
        if c not in ("Mode", "Year"):
            if "bp" in c or "jobs" in c:
                ann_fmt[c] = ann_fmt[c].map(lambda x: "0.0" if abs(x) < 0.05 else f"{x:+.1f}")
            else:
                ann_fmt[c] = ann_fmt[c].map(lambda x: "0.00" if abs(x) < 0.005 else f"{x:+.2f}")
    ann_html = df_to_booktabs_html(
        ann_fmt,
        caption="Annual Main Scenario Path (Deviations from Baseline, 2027–2036)",
        subtitle="Annual means for GDP, unemployment, employment, and deficit/GDP; Q4 values for core PCE, funds rate, 10-yr yield, and debt/GDP",
        right_align_cols=[c for c in ann_fmt.columns if c != "Mode"],
    )

    manifest_html = data_manifest_html(
        [
            {"path": "data/summary_table.csv", "description": "Full 19-row scenario summary across VAR, MCE, and VAR r* sensitivity", "format": "CSV"},
            {"path": "data/vintage_comparison.csv", "description": "Side-by-side October 2026 vs. July 2026 comparison across all 19 runs", "format": "CSV"},
            {"path": "data/annual_summary_main.csv", "description": "Annual macro and fiscal deviations (2027–2036) for VAR and MCE main cases", "format": "CSV"},
            {"path": "data/quarterly_paths_main.csv", "description": "Quarterly deviations (2026Q1–2036Q4) for main and main_hold in VAR & MCE", "format": "CSV"},
            {"path": "data/lit_compare_frbus.csv", "description": "FRB/US 2036 yield elasticities per 1pp of debt/GDP and deficit/GDP", "format": "CSV"},
            {"path": "data/lit_compare_reference.csv", "description": "Published literature benchmark ranges (CBO, Laubach, Engen-Hubbard, Gale-Orszag)", "format": "CSV"},
            {"path": "data/ten_year_noise.json", "description": "U.S. Treasury 10-yr weekly and 13-week volatility statistics", "format": "JSON"},
            {"path": "data/run_log.txt", "description": "Solver timing, ex-ante/ex-post budget scores, and ELB checks", "format": "TXT"},
        ]
    )

    data_package_html = "\n".join(
        [
            f'<div class="breakout">{tenyr_html}</div>',
            f'<div class="breakout">{lit_html}</div>',
            f'<div class="breakout">{vc_html}</div>',
            f'<div class="breakout">{ann_html}</div>',
            f'<div class="breakout">{manifest_html}</div>',
        ]
    )

    html_doc = render_memo_html(
        title="FRB/US Scenario: A $2 Trillion, 10-Year Deficit Reduction Plan Starting 2027Q1",
        subtitle="Macroeconomic, monetary-policy, and 10-year Treasury yield effects across pacing and composition variants",
        date_str="2026-12-06 (replicated from 2026-11)",
        vintage_label=f"{vintage['vintage_label']} (history through {vintage['histdata_end']})",
        model_spec="pyfrbus 1.1.1; VAR & MCE (mcap+wp, 60-yr); dfpex=1",
        scenario_path="scenarios/2026-11_deficit_reduction_2027",
        memo_body_html=memo_body,
        charts=charts,
        data_package_html=data_package_html,
        footer_note=f"FRB/US Policy Simulation Memorandum | Data vintage {vintage['vintage_label']} | Replicated in frbus_model",
    )
    out_path = write_memo_html(SCENARIO_DIR / "memo.html", html_doc)
    print(f"Wrote {out_path} and 7 charts in {FIG_DIR}")


if __name__ == "__main__":
    main()
