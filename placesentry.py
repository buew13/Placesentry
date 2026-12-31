"""PlaceSentry: conservative, local structural checks for Roblox XML places."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
from placesentry_input import read_place as _read_place
from placesentry_geometry import scan_geometry
from placesentry_ui import scan_ui
from placesentry_convert import xml_input
from placesentry_baseline import compare_reports, config_fingerprint, load_report
from placesentry_html import render_html
from placesentry_i18n import LANGUAGES, tr

VERSION = "0.3.0"
MAX_XML_BYTES = 64 * 1024 * 1024
PARTS = {"Part", "MeshPart", "UnionOperation", "WedgePart", "CornerWedgePart",
         "TrussPart", "Seat", "VehicleSeat", "SpawnLocation"}
Vec = tuple[float, float, float]


@dataclass
class Node:
    cls: str
    name: str
    path: str
    props: dict[str, ET.Element]
    parent: Node | None = None
    children: list[Node] = field(default_factory=list)

    def prop(self, key: str, default: str = "") -> str:
        elem = self.props.get(key)
        return (elem.text or "").strip() if elem is not None else default

    def bool(self, key: str, default: bool = True) -> bool:
        return self.prop(key, "true" if default else "false").lower() == "true"

    def ancestors(self):
        node = self.parent
        while node:
            yield node
            node = node.parent


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    path: str
    message: str
    evidence: dict

    def to_dict(self):
        return dict(rule=self.rule, severity=self.severity, path=self.path,
                    message=self.message, evidence=self.evidence)


@dataclass(frozen=True)
class Box:
    node: Node
    center: Vec
    half: Vec
    axes: tuple[Vec, Vec, Vec]
    lo: Vec
    hi: Vec


def numbers(elem: ET.Element | None, names: tuple[str, ...]):
    if elem is None:
        return None
    try:
        values = tuple(float(elem.findtext(n, "")) for n in names)
        return values if all(math.isfinite(x) for x in values) else None
    except (ValueError, TypeError, OverflowError):
        return None


def read_place(path: Path) -> list[Node]:
    return _read_place(path, Node, max_bytes=MAX_XML_BYTES)

def dot(a: Vec, b: Vec) -> float:
    return sum(x * y for x, y in zip(a, b))


def vecsub(a: Vec, b: Vec) -> Vec:
    return tuple(x - y for x, y in zip(a, b))


def cross(a: Vec, b: Vec) -> Vec:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


_CFRAME_FIELDS = (
    "X", "Y", "Z", "R00", "R01", "R02", "R10", "R11", "R12", "R20", "R21", "R22"
)


def box_for(node: Node) -> Box | None:
    """Read the physical volume of an anchored, collidable block."""
    shape = node.prop("shape", node.prop("Shape", "1"))
    if node.cls != "Part" or shape not in {"1", "Block", "block"}:
        return None
    if not node.bool("CanCollide") or not node.bool("Anchored", False):
        return None

    size = numbers(node.props.get("size", node.props.get("Size")), ("X", "Y", "Z"))
    frame = numbers(node.props.get("CFrame"), _CFRAME_FIELDS)
    if size is None or frame is None or any(n <= 0 for n in size):
        return None

    # The rotation matrix is stored row-major, so its columns are the
    # directions of the part's local axes in world space.
    axes = (
        (frame[3], frame[6], frame[9]),
        (frame[4], frame[7], frame[10]),
        (frame[5], frame[8], frame[11]),
    )
    unit_length = all(abs(dot(axis, axis) - 1) <= 1e-4 for axis in axes)
    perpendicular = all(
        abs(dot(axes[i], axes[j])) <= 1e-4
        for i in range(3)
        for j in range(i)
    )
    if not unit_length or not perpendicular:
        return None
    half = tuple(x / 2 for x in size)
    center = frame[:3]
    extent = tuple(
        sum(abs(axes[j][i]) * half[j] for j in range(3)) for i in range(3)
    )
    lo = tuple(c - e for c, e in zip(center, extent))
    hi = tuple(c + e for c, e in zip(center, extent))
    return Box(node, center, half, axes, lo, hi)


def penetration(a: Box, b: Box, tolerance: float) -> float | None:
    """Smallest projection overlap on the 15 separating axes, in studs."""
    delta = vecsub(b.center, a.center)
    axes = (*a.axes, *b.axes, *(cross(x, y) for x in a.axes for y in b.axes))
    minimum = float("inf")

    for axis in axes:
        length = math.sqrt(dot(axis, axis))
        if length < 1e-9:
            continue  # Parallel edges do not add a separating axis.
        unit = tuple(x / length for x in axis)
        radius_a = sum(h * abs(dot(q, unit)) for h, q in zip(a.half, a.axes))
        radius_b = sum(h * abs(dot(q, unit)) for h, q in zip(b.half, b.axes))
        overlap = radius_a + radius_b - abs(dot(delta, unit))

        if overlap <= tolerance:
            return None
        minimum = min(minimum, overlap)
    return minimum


def segment_box(a: Vec, b: Vec, box: Box, radius: float) -> bool:
    """Test a segment against the expanded box, using the part's local axes."""
    origin = vecsub(a, box.center)
    delta = vecsub(b, a)
    enter, leave = 0.0, 1.0

    for axis, half in zip(box.axes, box.half):
        offset = dot(origin, axis)
        direction = dot(delta, axis)
        bound = half + radius
        if abs(direction) < 1e-12:
            if abs(offset) > bound:
                return False
            continue
        t0, t1 = sorted(
            ((-bound - offset) / direction, (bound - offset) / direction)
        )
        enter, leave = max(enter, t0), min(leave, t1)
        if enter > leave:
            return False
    return True


def _finite_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _validate_routes(routes: list) -> None:
    if not isinstance(routes, list) or len(routes) > 100:
        raise ValueError("routes must be a list of at most 100 routes.")

    names = set()
    for route in routes:
        if (
            not isinstance(route, dict)
            or set(route) != {"name", "points", "radius"}
            or not isinstance(route["name"], str)
        ):
            raise ValueError("Each route needs name, points, radius.")
        name = route["name"]
        if not name.strip() or name in names:
            raise ValueError("Route names must be nonblank and unique.")
        names.add(name)

        radius = route["radius"]
        if not _finite_number(radius) or radius < 0:
            raise ValueError("Route radius must be a finite nonnegative number.")
        points = route["points"]
        if not isinstance(points, list) or not 2 <= len(points) <= 100:
            raise ValueError("Routes need 2–100 finite [x,y,z] points.")
        for point in points:
            if (
                not isinstance(point, list)
                or len(point) != 3
                or not all(_finite_number(value) for value in point)
            ):
                raise ValueError("Routes need 2–100 finite [x,y,z] points.")


def config(raw: dict) -> dict:
    """Expand user options and reject invalid or conflicting values."""
    defaults = {
        "overlap_tolerance": 0.1,
        "comparison_budget": 250_000,
        "max_findings": 1000,
        "min_button_px": 36,
        "min_text_px": 12,
        "part_budget": 10_000,
        "unanchored_budget": 500,
        "routes": [],
        "ignore_path_prefixes": [],
    }
    if not isinstance(raw, dict) or set(raw) - set(defaults):
        raise ValueError("Unknown configuration keys (see README).")

    options = defaults | raw
    positive_integers = (
        "comparison_budget", "max_findings", "min_button_px", "min_text_px",
        "part_budget", "unanchored_budget",
    )
    for key in positive_integers:
        if type(options[key]) is not int or options[key] < 1:
            raise ValueError(f"{key} must be a positive integer.")

    if options["comparison_budget"] > 5_000_000 or options["max_findings"] > 10_000:
        raise ValueError("Comparison budget or finding limit too large.")
    tolerance = options["overlap_tolerance"]
    if not _finite_number(tolerance) or tolerance < 0:
        raise ValueError("overlap_tolerance must be finite and nonnegative.")

    prefixes = options["ignore_path_prefixes"]
    if not isinstance(prefixes, list) or any(
        not isinstance(prefix, str) or not prefix.startswith("/")
        for prefix in prefixes
    ):
        raise ValueError("ignore_path_prefixes must be a list of absolute instance paths.")
    _validate_routes(options["routes"])
    return options


def lint(nodes: list[Node], raw_config: dict) -> dict:
    options = config(raw_config)
    findings: list[Finding] = []
    omitted = 0

    def report(rule, severity, path, message, **evidence):
        nonlocal omitted
        if len(findings) < options["max_findings"]:
            findings.append(Finding(rule, severity, path, message, evidence))
        else:
            omitted += 1

    def ignored(node: Node) -> bool:
        return any(
            node.path == prefix or node.path.startswith(prefix + "/")
            for prefix in options["ignore_path_prefixes"]
        )

    scope = [node for node in nodes if not ignored(node)]
    counts = Counter(node.cls for node in scope)
    has_workspace = any(node.cls == "Workspace" for node in nodes)
    world = [
        node for node in scope
        if node.cls in PARTS and (
            not has_workspace or any(parent.cls == "Workspace" for parent in node.ancestors())
        )
    ]
    anchored = [node for node in world if node.bool("Anchored", False)]
    loose_count = len(world) - len(anchored)

    if len(world) > options["part_budget"]:
        report(
            "PERF001", "warning", "/Workspace",
            "Serialized part count exceeds configured budget; measure runtime separately.",
            count=len(world), threshold=options["part_budget"],
        )
    if loose_count > options["unanchored_budget"]:
        report(
            "PERF002", "warning", "/Workspace",
            "Many serialized unanchored parts; inspect assembly and physics costs.",
            count=loose_count, threshold=options["unanchored_budget"],
        )

    boxes = [box for node in world if (box := box_for(node))]
    comparisons, incomplete = scan_geometry(
        boxes, options, penetration, segment_box, report
    )
    scan_ui(scope, options, report)

    return {
        "schema_version": 2,
        "tool_version": VERSION,
        "config_fingerprint": config_fingerprint(options),
        "scope": "static Roblox XML; not runtime/physics/FPS; input: studio-xml",
        "source_format": "studio-xml",
        "counts": {
            "instances": len(scope),
            "workspace_parts": len(world),
            "geometry_scope": "workspace" if has_workspace else "standalone model",
            "anchored_parts": len(anchored),
            "solid_block_boxes_checked": len(boxes),
            "class_counts": dict(sorted(counts.items())),
        },
        "checks": {
            "geometry_comparisons": comparisons,
            "comparison_budget": options["comparison_budget"],
            "geometry_incomplete": incomplete,
            "findings_omitted": omitted,
        },
        "findings": [
            finding.to_dict()
            for finding in sorted(findings, key=lambda f: (f.rule, f.path, f.message))
        ],
    }


def load_config(path: Path) -> dict:
    def unique_pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Configuration contains a duplicate JSON key.")
            result[key] = value
        return result

    with path.open("rb") as file:
        data = file.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError("Configuration exceeds 1 MiB.")
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_pairs)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("Invalid or overly nested JSON configuration.") from exc


def _incomplete(result: dict) -> bool:
    checks = result["checks"]
    return bool(checks["geometry_incomplete"] or checks["findings_omitted"])


def _print_report(result: dict, lang: str = "en") -> None:
    instance_count = result["counts"]["instances"]
    finding_count = len(result["findings"])
    instances = tr("{n} instances",lang,n=instance_count)
    summary = tr("{n} reported findings",lang,n=finding_count)
    print(f"PlaceSentry {VERSION} | {instances} | {summary}")

    for finding in result["findings"]:
        print(
            f"{tr(finding['severity'],lang).upper()} {finding['rule']} "
            f"{finding['path']}: {tr(finding['message'],lang)}"
        )
    if "baseline" in result:
        counts = result["baseline"]["counts"]
        print(
            tr("Baseline: {new} new, {resolved} resolved, {unchanged} still present", lang, **counts)
        )
    print(tr("Static evidence only. Runtime physics, render and accessibility behavior require Studio testing.",lang))
    if _incomplete(result):
        print(tr("WARNING: scan or output cap reached. Review JSON check counts.",lang))


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("place", type=Path, help="Studio .rbxlx/.rbxmx XML export; .rbxl/.rbxm with --lune")
    parser.add_argument("--config", type=Path, help="JSON configuration")
    fmt = parser.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true", help="Emit machine-readable report")
    fmt.add_argument("--html", action="store_true", help="Emit standalone HTML report to stdout")
    parser.add_argument(
        "--baseline", type=Path,
        help="Compare against a complete JSON report using the same version, configuration and input mode",
    )
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument("--fail-on-warning", action="store_true", help="Exit 1 if findings exist")
    policy.add_argument("--fail-on-new", action="store_true", help="Exit 1 only on new findings compared with --baseline")
    parser.add_argument("--lune", help="Installed Lune executable for binary scan projection (no auto-download)")
    parser.add_argument("--lang", choices=LANGUAGES, default="en", help="Text/HTML language (JSON and identifiers stay canonical)")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    if args.fail_on_new and not args.baseline:
        parser.error("--fail-on-new requires --baseline")
    return args


def main(argv=None):
    # HTML always uses UTF-8, even on Windows with legacy output encodings.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    args = _arguments(argv)

    try:
        raw = load_config(args.config) if args.config else {}
        config(raw)  # Validate before converting a potentially large binary.
        with xml_input(args.place, args.lune) as (path, mode):
            result = lint(read_place(path), raw)

        result["source_format"] = mode
        result["scope"] = f"static Roblox XML; not runtime/physics/FPS; input: {mode}"
        if args.baseline:
            result["baseline"] = compare_reports(load_report(args.baseline), result)
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        print(f"placesentry: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    elif args.html:
        html = render_html(result,args.lang)
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(html.encode("utf-8"))
        else:
            sys.stdout.write(html)
    else:
        _print_report(result,args.lang)

    if _incomplete(result):
        return 2
    if args.fail_on_new:
        return int(bool(result["baseline"]["new"]))
    return int(args.fail_on_warning and bool(result["findings"]))


if __name__ == "__main__":
    sys.exit(main())
