"""CLI: reports go to stdout; input/setup errors go to stderr, never mixed."""
import argparse
from dataclasses import asdict
import json
import sqlite3
import sys

from . import __version__
from .contract import InputError
from .engine import open_archive
from .handover import handover
from .demo import create_demo
from .render import html_report, text_report


def emit(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True)


def main(argv=None):
    p=argparse.ArgumentParser(prog="spanharbor",description="Compare two offline block header archives.")
    p.add_argument("--version",action="version",version=f"%(prog)s {__version__}")
    sub=p.add_subparsers(dest="command",required=True)
    d=sub.add_parser("demo",help="create a synthetic migration example in a NEW directory")
    d.add_argument("directory")
    def action(name,help_):
        q=sub.add_parser(name,help=help_)
        q.add_argument("manifest")
        q.add_argument("--spool-dir",metavar="DIR",help="existing directory for a temporary SQLite index")
        return q
    a=action("audit","render coverage, agreement and continuity evidence")
    a.add_argument("--format",choices=("text","json","html"),default="text")
    a.add_argument("--sample-limit",type=int,default=24,metavar="N")
    a.add_argument("--check",action="store_true",help="CI gate: 0 agree, 1 different, 3 incomplete; errors 2")
    s=action("segments","stream every contiguous state/link run as JSON Lines")
    s.add_argument("--findings-only",action="store_true")
    e=action("explain","show bounded source witnesses for one height")
    e.add_argument("height")
    e.add_argument("--limit",type=int,default=10)
    h=action("handover","find the continuous agreed prefix anchored to an expected parent ID")
    h.add_argument("--anchor",required=True,metavar="HEX",help="expected parent ID of the first height")
    h.add_argument("--check",action="store_true",help="gate on complete anchored coverage")
    args=p.parse_args(argv)
    try:
        if args.command=="demo":
            print(create_demo(args.directory))
            return 0
        with open_archive(args.manifest,spool_dir=args.spool_dir) as archive:
            if args.command=="audit":
                r=archive.scan(sample_limit=args.sample_limit)
                print({"text":text_report,"json":emit,"html":html_report}[args.format](r))
                return {"agree":0,"different":1,"incomplete":3}[r["verdict"]] if args.check else 0
            if args.command=="handover":
                r=handover(archive,args.anchor)
                print(emit(r))
                return {"agree":0,"different":1,"incomplete":3}[r["verdict"]] if args.check else 0
            if args.command=="explain":
                print(emit(archive.explain(args.height,args.limit)))
            else:
                def show(seg):
                    if not args.findings_only or seg.state!="agree" or seg.broken_links:
                        print(emit(asdict(seg)))
                archive.scan(sample_limit=0,on_segment=show)
            return 0
    except BrokenPipeError:
        return 0
    except (InputError,OSError,sqlite3.Error,RuntimeError) as exc:
        print(f"spanharbor: {exc}",file=sys.stderr)
        return 2
