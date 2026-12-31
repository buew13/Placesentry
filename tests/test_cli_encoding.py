"""Redirected CLI output must remain usable across Windows legacy code pages."""
import json, os, subprocess, tempfile, unittest
from pathlib import Path
from test_independent_qa import wrap, part, cli_cmd


class RedirectedOutput(unittest.TestCase):
    def test_redirected_cp1254_stream_with_nonwestern_name(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'input.rbxlx';f.write_text(wrap(part('岩石'),part('Taş')),encoding='utf-8')
            env={**os.environ,'PYTHONIOENCODING':'cp1254','PYTHONDONTWRITEBYTECODE':'1'}
            for flag in ('--html','--json',''):
                with self.subTest(mode=flag):
                    p=subprocess.run(cli_cmd()+[str(f)]+([flag] if flag else []),env=env,capture_output=True,timeout=20)
                    self.assertEqual(p.returncode,0,p.stderr.decode('ascii','replace'))
                    if flag=='--html':self.assertIn('岩石',p.stdout.decode('utf-8'))  # matches <meta charset=utf-8>
                    elif flag=='--json':self.assertEqual(json.loads(p.stdout)['counts']['workspace_parts'],2)
                    else:self.assertIn(b'GEO001',p.stdout)

if __name__=='__main__':unittest.main()
