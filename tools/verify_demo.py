"""Validate the documented handover through the installed executable, outside source."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path


def verify(executable):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        def run(*args,expected=0):
            r=subprocess.run([executable,*map(str,args)],cwd=root,capture_output=True,text=True)
            if r.returncode!=expected:
                raise AssertionError(f"{args}: exit {r.returncode}; stderr={r.stderr}")
            return r.stdout
        d=root/"sample";p=d/"manifest.json"
        run("demo",d)
        report=json.loads(run("audit",p,"--format","json","--check",expected=3))
        assert report["heights"]==10 and report["different_heights"]==2 and report["incomplete_heights"]==3
        assert report["sources"][1]["duplicates"]==1
        spans=list(map(json.loads,run("segments",p).splitlines()))
        assert sum(s["end"]-s["start"]+1 for s in spans)==10 and len(spans)==report["segment_count"]
        e=json.loads(run("explain",p,106)); assert [s["variants"] for s in e["sources"]]==[1,2]
        cut=json.loads(run("handover",p,"--anchor",f"{100:064x}","--check",expected=3))
        assert cut["prefix"]["end"]==102 and cut["first_stop"]["height"]==103
        assert "Evidence coverage" in run("audit",p,"--format","html")
        assert "INCOMPLETE" in run("audit",p)
        run("demo",d,expected=2)
        print("Installed end-to-end smoke: demo, audit text/JSON/HTML, segments, explain, handover, and no-overwrite guard passed.")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("executable")
    verify(p.parse_args().executable)
