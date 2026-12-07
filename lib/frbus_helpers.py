"""Standardized FRB/US loading, closure, monetary-policy, and sanity-check helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

from pyfrbus.frbus import Frbus
from pyfrbus.load_data import load_data

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
LONGBASE_PATH = DATA_DIR / "LONGBASE.TXT"
HISTDATA_PATH = DATA_DIR / "HISTDATA.TXT"
VINTAGE_JSON = DATA_DIR / "VINTAGE.json"
MODEL_XML = REPO_ROOT / "pyfrbus" / "models" / "model.xml"


def load_longbase(path: str | Path = LONGBASE_PATH) -> pd.DataFrame:
    """Load the FRB/US LONGBASE database as a PeriodIndex DataFrame."""
    return load_data(str(path))


def load_vintage(path: str | Path = VINTAGE_JSON) -> dict:
    """Load metadata for the active Fed FRB/US data vintage."""
    return json.loads(Path(path).read_text())


def make_model(mce: str | None = None, exogenize: Sequence[str] | None = None) -> Frbus:
    """Instantiate Frbus from the vendored model.xml and optionally exogenize variables."""
    model = Frbus(str(MODEL_XML), mce=mce) if mce else Frbus(str(MODEL_XML))
    if exogenize:
        model.exogenize(list(exogenize))
    return model


def apply_fiscal_closure(
    df: pd.DataFrame,
    start: pd.Period,
    end: pd.Period,
    mode: str = "dfpex",
) -> pd.DataFrame:
    """Configure the FRB/US fiscal closure switches over start..end (in-place on a copy).

    Modes:
      - "dfpex": Exogenize personal tax rate trptx at baseline trpt so debt/surplus
        rules do not mechanically offset a discretionary fiscal plan.
      - "dfpsrp": Surplus-ratio targeting (pyfrbus demo standard for non-fiscal or
        one-off transitory shocks).
      - "dfpdbt": Debt-to-GDP ratio targeting (LONGBASE baseline default).
    """
    out = df.copy()
    if mode == "dfpex":
        out.loc[start:end, "dfpdbt"] = 0
        out.loc[start:end, "dfpsrp"] = 0
        out.loc[start:end, "dfpex"] = 1
        out.loc[start:end, "trptx"] = out.loc[start:end, "trpt"]
    elif mode == "dfpsrp":
        out.loc[start:end, "dfpdbt"] = 0
        out.loc[start:end, "dfpsrp"] = 1
        out.loc[start:end, "dfpex"] = 0
    elif mode == "dfpdbt":
        out.loc[start:end, "dfpdbt"] = 1
        out.loc[start:end, "dfpsrp"] = 0
        out.loc[start:end, "dfpex"] = 0
    else:
        raise ValueError(f"Unknown fiscal closure mode: {mode!r}")
    return out


def apply_mce_rstar(
    df: pd.DataFrame,
    start: pd.Period,
    end: pd.Period,
    rstar_after_quarters: int = 39,
) -> pd.DataFrame:
    """Follow pyfrbus MCE convention: hold drstar=0 near term, turn on after 10 years."""
    out = df.copy()
    out.loc[start:end, "drstar"] = 0
    if rstar_after_quarters is not None:
        out.loc[(start + rstar_after_quarters) : end, "drstar"] = 1
    return out


def apply_rff_hold(df: pd.DataFrame, hold_periods: pd.PeriodIndex) -> pd.DataFrame:
    """Pin the federal funds rate to its baseline path over hold_periods via dmpex=1."""
    out = df.copy()
    out.loc[hold_periods, "dmpex"] = 1
    out.loc[hold_periods, "dmpintay"] = 0
    out.loc[hold_periods, "rfffix"] = out.loc[hold_periods, "rff"]
    return out


def check_baseline_tracking(
    base: pd.DataFrame,
    raw: pd.DataFrame,
    start: pd.Period,
    end: pd.Period,
    vars_to_check: Iterable[str] = ("rff", "xgdp", "lur", "pcxfe"),
    tol: float = 1e-4,
    label: str = "baseline",
) -> dict[str, float]:
    """Verify init_trac reproduced LONGBASE within tolerance across key series."""
    residuals: dict[str, float] = {}
    for v in vars_to_check:
        if v in base.columns and v in raw.columns:
            diff = (base.loc[start:end, v] - raw.loc[start:end, v]).abs().max()
            residuals[v] = float(diff)
    max_res = max(residuals.values()) if residuals else 0.0
    summary = ", ".join(f"{k}={val:.2e}" for k, val in residuals.items())
    print(f"[sanity:{label}] init_trac max |base - raw|: {summary}")
    if max_res > tol:
        raise AssertionError(
            f"[{label}] init_trac tracking residual {max_res:.2e} exceeded tolerance {tol:.2e}: {residuals}"
        )
    return residuals


def check_elb(
    sim: pd.DataFrame,
    start: pd.Period,
    end: pd.Period,
    threshold: float = 0.25,
    label: str = "sim",
) -> dict[str, object]:
    """Check whether the federal funds rate approaches or hits the effective lower bound."""
    rff = sim.loc[start:end, "rff"]
    min_val = float(rff.min())
    min_q = str(rff.idxmin())
    near_elb = min_val <= threshold
    if near_elb:
        print(f"[sanity:{label}] WARNING: rff approaches ELB: min={min_val:.2f}% in {min_q}")
    else:
        print(f"[sanity:{label}] ELB clear: min rff={min_val:.2f}% in {min_q}")
    return {"min_rff": min_val, "min_quarter": min_q, "near_elb": near_elb}


def annual_summary_table(
    sim: pd.DataFrame,
    base: pd.DataFrame,
    years: Sequence[int],
    vars_spec: Sequence[dict] | None = None,
) -> pd.DataFrame:
    """Aggregate quarterly scenario vs baseline into an annual summary table.

    Supported kinds in vars_spec entries:
      - {"col": "xgdp", "name": "Real GDP (% dev.)", "kind": "pct_dev", "agg": "mean"}
      - {"col": "lur", "name": "Unemployment rate (pp dev.)", "kind": "diff", "agg": "mean"}
      - {"col": "rg10", "name": "10-yr Treasury (bp dev.)", "kind": "bp_diff", "agg": "q4"}
      - {"col": "pcxfe", "name": "Core PCE 4-qtr (pp dev.)", "kind": "pct_chg4_diff", "agg": "q4"}
    """
    if vars_spec is None:
        vars_spec = [
            {"col": "xgdp", "name": "Real GDP (% dev.)", "kind": "pct_dev", "agg": "mean"},
            {"col": "lur", "name": "Unemployment (pp dev.)", "kind": "diff", "agg": "mean"},
            {"col": "leh", "name": "Employment (k jobs)", "kind": "k_diff", "agg": "mean"},
            {"col": "pcxfe", "name": "Core PCE Q4/Q4 (pp dev.)", "kind": "pct_chg4_diff", "agg": "q4"},
            {"col": "rff", "name": "Fed funds Q4 (pp dev.)", "kind": "diff", "agg": "q4"},
            {"col": "rg10", "name": "10-yr Treasury Q4 (bp dev.)", "kind": "bp_diff", "agg": "q4"},
        ]

    computed: dict[str, pd.Series] = {}
    for spec in vars_spec:
        col = spec["col"]
        kind = spec["kind"]
        if kind == "pct_dev":
            ser = (sim[col] / base[col] - 1.0) * 100.0
        elif kind == "diff":
            ser = sim[col] - base[col]
        elif kind == "bp_diff":
            ser = (sim[col] - base[col]) * 100.0
        elif kind == "k_diff":
            ser = (sim[col] - base[col]) * 1000.0
        elif kind == "pct_chg4_diff":
            ser = (sim[col].pct_change(4) - base[col].pct_change(4)) * 100.0
        elif kind == "ratio_gdp_pp":
            ser = (sim[col] / sim["xgdpn"] - base[col] / base["xgdpn"]) * 100.0
        elif kind == "neg_ratio_gdp_pp":
            ser = -(sim[col] / sim["xgdpn"] - base[col] / base["xgdpn"]) * 100.0
        else:
            raise ValueError(f"Unknown summary kind: {kind!r}")
        computed[spec["name"]] = ser

    rows = []
    for yr in years:
        q4 = pd.Period(f"{yr}Q4", freq="Q")
        yr_qs = pd.period_range(f"{yr}Q1", f"{yr}Q4", freq="Q")
        row: dict[str, object] = {"Year": yr}
        for spec in vars_spec:
            name = spec["name"]
            agg = spec.get("agg", "mean")
            ser = computed[name]
            if agg == "q4":
                row[name] = float(ser.loc[q4])
            elif agg == "mean":
                row[name] = float(ser.loc[yr_qs].mean())
            elif agg == "sum4":
                row[name] = float(ser.loc[yr_qs].sum() / 4.0)
            else:
                raise ValueError(f"Unknown aggregation: {agg!r}")
        rows.append(row)
    return pd.DataFrame(rows)
