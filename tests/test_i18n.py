import base64
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from placesentry_html import render_html
from placesentry_i18n import LANGUAGES, tr
from test_html import Inspect, sample

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "placesentry.py"
ARGS = [sys.executable, str(CLI), str(ROOT/"examples/demo.rbxlx"),
        "--config", str(ROOT/"examples/config.json")]


class LocalizationTests(unittest.TestCase):
    def test_cli_all_languages(self):
        headings = {"en": "13 instances",
                    "es": "13 instancias", "de": "13 Instanzen"}
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                p = subprocess.run(ARGS+["--lang",lang], capture_output=True,text=True)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertIn(headings[lang],p.stdout)
                self.assertIn("GEO001",p.stdout)
                self.assertIn("/Workspace[1]/Intersecting cabinet[1]",p.stdout)

    def test_json_schema_and_baseline_payload_are_language_neutral(self):
        documents = [
            json.loads(subprocess.run(ARGS+["--lang",lang,"--json"],
                                      capture_output=True,text=True,check=True).stdout)
            for lang in LANGUAGES
        ]
        self.assertTrue(all(value==documents[0] for value in documents))

    def test_html_translations_attributes_and_csp(self):
        title = {"en":"Place inspection",
                 "es":"Inspección del escenario","de":"Szenenprüfung"}
        for lang in LANGUAGES:
            doc=render_html(sample(),lang)
            parsed=Inspect(doc)
            self.assertIn(title[lang],doc)
            self.assertTrue(any(t=="html" and a.get("lang")==lang for t,a in parsed.tags))
            self.assertTrue(any(a.get("id")=="count" and "{shown}" in a.get("data-template","")
                                for _,a in parsed.tags))
            self.assertIn('data-severity="warning"',doc)
            policy=next(a["content"] for _,a in parsed.tags if a.get("http-equiv")=="Content-Security-Policy")
            for tag,data in parsed.inline.items():
                digest=base64.b64encode(hashlib.sha256(data.encode()).digest()).decode()
                self.assertIn(f"{tag}-src 'sha256-{digest}'",policy)

    def test_unknown_message_and_evidence_remain_literal(self):
        data=sample()
        data["findings"][0]["message"]='<script>alert(9)</script>'
        data["findings"][0]["path"]="/Özel[1]/<insertion>"
        for lang in LANGUAGES:
            d=Inspect(render_html(data,lang))
            self.assertIn('<script>alert(9)</script>',d.text)
            self.assertIn("/Özel[1]/<insertion>",d.text)
            self.assertEqual(sum(tag=="script" for tag,_ in d.tags),1)

    def test_unsupported_language_is_rejected(self):
        for lang in ("xx", "tr"):
            with self.subTest(lang=lang):
                p=subprocess.run(ARGS+["--lang",lang],capture_output=True,text=True)
                self.assertEqual(p.returncode,2)
                with self.assertRaises(ValueError):render_html(sample(),lang)

    def test_translated_known_warning_unknown_label_fallback(self):
        msg="Fixed-offset interactive button is smaller than the configured target."
        for lang in LANGUAGES[1:]:
            self.assertNotEqual(tr(msg,lang),msg)
            self.assertEqual(tr("Unknown label with {braces}",lang),"Unknown label with {braces}")

if __name__=="__main__": unittest.main()
