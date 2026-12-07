# `frbus_model` — Federal Reserve FRB/US Scenario Workspace

Working repository for running macroeconomic policy simulations with the Federal Reserve Board's Python FRB/US platform (`pyfrbus`), producing FOMC/Tealbook-style briefing memos, Working Questions graphics, and machine-readable data packages.

## Quickstart

The repository uses a thin `--system-site-packages` Python 3.13 virtual environment (`.venv`) managed with `uv` that shares your system scientific packages (`pandas`, `scipy`, `numpy`, `matplotlib`, `lxml`, `networkx`, `requests`) and isolates only `sympy==1.3`, `symengine`, `multiprocess`, and vendored `pyfrbus 1.1.1`.

```bash
# Run an existing scenario and build its HTML memo
.venv/bin/python scenarios/2026-09_stimulus_2026q4/run_scenario.py
.venv/bin/python scenarios/2026-09_stimulus_2026q4/build_memo.py

# Scaffold a new scenario folder
.venv/bin/python scripts/new_scenario.py my_new_policy

# Check whether the Fed posted a newer FRB/US data package
.venv/bin/python scripts/update_data.py --check
# Download and apply an update (prints baseline diffs and updates data/VINTAGE.json)
.venv/bin/python scripts/update_data.py --apply
```

If setting up from a fresh clone:

```bash
uv venv --python python3 --system-site-packages .venv
uv pip install --python .venv/bin/python symengine "sympy==1.3" multiprocess
uv pip install --python .venv/bin/python --no-deps -e ./pyfrbus
```

## Active Data Vintage

Tracked in [`data/VINTAGE.json`](data/VINTAGE.json):
- **Vintage:** `2026-10` (October 2026 release from `https://www.federalreserve.gov/econres/us-models-python.htm`)
- **Historical sample (`HISTDATA.TXT`):** `1968Q1` through `2026Q2`
- **Baseline projection (`LONGBASE.TXT`):** `1962Q1` through `2176Q3`
- **Model:** `pyfrbus 1.1.1` (`pyfrbus/models/model.xml`)

## Directory Layout

- [`AGENTS.md`](AGENTS.md) — Canonical Fed macroeconomist instructions, simulation defaults, sanity checks, and memo contract (`GEMINI.md` and `CLAUDE.md` point here)
- [`docs/FRBUS_REFERENCE.md`](docs/FRBUS_REFERENCE.md) — FRB/US variable glossary, SAAR conversion rules, closure switches, and solver quirks
- [`data/`](data/) — Active Fed database (`LONGBASE.TXT`, `HISTDATA.TXT`, `README.TXT`, `VINTAGE.json`)
- [`pyfrbus/`](pyfrbus/) — Vendored Fed `pyfrbus 1.1.1` source and `models/model.xml`
- [`lib/`](lib/) — Shared FRB/US helpers (`frbus_helpers.py`), Working Questions palette (`style.py`), and HTML memo builder (`memo_html.py`)
- [`scripts/`](scripts/) — `update_data.py` and `new_scenario.py`
- [`scenarios/`](scenarios/) — One dated folder per exercise containing `run_scenario.py`, `build_memo.py`, `figures/`, `data/` CSVs, and `memo.html`

## Scenario Index

| Scenario | Date | Data Vintage | Summary | Deliverable |
|---|---|---|---|---|
| `$1.2T One-Time Stimulus Check (2026Q4)` | 2026-09 (replicated 2026-12) | 2026-10 | +3.28% GDP spike (0.23 same-qtr / 0.27–0.30 8-qtr multiplier), -1.41pp LUR, +49bp RFF, muted core PCE (+0.03pp VAR / 0.00pp MCE) | [`memo.html`](scenarios/2026-09_stimulus_2026q4/memo.html) |
| `$2T 10-Year Deficit Reduction (2027-2036)` | 2026-11 (replicated 2026-12) | 2026-10 | Main trough -0.30% (VAR) / -0.18% (MCE) GDP; 2036Q4 10-yr yield -14bp (VAR) / -24bp (MCE); debt/GDP -4.2 to -4.9pp | [`memo.html`](scenarios/2026-11_deficit_reduction_2027/memo.html) |
