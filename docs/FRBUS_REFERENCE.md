# FRB/US Technical Reference (`pyfrbus` 1.1.1)

Quick technical cheat sheet for building FRB/US policy simulations in `frbus_model`. Variable definitions live in `pyfrbus/models/model.xml` and documentation in `pyfrbus/docs/index.html`.

---

## 1. Core Variable Glossary

| Variable | Description | Units / Sign Convention |
|---|---|---|
| `xgdp` | Real GDP | Billions of chained $ (SAAR) |
| `xgdpn` | Nominal GDP | Billions of current $ (SAAR) |
| `xgap2` | Output gap (actual relative to potential GDP) | Percent (`> 0` = above potential) |
| `lur` | Civilian unemployment rate | Percent |
| `lurnat` | Natural rate of unemployment (NAIRU) | Percent |
| `leh` | Civilian employment (household survey) | Millions of persons (`* 1000` = thousands) |
| `pcxfe` | Core PCE price index | Index level (4-qtr inflation = `pcxfe.pct_change(4) * 100`) |
| `picxfe` | Core PCE inflation (quarterly annualized) | Percent, annualized |
| `pieci` | ECI wage/compensation inflation (quarterly annualized) | Percent, annualized |
| `ptr`, `pitarg` | Survey 10-yr inflation expectations / FOMC inflation target | Percent, annualized |
| `rff` | Effective federal funds rate | Percent |
| `rstar` | Neutral real federal funds rate (`drstar` controls learning) | Percent |
| `rg10`, `rg10p` | 10-year Treasury yield / 10-year term premium | Percent (`* 100` = basis points) |
| `gtn` | Federal government net transfer payments (NIPA) | Billions of current $ (SAAR) |
| `tpn` | Federal personal income tax receipts (NIPA) | Billions of current $ (SAAR) |
| `tcin` | Federal corporate income tax accruals (NIPA) | Billions of current $ (SAAR) |
| `trcit` | Trend average corporate income tax rate | Decimal / ratio (`tcin / ynicpn` scale) |
| `trpt`, `trptx` | Federal personal income tax rate / exogenous target rate | Ratio |
| `egfe`, `egfen` | Real / nominal federal non-compensation purchases | Chained / current $ billions (SAAR) |
| `pegfr`, `pxp` | Federal purchases relative price / business output deflator | Index (`nominal = egfe * 0.01 * pegfr * pxp`) |
| `gfsrpn` | Federal government net saving / surplus (NIPA, `+` = surplus) | Billions of current $ (SAAR) |
| `gfdbtnp` | Federal debt held by the public (nominal, end of quarter) | Billions of current $ |

---

## 2. NIPA SAAR Conversion Rules

All NIPA flow variables (`xgdp`, `xgdpn`, `gtn`, `tpn`, `tcin`, `egfen`, `gfsrpn`) are reported at **Seasonally Adjusted Annual Rates ($B SAAR)**:
- A **one-quarter** `$X` billion transfer requires adding `4 * X` ($B SAAR) in that single quarter.
  - Example: `$1,200B` stimulus check disbursed in `2026Q4` = `+$4,800B` SAAR in `gtn_aerr` in `2026Q4` only.
- A **multi-year** cumulative `$T` billion policy over a window `W` satisfies:
  $$\sum_{q \in W} \frac{\text{shock}_q^{\text{SAAR}}}{4} = T$$
- Always verify both the **ex-ante** static path sum and the **ex-post** endogenous primary (`tpn + tcin - egfen - egfln - gtn`) and total (`gfsrpn`) sums.

---

## 3. Fiscal Closure Switches

`LONGBASE.TXT` embeds a debt-stabilizing personal tax rule (`dfpdbt=1`) by default. Choose closure explicitly in every run:

- **Discretionary fiscal policy plans (`mode="dfpex"`):**
  Set `dfpdbt=0`, `dfpsrp=0`, `dfpex=1`, and pin `trptx = baseline trpt`. This reproduces `LONGBASE` exactly in `init_trac` while preventing endogenous tax rates from offsetting your fiscal scenario.
- **Non-fiscal shocks or short-lived one-off transfers (`mode="dfpsrp"`):**
  Set `dfpdbt=0`, `dfpsrp=1`, `dfpex=0` (surplus-ratio targeting, `pyfrbus` demo convention). Tax rates adjust gradually over a multi-decade horizon.

---

## 4. Monetary Policy & Expectations Modes

- **VAR expectations (`Frbus("pyfrbus/models/model.xml")`, default):**
  Backward-looking VAR expectations for financial and wage-price equations. Usually sufficient to solve through `2042Q4` or `START + 24..64` quarters.
- **Model-consistent expectations (`Frbus("pyfrbus/models/model.xml", mce="mcap+wp")`):**
  Forward-looking expectations in capital/asset markets (`mcap`) and wage-price setting (`wp`). Must be solved over a **60-year horizon** (`START + 240` quarters) so terminal conditions do not distort near-term dynamics, with `drstar=0` for the first 10 years and `drstar=1` from `START + 39` onward (matching `pyfrbus/demos/example2.py`).
  - Note: under MCE, agents see the entire announced policy path from `START`. Include at least 1 pre-implementation quarter after `START` if the policy is anticipated before taking effect.
- **Monetary policy counterfactuals:**
  - **Inertial Taylor rule (default):** `dmpintay=1` (already active in `LONGBASE`).
  - **Fed holds at baseline:** Either pin a finite window (e.g., 2 years) via `dmpex=1`, `dmpintay=0`, `rfffix = baseline rff` (returning to the Taylor rule afterward), or hold for the full horizon via `model.exogenize(["rff"])`.

---

## 5. Documented Model Mechanics & Solver Quirks

1. **Exogenizing `egfe` (federal purchases):**
   `pyfrbus` expects an `egfe_aerr` column whenever `egfe` is exogenized. Initialize `data["egfe_aerr"] = 0.0` before calling `init_trac`. Cut real purchases by `nominal_cut_saar / (0.01 * pegfr * pxp)` at baseline prices. Exogenizing `egfe` disables its small cyclical feedback to `xgap2` in both baseline and shock runs equally.
2. **Corporate income tax shocks (`tcin_aerr` vs `trcit`):**
   Direct shocks to `tcin_aerr` frequently fail to converge in the VAR solver. Instead, shock the trend average corporate tax rate `trcit` by `nominal_tax_hike_saar / ynicpn(baseline)`, which raises accruals ex ante by the intended dollar amount without breaking convergence (holding marginal rate `trfcim` unchanged).
3. **Flat wage-price Phillips curve:**
   Core PCE (`picxfe`) has no direct output-gap or unemployment term. Labor market tightness enters indirectly through wage inflation (`pieci`), where the estimated coefficient on `lur(-1) - lurnat(-1)` is `y_pieci(2) = -0.0167`, and `ptr` / `pitarg` remain anchored by assumption. Consequently, transitory demand shocks yield muted 4-quarter inflation deviations unless sustained or coupled with anchored-expectations drift.
4. **10-year Treasury channel:**
   `rg10` moves primarily through the expected path of short rates (`rff`) plus a term premium (`rg10p`) that responds to the expected output gap—there is no independent debt-supply crowding-out term on `rstar` or `rg10p`.
