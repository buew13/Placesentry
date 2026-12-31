"""Synthetic geometry contracts only. No Studio session or private place data."""
import itertools
import math
import random
import unittest
from types import SimpleNamespace

from placesentry import Box, penetration, segment_box
from placesentry_geometry import scan_geometry


def box(name, center=(0.,0.,0.), half=(1.,1.,1.), yaw=0., tilt=0., axes=None):
    c,s,ct,st = math.cos(yaw),math.sin(yaw),math.cos(tilt),math.sin(tilt)
    axes = axes or ((c,s,0.), (-s*ct,c*ct,st), (s*st,-c*st,ct))
    ext = tuple(sum(abs(v[k])*h for v,h in zip(axes,half)) for k in range(3))
    return Box(SimpleNamespace(path=str(name)),center,half,axes,
               tuple(x-e for x,e in zip(center,ext)), tuple(x+e for x,e in zip(center,ext)))


def route(pts, r=0.):
    return {"name":"walk","points":pts,"radius":r}


def run(boxes,routes=(),tol=.1,limit=100000):
    reports = []
    def emit(rule,level,path,msg,**ev):
        reports.append((rule,path,tuple(sorted(ev.items()))))
    checks = scan_geometry(boxes,dict(overlap_tolerance=tol,comparison_budget=limit,routes=routes),
                           penetration,segment_box,emit)
    return checks,reports


def oracle(boxes,routes=(),tol=.1):
    out = []
    boxes = sorted(boxes,key=lambda b:(b.lo[0],b.node.path,b.center,b.half,b.axes))
    for a,b in itertools.combinations(boxes,2):
        p = penetration(a,b,tol)
        if p is not None:
            out.append(("GEO001",b.node.path,(("other",a.node.path),("penetration_studs",round(p,4)))))
    for r in routes:
        for i,(a,b) in enumerate(zip(r["points"],r["points"][1:])):
            for ob in boxes:
                if segment_box(a,b,ob,r["radius"]):
                    out.append(("ROUTE001",ob.node.path,(("radius",r["radius"]),("route",r["name"]),("segment",i))))
    return sorted(out)


class TestGeometryIndex(unittest.TestCase):
    def matches(self,boxes,routes=(),tol=.1):
        metrics, actual = run(boxes,routes,tol)
        self.assertFalse(metrics[1])
        self.assertEqual(sorted(actual),oracle(boxes,routes,tol))
        return actual

    def test_randomized_volume_and_route_oracle(self):
        for seed in range(5):
            rng = random.Random(seed)
            v = lambda a,b: tuple(rng.uniform(a,b) for _ in range(3))
            obs = [box(i,v(-5,5),v(.04,2),rng.uniform(-3,3),rng.uniform(-3,3)) for i in range(32)]
            pts = [v(-7,7) for _ in range(7)]
            routes = [route(pts,r) for r in (0.,.75)]
            self.matches(obs,routes,tol=.03)
            first = run(obs,routes,tol=.03,limit=11)
            rng.shuffle(obs)
            self.assertEqual(first,run(obs,routes,tol=.03,limit=11))

    def test_zero_segment_and_rotated_radius_corner(self):
        ob = box(0,half=(.3,.3,.3),yaw=math.pi/4)
        # x=1.70 is outside x-high + radius, inside the expanded rotated slabs.
        self.assertGreater(1.70,ob.hi[0]+1)
        hits = self.matches([ob],[route([(1.70,0.,0.)]*2,1.)])
        self.assertEqual(len(hits),1)

    def test_rounded_basis_input_keeps_valid_local_route_contact(self):
        ob = box(0,half=(100,1,1),axes=((.99996,0.,0.),(0.,1.,0.),(0.,0.,1.)))
        self.assertGreater(100.,ob.hi[0])
        self.assertEqual(len(self.matches([ob],[route([(100.,0.,0.)]*2)])),1)

    def test_contained_thin_panel_is_not_pruned_by_tolerance(self):
        a, b = box("host",half=(3,3,3)), box("thin",half=(1,.01,1))
        self.assertEqual(len(self.matches([a,b],tol=.1)),1)

    def test_touch_and_near_touch(self):
        obs=[box("A"),box("B",(2.,0.,0.)),box("C",(4.0001,0.,0.))]
        results = self.matches(obs,[route([(1.,1.,1.)]*2)],tol=0.)
        self.assertFalse(any(x[0]=="GEO001" for x in results))

    def test_sparse_common_x_axis_and_diagonal_routes(self):
        # A single sweep on X enumerates every pair before looking at y.
        obs = [box(i,(0.,i*4.,0.)) for i in range(512)]
        r = route([(-100.,-100.,0.),(100.,100.,0.)])
        (calls,partial),actual=run(obs,[r],limit=10)
        self.assertFalse(partial)
        self.assertEqual(calls,1)
        self.assertEqual(len(actual),1)

    def test_shared_budget_exact_and_one_more(self):
        obs = [box("a"),box("b")]
        path = route([(0,0,0),(0,1,0)])
        self.assertEqual(run(obs,limit=1)[0],(1,False))
        self.assertEqual(run(obs,[path],limit=1)[0],(1,True))
        self.assertEqual(run(obs,[path],limit=3)[0],(3,False))
        self.assertEqual(run([], [path], limit=1)[0],(0,False))

    def test_dense_budget_stops_callbacks(self):
        obs = [box(i) for i in range(200)]
        (calls,partial),hits=run(obs,limit=13)
        self.assertEqual((calls,partial,len(hits)),(13,True,13))
