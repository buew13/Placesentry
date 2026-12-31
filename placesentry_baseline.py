"""Compare complete PlaceSentry v0.2 JSON reports without third-party dependencies."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re

MAX_REPORT_BYTES = 64 * 1024 * 1024
MAX_FINDINGS = 10_000
MAX_JSON_DEPTH = 64


class BaselineError(ValueError):
    """Input is malformed or cannot be compared safely."""


def _json_tree(value, depth=0):
    """Reject types Python's encoder would otherwise silently coerce (e.g. tuples)."""
    if depth > MAX_JSON_DEPTH:
        raise BaselineError("JSON nesting exceeds the allowed depth (or contains a cycle).")
    kind = type(value)
    if kind in (str, int, bool) or value is None:
        return
    if kind is float and math.isfinite(value):
        return
    if kind is dict:
        for key, child in value.items():
            if type(key) is not str:
                raise BaselineError("JSON object keys must be strings.")
            _json_tree(child, depth + 1)
    elif kind is list:
        for child in value:
            _json_tree(child, depth + 1)
    else:
        raise BaselineError("Expected JSON data with finite numbers.")


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False)


def config_fingerprint(effective_config: dict) -> str:
    """Fingerprint validated, default-expanded options, *not* the raw config file."""
    if type(effective_config) is not dict:
        raise BaselineError("Effective configuration must be an object.")
    _json_tree(effective_config)
    return hashlib.sha256(_dump(effective_config).encode("ascii")).hexdigest()


def load_report(path: str | Path) -> dict:
    """Read a size-bounded UTF-8 JSON object; ambiguity is an error, not 'last wins'."""
    def unique_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise BaselineError("Report contains a duplicate JSON key.")
            obj[key] = value
        return obj

    with Path(path).open("rb") as f:
        data = f.read(MAX_REPORT_BYTES + 1)
    if len(data) > MAX_REPORT_BYTES:
        raise BaselineError("Baseline report exceeds the input size limit.")
    try:
        obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise BaselineError("Invalid UTF-8 JSON baseline report.") from exc
    if type(obj) is not dict:
        raise BaselineError("Baseline report must be a JSON object.")
    _json_tree(obj)  # Includes exponent overflow (1e999), NaN, and excessive nesting.
    return obj


def _nat(value):
    return type(value) is int and value >= 0


def _path(value):
    return type(value) is str and value.startswith("/")


def _text(value):
    return type(value) is str and bool(value.strip())


def _identity(f):
    if type(f) is not dict:
        raise BaselineError("Each finding must be a JSON object.")
    rule, severity, path = (f.get(k) for k in ("rule", "severity", "path"))
    if not (_text(rule) and re.fullmatch(r"[A-Z][A-Z0-9]*[0-9]{3}", rule)
            and severity in ("info", "warning", "error") and _path(path)
            and _text(f.get("message")) and type(f.get("evidence")) is dict):
        raise BaselineError("Invalid finding: expected rule, severity, absolute path, message and evidence.")
    e = f["evidence"]
    if rule == "GEO001":
        if not _path(e.get("other")):
            raise BaselineError("GEO001 requires an absolute evidence.other path.")
        return (rule, severity, *sorted((path, e["other"])))
    if rule == "ROUTE001":
        if not (_text(e.get("route")) and _nat(e.get("segment"))):
            raise BaselineError("ROUTE001 requires a route name and nonnegative integer segment.")
        return (rule, severity, path, e["route"], e["segment"])
    return (rule, severity, path)


def _report_index(report, label):
    if type(report) is not dict:
        raise BaselineError(f"{label}: expected a report object.")
    _json_tree(report)
    version = report.get("schema_version")
    if type(version) is not int or version != 2:
        raise BaselineError(f"{label}: expected schema_version 2. Regenerate an older baseline with the current tool.")
    if not (_text(report.get("scope")) and _text(report.get("tool_version"))):
        raise BaselineError(f"{label}: missing report scope or tool version.")
    fp = report.get("config_fingerprint")
    if type(fp) is not str or not re.fullmatch(r"[0-9a-f]{64}", fp):
        raise BaselineError(f"{label}: missing or malformed config_fingerprint; regenerate the report.")
    counts = report.get("counts")
    if type(counts) is not dict or counts.get("geometry_scope") not in ("workspace", "standalone model"):
        raise BaselineError(f"{label}: missing or invalid geometry scope.")
    counters = ("instances", "workspace_parts", "anchored_parts", "solid_block_boxes_checked")
    if not all(_nat(counts.get(k)) for k in counters):
        raise BaselineError(f"{label}: invalid instance counts.")
    class_counts = counts.get("class_counts")
    if type(class_counts) is not dict or not all(_nat(v) for v in class_counts.values()):
        raise BaselineError(f"{label}: invalid class_counts.")
    if (sum(class_counts.values()) != counts["instances"] or
        not counts["solid_block_boxes_checked"] <= counts["anchored_parts"]
            <= counts["workspace_parts"] <= counts["instances"]):
        raise BaselineError(f"{label}: inconsistent instance counts.")
    checks = report.get("checks")
    if (type(checks) is not dict or type(checks.get("geometry_incomplete")) is not bool
            or not all(_nat(checks.get(k)) for k in ("findings_omitted", "comparison_budget", "geometry_comparisons"))
            or checks["comparison_budget"] == 0
            or checks["geometry_comparisons"] > checks["comparison_budget"]):
        raise BaselineError(f"{label}: invalid or missing completeness checks.")
    if checks["geometry_incomplete"] or checks["findings_omitted"]:
        raise BaselineError(f"{label}: cannot compare an incomplete scan or truncated finding list.")
    findings = report.get("findings")
    if type(findings) is not list or len(findings) > MAX_FINDINGS:
        raise BaselineError(f"{label}: invalid findings list or finding cap exceeded.")

    groups = defaultdict(lambda: defaultdict(list))
    for i, finding in enumerate(findings):
        try:
            key = _identity(finding)
        except BaselineError as exc:
            raise BaselineError(f"{label}.findings[{i}]: {exc}") from exc
        # Exact occurrences match first. Reverse pair order is a presentation detail.
        normalized = finding
        if key[0] == "GEO001":
            normalized = {**finding, "path": key[2], "evidence": {**finding["evidence"], "other": key[3]}}
        groups[key][_dump(normalized)].append(finding)
    return groups


def compare_reports(previous: dict, current: dict) -> dict:
    """Return new/resolved/unchanged occurrences and their counts (no input mutation).

    Unchanged means the *issue* persists: its message or measurement may have changed.
    Entries in unchanged/new come from current; resolved entries come from previous.
    """
    old = _report_index(previous, "previous")
    new = _report_index(current, "current")
    for field in ("tool_version", "scope", "config_fingerprint"):
        if previous[field] != current[field]:
            raise BaselineError(f"Incompatible {field}; regenerate the baseline with the same version and configuration.")
    if previous["counts"]["geometry_scope"] != current["counts"]["geometry_scope"]:
        raise BaselineError("Incompatible geometry scopes (workspace vs standalone model).")

    result = {"new": [], "resolved": [], "unchanged": []}
    for key in sorted(old.keys() | new.keys()):
        a, b = old.get(key, {}), new.get(key, {})
        left, right = [], []
        for sig in sorted(a.keys() | b.keys()):
            before = sorted(a.get(sig, ()), key=_dump)
            after = sorted(b.get(sig, ()), key=_dump)
            same = min(len(before), len(after))
            result["unchanged"].extend(after[:same])
            left.extend(before[same:])
            right.extend(after[same:])
        # Match residual occurrences of this identity deterministically. An added
        # duplicate stays new, even when existing instances have new measurements.
        common = min(len(left), len(right))
        result["unchanged"].extend(right[:common])
        result["new"].extend(right[common:])
        result["resolved"].extend(left[common:])

    result["counts"] = {k: len(v) for k, v in result.items()}
    return deepcopy(result)
