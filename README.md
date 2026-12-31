# PlaceSentry

[![Tests](https://github.com/buew13/Placesentry/actions/workflows/tests.yml/badge.svg)](https://github.com/buew13/Placesentry/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f)](LICENSE)

[Español](docs/quickstart.es.md) · [Deutsch](docs/quickstart.de.md)

**Find layout and interface problems in a Roblox project before you playtest.**

PlaceSentry is a local, read-only checker for Roblox places and models. It helps you spot overlapping parts, blocked walkways, tiny UI buttons, broken interaction prompts and excessive part counts. It reports possible problems for you to review instead of changing your game.

## Try it in a minute

You'll need **Python 3.10 or newer**. No Roblox account, external API or Python packages are required.

```sh
git clone https://github.com/buew13/Placesentry.git
cd Placesentry
python placesentry.py examples/demo.rbxlx --config examples/config.json
```

The included demo contains intentional problems, so you can see what the checker does without sharing your game. Example output:

```text
PlaceSentry 0.3.0 | 13 instances | 7 reported findings
WARNING GEO001 ... Anchored collidable block volumes overlap
WARNING UI001 ... Fixed-offset interactive button is smaller than the configured target
```

## Check your own game

1. In Roblox Studio, save a **copy** as an XML place (`.rbxlx`) or model (`.rbxmx`).
2. Run the command below with the path to that file.
3. Review the findings in Studio and decide what actually needs fixing.

```sh
python placesentry.py workshop.rbxlx
python placesentry.py workshop.rbxlx --html > report.html
```

Open `report.html` to search and filter the results in your browser. JSON is available with `--json`. The original project stays untouched. Use `--lang es` or `--lang de` for translated text and HTML reports; JSON and rule IDs stay language-neutral.

## What does it check?

| Area | Examples |
| --- | --- |
| Geometry | Overlapping anchored blocks, obstructed configured routes |
| UI | Small buttons or text, conflicting constraints, fully clipped controls |
| Interactions | Missing prompt action labels or activation distance |
| Performance | Configurable part and unanchored-part count budgets |

These are **static warning candidates**, not confirmed gameplay bugs. Intentional joints can overlap. Mesh collisions, real physics, navigation, FPS, memory and live UI still need Studio testing. See the [full rule and configuration guide](docs/configuration.md).

## Optional: check binary Roblox files

For `.rbxl` and `.rbxm`, provide a compatible, installed [Lune](https://lune-org.github.io/docs/) executable:

```sh
python placesentry.py workshop.rbxl --lune /path/to/lune --json
```

Tested with Lune 0.11.2. PlaceSentry creates a temporary scan-only projection, never executes the game's scripts, and does not write back to the place. If binary conversion fails, use a Studio XML export instead.

## Catch regressions in CI

Save the current scan as a baseline, then check the next version for new findings:

```sh
python placesentry.py before.rbxlx --config examples/config.json --json > baseline.json
python placesentry.py after.rbxlx --config examples/config.json --baseline baseline.json --fail-on-new
```

Exit codes: `0` completed scan, `1` configured warning/regression gate failed, `2` invalid input or incomplete scan. Compare with the same tool version, config and input format.

## Development and contributions

The Python scanner uses native Luau for optional binary projection and separate JavaScript/CSS for the offline report. These resources are bundled with the Python package; no Node.js is needed to run PlaceSentry.

```sh
python -m unittest discover -s tests -v
python benchmarks/bench_synthetic.py --check
```

- [Configuration](docs/configuration.md) — customize thresholds and routes.
- [Verification](docs/VERIFICATION.md) — what is tested and what isn't.
- [Contributing](CONTRIBUTING.md) — report reproducible bugs or propose a patch.
- [Changelog](CHANGELOG.md) — release history.

MIT licensed. No private game files are included.
