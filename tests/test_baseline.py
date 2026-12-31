"""Contracts for schema v2 baseline comparison; no Roblox installation or network."""
from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from placesentry_baseline import BaselineError, compare_reports, config_fingerprint, load_report


def finding(path="/W/A", rule="UI001", **evidence):
    return {"rule": rule, "severity": "warning", "path": path,
            "message": "Inspect serialized value.", "evidence": evidence}


def report(*items):
    return {"schema_version": 2, "tool_version": "0.2.0",
            "scope": "static Roblox XML; not runtime/physics/FPS",
            "config_fingerprint": config_fingerprint({"min_button_px": 36}),
            "counts": {"geometry_scope": "workspace", "instances": 8, "workspace_parts": 4,
                       "anchored_parts": 3, "solid_block_boxes_checked": 2,
                       "class_counts": {"Part": 4, "TextButton": 4}},
            "checks": {"geometry_comparisons": 2, "comparison_budget": 2,
                       "geometry_incomplete": False, "findings_omitted": 0},
            "findings": list(items)}


class ComparisonTests(unittest.TestCase):
    def test_empty_and_resolved_direction(self):
        a, b = finding(), finding("/W/B")
        diff = compare_reports(report(a), report(b))
        self.assertEqual(diff, {"counts": {"new": 1, "resolved": 1, "unchanged": 0},
                                "new": [b], "resolved": [a], "unchanged": []})
        self.assertEqual(compare_reports(report(), report())["counts"], dict(new=0, resolved=0, unchanged=0))

    def test_evidence_changed_not_new(self):
        a = finding(size_px=[12, 22], threshold_px=36)
        b = finding(size_px=[13, 22], threshold_px=36)
        b["message"] = "New presentation."
        diff = compare_reports(report(a), report(b))
        self.assertEqual(diff["unchanged"], [b])
        self.assertEqual(diff["counts"], {"unchanged": 1, "resolved": 0, "new": 0})
        diff["unchanged"][0]["evidence"]["size_px"][0] = 10
        self.assertEqual(b["evidence"]["size_px"][0], 13)

    def test_severity_change_visible(self):
        a = finding()
        b = dict(a, severity="error")
        self.assertEqual(compare_reports(report(a), report(b))["counts"], dict(new=1, resolved=1, unchanged=0))

    def test_pair_reversal_and_distinct_other(self):
        a = finding("/W/A", "GEO001", other="/W/B", penetration_studs=.2)
        b = finding("/W/B", "GEO001", other="/W/A", penetration_studs=.7)
        c = finding("/W/A", "GEO001", other="/W/C", penetration_studs=.2)
        result = compare_reports(report(a), report(b, c))
        self.assertEqual(result["unchanged"], [b])
        self.assertEqual(result["new"], [c])
        self.assertEqual(result["resolved"], [])

    def test_routes_disambiguate_segments_names_and_parts(self):
        a = finding("/W/A", "ROUTE001", route="A|B", segment=0, radius=1)
        b = finding("/W/A", "ROUTE001", route="A|B", segment=1, radius=1)
        c = finding("/W/A", "ROUTE001", route="A", segment=0, radius=1)
        d = finding("/W/B", "ROUTE001", route="A|B", segment=0, radius=1)
        diff = compare_reports(report(a), report(a, b, c, d))
        self.assertEqual(diff["counts"], dict(new=3, resolved=0, unchanged=1))
        self.assertEqual(diff["unchanged"], [a])

    def test_maximal_exact_match_duplicate_occurrences(self):
        repeated = finding(sample="Z")
        extra = finding(sample="A")
        self.assertEqual(compare_reports(report(repeated), report(extra, repeated, repeated))["new"],
                         [extra, repeated])
        self.assertEqual(compare_reports(report(extra, repeated, repeated), report(repeated))["resolved"],
                         [extra, repeated])

    def test_duplicates_stable_under_permutation(self):
        a, b, c = [finding(sample=s) for s in ("q", "r", "s")]
        old = [a, b, a]
        new = [b, c, c, a]
        expected = compare_reports(report(*old), report(*new))
        self.assertEqual(expected["counts"], dict(new=1, resolved=0, unchanged=3))
        for i in permutations(old):
            for j in permutations(new):
                self.assertEqual(compare_reports(report(*i), report(*j)), expected)

    def test_seeded_multiset_oracle(self):
        rng = random.Random(183)
        for _ in range(200):
            old = [finding("/W/" + rng.choice("ABCD"), n=rng.randrange(3)) for _ in range(rng.randrange(12))]
            new = [finding("/W/" + rng.choice("ABCD"), n=rng.randrange(3)) for _ in range(rng.randrange(12))]
            diff = compare_reports(report(*old), report(*new))
            for path in ("/W/"+k for k in "ABCD"):
                def n(xs):
                    return sum(f["path"] == path for f in xs)
                self.assertEqual(n(diff["unchanged"]), min(n(old), n(new)))
                self.assertEqual(n(diff["new"]), max(n(new)-n(old), 0))
                self.assertEqual(n(diff["resolved"]), max(n(old)-n(new), 0))
            sorted_rows = lambda rows: sorted(json.dumps(f, sort_keys=True) for f in rows)
            self.assertEqual(sorted_rows(new), sorted_rows(diff["unchanged"] + diff["new"]))

    def test_incompatible_inputs(self):
        for k, v in (("tool_version", "0.2.1"), ("scope", "other scope"),
                     ("config_fingerprint", "f"*64), ("schema_version", 1),
                     ("config_fingerprint", "bad"), ("schema_version", True)):
            with self.subTest(k=k,v=v), self.assertRaises(BaselineError):
                compare_reports(report(), {**report(), k: v})
        r = report()
        r["counts"]["geometry_scope"] = "standalone model"
        with self.assertRaisesRegex(BaselineError, "geometry scopes"):
            compare_reports(report(), r)

    def test_reject_incomplete_and_bad_schema_either_side(self):
        variants = []
        for container, field, value in [
            ("checks","geometry_incomplete", True), ("checks","geometry_incomplete", 0),
            ("checks","findings_omitted", 1), ("checks","findings_omitted", False),
            ("checks","geometry_comparisons", 3), ("checks","comparison_budget", 0),
            ("counts","class_counts", {"Part":3}), ("counts","workspace_parts", -1),
        ]:
            r = report(); r[container][field] = value; variants.append(r)
        for field in report():
            r = report(); del r[field]; variants.append(r)
        variants.extend([[], report({}), report(finding("relative")),
                         report(finding("/A","GEO001", other="other")),
                         report(finding("/A","ROUTE001", route="A", segment=False)),
                         report(finding("/A","ROUTE001", route=" ", segment=0)),
                         report(finding("/A","ROUTE001", route="A", segment=-1)),
                         report(finding("/A","BUG")), report(finding(n=float("nan"))),
                         report(finding(n=(1,2))), report(finding(data={1:2})),
                         report(finding(n=float("inf")))])
        for r in variants:
            for a, b in [(report(), r), (r,report())]:
                with self.subTest(report=r), self.assertRaises(BaselineError):
                    compare_reports(a,b)

    def test_schema_rejects_object_above_finding_cap(self):
        with patch("placesentry_baseline.MAX_FINDINGS", 2):
            with self.assertRaisesRegex(BaselineError, "cap"):
                compare_reports(report(), report(finding(), finding(), finding()))

    def test_no_input_mutations_and_json_safe_output(self):
        r = report(finding(),finding())
        before = deepcopy(r)
        d = compare_reports(r, r)
        self.assertEqual(r, before)
        self.assertEqual(d, json.loads(json.dumps(d, allow_nan=False)))
        r["extra"] = r
        with self.assertRaisesRegex(BaselineError, "depth"):
            compare_reports(report(), r)


class InputTests(unittest.TestCase):
    def test_fingerprint_canonical_json(self):
        a = {"a": 0, "routes": [{"name":"ç", "radius":0.5}]}
        b = {"routes": [{"radius":0.5, "name":"ç"}], "a":0}
        self.assertEqual(config_fingerprint(a), config_fingerprint(b))
        self.assertNotEqual(config_fingerprint(a), config_fingerprint({**a, "a":1}))
        self.assertRegex(config_fingerprint(a), r"^[0-9a-f]{64}$")
        with self.assertRaises(BaselineError):
            config_fingerprint({"a": float("nan")})

    def test_strict_bounded_json_loader(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/"base.json"
            p.write_bytes(b"\xef\xbb\xbf" + json.dumps(report()).encode())
            self.assertEqual(load_report(p), report())
            for bad in (b'[{', b'{"a":1,"a":2}', b'{"a":{"x":1,"x":2}}',
                        b'{} {}', b'{"x":1e999}', b'{"a":NaN}', b'{"x":Infinity}',
                        b'[]', b'"string"', b'{"a":"\xff"}', b'{"x":' + b'['*68 + b']'*68 + b'}'):
                p.write_bytes(bad)
                with self.subTest(raw=bad), self.assertRaises(BaselineError):
                    load_report(p)
            p.write_bytes(b'{"x":1234}')
            with patch("placesentry_baseline.MAX_REPORT_BYTES", 9):
                with self.assertRaisesRegex(BaselineError, "size limit"):
                    load_report(p)

if __name__ == "__main__":
    unittest.main()
