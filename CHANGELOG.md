# Changelog

## 0.3.0 — multilingual reports

- English, Spanish and German console/HTML report language via `--lang`.
- Separate native Luau binary projection and offline JavaScript/CSS report resources, bundled in the same Python distribution.
- Localized filtering and finding explanations without changing JSON keys, instance paths or rule IDs.
- Three quick-start guides and localization regression tests.

## 0.2.1 — readability and maintenance pass

- Clearer geometry, configuration, and CLI code without changing rule semantics.
- Shorter README, dedicated rule/configuration reference, and maintainer guide.

## 0.2.0 — local release candidate

- Deterministic regression comparison and fail-on-new CI gate.
- Bounded spatial BVH with independent rotated-box and route oracles.
- Hardened incremental XML parser, resource limits and safe literal CDATA.
- Two UI rules, improved visibility and layout guards.
- Searchable self-contained HTML report, no external requests.
- Optional read-only binary RBXL/RBXM projection through local Lune.
- Updated synthetic fixtures, CLI tests and stress benchmarks.

## 0.1.0 — initial local release candidate

- Roblox XML place/model reader with bounded input and DTD rejection.
- Oriented block overlap detection and configurable clearance routes.
- Fixed UI button/text and proximity-prompt checks.
- Configurable structural count budgets and machine-readable findings.
- CLI exit codes, synthetic demo and regression tests.
- No binary input support or live Studio/runtime validation.
