# Configuration and rules

Pass a JSON object with `--config path.json`. Missing options use these defaults:

| Field | Default | Meaning |
| --- | ---: | --- |
| overlap_tolerance | 0.1 | Minimum projection overlap in studs |
| comparison_budget | 250000 | Narrow-phase pair/route budget, at most 5 million. Broad phase has its own operation cap. |
| max_findings | 1000 | Findings retained, up to 10000 |
| min_button_px | 36 | Minimum fixed-offset button width/height |
| min_text_px | 12 | Minimum serialized text size |
| part_budget | 10000 | Structural part count threshold |
| unanchored_budget | 500 | Unanchored part threshold |
| routes | [] | Unique, nonblank name, 2–100 world-coordinate XYZ triples, and clearance radius in studs |
| ignore_path_prefixes | [] | Full instance paths and subtrees intentionally excluded |

Paths use hierarchy names plus per-sibling ordinal suffixes. For an intentional
cabinet joint, ignore the narrowest matching path; avoid excluding a whole room
solely to suppress its findings. A door that opens at runtime may still appear
as an obstruction in a configured static route.

## How to interpret findings

- **GEO001:** full oriented box test, not an axis-aligned broad-phase guess.
  Noncollidable, unanchored, curved and mesh parts are outside this test.
- **ROUTE001:** configured segment versus expanded oriented box. Use waypoints
  at the intended clearance height. This is not a navmesh calculation.
- **UI001–004:** small fixed controls/text, contradictory explicit bounds and
  controls outside an explicitly clipped parent. Dynamic or uncertain layouts
  are skipped; inspect the game at the relevant resolutions and text scales.
- **PROMPT001–002:** serialized prompt activation/action label; actual available
  interactions may depend on script state.
- **PERF001–002:** structural count budgets. Use Studio profiling for actual
  render, memory or physics cost.

## Input formats

Full XML places (`.rbxlx`) and models (`.rbxmx`) are read without a runtime.
A full place checks Workspace geometry; standalone model input checks its own
parts. The XML parser accepts up to 64 MiB, rejects DTD declarations and limits
tree depth, path length and instance count. Invalid or partial inputs are not
clean scans.

For binary `.rbxl` or `.rbxm`, pass a trusted installed Lune executable via
`--lune`. The converter only retains scene instance identity and relevant
properties, not script source or unrelated assets. Temporary output is
discarded. The projection is not a lossless place export and cannot be used to
restore the project. Native binary format compatibility depends on Lune;
there are no automatic downloads or network requests. This is not a hostile
file sandbox. Binary input and output projection are limited to 64 MiB;
conversion stops after 90 seconds. Prefer matching input method and Lune
version for baseline comparisons.

## Output and CI

JSON schema version 2 includes counts, scan completeness, a configuration
fingerprint, findings and optional baseline delta. HTML renders the same
report locally without remote assets. Return codes:

| Exit | Interpretation |
| --- | --- |
| 0 | Completed scan; configured gate passed. Warnings may still exist. |
| 1 | Configured fail-on-warning or fail-on-new gate failed. |
| 2 | Invalid data, incompatible baseline, or incomplete scan/report. |

Baselines must be complete and use the same tool version, configuration,
input method and geometry scope. New/resolved findings represent changed
identities, not necessarily newly created/deleted instances. Moving or
renaming an instance may change its path; numerical measurements may change
while a finding remains present.
