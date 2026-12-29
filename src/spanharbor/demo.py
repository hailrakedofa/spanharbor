"""A synthetic migration rehearsal; IDs are labelled integers, not real blocks."""
import csv
import gzip
import json
from pathlib import Path

from .contract import InputError


def synthetic_id(value):
    return f"0x{value:064x}"


def create_demo(directory):
    d = Path(directory)
    try:
        d.mkdir(parents=True,exist_ok=False)
    except FileExistsError as exc:
        raise InputError("demo destination already exists; choose a new directory") from exc
    def block(h):
        return synthetic_id(h+1)
    src = [(h,block(h),block(h-1)) for h in range(100,110)]
    with (d/"original.csv").open("w",encoding="utf-8",newline="") as stream:
        w=csv.writer(stream)
        w.writerow(("number","hash","parent_hash"))
        w.writerows(src)
    # Same number of raw rows and same endpoints as original. In the middle
    # are missing heights, ambiguous evidence, a different branch and duplicates.
    right = [s for s in src if s[0] not in (103,104)]
    right = [(h, synthetic_id(208) if h==107 else b,
              synthetic_id(208) if h==108 else p) for h,b,p in right]
    right += [src[2], (106,synthetic_id(777),block(105))]
    with (d/"mirror.jsonl.gz").open("wb") as out:
        with gzip.GzipFile(filename="", mode="wb", fileobj=out,mtime=0) as f:
            for h,b,p in reversed(right):
                f.write((json.dumps(dict(block_number=str(h),block_hash=b,parent_hash=p))+"\n").encode())
    cfg={"version":1,"network":"test-archive","span":[100,109],"sources":[
        {"name":"Original","network":"test-archive","profile":"dune-hex","files":["original.csv"]},
        {"name":"Mirror","network":"test-archive","profile":"warehouse-hex","files":["mirror.jsonl.gz"]}]}
    (d/"manifest.json").write_text(json.dumps(cfg,indent=2)+"\n", encoding="utf8")
    return d/"manifest.json"
