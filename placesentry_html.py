"""A self-contained, offline, progressively enhanced inspection report."""
from __future__ import annotations

import base64
import hashlib
from html import escape
from importlib.resources import files
import json
from collections import Counter
from placesentry_i18n import LANGUAGES, tr


_CSS = files("placesentry_assets").joinpath("report.css").read_text(encoding="utf-8")

_JS = files("placesentry_assets").joinpath("report.js").read_text(encoding="utf-8")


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


def _options(items, lang="en", translate_values=False):
    return "".join(
        f'<option value="{_s(key)}">{_s(tr(key, lang) if translate_values else key)} ({n})</option>'
        for key, n in sorted(Counter(items).items())
    )


def _finding(f, lang):
    rule, severity = str(f.get("rule", "Unknown")), str(f.get("severity", "unknown"))
    message = _s(tr(str(f.get("message", "")), lang))
    path = _s(f.get("path", ""))
    evidence = f.get("evidence", {})
    if evidence:
        detail = f'<details><summary>{_s(tr("Evidence", lang))}</summary><pre>{_json(evidence)}</pre></details>'
    else:
        detail = f'<span class="dim">{_s(tr("No additional evidence recorded.", lang))}</span>'
    return (
        f'<li class="finding" data-rule="{_s(rule)}" data-severity="{_s(severity)}">'
        f'<div class="row"><span class="tag">{_s(rule)}</span>'
        f'<span class="severity">{_s(tr(severity, lang))}</span></div>'
        f'<h3>{message}</h3><p class="path">{path}</p>{detail}</li>'
    )


def _baseline(data, lang):
    if not isinstance(data, dict):
        return ""
    labels = (("new", "New"), ("resolved", "Resolved"), ("unchanged", "Unchanged"))
    metrics, groups = [], []
    counts = data.get("counts") or {}
    for key, label in labels:
        entries = data.get(key, [])
        total = counts.get(key, len(entries) if isinstance(entries, list) else entries)
        localized = tr(label, lang)
        metrics.append(_metric(_s(localized), total))
        if isinstance(entries, list) and entries and key != "unchanged":
            summary = _s(tr("{label} entries ({n})", lang, label=localized, n=len(entries)))
            # Preserve canonical English machine-readable evidence here.
            groups.append(f'<details><summary>{summary}</summary><pre>{_json(entries)}</pre></details>')
    return (
        f'<section id="baseline"><p class="kicker">{_s(tr("Change review", lang))}</p>'
        f'<h2>{_s(tr("Baseline comparison", lang))}</h2>'
        f'<p class="sub">{_s(tr("Compares recorded findings, not live gameplay. A missing finding alone does not prove a repair.", lang))}</p>'
        + '<dl class="metrics">' + "".join(metrics) + '</dl>' + "".join(groups) + '</section>'
    )


def render_html(report: dict, lang: str = "en") -> str:
    """Render localized presentation; instance identifiers and evidence are unchanged."""
    if lang not in LANGUAGES:
        raise ValueError("Unsupported report language.")
    def t(text, **values):
        return _s(tr(text, lang, **values))

    findings = report["findings"]
    counts, checks = report.get("counts", {}), report.get("checks", {})
    version = _s(report.get("tool_version", "unknown"))
    policy = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
              f"style-src 'sha256-{_hash(_CSS)}'; script-src 'sha256-{_hash(_JS)}'")
    bits = [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
        f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{t("Place inspection report")} · PlaceSentry</title><style>{_CSS}</style></head><body>',
        f'<a class="skip" href="#findings">{t("Skip to findings")}</a><header><div class="brand">PlaceSentry / {t("Field report")}</div>',
        f'<h1>{t("Place inspection")}</h1><p class="sub">{t("Review static checks on serialized Roblox objects. Use the instance paths to locate items in Studio before changing your place.")}</p>',
        f'<p class="stamp">{t("Scanner")} {version} · {t("Report schema")} {_s(report.get("schema_version", "unknown"))}</p></header>',
        f'<main><section aria-labelledby="overview"><p class="kicker">01 / {t("Overview")}</p><h2 id="overview">{t("Scan at a glance")}</h2>',
        '<dl class="metrics">', _metric(t("Recorded findings"), len(findings)),
        _metric(t("Instances inspected"), counts.get("instances", "—")),
        _metric(t("Parts in geometry scope"), counts.get("workspace_parts", "—")),
        _metric(t("Block boxes checked"), counts.get("solid_block_boxes_checked", "—")), '</dl>',
    ]
    notes = []
    if checks.get("geometry_incomplete"):
        notes.append(t("The geometry scan reached a work limit; not all candidate comparisons ran."))
    if checks.get("findings_omitted"):
        notes.append(t("{n} finding(s) omitted from this report.", n=checks["findings_omitted"]))
    if notes:
        bits.extend([
            f'<aside class="notice" aria-label="{t("Coverage warning")}"><strong>{t("Incomplete scan or output")}</strong><p>',
            ' '.join(notes), '</p></aside>',
        ])

    stats = [
        (t("Geometry scope"), _s(counts.get("geometry_scope", "not recorded"))),
        (t("Anchored parts"), _number(counts.get("anchored_parts", "—"))),
        (t("Geometry comparisons"), f'{_number(checks.get("geometry_comparisons", "—"))} / {_number(checks.get("comparison_budget", "—"))} {t("budget")}'),
    ]
    bits.extend([
        f'<details><summary>{t("Scan details")}</summary><dl class="stats">',
        ''.join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in stats), '</dl>',
    ])
    if counts.get("class_counts"):
        bits.extend([
            f'<p>{t("Instances by class")}</p><dl class="stats">',
            ''.join(f'<dt>{_s(k)}</dt><dd>{_number(v)}</dd>' for k, v in sorted(counts["class_counts"].items())), '</dl>',
        ])
    bits.extend([
        '</details></section>', _baseline(report.get("baseline"), lang),
        f'<section id="findings" tabindex="-1"><p class="kicker">02 / {t("Review")}</p><h2>{t("Findings")}</h2>',
    ])
    if findings:
        bits.extend([
            f'<div id="controls" class="toolbar" role="search" aria-label="{t("Filter findings")}" hidden>',
            f'<label class="search">{t("Search findings")}<input id="search" type="search" placeholder="{t("Path, message, or evidence")}"></label>',
            f'<label>{t("Rule")}<select id="rule"><option value="">{t("All rules")}</option>',
            _options(str(f.get("rule", "Unknown")) for f in findings), '</select></label>',
            f'<label>{t("Severity")}<select id="severity"><option value="">{t("All severities")}</option>',
            _options((str(f.get("severity", "unknown")) for f in findings), lang, True), '</select></label>',
            f'<button type="button" id="reset">{t("Clear filters")}</button></div>',
            f'<p class="counter" id="count" role="status" aria-live="polite" data-template="{t("{shown} of {total} recorded findings shown.")}"></p>',
            f'<p id="no-match" hidden>{t("No findings match these filters. Clear the filters to see all entries.")}</p>',
            '<ol id="findings-list" class="entries">', ''.join(_finding(f, lang) for f in findings), '</ol>',
        ])
    else:
        bits.append(f'<p>{t("No findings were recorded by the checks that ran.")}</p>')
    bits.extend([
        f'</section><section><p class="kicker">03 / {t("Limits")}</p><h2>{t("What this cannot verify")}</h2>',
        f'<p class="sub">{t("This is a static XML inspection, not a Studio playtest. It cannot verify runtime logic, rendered layout, physics, frame rate, or whether an overlap is intentional. A quiet report is not a release sign-off.")}</p>',
        f'</section></main><footer>PlaceSentry · {t("Self-contained report")} · {t("No network access required.")}</footer>',
        f'<script>{_JS}</script></body></html>\n',
    ])
    return ''.join(bits)
