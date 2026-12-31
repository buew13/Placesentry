# Design decisions

- Static scanner first, rather than a Studio plugin: it can run in ordinary
  project CI with no Roblox account, while actual runtime testing remains a
  separate task. A plugin may later make it easier to prepare a local scan.
- OBB intersection on serialized collidable anchored blocks, not raw AABB-only
  overlaps: rotations matter, and broad-phase hits must be checked before
  reporting geometry. Avoid claims about mesh collision, studs at runtime or
  intentionally joined furniture.
- Explicit route waypoints rather than invented navmesh: developers choose
  useful paths. Conservative expanded boxes catch candidates without promising
  movement or collision simulation.
- Baseline comparison rather than always blocking on old warnings: adopters
  can prevent regressions incrementally. Incomplete/mismatched reports cannot
  be compared; ordinal paths support duplicates but not persistent IDs.
- Optional trusted Lune projection rather than a new binary parser or auto-
  installed dependency: binary projects can be inspected on the user's
  machine, but XML stays dependency-free and coverage is explicit. Projection
  intentionally drops script source and irrelevant properties.
- Standalone local HTML rather than web dashboard: reports can be searched
  and shared by choice without a server, login, tracking or remote assets.
  All serialized evidence is escaped and the script is fixed.
- Configurable pragmatic thresholds and explicit evidence rather than
  unsubstantiated quality scores, metrics or certification.
