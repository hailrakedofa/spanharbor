import json
import os
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from test_alignment import spec


class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.elements=[]
    def handle_starttag(self,tag,attrs):
        self.elements.append((tag,dict(attrs)))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Path(self.tmp.name)

    def call(self,*args):
        return subprocess.run([sys.executable,"-m","spanharbor",*map(str,args)],text=True,
                              capture_output=True,check=False)

    def test_demo_end_to_end(self):
        dest=self.d/"tour"
        self.assertEqual(self.call("demo",dest).returncode,0)
        p=dest/"manifest.json"
        self.assertEqual(self.call("demo",dest).returncode,2)
        r=self.call("audit",p,"--check","--format","json","--sample-limit","0")
        self.assertEqual(r.returncode,3,r.stderr)
        report=json.loads(r.stdout);self.assertEqual(report["verdict"],"incomplete")
        self.assertEqual(report["findings_sample"],[])
        full=self.call("segments",p);self.assertEqual(full.returncode,0)
        segs=list(map(json.loads,full.stdout.splitlines()))
        self.assertEqual(len(segs),report["segment_count"])
        self.assertEqual(sum(s["end"]-s["start"]+1 for s in segs),10)
        findings=self.call("segments",p,"--findings-only")
        self.assertEqual(len(findings.stdout.splitlines()),report["finding_segment_count"])
        e=json.loads(self.call("explain",p,106,"--limit",1).stdout)
        self.assertEqual(e["sources"][1]["omitted_variants"],1)
        self.assertIn("INCOMPLETE",self.call("audit",p).stdout)
        page=self.call("audit",p,"--format","html");self.assertEqual(page.returncode,0)
        parser=Parser();parser.feed(page.stdout)
        self.assertNotIn("script",[t for t,_ in parser.elements])
        self.assertTrue(any(t=="table" for t,_ in parser.elements))
        self.assertIn("Content-Security-Policy",page.stdout)

    def test_four_exit_codes(self):
        for a,b,rc in [([(1,2,0)],[(1,2,0)],0), ([(1,2,0)],[(1,3,0)],1),
                       ([(1,2,0)],[],3)]:
            p=spec(self.d,a,b,(1,1))
            r=self.call("audit",p,"--check","--format","json")
            self.assertEqual(r.returncode,rc,r.stderr)
            self.assertEqual(self.call("audit",p,"--format","json").returncode,0)
        (self.d/"1.jsonl").write_text("[")
        err=self.call("audit",p,"--check","--format","json")
        self.assertEqual(err.returncode,2)
        self.assertEqual(err.stdout,"")
        self.assertIn("physical line",err.stderr)

    def test_help_and_version(self):
        self.assertIn("0.1.0",self.call("--version").stdout)
        self.assertIn("segments",self.call("--help").stdout)
        self.assertEqual(self.call("nothere").returncode,2)
