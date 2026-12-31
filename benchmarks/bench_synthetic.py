"""Reproducible offline release fixture. Timings measure CLI process wall time, NOT Roblox."""
import argparse
import json
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from test_independent_qa import columns, part, run_xml, wrap


def fixture_sparse():
    pieces=[]
    # 50 x 40 x 5 spaced work bays, varying height/footprint; small rotations.
    # Move last block to first block's centre: exactly one intentional overlap.
    for i in range(10000):
        pos=((i%50)*7, (i//2000)*9, ((i//50)%40)*8) if i!=9999 else (0,0,0)
        dim=(1.8+.1*(i%7),2+.2*(i%5),1.6+.15*(i%4))
        pieces.append(part(f'Bay{i:05}',pos,dim,columns(0.,(i%9-4)*.07,0.)))
    return wrap(*pieces),{'comparison_budget':20000,'max_findings':32,'routes':[
        {'name':'empty aisle','points':[[-9,2,-20],[-9,2,360]],'radius':.5},
        {'name':'origin probe','points':[[0,0,0],[.05,.05,.05]],'radius':0}]}


def fixture_dense():
    return wrap(*(part(f'Dense{i}',((i%5)*.02,0,0)) for i in range(1200))),{'comparison_budget':80,'max_findings':7}


def evaluate(name,make):
    doc,cfg=make(); start=time.perf_counter(); p=run_xml(doc,cfg); wall=round(time.perf_counter()-start,3)
    if not p.stdout.strip():raise RuntimeError(p.stderr)
    r=json.loads(p.stdout); findings=r['findings']; g=[f for f in findings if f['rule']=='GEO001'];routes=[f for f in findings if f['rule']=='ROUTE001']; ch=r['checks']
    out={'case':name,'tool_version':r['tool_version'],'fixture_bytes':len(doc.encode('utf-8')),'block_count':r['counts']['solid_block_boxes_checked'],'comparison_budget':cfg['comparison_budget'],'comparisons_reported':ch['geometry_comparisons'],'partial':ch['geometry_incomplete'],'omitted':ch['findings_omitted'],'retained_overlap_findings':len(g),'retained_route_findings':len(routes),'exit_status':p.returncode,'cli_elapsed_wall_seconds':wall}
    if name=='sparse-10000':
        pairs=[{f['path'],f['evidence']['other']} for f in g]; origin={'/Workspace[1]/Bay00000[1]','/Workspace[1]/Bay09999[1]'}
        hit={f['path'] for f in routes if f['evidence']['route']=='origin probe'}
        out['gate_passed']=(p.returncode==0 and not ch['geometry_incomplete'] and ch['findings_omitted']==0 and pairs==[origin] and len(routes)==2 and hit==origin)
    else: out['gate_passed']=(p.returncode==2 and ch['geometry_incomplete'] and ch['geometry_comparisons']==80 and ch['findings_omitted']==73 and len(g)==7)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--check',action='store_true',help='Exit nonzero if any behavior gate fails; no timing threshold.');args=parser.parse_args()
    results=[evaluate('sparse-10000',fixture_sparse),evaluate('dense-1200',fixture_dense)]
    print(json.dumps({'type':'synthetic local XML; not engine, RAM, FPS or Studio measurements','results':results},indent=2));return int(args.check and not all(r['gate_passed'] for r in results))

if __name__=='__main__': raise SystemExit(main())
