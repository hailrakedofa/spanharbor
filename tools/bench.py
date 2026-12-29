"""Generate an offline synthetic throughput workload; absolutely no remote inputs."""
import argparse
import json
import tempfile
import time
from pathlib import Path
from spanharbor import analyze


def run(n):
    if not 1<=n<=1000000:
        raise ValueError("rows must be 1..1,000,000")
    with tempfile.TemporaryDirectory() as raw:
        d=Path(raw)
        paths=[]
        for side in range(2):
            path=d/f"source{side}.csv";paths.append(path)
            with path.open("w",encoding="ascii",newline="") as out:
                out.write("height,block_id,parent_id\n")
                for h in (range(n) if side==0 else reversed(range(n))):
                    out.write(f"{h},{h+1:064x},{h:064x}\n")
        cfg={"version":1,"network":"synthetic","span":[0,n-1],"sources":[
            {"name":str(i),"network":"synthetic","profile":"canonical","files":[p.name]}
            for i,p in enumerate(paths)]}
        manifest=d/"manifest.json";manifest.write_text(json.dumps(cfg))
        start=time.perf_counter()
        result=analyze(manifest,sample_limit=0,spool_dir=d)
        sec=time.perf_counter()-start
        assert result["verdict"]=="agree" and result["coverage"]["agree"]==n
        assert all(s["checked_edges"]==n-1 for s in result["sources"])
        print(json.dumps(dict(rows_per_source=n,input_bytes=sum(p.stat().st_size for p in paths),
              seconds=round(sec,3),rows_per_second=round(2*n/sec),segments=result["segment_count"])))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--rows",type=int,default=25000)
    run(p.parse_args().rows)
