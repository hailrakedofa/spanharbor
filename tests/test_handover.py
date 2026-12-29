import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from spanharbor import InputError,open_archive
from spanharbor.handover import handover
from spanharbor.demo import create_demo
from test_alignment import spec,hx


class Handover(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Path(self.tmp.name)

    def test_cutover_never_leaps_over_a_missing_height(self):
        p=create_demo(self.d/"demo")
        with open_archive(p) as a:
            r=handover(a,hx(100))
            self.assertEqual(r["prefix"],dict(start=100,end=102,last_block=hx(103)))
            self.assertEqual(r["first_stop"],dict(height=103,reason="left_only",outcome="incomplete"))
            bad=handover(a,hx(500))
            self.assertIsNone(bad["prefix"])
            self.assertEqual(bad["first_stop"]["reason"],"anchor_mismatch")

    def test_bad_anchor_input(self):
        p=spec(self.d,[],[],(1,3))
        with open_archive(p) as a,self.assertRaises(InputError):handover(a,"wrong")

    def test_shuffled_prefix_oracle(self):
        rnd=random.Random(2409)
        for case in range(150):
            lo,hi=4,14
            rows=[[(h,h+1,h) for h in range(lo,hi+1)] for _ in range(2)]
            position=rnd.randint(lo,hi)
            reason=rnd.choice(["missing_both","left_only","right_only","ambiguous","different_block",
                               "different_parent","broken_link","anchor_mismatch","clean","duplicates"])
            anchor=lo
            if reason=="anchor_mismatch":anchor=777;position=lo
            if reason=="broken_link" and position==lo:position+=1
            for side,records in enumerate(rows):
                i=position-lo
                if reason=="missing_both" or (reason=="left_only" and side==1) or (reason=="right_only" and side==0):
                    records.pop(i)
                elif reason=="ambiguous" and side==1:
                    records.append((position,77,position))
                elif reason=="different_block" and side==0:records[i]=(position,123,position)
                elif reason=="different_parent" and side==1:records[i]=(position,position+1,999)
                elif reason=="broken_link":records[i]=(position,position+1,999)
                elif reason=="duplicates":records.append(records[i])
                rnd.shuffle(records)
            p=spec(self.d,*rows,(lo,hi))
            with self.subTest(case=case),open_archive(p) as a:
                r=handover(a,hx(anchor))
                if reason in ("clean","duplicates"):
                    self.assertIsNone(r["first_stop"]);self.assertEqual(r["prefix"]["end"],hi)
                else:
                    self.assertEqual(r["first_stop"]["reason"],reason)
                    self.assertEqual(r["accepted_heights"],position-lo)
                    self.assertEqual(r["prefix"],None if lo==position else
                                     {"start":lo,"end":position-1,"last_block":hx(position)})

    def test_cli_frontier_exit_codes(self):
        cases=[([(3,4,3)],[(3,4,3)],hx(3),0),([],[],hx(3),3),
               ([(3,4,3)],[(3,4,3)],hx(9),1),([],[],"bad",2)]
        for left,right,anchor,expected in cases:
            p=spec(self.d,left,right,(3,3))
            r=subprocess.run([sys.executable,"-m","spanharbor","handover",str(p),"--anchor",anchor,"--check"],
                             text=True,capture_output=True)
            self.assertEqual(r.returncode,expected,r.stderr)
            if expected==2:self.assertEqual(r.stdout,"")
            else:self.assertEqual(json.loads(r.stdout)["schema"],"spanharbor.handover/1")
