import base64
from hashlib import sha256
from html.parser import HTMLParser
import unittest

from placesentry_html import render_html


class Inspect(HTMLParser):
    def __init__(self, doc):
        super().__init__()
        self.tags = []
        self.text = []
        self.inline = {}
        self.current = None
        self.feed(doc)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in {"style","script"}:
            self.current = tag
            self.inline[tag] = ""

    def handle_endtag(self, tag):
        if self.current == tag:
            self.current = None

    def handle_data(self, value):
        if self.current:
            self.inline[self.current] += value
        else:
            self.text.append(value)

    def ids(self):
        return [p["id"] for t,p in self.tags if "id" in p]


def sample():
    return {"schema_version":1,"tool_version":"0.2","counts":{"instances":5,"workspace_parts":3,
            "class_counts":{"Part":3}},"checks":{"geometry_comparisons":15,"comparison_budget":100},
            "findings":[{"rule":"UI002","severity":"warning","path":"/Workbench[1]","message":"Small button","evidence":{"size_px":[12,24]}}]}


class HtmlReportTests(unittest.TestCase):
    def test_semantics_and_controls(self):
        d = Inspect(render_html(sample()))
        ids = d.ids()
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue({"search","rule","severity","reset","count","findings-list"}.issubset(ids))
        self.assertTrue(any(t == "html" and a.get("lang") == "en" for t,a in d.tags))
        self.assertTrue(any(t == "p" and a.get("role") == "status" for t,a in d.tags))
        self.assertTrue(any(t == "div" and a.get("id")=="controls" and "hidden" in a for t,a in d.tags))
        for tag in ("h1","h2","h3","main","details","summary","pre","label","option","button"):
            self.assertIn(tag, [t for t,_ in d.tags])
        self.assertEqual(1, [t for t,_ in d.tags].count("h1"))
        self.assertTrue(any('size_px' in text for text in d.text))

    def test_untrusted_markup_and_no_external_requests(self):
        payload = '\"><img src="https://evil.invalid/" onerror="alert(9)"></script><script>alert(1)</script>'
        r=sample()
        for key in ("path","message","rule","severity"):
            r["findings"][0][key] = payload
        r["findings"][0]["evidence"] = {payload:payload}
        r["tool_version"] = payload
        r["counts"]["class_counts"] = {payload:1}
        r["baseline"] = {"new":r["findings"],"resolved":[],"unchanged":[]}
        doc=render_html(r)
        self.assertNotIn(payload,doc)
        d=Inspect(doc)
        self.assertEqual(sum(t=="script" for t,_ in d.tags),1)
        self.assertFalse(any(t in ("img","iframe","link","object","form") for t,_ in d.tags))
        for tag, attrs in d.tags:
            self.assertFalse(any(k.startswith("on") or k=="src" for k in attrs))
            if "href" in attrs:
                self.assertTrue(attrs["href"].startswith("#"))
        self.assertIn(payload, d.text)

    def test_real_content_policy_digests(self):
        d=Inspect(render_html(sample()))
        policy=next(p["content"] for t,p in d.tags if p.get("http-equiv")=="Content-Security-Policy")
        for tag, data in d.inline.items():
            digest=base64.b64encode(sha256(data.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'",policy)
        self.assertIn("default-src 'none'",policy)
        self.assertNotIn("'unsafe-inline'",policy)

    def test_empty_and_partial_scan(self):
        r=sample(); r["findings"]=[]; r["checks"].update(geometry_incomplete=True, findings_omitted=3)
        doc=render_html(r)
        self.assertIn("Incomplete scan or output",doc)
        self.assertIn("not all candidate comparisons ran",doc)
        self.assertIn("3 finding(s) omitted",doc)
        self.assertIn("No findings were recorded",doc)
        self.assertNotIn('id="controls"', doc)
        self.assertIn("not a Studio playtest",doc)

    def test_baseline_and_determinism(self):
        r=sample()
        self.assertNotIn('id="baseline"',render_html(r))
        r["baseline"]={"new":r["findings"],"resolved":[{"path":"/retired","rule":"R002"}],"unchanged":[],
                       "counts":{"new":1,"resolved":1,"unchanged":0}}
        doc=render_html(r)
        self.assertEqual(doc,render_html(r))
        self.assertIn("Baseline comparison",doc)
        self.assertIn("New entries (1)",doc)
        self.assertIn("Resolved entries (1)",doc)
        self.assertIn("/retired",doc)


if __name__ == "__main__":
    unittest.main()
