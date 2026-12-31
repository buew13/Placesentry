# PlaceSentry

[![Tests](https://github.com/buew13/Placesentry/actions/workflows/tests.yml/badge.svg)](https://github.com/buew13/Placesentry/actions/workflows/tests.yml)

A local preflight tool for Roblox places and models. Catch a wall intersecting a
cabinet, a blocked workshop aisle, or an unreadably small button before opening
a playtest. Treat the results as things worth reviewing—not proven gameplay bugs.

PlaceSentry runs on Python 3.10+ with no Python dependencies. Everything stays on
your machine. It does not sign into Roblox, run scripts from your game, publish
a place, or change the original file.

## Try it

Save a copy of a place in Studio's XML format (`.rbxlx`), then run:

```sh
python placesentry.py workshop.rbxlx
python placesentry.py workshop.rbxlx --html > report.html
```

Open `report.html` in a browser to filter findings and inspect their evidence.
There is a small, deliberately flawed [demo](examples/demo.rbxlx) in this
repository if you want to try it without using your own game.

## What it checks

| Rule | Finding |
| --- | --- |
| GEO001 | Anchored, collidable block Parts overlap in 3D. |
| ROUTE001 | An explicitly configured clearance route may be obstructed. |
| UI001 | A fixed-offset interactive button is too small. |
| UI002 | Visible, non-scaled text is small. |
| UI003 | Explicit UI size constraints conflict. |
| UI004 | A fixed-position button sits entirely outside a clipped parent. |
| PROMPT001 | An enabled ProximityPrompt has no positive activation distance. |
| PROMPT002 | A default-style prompt has no action text. |
| PERF001 | Serialized part count exceeds a chosen budget. |
| PERF002 | Serialized unanchored part count exceeds a chosen budget. |

Geometry covers block Parts only; intentional joints can produce findings.
Mesh collisions, terrain, live physics, navigation, FPS and actual on-screen
UI remain Studio test work. The defaults are project heuristics, not official
Roblox performance or accessibility requirements.

## Configuration

Start with [examples/config.json](examples/config.json). For instance, a
clearance route from one side of a work area to the other:

```json
{
  "overlap_tolerance": 0.1,
  "min_button_px": 36,
  "routes": [
    {"name": "aisle", "points": [[0, 3, 0], [12, 3, 0]], "radius": 0.5}
  ]
}
```

```sh
python placesentry.py workshop.rbxlx --config check.json --json > report.json
```

For the complete list of options, interpretation and limitations, see
[Configuration and rules](docs/configuration.md).

## Binary places

If you already have Lune installed, you can inspect binary places and models
without manually exporting XML:

```sh
python placesentry.py workshop.rbxl --lune /path/to/lune --html > report.html
```

This makes a temporary, scan-only projection and does not copy game script
source into it. Lune 0.11.2 was tested. Binary compatibility varies by parser
version, so export XML in Studio if conversion fails. See
[the input notes](docs/configuration.md#input-formats).

## Regression checks

Capture a baseline, then compare later changes using the same config:

```sh
python placesentry.py before.rbxlx --config check.json --json > baseline.json
python placesentry.py after.rbxlx --config check.json --baseline baseline.json --fail-on-new
```

The gate returns 1 only if it finds new issues. It still returns 2 for invalid or
incomplete data, and does not treat an old warning as a regression. For a full
report, add `--json` or `--html`. Recreate baselines after upgrading the tool.

## Development

```sh
python -m unittest discover -s tests -v
python benchmarks/bench_synthetic.py --check
```

See [verification notes](docs/VERIFICATION.md) for the tests actually run and
[contributing](CONTRIBUTING.md) for reproductions and patches. The next useful
milestone is validation against a publishable Studio-export sample and feedback
from developers using the scanner on real projects.
