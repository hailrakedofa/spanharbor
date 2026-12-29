import csv
import gzip
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from spanharbor import InputError, analyze,open_archive,read_manifest
from spanharbor.contract import MAX_HEIGHT, integer_height,identifier,strict_json
from test_alignment import hx,spec


class Contract(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.d=Path(self.tmp.name)
        self.p=spec(self.d,[(5,6,5)],[(5,6,5)],(5,5))
        self.base=self.p.read_bytes()

    def test_canonical_height_types(self):
        for v in [0,"0","9",MAX_HEIGHT,str(MAX_HEIGHT)]:
            self.assertEqual(integer_height(v),int(v))
        for v in [False,True,None,1.0,[],{},-1,"-1","01","0x1","1e0","1.0"," 1","1 ","+1","１",MAX_HEIGHT+1,"9"*20]:
            with self.subTest(v=v),self.assertRaises(InputError):integer_height(v)

    def test_identifier_contract(self):
        for v in ["aB"*32,"0x"+"Ab"*32,"0X"+"ab"*32]:
            self.assertEqual(identifier(v),bytes.fromhex("ab"*32))
        for v in [None,3,[],{},True,"0x","0"*63,"0"*65,"G"*64," "+"0"*64]:
            with self.subTest(v=v),self.assertRaises(InputError):identifier(v)

    def test_json_rejections(self):
        for v in ['{"a":1,"a":2}','{"a":{"b":2,"b":3}}','[]x','NaN','Infinity','-Infinity','{"unclosed":']:
            with self.subTest(v=v),self.assertRaises(InputError):strict_json(v)

    def test_bad_manifest_changes(self):
        changes=[
            ((), "version",True),((), "version",2),((), "network","<bad>"),((), "unexpected",1),
            ((),"sources",[]),((),"span",[1,0]),((),"span",[1]),((),"span",[1,1.0]),
            (("sources",0),"name",""),(("sources",0),"name","B"),(("sources",0),"network","other"),
            (("sources",0),"profile","unknown"),(("sources",0),"profile",{}),
            (("sources",0),"files",[]),(("sources",0),"files",["0.jsonl","0.jsonl"]),
            (("sources",0),"files",["absent.jsonl"]),(("sources",0),"files",["../x.jsonl"]),
            (("sources",0),"files",["http://localhost/input.jsonl"]),(("sources",0),"files",[str(self.d/"0.jsonl")]),
            (("sources",0),"files",["0.jsonl"]*257), (("sources",0),"fields",{}),
        ]
        for keys,key,val in changes:
            cfg=json.loads(self.base);parent=cfg
            for k in keys:parent=parent[k]
            parent[key]=val;self.p.write_text(json.dumps(cfg))
            with self.subTest(k=key,val=repr(val)[:60]),self.assertRaises(InputError):read_manifest(self.p)

    def test_duplicate_custom_mapping(self):
        cfg=json.loads(self.base);s=cfg["sources"][0];s.pop("profile")
        s["fields"]=dict(height="n",block="id",parent="id")
        self.p.write_text(json.dumps(cfg))
        with self.assertRaises(InputError):read_manifest(self.p)

    def test_reordered_headers_and_mixed_encodings(self):
        raw=("parent_hash,extra,number,hash\r\n"+hx(5).upper()+',"hi, ""world""",5,'+hx(6)[2:]+"\r\n").encode("utf-8-sig")
        (self.d/"data.csv.gz").write_bytes(gzip.compress(raw))
        c=json.loads(self.base);s=c["sources"][0];s.update(files=["data.csv.gz"],profile="dune-hex")
        self.p.write_text(json.dumps(c))
        r=analyze(self.p)
        self.assertEqual(r["verdict"],"agree")
        self.assertEqual(r["sources"][0]["files"][0]["sha256_decoded"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(r["sources"][0]["files"][0]["decoded_bytes"],len(raw))

    def test_custom_fields(self):
        c=json.loads(self.base);s=c["sources"][0];s.pop("profile")
        s["fields"]={"height":"x","block":"y","parent":"z"}
        (self.d/"0.jsonl").write_text(json.dumps({"x":"5","y":hx(6),"z":hx(5),"ignored":23})+"\n")
        self.p.write_text(json.dumps(c))
        self.assertEqual(analyze(self.p)["verdict"],"agree")

    def test_invalid_data_is_not_a_partial_report(self):
        bad=[b"\n",b"{}",b"[]" ,b"null",b"NaN",b"\xff",b'{"height":5,"height":5}',b"x"*(1024*1024+1)]
        sp=self.d/"sp";sp.mkdir()
        for raw in bad:
            (self.d/"0.jsonl").write_bytes(raw)
            with self.subTest(length=len(raw)),self.assertRaises(InputError):analyze(self.p,spool_dir=sp)
            self.assertEqual(list(sp.iterdir()),[])

    def test_invalid_outside_range_is_not_silently_ignored(self):
        (self.d/"0.jsonl").write_text(json.dumps({"height":0,"block_id":"bad","parent_id":hx(0)}))
        with self.assertRaises(InputError):analyze(self.p)

    def test_bad_csv_cases(self):
        c=json.loads(self.base);c["sources"][0]["files"]=["a.csv"];self.p.write_text(json.dumps(c))
        for raw in ["","height,block_id","height,block_id,parent_id,height","height,block_id,parent_id\n1,2",
                    'height,block_id,parent_id\n"multiline\nmore",1,1']:
            (self.d/"a.csv").write_text(raw)
            with self.subTest(raw=raw),self.assertRaises(InputError):analyze(self.p)

    def test_invalid_gzip(self):
        c=json.loads(self.base);c["sources"][1]["files"]=["a.jsonl.gz"];self.p.write_text(json.dumps(c))
        for raw in [b"not-gzip",gzip.compress((self.d/"1.jsonl").read_bytes())[:-3]]:
            (self.d/"a.jsonl.gz").write_bytes(raw)
            with self.assertRaises(InputError):analyze(self.p)

    def test_limits(self):
        with open_archive(self.p) as a:
            for x in [True,-1,1001,1.0]:
                with self.subTest(x=x),self.assertRaises(InputError):a.scan(sample_limit=x)
            for x in [4,6]:
                with self.subTest(x=x),self.assertRaises(InputError):a.explain(x)
            with self.assertRaises(InputError):a.explain(5,0)
            self.assertEqual(len(a.scan(sample_limit=0)["segments_sample"]),0)
