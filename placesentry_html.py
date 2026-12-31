"""A self-contained, offline, progressively enhanced inspection report."""
from __future__ import annotations

import base64
import hashlib
from html import escape
import json
from collections import Counter


_CSS = """
:root{color-scheme:light;--ink:#1c2c29;--sub:#485d55;--line:#c4cec3;--paper:#f5f5ee;--accent:#28563e;--warn:#743e13}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:1rem/1.55 system-ui,sans-serif}
main,header,footer{max-width:68rem;margin:auto;padding:1.3rem clamp(1rem,4vw,3rem)}
header{border-bottom:2px solid var(--accent);padding-top:2.6rem}
h1,h2,.metric strong{font-family:Georgia,serif;line-height:1.15}h1{font-size:clamp(2rem,6vw,4rem);margin:.55rem 0}
h2{font-size:1.55rem;margin:0 0 .5rem}h3{font-size:1rem;margin:.25rem 0}p{margin:.35rem 0 .65rem}
section{margin:1rem 0 2rem}a{color:var(--accent)}
.brand,.kicker,.tag,code,pre,.path,.stamp{font-family:ui-monospace,Consolas,monospace}
.brand,.kicker{text-transform:uppercase;letter-spacing:.11em;font-weight:700;color:var(--accent);font-size:.8rem}
.sub,.path,.stamp,.dim{color:var(--sub)}.sub{max-width:65ch}.stamp{font-size:.88rem}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.6rem;margin:1.3rem 0}
.metric{padding:.85rem 1rem;border:1px solid var(--line);border-top:3px solid var(--accent);background:white}
.metric dt{font-size:.85rem;color:var(--sub)}.metric dd{margin:0}.metric strong{font-size:2rem;font-weight:normal;font-variant-numeric:tabular-nums}
.notice{padding:.7rem 1rem;background:#fff0d8;border-left:.3rem solid #aa671f;color:#603713}.notice p:last-child{margin-bottom:0}
.toolbar{padding:.85rem;background:#e7ede5;display:flex;gap:.7rem;align-items:end;flex-wrap:wrap;margin:1rem 0 .5rem}
label{display:grid;font-weight:600;font-size:.87rem;gap:.18rem}label.search{flex:1 1 16rem}
input,select,button{max-width:100%;background:white;color:var(--ink);min-height:2.65rem;font:inherit;border:1px solid #788d80;border-radius:.25rem;padding:.35rem .65rem}
button{cursor:pointer}button:hover{background:#f4f6f1}
:focus-visible{outline:3px solid #0059a8;outline-offset:3px}
.skip{position:absolute;top:.2rem;left:.3rem;padding:.25rem;background:white;transform:translateY(-180%)}.skip:focus{transform:none}
.entries{list-style:none;margin:.5rem 0 0;padding:0}
.finding{border-top:1px solid var(--line);padding:.9rem 0;overflow-wrap:anywhere}.row{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
.tag{display:inline-block;background:#dce8dc;color:#214a33;font-size:.82rem;padding:.12rem .45rem;border-radius:.2rem}
.severity{text-transform:capitalize;color:var(--warn);font-weight:600;font-size:.86rem}.path{margin:.2rem 0;font-size:.9rem}
summary{cursor:pointer;color:var(--accent);width:fit-content;font-weight:600}
pre{margin:.4rem 0;padding:.75rem;background:#eaeee8;color:var(--ink);white-space:pre-wrap;overflow-wrap:anywhere;font-size:.86rem}
dl{margin:.4rem 0}.stats{display:grid;grid-template-columns:minmax(9rem,auto) 1fr;gap:.1rem 1rem;max-width:37rem}
.stats dt{color:var(--sub)}.stats dd{margin:0;overflow-wrap:anywhere}
footer{border-top:1px solid var(--line);font-size:.85rem;color:var(--sub);padding-bottom:2rem}
[hidden]{display:none!important}@media(max-width:34rem){.metrics{grid-template-columns:1fr 1fr}.toolbar>*{width:100%}.stats{grid-template-columns:1fr}.stats dd{margin-bottom:.4rem}}
@media print{body{background:white;color:black;font-size:10pt}main,header,footer{padding:.4rem 0;max-width:none}.toolbar,.counter,.skip,#no-match{display:none!important}.entries .finding[hidden]{display:list-item!important}.finding{break-inside:avoid}.metrics{grid-template-columns:repeat(4,1fr)}details>*,details:not([open])>*,details::details-content{display:block!important;content-visibility:visible!important}summary{list-style:none}}
"""

_JS = """
(() => {
  const el = id => document.getElementById(id);
  const bar = el('controls'), search = el('search'), rule = el('rule'), sev = el('severity');
  const rows = Array.from(document.querySelectorAll('#findings-list > li'));
  if (!rows.length) return;
  const indexed = rows.map(row => [row, row.textContent.toLowerCase()]);
  function apply() {
    const q = search.value.trim().toLowerCase();
    let n = 0;
    for (const [row, text] of indexed) {
      const match = (!rule.value || row.dataset.rule === rule.value) &&
                    (!sev.value || row.dataset.severity === sev.value) && text.includes(q);
      row.hidden = !match;
      if (match) ++n;
    }
    el('count').textContent = n + ' of ' + rows.length + ' recorded findings shown.';
    el('no-match').hidden = n !== 0;
  }
  bar.hidden = false;
  search.addEventListener('input', apply);
  rule.addEventListener('change', apply);
  sev.addEventListener('change', apply);
  el('reset').addEventListener('click', () => {
    search.value = rule.value = sev.value = ''; apply(); search.focus();
  });
  let printClosed = [];
  window.addEventListener('beforeprint', () => {
    printClosed = Array.from(document.querySelectorAll('details:not([open])'));
    printClosed.forEach(d => {d.open = true;});
  });
  window.addEventListener('afterprint', () => {
    printClosed.forEach(d => {d.open = false;}); printClosed = [];
  });
  apply();
})();
"""


def _s(value):
    """Escape all report data for both HTML text and quoted attributes."""
    return escape(str(value).encode("utf-8", "replace").decode("utf-8"), quote=True)


def _hash(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode("ascii")


def _number(value):
    return f"{value:,}" if isinstance(value, int) and not isinstance(value, bool) else _s(value)


def _json(value):
    return _s(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))


def _metric(label, value):
    return f'<div class="metric"><dt>{label}</dt><dd><strong>{_number(value)}</strong></dd></div>'


def _options(items):
    return "".join(f'<option value="{_s(k)}">{_s(k)} ({n})</option>' for k,n in sorted(Counter(items).items()))


def _finding(f):
    rule, severity = _s(f.get("rule", "Unknown")), _s(f.get("severity", "unknown"))
    message, path = _s(f.get("message", "")), _s(f.get("path", ""))
    evidence = f.get("evidence", {})
    detail = (f'<details><summary>Evidence</summary><pre>{_json(evidence)}</pre></details>'
              if evidence else '<span class="dim">No additional evidence recorded.</span>')
    return (f'<li class="finding" data-rule="{rule}" data-severity="{severity}">'
            f'<div class="row"><span class="tag">{rule}</span><span class="severity">{severity}</span></div>'
            f'<h3>{message}</h3><p class="path">{path}</p>{detail}</li>')


def _baseline(data):
    if not isinstance(data, dict):
        return ""
    labels = (("new", "New"), ("resolved", "Resolved"), ("unchanged", "Unchanged"))
    metrics, groups = [], []
    counts = data.get("counts") or {}
    for key, label in labels:
        entries = data.get(key, [])
        total = counts.get(key, len(entries) if isinstance(entries, list) else entries)
        metrics.append(_metric(label, total))
        if isinstance(entries, list) and entries and key != "unchanged":
            groups.append(f'<details><summary>{label} entries ({len(entries)})</summary><pre>{_json(entries)}</pre></details>')
    return ('<section id="baseline"><p class="kicker">Change review</p><h2>Baseline comparison</h2>'
            '<p class="sub">Compares recorded findings, not live gameplay. A missing finding alone does not prove a repair.</p>'
            + '<dl class="metrics">' + "".join(metrics) + '</dl>' + "".join(groups) + '</section>')


def render_html(report: dict) -> str:
    """Return a standalone HTML document. Scan contents are treated as text only."""
    findings = report["findings"]
    counts, checks = report.get("counts", {}), report.get("checks", {})
    version = _s(report.get("tool_version", "unknown"))
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
              f"style-src 'sha256-{_hash(_CSS)}'; script-src 'sha256-{_hash(_JS)}'")
    bits = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<title>Place inspection report · PlaceSentry</title>', f'<style>{_CSS}</style></head><body>',
            '<a class="skip" href="#findings">Skip to findings</a><header><div class="brand">PlaceSentry / Field report</div>',
            '<h1>Place inspection</h1><p class="sub">Review static checks on serialized Roblox objects. '
            'Use the instance paths to locate items in Studio before changing your place.</p>',
            f'<p class="stamp">Scanner {version} · Report schema {_s(report.get("schema_version", "unknown"))}</p></header>',
            '<main><section aria-labelledby="overview"><p class="kicker">01 / Overview</p><h2 id="overview">Scan at a glance</h2>',
            '<dl class="metrics">', _metric("Recorded findings", len(findings)),
            _metric("Instances inspected", counts.get("instances", "—")), _metric("Parts in geometry scope", counts.get("workspace_parts","—")),
            _metric("Block boxes checked", counts.get("solid_block_boxes_checked","—")), '</dl>']
    notes = []
    if checks.get("geometry_incomplete"):
        notes.append("The geometry scan reached a work limit; not all candidate comparisons ran.")
    if checks.get("findings_omitted"):
        notes.append(f'{_number(checks["findings_omitted"])} finding(s) omitted from this report.')
    if notes:
        bits.extend(['<aside class="notice" aria-label="Coverage warning"><strong>Incomplete scan or output</strong><p>',
                     ' '.join(notes), '</p></aside>'])
    stats = [("Geometry scope", _s(counts.get("geometry_scope", "not recorded"))),
             ("Anchored parts", _number(counts.get("anchored_parts", "—"))),
             ("Geometry comparisons", f'{_number(checks.get("geometry_comparisons", "—"))} / {_number(checks.get("comparison_budget", "—"))} budget')]
    bits.extend(['<details><summary>Scan details</summary><dl class="stats">',
                 ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k,v in stats), '</dl>'])
    if counts.get("class_counts"):
        bits.extend(['<p>Instances by class</p><dl class="stats">',
                     ''.join(f'<dt>{_s(k)}</dt><dd>{_number(v)}</dd>' for k,v in sorted(counts["class_counts"].items())), '</dl>'])
    bits.extend(['</details></section>',_baseline(report.get("baseline")),
                 '<section id="findings" tabindex="-1"><p class="kicker">02 / Review</p><h2>Findings</h2>'])
    if findings:
        bits.extend(['<div id="controls" class="toolbar" role="search" aria-label="Filter findings" hidden>',
                     '<label class="search">Search findings<input id="search" type="search" placeholder="Path, message, or evidence"></label>',
                     '<label>Rule<select id="rule"><option value="">All rules</option>',
                     _options(str(f.get("rule","Unknown")) for f in findings),'</select></label>',
                     '<label>Severity<select id="severity"><option value="">All severities</option>',
                     _options(str(f.get("severity","unknown")) for f in findings),'</select></label>',
                     '<button type="button" id="reset">Clear filters</button></div>',
                     '<p class="counter" id="count" role="status" aria-live="polite"></p>',
                     '<p id="no-match" hidden>No findings match these filters. Clear the filters to see all entries.</p>',
                     '<ol id="findings-list" class="entries">', ''.join(_finding(f) for f in findings), '</ol>'])
    else:
        bits.append('<p>No findings were recorded by the checks that ran.</p>')
    bits.extend(['</section><section><p class="kicker">03 / Limits</p><h2>What this cannot verify</h2>',
                 '<p class="sub">This is a static XML inspection, not a Studio playtest. It cannot verify runtime logic, '
                 'rendered layout, physics, frame rate, or whether an overlap is intentional. A quiet report is not a release sign-off.</p>',
                 '</section></main><footer>PlaceSentry · Self-contained report · No network access required.</footer>',
                 f'<script>{_JS}</script></body></html>\n'])
    return ''.join(bits)
