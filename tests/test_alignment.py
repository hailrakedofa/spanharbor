import csv
import gzip
import json
import random
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path

from spanharbor import analyze,open_archive
from spanharbor.contract import MAX_HEIGHT
from spanharbor.demo import create_demo
from spanharbor.engine import STATES


def hx(n):
    return "0x"+format(n,"064x")


def spec(d,a,b,span):
    for side,rows in enumerate([a,b]):
        (d/f"{side}.jsonl").write_text("".join(json.dumps(
            dict(height=h,block_id=hx(block),parent_id=hx(parent)))+"\n"
            for h,block,parent in rows),encoding="utf8")
    cfg={"version":1,"network":"synth","span":list(span),"sources":[
        {"name":name,"network":"synth","profile":"canonical","files":[f"{side}.jsonl"]}
        for side,name in enumerate(["A","B"])]}
    path=d/"spec.json"
    path.write_text(json.dumps(cfg),encoding="utf8")
    return path


def oracle(a,b,lo,hi):
    # Dense reference with no SQLite or code from the production analyzer.
    cells=[defaultdict(Counter),defaultdict(Counter)]
    for side,rows in enumerate((a,b)):
        for h,key,prev in rows:
            if lo<=h<=hi:
                cells[side][h][(key,prev)]+=1
    counts=Counter()
    checked=[0,0];broken=[0,0]
    ledger=[]
    for h in range(lo,hi+1):
        l,r=(set(side[h]) for side in cells)
        if len(l)>1 or len(r)>1: state="ambiguous"
        elif not (l or r): state="missing_both"
        elif not l: state="right_only"
        elif not r: state="left_only"
        elif l==r: state="agree"
        elif {v[0] for v in l}=={v[0] for v in r}: state="different_parent"
        else: state="different_block"
        counts[state]+=1
        failing=[]
        for i,side in enumerate(cells):
            if h>lo and len(side[h])==len(side[h-1])==1:
                checked[i]+=1
                if next(iter(side[h]))[1] != next(iter(side[h-1]))[0]:
                    broken[i]+=1;failing.append(["left","right"][i])
        if ledger and ledger[-1][2:]==(state,tuple(failing)):
            ledger[-1]=(ledger[-1][0],h,state,tuple(failing))
        else:
            ledger.append((h,h,state,tuple(failing)))
    return dict(counts),checked,broken,ledger


class Alignment(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name)

    def test_two_hundred_randomized_oracles(self):
        rng=random.Random(872211)
        for k in range(200):
            sets=[[],[]]
            n=rng.randint(1,22)
            for side,rows in enumerate(sets):
                for h in range(n):
                    if rng.random()<.21: continue
                    block=h+17+(rng.random()<.15)*1000
                    parent=h+16+(rng.random()<.12)*1000
                    row=(h,block,parent);rows.append(row)
                    if rng.random()<.27: rows.extend([row]*rng.randint(1,3))
                    if rng.random()<.12: rows.append((h,block+9,parent))
                # Out-of-range data must not sneak back into edges or verdicts.
                rows.append((n+4,520,0));rng.shuffle(rows)
            counts,c,b,segments=oracle(*sets,0,n-1)
            path=spec(self.d,*sets,(0,n-1))
            with self.subTest(seed_case=k),open_archive(path) as arch:
                actual=[]
                result=arch.scan(sample_limit=k%5,on_segment=lambda x:actual.append(
                    (x.start,x.end,x.state,x.broken_links)))
                self.assertEqual(result["coverage"],{s:counts.get(s,0) for s in STATES})
                self.assertEqual(sum(result["coverage"].values()),n)
                self.assertEqual(result["segment_count"],len(segments))
                self.assertEqual(actual,segments)
                self.assertEqual(result["broken_edges"],sum(b))
                self.assertEqual([x["checked_edges"] for x in result["sources"]],c)
                self.assertEqual([x["broken_edges"] for x in result["sources"]],b)
                for j,s in enumerate(result["sources"]):
                    self.assertEqual(s["checked_edges"]+s["unchecked_edges"],n-1)
                    valid=[v for v in sets[j] if 0<=v[0]<n]
                    self.assertEqual(s["duplicates"],len(valid)-len(set(valid)))
                    self.assertEqual(s["missing"],n-len({v[0] for v in valid}))
                deficit=sum(counts.get(t,0) for t in ("ambiguous","missing_both","left_only","right_only"))
                definite=sum(counts.get(t,0) for t in ("different_parent","different_block"))+sum(b)
                self.assertEqual(result["verdict"],"incomplete" if deficit else ("different" if definite else "agree"))

    def test_sparse_int64_max(self):
        p=spec(self.d,[(0,1,0),(MAX_HEIGHT,2,1)],[(0,1,0),(MAX_HEIGHT,2,1)],(0,MAX_HEIGHT))
        r=analyze(p)
        self.assertEqual(r["heights"],2**63)
        self.assertEqual(r["coverage"]["missing_both"],2**63-2)
        self.assertEqual(r["segment_count"],3)
        self.assertEqual(r["sources"][1]["checked_edges"],0)

    def test_same_wrong_parent_still_fails(self):
        p=spec(self.d,[(0,1,0),(1,2,88)],[(0,1,0),(1,2,88)],(0,1))
        r=analyze(p)
        self.assertEqual(r["coverage"]["agree"],2)
        self.assertEqual(r["different_heights"],0)
        self.assertEqual(r["broken_edges"],2)
        self.assertEqual(r["verdict"],"different")

    def test_demo_and_witness(self):
        p=create_demo(self.d/"demo")
        with open_archive(p) as arch:
            r=arch.scan(sample_limit=1)
            self.assertEqual(r["coverage"],dict(agree=5,left_only=2,right_only=0,
                different_parent=1,different_block=1,ambiguous=1,missing_both=0))
            self.assertEqual(r["sources"][1]["duplicates"],1)
            self.assertEqual(r["sources"][1]["files"][0]["rows"],10)
            s=arch.explain(106,limit=1)["sources"][1]
            self.assertEqual((s["rows"],s["variants"],s["omitted_variants"]),(2,2,1))
            line=s["evidence"][0]["first_line"]
            with gzip.open(p.parent/"mirror.jsonl.gz","rt") as f:
                self.assertEqual(json.loads(f.readlines()[line-1])["block_hash"],s["evidence"][0]["block"])
            self.assertEqual(len(r["findings_sample"]),1)
            self.assertGreater(r["finding_segment_count"],1)

    def test_cross_shard_duplicate_positions(self):
        p=spec(self.d,[(1,2,1)],[(1,2,1)],(1,1))
        cfg=json.loads(p.read_text())
        (self.d/"dup.jsonl").write_bytes((self.d/"0.jsonl").read_bytes())
        cfg["sources"][0]["files"].append("dup.jsonl");p.write_text(json.dumps(cfg))
        with open_archive(p) as arch:
            r=arch.scan()
            self.assertEqual(r["verdict"],"agree")
            self.assertEqual(r["sources"][0]["duplicates"],1)
            e=arch.explain(1)["sources"][0]["evidence"][0]
            self.assertEqual((e["occurrences"],e["first_shard"],e["first_line"]),(2,1,1))

    def test_spool_removed_on_success_or_raise(self):
        p=spec(self.d,[],[],(8,12));sp=self.d/"spool";sp.mkdir()
        with self.assertRaises(LookupError),open_archive(p,spool_dir=sp) as arch:
            self.assertEqual(len(list(sp.iterdir())),1)
            raise LookupError
        self.assertEqual(list(sp.iterdir()),[])
        self.assertEqual(analyze(p,spool_dir=sp)["coverage"]["missing_both"],5)
        self.assertEqual(list(sp.iterdir()),[])
