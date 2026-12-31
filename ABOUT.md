# About PlaceSentry

I am **buew13**, the creator and maintainer of [PlaceSentry](https://github.com/buew13/Placesentry). While `README.md` covers installation and CLI usage, this `ABOUT.md` explains why I built this project, the design principles I followed, and how the codebase is structured.

---

## Why I Built It

While developing Roblox projects, I repeatedly ran into a slow feedback loop: launching Roblox Studio, entering playtest mode, and manually checking maps and interfaces just to catch basic layout errors.

I wanted a deterministic preflight tool that could catch obvious mistakes—such as overlapping anchored parts, obstructed walkways, undersized mobile UI buttons, or misconfigured interaction prompts—before playtesting even begins. My core goals were:

* **Zero Cloud or Account Lock-in:** Run completely offline and locally without requiring a Roblox account, authentication tokens, or external APIs.
* **Strict Safety & Read-Only Execution:** Never modify source files and never execute embedded Luau scripts during analysis.
* **CI/CD Ready:** Integrate seamlessly into automated pipelines to catch layout and UI regressions between builds.

---

## Design Philosophy & Engineering Decisions

Every technical choice in PlaceSentry was made to keep the tool fast, transparent, and friction-free:

* **Python 3.10+ Standard Library Core:** I intentionally avoided third-party Python dependencies. Anyone with Python 3.10+ can clone the repository and run `placesentry.py` immediately without virtual environments or dependency conflicts. The optional binary projector is Luau; the offline report uses JavaScript and CSS.
* **Static Warning Candidates Over False Positives:** Static analysis cannot replace live physics, mesh collisions, or real gameplay testing. I designed PlaceSentry to flag *static warning candidates* (e.g., `GEO001`, `UI001`) so developers can inspect flagged instances in Studio and make informed decisions.
* **Optional Binary Support via Lune:** PlaceSentry natively parses XML exports (`.rbxlx`, `.rbxmx`). For binary `.rbxl` and `.rbxm` files, I built an optional conversion layer (`placesentry_convert.py`) using [Lune](https://lune-org.github.io/docs/) to create a temporary scan-only projection without altering the original file.
* **Baseline Diffing for Regressions:** By outputting structured JSON snapshots (`--json`) and comparing them against new builds (`--baseline` with `--fail-on-new`), teams can fail CI checks only when *new* layout or UI issues are introduced.

---

## Project Architecture

I split PlaceSentry into focused, single-responsibility modules to keep the codebase clean and easy to extend:

| File | Responsibility |
| :--- | :--- |
| `placesentry.py` | Main CLI entry point, configuration parsing, check orchestration, and CI exit codes (`0`, `1`, `2`). |
| `placesentry_geometry.py` | Detects overlapping collidable blocks, obstructed routes, and excessive part/unanchored-part counts. |
| `placesentry_ui.py` | Audits UI elements for small buttons/text, conflicting constraints, and clipped controls. |
| `placesentry_input.py` | Validates interaction prompts for missing action labels and proper activation distances. |
| `placesentry_convert.py` | Handles safe, temporary binary-to-XML conversion when a Lune executable is provided. |
| `placesentry_baseline.py` | Compares scan results against a saved baseline to isolate newly introduced regressions. |
| `placesentry_html.py` | Generates self-contained, searchable, and filterable HTML reports (`--html`) alongside JSON output. |
| `placesentry_assets/convert.luau` | Projects binary place/model properties to scan-only XML using Lune. |
| `placesentry_assets/report.js` and `report.css` | Offline filtering and responsive report styling. |

---

## Verification & Quality Assurance

To ensure the checker remains reliable and fast as rules evolve, I included dedicated testing and benchmarking suites in the repository:

* **Unit Tests & Demo Scene (`tests/`, `examples/demo.rbxlx`):** A deterministic test suite paired with a sample place containing intentional flaws to verify rule accuracy.
* **Synthetic Benchmarks (`benchmarks/bench_synthetic.py`):** Performance tests designed to validate scan speed across large instance hierarchies.

---

## Author & License

Created and maintained by **[buew13](https://github.com/buew13)**.
Licensed under the **MIT License** (see `LICENSE` for details).
