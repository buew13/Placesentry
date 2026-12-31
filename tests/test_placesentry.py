import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from placesentry import read_place, lint, box_for, penetration, config

def prop(parent,tag,name,value):
    e=ET.SubElement(parent,tag,{"name":name})
    if isinstance(value,dict):
        for k,v in value.items():ET.SubElement(e,k).text=str(v)
    else:e.text=str(value)
    return e

def item(parent, cls, name, props=()):
    e=ET.SubElement(parent,"Item",{"class":cls})
    p=ET.SubElement(e,"Properties")
    prop(p,"string","Name",name)
    for tag,key,value in props:prop(p,tag,key,value)
    return e

def part(parent,name,center,size=(2,2,2),theta=0,anchored=True,collide=True,shape=1):
    c,s=math.cos(theta),math.sin(theta)
    return item(parent,"Part",name,[
        ("bool","Anchored",str(anchored).lower()),("bool","CanCollide",str(collide).lower()),
        ("token","shape",shape),("Vector3","size",dict(zip("XYZ",size))),
        ("CoordinateFrame","CFrame",dict(zip(("X","Y","Z","R00","R01","R02","R10","R11","R12","R20","R21","R22"),(*center,c,-s,0,s,c,0,0,0,1))))])

def fixture():
    root=ET.Element("roblox",version="4")
    w=item(root,"Workspace","Workspace")
    part(w,"Wall",(0,2,0),size=(2,4,4))
    part(w,"Intersecting cabinet",(1.75,2,0))
    part(w,"Contact only",(0,5,0),size=(2,2,2))
    part(w,"Ghost",(0,2,0),collide=False)
    part(w,"Loose",(10,2,0),anchored=False)
    part(w,"Round",(0,2,0),shape=0)
    item(w,"ProximityPrompt","Prompt",[("bool","Enabled","true"),("float","MaxActivationDistance",0),("string","ActionText","")])
    g=item(root,"StarterGui","StarterGui")
    sg=item(g,"ScreenGui","Interface")
    item(sg,"TextButton","Tiny",[("UDim2","Size",{"XS":0,"XO":20,"YS":0,"YO":24}),("string","Text","Open"),("float","TextSize",9)])
    item(sg,"TextButton","Responsive",[("UDim2","Size",{"XS":0.5,"XO":0,"YS":0.1,"YO":0}),("string","Text","Good"),("float","TextSize",16)])
    item(sg,"TextButton","Hidden",[("bool","Visible","false"),("UDim2","Size",{"XS":0,"XO":3,"YS":0,"YO":3}),("string","Text","Hidden"),("float","TextSize",5)])
    return root

class TestPlaceSentry(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.rbxlx"
    def tearDown(self): self.tmp.cleanup()
    def nodes(self,root=None):
        ET.ElementTree(root if root is not None else fixture()).write(self.path,encoding="utf-8",xml_declaration=True)
        return read_place(self.path)
    def test_expected_findings(self):
        r=lint(self.nodes(),{})
        rules=[f["rule"] for f in r["findings"]]
        self.assertCountEqual(rules,["GEO001","UI001","UI002","PROMPT001","PROMPT002"])
        self.assertEqual(r["counts"]["workspace_parts"],6)
        self.assertEqual(r["counts"]["solid_block_boxes_checked"],3)
    def test_route(self):
        n=self.nodes()
        r=lint(n,{"routes":[{"name":"hall","points":[[-3,2,0],[3,2,0]],"radius":0.5}]})
        hits=[f for f in r["findings"] if f["rule"]=="ROUTE001"]
        self.assertEqual(len(hits),2)
        self.assertTrue(all(x["evidence"]["route"]=="hall" for x in hits))
    def test_ignore_path(self):
        r=lint(self.nodes(),{"ignore_path_prefixes":["/Workspace[1]/Intersecting cabinet[1]"]})
        self.assertNotIn("GEO001",[f["rule"] for f in r["findings"]])
    def test_rotated_broadphase_false_positive(self):
        root=ET.Element("roblox");w=item(root,"Workspace","Workspace")
        part(w,"A",(0,0,0),(6,0.3,1),math.pi/4)
        part(w,"B",(-1.2,1.2,0),(6,0.3,1),math.pi/4)
        a,b=[box_for(n) for n in self.nodes(root) if n.cls=="Part"]
        self.assertTrue(all(min(a.hi[i],b.hi[i])>max(a.lo[i],b.lo[i]) for i in range(3)))
        self.assertIsNone(penetration(a,b,0.01))
    def test_rotated_overlap(self):
        root=ET.Element("roblox");w=item(root,"Workspace","Workspace")
        part(w,"A",(0,0,0),(4,1,1),math.pi/4)
        part(w,"B",(0,0,0),(4,1,1),-math.pi/4)
        a,b=[box_for(n) for n in self.nodes(root) if n.cls=="Part"]
        self.assertGreater(penetration(a,b,0.01),0)
    def test_touch_not_penetration(self):
        root=ET.Element("roblox");w=item(root,"Workspace","Workspace")
        part(w,"A",(0,0,0));part(w,"B",(2,0,0))
        self.assertFalse(lint(self.nodes(root),{})["findings"])
    def test_budget_protection(self):
        root=ET.Element("roblox");w=item(root,"Workspace","Workspace")
        for i in range(8):part(w,str(i),(0,0,0))
        r=lint(self.nodes(root),{"comparison_budget":3,"max_findings":2})
        self.assertTrue(r["checks"]["geometry_incomplete"])
        self.assertEqual(r["checks"]["geometry_comparisons"],3)
        self.assertEqual(r["checks"]["findings_omitted"],1)
    def test_perf_threshold(self):
        r=lint(self.nodes(),{"part_budget":2,"unanchored_budget":10})
        self.assertIn("PERF001",[x["rule"] for x in r["findings"]])
    def test_dynamic_gui_skips_guesses(self):
        root=ET.Element("roblox");s=item(root,"ScreenGui","Gui")
        item(s,"UIScale","Scale",[("float","Scale",2)])
        item(s,"TextButton","Tiny",[("UDim2","Size",{"XS":0,"XO":10,"YS":0,"YO":10}),("string","Text","Open"),("float","TextSize",8)])
        self.assertFalse(lint(self.nodes(root),{})["findings"])
    def test_standalone_model_geometry(self):
        root=ET.Element("roblox");m=item(root,"Model","Model")
        part(m,"A",(0,0,0));part(m,"B",(0.5,0,0))
        r=lint(self.nodes(root),{})
        self.assertEqual(r["counts"]["geometry_scope"],"standalone model")
        self.assertIn("GEO001",[x["rule"] for x in r["findings"]])
    def test_xml_rejects_dtd(self):
        self.path.write_text('<!DOCTYPE roblox [<!ENTITY x "x">]><roblox/>')
        with self.assertRaisesRegex(ValueError,"DTD"):read_place(self.path)
    def test_xml_wrong_root(self):
        self.path.write_text("<other/>")
        with self.assertRaisesRegex(ValueError,"root"):read_place(self.path)
    def test_unrecognized_binary(self):
        p=self.path.with_suffix(".rbxl");p.write_bytes(b"<roblox!>")
        with self.assertRaisesRegex(ValueError,"not binary"):read_place(p)
    def test_paths_duplicate_and_escape(self):
        root=ET.Element("roblox");item(root,"Folder","Name/A");item(root,"Folder","Name/A")
        paths=[x.path for x in self.nodes(root)]
        self.assertEqual(paths,["/Name~1A[1]","/Name~1A[2]"])
    def test_bad_config(self):
        for raw in ({"unknown":0},{"max_findings":0},{"overlap_tolerance":float("nan")},{"routes":[{"name":"bad","points":[[1,2,3]],"radius":1}]}):
            with self.subTest(raw=raw),self.assertRaises(ValueError):config(raw)
    def test_cli_json_and_exit(self):
        self.nodes()
        cmd=[sys.executable,"placesentry.py",str(self.path),"--json"]
        p=subprocess.run(cmd,capture_output=True,text=True,check=True)
        self.assertEqual(len(json.loads(p.stdout)["findings"]),5)
        p=subprocess.run(cmd+["--fail-on-warning"],capture_output=True)
        self.assertEqual(p.returncode,1)
    def test_cli_bad_file(self):
        p=subprocess.run([sys.executable,"placesentry.py",str(self.path)],capture_output=True)
        self.assertEqual(p.returncode,2)
    def test_cli_incomplete_is_error(self):
        self.nodes()
        cfg=Path(self.tmp.name)/"config.json";cfg.write_text('{"max_findings":1}')
        p=subprocess.run([sys.executable,"placesentry.py",str(self.path),"--config",str(cfg),"--json"],capture_output=True,text=True)
        self.assertEqual(p.returncode,2)
        self.assertGreater(json.loads(p.stdout)["checks"]["findings_omitted"],0)

if __name__=="__main__":unittest.main()
