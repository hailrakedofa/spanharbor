"""Disk-backed bounded-memory alignment, segment extraction and local evidence."""
from __future__ import annotations

import itertools
import sqlite3
import tempfile
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from .contract import InputError, Manifest, integer_height, read_manifest
from .reader import FileAudit, read_shard

STATES = ("agree", "different_block", "different_parent", "left_only", "right_only",
          "missing_both", "ambiguous")
SCHEMA = """
CREATE TABLE variant (
 h INTEGER NOT NULL, side INTEGER NOT NULL, b BLOB NOT NULL, p BLOB NOT NULL,
 n INTEGER NOT NULL, shard INTEGER NOT NULL, line INTEGER NOT NULL,
 PRIMARY KEY(h,side,b,p)
) WITHOUT ROWID;
"""
INSERT = """INSERT INTO variant VALUES(?,?,?,?,1,?,?)
ON CONFLICT(h,side,b,p) DO UPDATE SET n=n+1"""


@dataclass
class Cell:
    variants: int = 0
    rows: int = 0
    block: bytes | None = None
    parent: bytes | None = None

    def add(self, b, p, n):
        self.variants += 1
        self.rows += n
        if self.variants == 1:
            self.block, self.parent = b, p
        else:
            self.block = self.parent = None


def classify(a, b):
    if max(a.variants, b.variants) > 1:
        return "ambiguous"
    if not a.variants:
        return "right_only" if b.variants else "missing_both"
    if not b.variants:
        return "left_only"
    if a.block != b.block:
        return "different_block"
    return "agree" if a.parent == b.parent else "different_parent"


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    state: str
    # Sides with a broken link at each height in this segment. Only checked
    # where both the current and preceding selected height have one variant.
    broken_links: tuple[str, ...]


class Archive:
    """Read-only analysis over the disposable spool managed by open_archive."""

    def __init__(self, db, spec, files):
        self._db, self.spec, self._files = db, spec, files

    def _cells(self):
        cur = self._db.execute("SELECT h,side,b,p,n FROM variant ORDER BY h,side,b,p")
        for h, variants in itertools.groupby(cur, key=lambda row: row[0]):
            pair = (Cell(), Cell())
            for _, side, b, p, n in variants:
                pair[side].add(b, p, n)
            yield h, pair

    def explain(self, height, limit=10):
        """Return bounded row witnesses, with 1-based shard/physical-line positions."""
        h = integer_height(height)
        if not self.spec.start <= h <= self.spec.end:
            raise InputError("height outside declared span")
        _bounded(limit, "limit", 1, 1000)
        sides = []
        for side, source in enumerate(self.spec.sources):
            count, rows = self._db.execute(
                "SELECT count(*),coalesce(sum(n),0) FROM variant WHERE h=? AND side=?", (h,side)
            ).fetchone()
            records = self._db.execute(
                """SELECT b,p,n,shard,line FROM variant WHERE h=? AND side=?
                ORDER BY b,p LIMIT ?""", (h,side,limit))
            views = [{"block":"0x"+b.hex(),"parent":"0x"+p.hex(),"occurrences":n,
                      "first_shard":shard,"first_line":line} for b,p,n,shard,line in records]
            sides.append({"name":source.name,"rows":rows,"variants":count,
                          "omitted_variants":count-len(views),"evidence":views})
        return {"schema":"spanharbor.explain/1","network":self.spec.network,
                "height":h,"sources":sides}

    def scan(self, *, sample_limit=24, on_segment=None):
        """Summarize a full interval; optionally stream *every* segment to callback.

        Space is bounded by sample_limit independently of span width or distinct
        observations (aside from the on-disk index and bounded SQLite page cache).
        Missing interior/edge runs use range arithmetic, never range expansion.
        """
        _bounded(sample_limit,"sample_limit",0,1000)
        lo,hi = self.spec.start,self.spec.end
        width = hi-lo+1
        totals = dict.fromkeys(STATES,0)
        stats = [dict(occupied=0,distinct_variants=0,duplicates=0,ambiguous_heights=0,
                      checked_edges=0,broken_edges=0) for _ in (0,1)]
        samples = []
        first_findings = []
        segment_count = finding_count = 0
        previous = None
        prev_h = None
        pending = None

        def finish(seg):
            nonlocal segment_count,finding_count
            if seg is None:
                return
            segment_count += 1
            if len(samples) < sample_limit:
                samples.append(asdict(seg))
            if seg.state != "agree" or seg.broken_links:
                finding_count += 1
                if len(first_findings) < sample_limit:
                    first_findings.append(asdict(seg))
            if on_segment is not None:
                on_segment(seg)

        def feed(start,end,state,broken=()):
            nonlocal pending
            totals[state] += end-start+1
            if (pending and pending.end+1 == start and pending.state == state
                    and pending.broken_links == broken):
                pending = Segment(pending.start,end,state,broken)
            else:
                finish(pending)
                pending = Segment(start,end,state,broken)

        cursor = lo
        for h,pair in self._cells():
            if h > cursor:
                feed(cursor,h-1,"missing_both")
            broken = []
            for side, cell in enumerate(pair):
                t = stats[side]
                t["occupied"] += int(cell.variants>0)
                t["distinct_variants"] += cell.variants
                t["duplicates"] += cell.rows-cell.variants
                t["ambiguous_heights"] += int(cell.variants>1)
                if prev_h is not None and prev_h+1 == h and cell.variants==previous[side].variants==1:
                    t["checked_edges"] += 1
                    if cell.parent != previous[side].block:
                        t["broken_edges"] += 1
                        broken.append(("left","right")[side])
            feed(h,h,classify(*pair),tuple(broken))
            cursor,prev_h,previous = h+1,h,pair
        if cursor<=hi:
            feed(cursor,hi,"missing_both")
        finish(pending)
        sides = []
        for side, t in enumerate(stats):
            t["missing"] = width-t["occupied"]
            t["unchecked_edges"] = width-1-t["checked_edges"]
            sides.append({"name":self.spec.sources[side].name,**t,
                          "files":[asdict(f) for f in self._files[side]]})
        incomplete = sum(totals[k] for k in ("left_only","right_only","missing_both","ambiguous"))
        differences = totals["different_block"] + totals["different_parent"]
        breaks = sum(t["broken_edges"] for t in stats)
        verdict = "incomplete" if incomplete else ("different" if differences or breaks else "agree")
        return {"schema":"spanharbor.audit/1","network":self.spec.network,"span":[lo,hi],
                "heights":width,"verdict":verdict,"incomplete_heights":incomplete,
                "different_heights":differences,"broken_edges":breaks,"coverage":totals,
                "sources":sides,"segment_count":segment_count,"finding_segment_count":finding_count,
                "segments_sample":samples,"findings_sample":first_findings}


def _bounded(value,name,lo,hi):
    if type(value) is not int or not lo <= value <= hi:
        raise InputError(f"{name} must be an integer in [{lo}, {hi}]")


@contextmanager
def open_archive(manifest, *, spool_dir=None):
    """Create a disposable ordered SQLite index. No user-supplied DB is opened."""
    spec = read_manifest(manifest) if not isinstance(manifest,Manifest) else manifest
    with tempfile.TemporaryDirectory(prefix="spanharbor-",dir=spool_dir) as tmp:
        db = sqlite3.connect(Path(tmp)/"variants.sqlite")
        try:
            db.execute("PRAGMA cache_size=-4096")
            db.execute("PRAGMA temp_store=FILE")
            # Temporary, single writer and never reused. A crash cannot leave a
            # persistent trusted index; SQL errors prevent report creation.
            db.execute("PRAGMA journal_mode=OFF")
            db.execute("PRAGMA synchronous=OFF")
            db.executescript(SCHEMA)
            files = [[],[]]
            for side,source in enumerate(spec.sources):
                for index,path in enumerate(source.paths,1):
                    audit = FileAudit(index)
                    def batch():
                        for h,b,p,line in read_shard(path,source.fields,audit):
                            if spec.start<=h<=spec.end:
                                audit.selected += 1
                                yield h,side,b,p,index,line
                    try:
                        db.executemany(INSERT,batch())
                    except InputError as exc:
                        raise InputError(f"{source.name}: {exc}") from exc
                    files[side].append(audit)
            db.commit()
            db.execute("PRAGMA query_only=ON")
            yield Archive(db,spec,files)
        finally:
            db.close()


def analyze(manifest, *, sample_limit=24, spool_dir=None):
    """Stable public convenience entry point returning a JSON-compatible report."""
    with open_archive(manifest,spool_dir=spool_dir) as archive:
        return archive.scan(sample_limit=sample_limit)
