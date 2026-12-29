import gzip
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

    def test_empty_shards_through_audit_gate(self):
        manifest = spec(self.d, [(5,6,5)], [(5,6,5)], (5,5))
        config = json.loads(manifest.read_text())
        base_file = config["sources"][1]["files"][0]
        header = b"height,block_id,parent_id\n"
        empty_member = gzip.compress(b"", mtime=0)
        # Every extra shard is declared beside one that already agrees.
        cases = [
            ("zero-byte JSONL gzip", "x.jsonl.gz", b"", "gzip shard has no member"),
            ("zero-byte CSV gzip", "x.csv.gz", b"", "gzip shard has no member"),
            ("valid empty JSONL member", "x.jsonl.gz", empty_member, None),
            ("valid empty CSV member, missing header", "x.csv.gz", empty_member, "requires a header"),
            ("valid header-only CSV gzip", "x.csv.gz", gzip.compress(header), None),
            ("plain empty JSONL", "x.jsonl", b"", None),
            ("plain empty CSV, missing header", "x.csv", b"", "requires a header"),
            ("plain header-only CSV", "x.csv", header, None),
        ]
        for label, name, body, error in cases:
            with self.subTest(label=label):
                (self.d / name).write_bytes(body)
                config["sources"][1]["files"] = [base_file, name]
                manifest.write_text(json.dumps(config))
                result = self.call("audit", manifest, "--check", "--format", "json")
                if error:
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(error, result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(report["verdict"], "agree")
                    self.assertEqual(report["sources"][1]["files"][1]["rows"], 0)

    def test_html_tables_have_named_keyboard_scroll_regions(self):
        manifest = spec(self.d, [(5,6,5)], [(5,7,5)], (5,5))
        result = self.call("audit", manifest, "--format", "html")
        self.assertEqual(result.returncode, 0, result.stderr)
        parser = Parser()
        parser.feed(result.stdout)
        headings = {a["id"] for tag, a in parser.elements if tag == "h2" and "id" in a}
        regions = [a for tag, a in parser.elements if a.get("role") == "region"]
        self.assertEqual(len(regions), 2)
        self.assertEqual(len({a["aria-labelledby"] for a in regions}), 2)
        self.assertTrue(all(a["aria-labelledby"] in headings and a.get("tabindex") == "0"
                            for a in regions))

    def test_help_and_version(self):
        self.assertIn("0.1.0",self.call("--version").stdout)
        self.assertIn("segments",self.call("--help").stdout)
        self.assertEqual(self.call("nothere").returncode,2)
