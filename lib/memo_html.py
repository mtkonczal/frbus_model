"""Standalone print-ready HTML memo builder following Federal Press Light Mode."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd


def df_to_booktabs_html(
    df: pd.DataFrame,
    caption: str | None = None,
    subtitle: str | None = None,
    note: str | None = None,
    highlight_rows: Iterable[int] | None = None,
    right_align_cols: Sequence[str] | None = None,
) -> str:
    """Render a DataFrame as a clean booktabs HTML table with tabular numerals."""
    hl = set(highlight_rows or [])
    if right_align_cols is None:
        right_cols = {
            c
            for c in df.columns
            if pd.api.types.is_numeric_dtype(df[c])
            or str(c).lower() not in {"scenario", "mode", "source", "quarter", "file", "notes", "description", "metric"}
        }
    else:
        right_cols = set(right_align_cols)

    parts = ['<div class="table-wrap">']
    if caption or subtitle:
        parts.append('<div class="table-header">')
        parts.append('<div class="accent-bar"></div>')
        if caption:
            parts.append(f'<div class="table-title">{html.escape(caption)}</div>')
        if subtitle:
            parts.append(f'<div class="table-subtitle">{html.escape(subtitle)}</div>')
        parts.append("</div>")

    parts.append('<table class="booktabs">')
    parts.append("<thead><tr>")
    for col in df.columns:
        cls = ' class="num"' if col in right_cols else ""
        parts.append(f"<th{cls}>{html.escape(str(col))}</th>")
    parts.append("</tr></thead>")

    parts.append("<tbody>")
    for idx, (_, row) in enumerate(df.iterrows()):
        tr_cls = ' class="highlight"' if idx in hl else ""
        parts.append(f"<tr{tr_cls}>")
        for col in df.columns:
            cls = ' class="num"' if col in right_cols else ""
            val = row[col]
            text = "" if pd.isna(val) else str(val)
            parts.append(f"<td{cls}>{html.escape(text)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")

    if note:
        parts.append(f'<div class="table-note">{html.escape(note)}</div>')
    parts.append("</div>")
    return "\n".join(parts)


def data_manifest_html(files: Sequence[dict[str, str]]) -> str:
    """Render a clean manifest table linking to CSV/JSON deliverables in the scenario folder."""
    rows = ['<div class="table-wrap">', '<div class="table-header"><div class="accent-bar"></div>',
            '<div class="table-title">Saved Data Files</div>',
            '<div class="table-subtitle">Machine-readable tables and quarterly model output paths in this scenario directory</div></div>',
            '<table class="booktabs">',
            "<thead><tr><th>File</th><th>Contents</th><th>Format</th></tr></thead><tbody>"]
    for item in files:
        href = html.escape(item["path"])
        name = html.escape(item["path"])
        desc = html.escape(item["description"])
        fmt = html.escape(item.get("format", "CSV"))
        rows.append(
            f'<tr><td><a class="file-link" href="{href}">{name}</a></td>'
            f"<td>{desc}</td><td>{fmt}</td></tr>"
        )
    rows.append("</tbody></table></div>")
    return "\n".join(rows)


def render_memo_html(
    *,
    title: str,
    subtitle: str,
    date_str: str,
    vintage_label: str,
    model_spec: str,
    scenario_path: str,
    memo_body_html: str,
    charts: Sequence[dict[str, str]],
    data_package_html: str,
    footer_note: str = "Federal Reserve Board FRB/US Simulation Memo",
) -> str:
    """Assemble a standalone light-mode HTML memo (Memo -> Charts -> Data Package)."""
    chart_blocks = []
    for ch in charts:
        src = html.escape(ch["src"])
        alt = html.escape(ch.get("alt", ch.get("caption", "")))
        cap = html.escape(ch.get("caption", ""))
        wide_cls = " wide" if ch.get("wide", True) else ""
        chart_blocks.append(
            f'<figure class="chart-fig{wide_cls}">'
            f'<img src="{src}" alt="{alt}" loading="lazy" />'
            f"<figcaption>{cap}</figcaption>"
            f"</figure>"
        )
    charts_html = "\n".join(chart_blocks)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Jost:wght@400;500;600&family=Libre+Caslon+Text:ital,wght@0,400;0,700;1,400&family=Newsreader:opsz,wght@6..72,500;6..72,600&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #ffffff;
      --surface: #ffffff;
      --wash: #f2f6f6;
      --tint: #e3f0f1;
      --ink: #16191d;
      --muted: #4e5c5e;
      --rule: #d2dfe0;
      --accent: #0f5c66;
      --amber: #d55e00;
    }}

    * {{ box-sizing: border-box; }}

    html, body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Libre Caslon Text", Georgia, serif;
      font-size: 16px;
      line-height: 1.58;
      -webkit-font-smoothing: antialiased;
    }}

    .page {{
      max-width: 980px;
      margin: 0 auto;
      padding: 2.25rem 1.5rem 3.5rem;
    }}

    .measure {{
      max-width: 680px;
      margin: 0 auto;
    }}

    .breakout {{
      max-width: 940px;
      margin: 1.4rem auto;
    }}

    .memo-header {{
      max-width: 680px;
      margin: 0 auto 1.6rem;
      padding-bottom: 1.1rem;
      border-bottom: 2px solid var(--ink);
    }}

    .accent-bar {{
      width: 28px;
      height: 3px;
      background: var(--accent);
      margin-bottom: 0.55rem;
    }}

    .memo-kicker {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.82rem;
      font-weight: 600;
      color: var(--accent);
      margin-bottom: 0.3rem;
    }}

    h1 {{
      font-family: "Newsreader", Georgia, serif;
      font-weight: 600;
      font-size: 1.85rem;
      line-height: 1.18;
      margin: 0 0 0.45rem;
      color: var(--ink);
    }}

    .subtitle {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 1.02rem;
      font-weight: 400;
      color: var(--muted);
      margin: 0 0 0.9rem;
      line-height: 1.38;
    }}

    .meta-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 0.35rem 1.5rem;
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.84rem;
      color: var(--muted);
      background: var(--wash);
      padding: 0.65rem 0.9rem;
    }}

    .meta-grid strong {{
      color: var(--ink);
      font-weight: 600;
    }}

    .memo-nav {{
      max-width: 680px;
      margin: 0 auto 1.5rem;
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.85rem;
      display: flex;
      gap: 1.25rem;
      flex-wrap: wrap;
    }}

    .memo-nav a {{
      color: var(--accent);
      text-decoration: none;
      font-weight: 500;
    }}

    .memo-nav a:hover {{
      text-decoration: underline;
    }}

    h2 {{
      font-family: "Newsreader", Georgia, serif;
      font-weight: 600;
      font-size: 1.32rem;
      line-height: 1.25;
      margin: 1.75rem 0 0.6rem;
      color: var(--ink);
    }}

    h3 {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-weight: 600;
      font-size: 1.02rem;
      margin: 1.25rem 0 0.4rem;
      color: var(--ink);
    }}

    p {{
      margin: 0 0 0.9rem;
    }}

    p strong {{
      color: var(--ink);
    }}

    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.86em;
      background: var(--wash);
      padding: 0.08rem 0.28rem;
    }}

    .callout {{
      background: var(--wash);
      border-left: 3px solid var(--accent);
      padding: 0.85rem 1rem;
      margin: 1.1rem 0;
      font-size: 0.95rem;
    }}

    .section-break {{
      max-width: 940px;
      margin: 2.5rem auto 1.2rem;
      padding-top: 1.25rem;
      border-top: 2px solid var(--ink);
    }}

    .section-break h2 {{
      margin-top: 0;
    }}

    .section-lead {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.92rem;
      color: var(--muted);
      margin: 0 0 1.2rem;
      max-width: 680px;
    }}

    .charts-grid {{
      max-width: 940px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1.4rem 1.4rem;
    }}

    .chart-fig {{
      margin: 0;
      background: var(--surface);
    }}

    .chart-fig.wide {{
      grid-column: 1 / -1;
    }}

    .chart-fig img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid var(--rule);
    }}

    .chart-fig figcaption {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.84rem;
      color: var(--muted);
      margin-top: 0.42rem;
      line-height: 1.38;
    }}

    .table-wrap {{
      margin: 1.25rem auto;
      overflow-x: auto;
    }}

    .table-header {{
      margin-bottom: 0.45rem;
    }}

    .table-title {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-weight: 600;
      font-size: 0.98rem;
      color: var(--ink);
    }}

    .table-subtitle {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.83rem;
      color: var(--muted);
      margin-top: 0.1rem;
    }}

    table.booktabs {{
      width: 100%;
      border-collapse: collapse;
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.86rem;
      font-variant-numeric: tabular-nums;
      border-top: 2px solid var(--ink);
      border-bottom: 2px solid var(--ink);
    }}

    table.booktabs th {{
      text-align: left;
      font-weight: 600;
      color: var(--ink);
      padding: 0.42rem 0.45rem;
      border-bottom: 1.5px solid var(--ink);
      vertical-align: bottom;
      line-height: 1.25;
    }}

    table.booktabs td {{
      padding: 0.34rem 0.45rem;
      border-bottom: 1px solid var(--rule);
      color: var(--ink);
      vertical-align: top;
    }}

    table.booktabs tbody tr:last-child td {{
      border-bottom: none;
    }}

    table.booktabs tr.highlight td {{
      background: var(--wash);
      font-weight: 500;
    }}

    table.booktabs th.num,
    table.booktabs td.num {{
      text-align: right;
    }}

    .table-note {{
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.78rem;
      color: var(--muted);
      margin-top: 0.35rem;
      line-height: 1.35;
    }}

    .file-link {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.84em;
      color: var(--accent);
      text-decoration: none;
    }}

    .file-link:hover {{
      text-decoration: underline;
    }}

    footer.memo-footer {{
      max-width: 940px;
      margin: 2.5rem auto 0;
      padding-top: 0.8rem;
      border-top: 1px solid var(--rule);
      font-family: "Jost", Helvetica, Arial, sans-serif;
      font-size: 0.78rem;
      color: var(--muted);
    }}

    @media (max-width: 720px) {{
      .meta-grid {{ grid-template-columns: 1fr; }}
      .charts-grid {{ grid-template-columns: 1fr; }}
      .page {{ padding: 1.25rem 1rem 2.5rem; }}
    }}

    @media print {{
      @page {{
        size: letter;
        margin: 0.52in;
      }}
      html, body {{
        font-size: 10pt;
        line-height: 1.42;
      }}
      .page {{
        max-width: 100%;
        padding: 0;
      }}
      .measure, .memo-header, .breakout, .section-break, .charts-grid, footer.memo-footer {{
        max-width: 100%;
      }}
      .memo-nav {{ display: none; }}
      .section-break {{
        break-before: page;
        margin-top: 0;
      }}
      .chart-fig, .table-wrap, .callout {{
        break-inside: avoid;
      }}
      .charts-grid {{
        gap: 0.9rem;
      }}
      table.booktabs {{
        font-size: 8.5pt;
      }}
      a {{ color: var(--ink); text-decoration: none; }}
    }}
  </style>
</head>
<body>
  <main class="page">
    <header class="memo-header">
      <div class="accent-bar"></div>
      <div class="memo-kicker">FRB/US Policy Simulation Memorandum</div>
      <h1>{html.escape(title)}</h1>
      <p class="subtitle">{html.escape(subtitle)}</p>
      <div class="meta-grid">
        <div><strong>Date:</strong> {html.escape(date_str)}</div>
        <div><strong>Data vintage:</strong> {html.escape(vintage_label)}</div>
        <div><strong>Model setup:</strong> {html.escape(model_spec)}</div>
        <div><strong>Scenario directory:</strong> <code>{html.escape(scenario_path)}</code></div>
      </div>
    </header>

    <nav class="memo-nav" aria-label="Document sections">
      <a href="#memo">Memo</a>
      <a href="#charts">Charts</a>
      <a href="#data-package">Data package</a>
    </nav>

    <article id="memo">
      {memo_body_html}
    </article>

    <section id="charts" class="section-break">
      <h2>Charts</h2>
      <p class="section-lead">Deviations from the baseline projection unless labeled as levels. Palette follows the Working Questions Deep Teal and Amber standard.</p>
      <div class="charts-grid">
        {charts_html}
      </div>
    </section>

    <section id="data-package" class="section-break">
      <h2>Data Package</h2>
      <p class="section-lead">Scenario summary tables, annual paths, and links to machine-readable CSV outputs stored in <code>data/</code>.</p>
      {data_package_html}
    </section>

    <footer class="memo-footer">
      {html.escape(footer_note)}
    </footer>
  </main>
</body>
</html>
"""


def write_memo_html(path: str | Path, html_text: str) -> Path:
    """Write standalone HTML memo to disk."""
    out = Path(path)
    out.write_text(html_text, encoding="utf-8")
    return out
