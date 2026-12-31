"""Independent v0.2 public entry-point contracts, runnable against installed wheel."""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_independent_qa import cli_cmd, part, wrap


class VisibleMarkup(HTMLParser):
    def __init__(self):
        super().__init__();self.sections=[];self.fetched=[];self.text=[];self.scriptdepth=0;self.styled=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='section':self.sections.append(a.get('id',''))
        if tag=='script':self.scriptdepth+=1
        if tag=='style':self.styled+=1
        if 'src' in a:self.fetched.append((tag,a['src']))
        if tag=='link' and a.get('rel')=='stylesheet':self.fetched.append((tag,a.get('href')))
    def handle_endtag(self,tag):
        if tag=='script':self.scriptdepth-=1
        if tag=='style':self.styled-=1
    def handle_data(self,data):
        if not self.scriptdepth and not self.styled:self.text.append(data)


class ReleaseSurfaces(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.original=self.root/'Base.rbxlx';self.changed=self.root/'Changed.rbxlx'; self.cache=self.root/'baseline.json'
        self.a='A~';self.b='Ore / Old';self.c='新しい石 & W'
        self.original.write_text(wrap(part(self.a),part(self.b)),encoding='utf-8')
        self.changed.write_text(wrap(part(self.c),part(self.a)),encoding='utf-8')
        run=self.scan(self.original,'--json'); self.assertEqual(run.returncode,0,run.stderr);self.cache.write_text(run.stdout,encoding='utf-8')
    def scan(self,*args):return subprocess.run(cli_cmd()+list(map(str,args)),cwd=self.root,capture_output=True,text=True,encoding='utf-8',env={**os.environ,'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1'},timeout=20)

    def test_cross_format_new_and_resolved_have_same_identity_and_exit(self):
        args=(self.changed,'--baseline',self.cache,'--fail-on-new'); raw=self.scan(*args,'--json');html=self.scan(*args,'--html');plain=self.scan(*args)
        self.assertEqual([raw.returncode,html.returncode,plain.returncode],[1,1,1]);d=json.loads(raw.stdout)['baseline'];self.assertEqual(d['counts'],{'new':1,'resolved':1,'unchanged':0})
        self.assertIn('/Workspace[1]/新しい石 & W[1]',{d['new'][0]['path'],d['new'][0]['evidence']['other']});self.assertIn('/Workspace[1]/Ore ~1 Old[1]',{d['resolved'][0]['path'],d['resolved'][0]['evidence']['other']})
        self.assertIn('1 new, 1 resolved',plain.stdout)
        visible=VisibleMarkup();visible.feed(html.stdout);self.assertIn('baseline',visible.sections);self.assertFalse(visible.fetched)
        body=' '.join(visible.text);self.assertIn('New entries (1)',body);self.assertIn('Resolved entries (1)',body); self.assertIn('新しい石 & W',body);self.assertIn('Ore ~1 Old',body)

    def test_existing_warnings_not_new_and_fixed_warnings_not_regression(self):
        for p,sizes in [(self.original,(0,0,1)),(self.changed,(0,1,0))]:
            if p==self.changed:p.write_text(wrap(part(self.a),part(self.b,pos=(5,0,0))),encoding='utf-8')
            r=self.scan(p,'--json','--baseline',self.cache,'--fail-on-new');self.assertEqual(r.returncode,0,r.stderr)
            d=json.loads(r.stdout)['baseline']['counts'];self.assertEqual(tuple(d[k] for k in ('new','resolved','unchanged')),sizes)

    def test_incompatible_configuration_fails_closed_in_all_outputs(self):
        config=self.root/'config.json';config.write_text('{"min_button_px":44}',encoding='utf-8')
        for flags in ((),('--json',),('--html',)):
            with self.subTest(flags=flags):
                r=self.scan(self.original,'--baseline',self.cache,'--config',config,'--fail-on-new',*flags);self.assertEqual(r.returncode,2); self.assertTrue(r.stderr.strip());self.assertFalse(r.stdout.strip())


if __name__=='__main__': unittest.main(verbosity=2)
