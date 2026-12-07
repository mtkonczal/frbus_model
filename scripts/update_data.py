#!/usr/bin/env python3
"""Check or apply FRB/US data package updates from the Federal Reserve Board website.

Usage:
    .venv/bin/python scripts/update_data.py --check
    .venv/bin/python scripts/update_data.py --apply
    .venv/bin/python scripts/update_data.py --record-local
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DATA_DIR = REPO_ROOT / "data"
VINTAGE_PATH = DATA_DIR / "VINTAGE.json"
FED_PAGE_URL = "https://www.federalreserve.gov/econres/us-models-python.htm"
DEFAULT_ZIP_URL = "https://www.federalreserve.gov/econres/files/data_only_package.zip"
HEADERS = {"User-Agent": "frbus_model-updater/1.0 (macroeconomic research repo)"}

SNAPSHOT_COLS = ["XGDP", "XGDPN", "LUR", "RFF", "RG10", "PCXFE", "GFDBTNP"]
SNAPSHOT_QUARTERS = ["2026Q2", "2026Q4", "2027Q4", "2030Q4", "2036Q4"]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_vintage_record(
    hist_path: Path,
    long_path: Path,
    *,
    vintage_label: str,
    release_notes: str,
    data_package_url: str,
    remote_headers: dict | None = None,
) -> dict:
    df_h = pd.read_csv(hist_path, index_col=0)
    df_l = pd.read_csv(long_path, index_col=0)

    quarters = [q for q in SNAPSHOT_QUARTERS if q in df_l.index]
    if str(df_h.index[-1]) not in quarters and str(df_h.index[-1]) in df_l.index:
        quarters.insert(0, str(df_h.index[-1]))
    snap = {
        q: {c: round(float(df_l.loc[q, c]), 4) for c in SNAPSHOT_COLS if c in df_l.columns}
        for q in quarters
    }

    record = {
        "vintage_label": vintage_label,
        "release_notes": release_notes,
        "source_url": FED_PAGE_URL,
        "data_package_url": data_package_url,
        "pyfrbus_version": "1.1.1",
        "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "histdata_start": str(df_h.index[0]),
        "histdata_end": str(df_h.index[-1]),
        "histdata_rows": int(len(df_h)),
        "histdata_cols": int(df_h.shape[1]),
        "histdata_sha256": sha256_file(hist_path),
        "longbase_start": str(df_l.index[0]),
        "longbase_end": str(df_l.index[-1]),
        "longbase_rows": int(len(df_l)),
        "longbase_cols": int(df_l.shape[1]),
        "longbase_sha256": sha256_file(long_path),
        "baseline_snapshot": snap,
    }
    if remote_headers:
        record["remote_headers"] = remote_headers
    return record


def scrape_fed_page() -> dict:
    resp = requests.get(FED_PAGE_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    html = resp.text

    data_match = re.search(r'href=["\']([^"\']*data_only_package[^"\']*\.zip)["\']', html, re.I)
    pkg_match = re.search(r'href=["\']([^"\']*pyfrbus[^"\']*\.zip)["\']', html, re.I)
    updated_match = re.search(r"Last Update:\s*([^<\n]+)", html, re.I)

    data_url = urljoin(FED_PAGE_URL, data_match.group(1)) if data_match else DEFAULT_ZIP_URL
    pyfrbus_url = urljoin(FED_PAGE_URL, pkg_match.group(1)) if pkg_match else None
    last_update_text = updated_match.group(1).strip() if updated_match else None

    head = requests.head(data_url, headers=HEADERS, timeout=20, allow_redirects=True)
    remote_headers = {
        "status": head.status_code,
        "last_modified": head.headers.get("Last-Modified"),
        "etag": head.headers.get("ETag"),
        "content_length": head.headers.get("Content-Length"),
    }
    return {
        "page_last_update": last_update_text,
        "data_package_url": data_url,
        "pyfrbus_url": pyfrbus_url,
        "remote_headers": remote_headers,
    }


def print_baseline_diff(old_snap: dict, new_snap: dict) -> None:
    common_q = [q for q in new_snap if q in old_snap]
    if not common_q:
        print("No overlapping snapshot quarters to compare.")
        return
    print("\nBaseline comparison (new - old):")
    for q in common_q:
        rows = []
        for col in SNAPSHOT_COLS:
            if col in old_snap[q] and col in new_snap[q]:
                o = old_snap[q][col]
                n = new_snap[q][col]
                rows.append({"var": col, "old": o, "new": n, "diff": round(n - o, 4)})
        print(f"--- {q} ---")
        print(pd.DataFrame(rows).to_string(index=False))


def cmd_record_local() -> None:
    existing = json.loads(VINTAGE_PATH.read_text()) if VINTAGE_PATH.exists() else {}
    label = existing.get("vintage_label", "2026-10")
    notes = existing.get(
        "release_notes",
        "Federal Reserve FRB/US data-only package (recorded from local data/)",
    )
    url = existing.get("data_package_url", DEFAULT_ZIP_URL)
    record = build_vintage_record(
        DATA_DIR / "HISTDATA.TXT",
        DATA_DIR / "LONGBASE.TXT",
        vintage_label=label,
        release_notes=notes,
        data_package_url=url,
        remote_headers=existing.get("remote_headers"),
    )
    VINTAGE_PATH.write_text(json.dumps(record, indent=2) + "\n")
    print(f"Recorded local vintage to {VINTAGE_PATH}: histdata_end={record['histdata_end']}")


def cmd_check() -> int:
    local = json.loads(VINTAGE_PATH.read_text()) if VINTAGE_PATH.exists() else {}
    info = scrape_fed_page()
    rh = info["remote_headers"]
    print(f"Fed page: {FED_PAGE_URL}")
    print(f"Page Last Update: {info['page_last_update']}")
    print(f"Data package URL: {info['data_package_url']}")
    print(
        f"Remote zip HEAD: status={rh['status']}, last_modified={rh['last_modified']}, "
        f"content_length={rh['content_length']}, etag={rh['etag']}"
    )
    if local:
        print(
            f"Local VINTAGE.json: label={local.get('vintage_label')}, "
            f"histdata_end={local.get('histdata_end')}, "
            f"longbase_sha256={local.get('longbase_sha256', '')[:12]}..."
        )
        prev_rh = local.get("remote_headers")
        if prev_rh and prev_rh.get("etag") == rh.get("etag") and prev_rh.get("last_modified") == rh.get("last_modified"):
            print("Status: Remote headers match recorded local vintage.")
        else:
            print(
                "Note: Remote headers either were not yet cached locally or differ from VINTAGE.json. "
                "Inspect Last-Modified above or run with --apply to download and compare SHA-256."
            )
    return 0


def cmd_apply() -> int:
    local = json.loads(VINTAGE_PATH.read_text()) if VINTAGE_PATH.exists() else {}
    info = scrape_fed_page()
    data_url = info["data_package_url"]
    print(f"Downloading {data_url} ...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        zip_path = tmp / "data_only_package.zip"
        with requests.get(data_url, headers=HEADERS, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(zip_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)
        extract_dir = tmp / "extracted"
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_dir)

        hist_src = next(extract_dir.rglob("HISTDATA.TXT"))
        long_src = next(extract_dir.rglob("LONGBASE.TXT"))
        readme_src = next(extract_dir.rglob("README.TXT"), None)

        new_lb_sha = sha256_file(long_src)
        old_lb_sha = local.get("longbase_sha256")
        if new_lb_sha == old_lb_sha:
            print("Downloaded LONGBASE.TXT is byte-identical to local data/LONGBASE.TXT. Updating remote headers only.")
            if local:
                local["remote_headers"] = info["remote_headers"]
                local["checked_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                VINTAGE_PATH.write_text(json.dumps(local, indent=2) + "\n")
            return 0

        df_h = pd.read_csv(hist_src, index_col=0)
        vintage_label = datetime.now().strftime("%Y-%m")
        record = build_vintage_record(
            hist_src,
            long_src,
            vintage_label=vintage_label,
            release_notes=f"Federal Reserve FRB/US data-only package (downloaded {datetime.now().strftime('%Y-%m-%d')}, history through {df_h.index[-1]})",
            data_package_url=data_url,
            remote_headers=info["remote_headers"],
        )

        if local.get("baseline_snapshot"):
            print_baseline_diff(local["baseline_snapshot"], record["baseline_snapshot"])

        shutil.copy2(hist_src, DATA_DIR / "HISTDATA.TXT")
        shutil.copy2(long_src, DATA_DIR / "LONGBASE.TXT")
        if readme_src:
            shutil.copy2(readme_src, DATA_DIR / "README.TXT")
        VINTAGE_PATH.write_text(json.dumps(record, indent=2) + "\n")
        print(f"\nUpdated data/ to vintage {vintage_label} (histdata_end={record['histdata_end']}).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Check or apply Fed FRB/US data updates.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Check Fed page for update status (default)")
    group.add_argument("--apply", action="store_true", help="Download and apply new Fed data package")
    group.add_argument("--record-local", action="store_true", help="Rebuild VINTAGE.json from local data/")
    args = parser.parse_args()

    if args.record_local:
        cmd_record_local()
        return 0
    if args.apply:
        return cmd_apply()
    return cmd_check()


if __name__ == "__main__":
    raise SystemExit(main())
