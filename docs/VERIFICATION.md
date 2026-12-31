# v0.2 verification

Local verification uses Python stdlib fixtures, an independent rotated-box
oracle, explicit malformed-input cases, red/green CLI regressions, and a
synthetic stress scene. At the time of this candidate:
- 10,000 sparse block bays complete with three narrow-phase candidate checks,
  recovering one intended overlap and two configured route hits.
- A 1,200-block dense adversarial scene respects an 80-comparison cap,
  retains seven findings, records 73 omitted, and exits 2 (incomplete).
- Lune 0.11.2 optional binary projection has been exercised on independently
  generated binary place/model fixtures and one private authorized place
  locally, with no published private material.
- The report's HTML and JS logic have fixture-based escaping, filtering
  and baseline tests. Rendered browser/device appearance has not been
  comprehensively verified.
- No live Roblox physics, navmesh, FPS, device memory or save data is tested.

Reproduce:
```sh
python -m unittest discover -s tests -v
python benchmarks/bench_synthetic.py --check
# Optional binary fixture tests: set PLACESENTRY_LUNE to an installed executable.
```
