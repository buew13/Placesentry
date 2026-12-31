"""Run from repository root: python benchmarks/geometry.py [number-of-boxes]."""
import json
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from placesentry import Box, penetration, segment_box
from placesentry_geometry import scan_geometry


def run(n, dense=False):
    axes = ((1,0,0),(0,1,0),(0,0,1))
    obs = []
    for i in range(n):
        center=(0.,0. if dense else 4.*i,0.)
        obs.append(Box(SimpleNamespace(path=f"/synthetic/{i}"),center,(1,1,1),axes,
                       tuple(x-1 for x in center),tuple(x+1 for x in center)))
    cfg={"overlap_tolerance":.1,"comparison_budget":250,"routes":[
        {"name":"cross","points":[(-4,0,0),(4,0,0)],"radius":0}]}
    hits=0
    def emit(*args,**kwargs):
        nonlocal hits
        hits+=1
    start=perf_counter()
    calls,partial=scan_geometry(obs,cfg,penetration,segment_box,emit)
    return dict(case="dense" if dense else "sparse_same_x", boxes=n,
                pair_and_route_slots_unpruned=n*(n-1)//2+n,
                calls=calls,partial=partial,reported=hits,seconds=round(perf_counter()-start,4))


if __name__=="__main__":
    n=int(sys.argv[1]) if len(sys.argv)>1 else 2048
    if not 1 <= n <= 100000:
        raise SystemExit("choose a count from 1 to 100000")
    print(json.dumps([run(n),run(n,dense=True)],indent=2))
