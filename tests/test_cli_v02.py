"""End-to-end v0.2 CLI, optional binary projection, and privacy checks."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from placesentry_convert import xml_input

ROOT=Path(__file__).resolve().parents[1]
ENTRY=ROOT/"placesentry.py"
DEMO=ROOT/"examples"/"demo.rbxlx"

def run(*args):
    return subprocess.run([sys.executable,str(ENTRY),*map(str,args)],text=True,capture_output=True)

class CliV02(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.dir=Path(self.temp.name)
    def test_baseline_real_cli(self):
        first=run(DEMO,"--json");self.assertEqual(first.returncode,0,first.stderr)
        report=json.loads(first.stdout);self.assertEqual(report["schema_version"],2)
        baseline=self.dir/"baseline.json";baseline.write_text(first.stdout)
        same=run(DEMO,"--json","--baseline",baseline,"--fail-on-new")
        self.assertEqual(same.returncode,0,same.stderr)
        self.assertEqual(json.loads(same.stdout)["baseline"]["counts"]["new"],0)
        changed=self.dir/"changed.rbxlx"
        s=DEMO.read_text().replace("<float name=\"TextSize\">16</float>","<float name=\"TextSize\">3</float>")
        self.assertNotEqual(s,DEMO.read_text());changed.write_text(s)
        new=run(changed,"--json","--baseline",baseline,"--fail-on-new")
        self.assertEqual(new.returncode,1,new.stderr)
        self.assertEqual(json.loads(new.stdout)["baseline"]["counts"]["new"],1)
        html=run(changed,"--html","--baseline",baseline)
        self.assertEqual(html.returncode,0,html.stderr)
        self.assertIn("<!doctype html>",html.stdout.lower())
    def test_config_change_and_incomplete_rejected(self):
        base=self.dir/"a.json";base.write_text(run(DEMO,"--json").stdout)
        cfg=self.dir/"config.json";cfg.write_text('{"min_button_px": 40}')
        self.assertEqual(run(DEMO,"--baseline",base,"--config",cfg).returncode,2)
        cfg.write_text('{"max_findings": 1}')
        incomplete=run(DEMO,"--json","--config",cfg)
        self.assertEqual(incomplete.returncode,2);base.write_text(incomplete.stdout)
        self.assertEqual(run(DEMO,"--baseline",base,"--config",cfg).returncode,2)
    def test_duplicate_config_and_required_baseline(self):
        cfg=self.dir/"config.json";cfg.write_text('{"min_button_px": 40, "min_button_px": 1}')
        self.assertEqual(run(DEMO,"--config",cfg).returncode,2)
        self.assertEqual(run(DEMO,"--fail-on-new").returncode,2)
    def test_binary_missing_executable(self):
        b=self.dir/"demo.rbxl";b.write_bytes(b"not a place")
        self.assertEqual(run(b,"--lune",self.dir/"missing").returncode,2)
    @unittest.skipUnless(os.getenv("PLACESENTRY_LUNE"),"Optional explicit local Lune binary not configured")
    def test_optional_binary_project_scan(self):
        lune=str(Path(os.environ["PLACESENTRY_LUNE"]).resolve())
        source=self.dir/"fixture.rbxl";model=self.dir/"fixture.rbxm";script=self.dir/"create.luau"
        script.write_text('''
local roblox=require("@lune/roblox")
local fs=require("@lune/fs")
local process=require("@lune/process")
local world=roblox.Instance.new("DataModel")
local workspace=world:GetService("Workspace")
local A=roblox.Instance.new("Part");A.Name="BlockA";A.Anchored=true;A.Size=roblox.Vector3.new(2,2,2);A.Parent=workspace
local B=roblox.Instance.new("Part");B.Name="BlockB";B.Anchored=true;B.Size=roblox.Vector3.new(2,2,2);B.CFrame=roblox.CFrame.new(1,0,0);B.Parent=workspace
local S=roblox.Instance.new("ModuleScript");S.Name="Test";S.Source="PRIVATE_SENTINEL_SCRIPT_CONTENT";S.Parent=workspace
fs.writeFile(process.args[1],roblox.serializePlace(world))
fs.writeFile(process.args[2],roblox.serializeModel({A,B}))
''')
        result=subprocess.run([lune,"run",str(script),str(source),str(model)],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        before=hashlib.sha256(source.read_bytes()).hexdigest()
        with xml_input(source,lune) as (xml,mode):
            self.assertEqual(mode,"lune-binary-projection")
            self.assertNotIn("PRIVATE_SENTINEL_SCRIPT_CONTENT",xml.read_text())
            self.assertNotIn('name="Source"',xml.read_text())
            old=xml
        self.assertFalse(old.exists())
        result=run(source,"--lune",lune,"--json")
        self.assertEqual(result.returncode,0,result.stderr)
        parsed=json.loads(result.stdout)
        self.assertEqual(parsed["source_format"],"lune-binary-projection")
        self.assertIn("GEO001",[x["rule"] for x in parsed["findings"]])
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),before)
        standalone=run(model,"--lune",lune,"--json");self.assertEqual(standalone.returncode,0,standalone.stderr)
        self.assertEqual(json.loads(standalone.stdout)["counts"]["geometry_scope"],"standalone model")
if __name__=="__main__":unittest.main()
