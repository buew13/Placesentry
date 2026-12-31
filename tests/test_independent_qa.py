"""Black-box release checks using original synthetic fixtures only; Python stdlib.

Set PLACESENTRY_ENTRY to a .py CLI file or installed executable. Without setting
it, looks for placesentry.py in this directory or its parent (release layout).
"""
import itertools
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from xml.sax.saxutils import escape


def cli_cmd():
    entry = os.environ.get('PLACESENTRY_ENTRY')
    if entry is None:
        p = Path(__file__).resolve()
        for folder in (p.parent, p.parent.parent):
            if (folder / 'placesentry.py').is_file():
                entry = str(folder / 'placesentry.py'); break
        else:
            entry = 'placesentry'
    return [sys.executable, entry] if entry.endswith('.py') else [entry]


def wrap(*items):
    return '<roblox version="4"><Item class="Workspace"><Properties><string name="Name">Workspace</string></Properties>' + ''.join(items) + '</Item></roblox>'


def columns(yaw=0., pitch=0., roll=0.):
    """Orthogonal basis Rz(yaw) Ry(pitch) Rx(roll); columns, not rows."""
    c,s = math.cos(yaw),math.sin(yaw)
    u,v = math.cos(pitch),math.sin(pitch)
    w,t = math.cos(roll),math.sin(roll)
    return ((c*u, s*u, -v), (c*v*t-s*w, s*v*t+c*w, u*t), (c*v*w+s*t, s*v*w-c*t, u*w))


def part(name, pos=(0.,0.,0.), dims=(2.,2.,2.), axes=None, cls='Part',shape=1,anchored='true'):
    a = columns() if axes is None else axes
    def xyz(values): return ''.join(f'<{tag}>{x:.15g}</{tag}>' for tag,x in zip('XYZ',values))
    rot=''.join(f'<R{i}{j}>{a[j][i]:.15g}</R{i}{j}>' for i in range(3) for j in range(3))
    return (f'<Item class="{cls}"><Properties><string name="Name">{escape(name)}</string>'
            f'<bool name="CanCollide">true</bool><bool name="Anchored">{anchored}</bool><token name="shape">{shape}</token>'
            f'<Vector3 name="size">{xyz(dims)}</Vector3><CoordinateFrame name="CFrame">{xyz(pos)}{rot}'
            f'</CoordinateFrame></Properties></Item>')


def run_xml(xml, cfg=None, flags=()):
    with tempfile.TemporaryDirectory() as d:
        place=Path(d)/'fixture.rbxlx'; place.write_text(xml,encoding='utf-8')
        args=cli_cmd()+[str(place),'--json',*flags]
        if cfg is not None:
            c=Path(d)/'config.json'; c.write_text(json.dumps(cfg),encoding='utf-8');args+=['--config',str(c)]
        return subprocess.run(args,capture_output=True,text=True,timeout=120,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONUTF8':'1'})


def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def axis_dots(vertices,u): return [sum(x*y for x,y in zip(p,u)) for p in vertices]

def vertices(spec):
    _,pos,dims,axes=spec
    return [tuple(pos[i]+sum(signs[j]*dims[j]*axes[j][i]/2 for j in range(3)) for i in range(3))
            for signs in itertools.product((-1,1),repeat=3)]


def oracle_depth(one,two):
    # Translate projected corner intervals fully apart in either direction;
    # unlike interval-intersection-length, this also handles containment.
    ca,cb=vertices(one),vertices(two); least=math.inf
    ax,bx=one[3],two[3]
    for v in list(ax)+list(bx)+[cross(a,b) for a in ax for b in bx]:
        norm=math.hypot(*v)
        if norm<1e-9: continue
        u=tuple(x/norm for x in v); a=axis_dots(ca,u); b=axis_dots(cb,u)
        least=min(least,max(a)-min(b),max(b)-min(a))
    return least


class IndependentCli(unittest.TestCase):
    def report(self,xml,cfg=None,code=0,flags=()):
        p=run_xml(xml,cfg,flags); self.assertEqual(p.returncode,code,p.stderr or p.stdout[:800]); return json.loads(p.stdout)

    def test_original_seeded_obb_corner_projection_and_permutation(self):
        rng=random.Random(711470); specs=[]
        for i in range(26):
            pos=tuple(rng.uniform(-3.,3.) for _ in range(3));dims=tuple(rng.uniform(.4,4.1) for _ in range(3)); axes=columns(*(rng.uniform(-2.6,2.6) for _ in range(3)))
            specs.append((f'P{i:02}',pos,dims,axes))
        expected={}
        for a,b in itertools.combinations(specs,2):
            d=oracle_depth(a,b)
            self.assertGreater(abs(d-.10),1.e-7)
            if d>.10: expected[frozenset((a[0],b[0]))]=d
        self.assertGreater(len(expected),10); self.assertLess(len(expected),280)
        def basename(p): return p.split('/')[-1].split('[')[0]
        for order in (specs,list(reversed(specs))):
            out=self.report(wrap(*(part(*s) for s in order)))
            found={}
            for f in out['findings']:
                if f['rule']=='GEO001':
                    pair=frozenset((basename(f['path']),basename(f['evidence']['other'])))
                    self.assertNotIn(pair,found);found[pair]=f['evidence']['penetration_studs']
            self.assertEqual(set(found),set(expected))
            for pair in expected:self.assertAlmostEqual(found[pair],expected[pair],delta=0.000101)

    def test_contained_thin_blocks_are_independent_of_world_axis(self):
        for i in range(3):
            with self.subTest(thin_axis=i):
                size=[1.,1.,1.];size[i]=.04
                report=self.report(wrap(part('Host',dims=(10,10,10)),part('Sheet',dims=size)))
                matches=[f for f in report['findings'] if f['rule']=='GEO001']; self.assertEqual(len(matches),1)
                self.assertAlmostEqual(matches[0]['evidence']['penetration_studs'],5.02,places=4)

    def test_in_scope_blocks_vs_mesh_round_and_loose(self):
        xml=wrap(part('Block'),part('Mesh',cls='MeshPart'),part('Ball',shape=0),part('Loose',anchored='false'))
        r=self.report(xml); self.assertEqual(r['counts']['solid_block_boxes_checked'],1)
        self.assertFalse(any(f['rule']=='GEO001' for f in r['findings']))

    def test_exact_axis_aligned_face_threshold_touch_vs_overlap(self):
        # .125 is an exactly representable threshold; avoid decimal drift at equality.
        for d,expected in ((2.0,False),(1.875,False),(1.874,True)):
            with self.subTest(center_distance=d):
                r=self.report(wrap(part('A'),part('B',(d,0,0))),{'overlap_tolerance':.125})
                self.assertEqual(any(f['rule']=='GEO001' for f in r['findings']),expected)

    def test_route_can_hit_a_grazing_point_or_miss_another(self):
        r=self.report(wrap(part('Cube')),{'routes':[{'name':'on-face','points':[[-3,1,0],[3,1,0]],'radius':0},
            {'name':'miss','points':[[-3,1.01,0],[3,1.01,0]],'radius':0},
            {'name':'point','points':[[0,1,0],[0,1,0]],'radius':0}]})
        hit=[f['evidence']['route'] for f in r['findings'] if f['rule']=='ROUTE001'];self.assertCountEqual(hit,['on-face','point'])

    def test_report_only_has_findings_for_real_workspace(self):
        xml=wrap(part('Visible'))[:-len('</roblox>')]+'<Item class="ServerStorage"><Properties><string name="Name">Archive</string></Properties>'+part('Archived')+part('Archived2')+'</Item></roblox>'
        r=self.report(xml);self.assertEqual(r['counts']['solid_block_boxes_checked'],1);self.assertFalse(any(f['rule']=='GEO001' for f in r['findings']))

    def test_dense_budget_states_partial_not_clean(self):
        r=self.report(wrap(*(part(f'B{i}') for i in range(16))),{'comparison_budget':13,'max_findings':3},2,('--fail-on-warning',))
        self.assertTrue(r['checks']['geometry_incomplete']);self.assertEqual(r['checks']['geometry_comparisons'],13)
        self.assertEqual(r['checks']['findings_omitted'],10);self.assertEqual(len(r['findings']),3)

    def test_xml_cdata_and_comments_are_not_markup(self):
        text='<Item class="ModuleScript"><Properties><string name="Name">Doc</string><ProtectedString name="Source"><![CDATA[return "<!DOCTYPE html>"]]></ProtectedString></Properties></Item>'
        r=self.report(wrap('<!-- example literal <!ENTITY is not markup -->',text,part('OK')))
        self.assertEqual(r['counts']['solid_block_boxes_checked'],1)

    def test_config_boolean_is_not_a_distance(self):
        p=run_xml(wrap(part('One')),{'overlap_tolerance':True});self.assertEqual(p.returncode,2)
        self.assertTrue(p.stderr.strip());self.assertNotIn('Traceback',p.stderr)

    def test_empty_and_binary_are_not_successful_scans(self):
        for doc in ('<roblox version="4"/>','Not an XML place'):
            p=run_xml(doc);self.assertEqual(p.returncode,2);self.assertFalse(p.stdout.strip()); self.assertNotIn('Traceback',p.stderr)


if __name__=='__main__': unittest.main(verbosity=2)
