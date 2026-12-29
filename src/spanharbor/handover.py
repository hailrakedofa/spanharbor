"""An explicitly anchored, monotonic resume frontier for local export migrations."""
from .contract import identifier
from .engine import classify


def handover(archive, expected_parent):
    """Return the longest agreed prefix linking to a caller-supplied predecessor.

    This is a statement about supplied data, not the identity of a canonical
    branch. Never jump over a hole. Stop at the first unprovable height even
    when later archive rows appear to agree perfectly.
    """
    anchor=identifier(expected_parent)
    previous=anchor
    lo,hi=archive.spec.start,archive.spec.end
    next_h=lo
    stop=None

    def halt(height,reason,outcome):
        return {"height":height,"reason":reason,"outcome":outcome}

    for h,pair in archive._cells():
        if h != next_h:
            stop=halt(next_h,"missing_both","incomplete");break
        state=classify(*pair)
        if state!="agree":
            definite=state in ("different_parent","different_block")
            stop=halt(h,state,"different" if definite else "incomplete");break
        if pair[0].parent!=previous:
            stop=halt(h,"anchor_mismatch" if h==lo else "broken_link","different");break
        previous=pair[0].block
        next_h+=1
    if stop is None and next_h<=hi:
        stop=halt(next_h,"missing_both","incomplete")
    frontier=None if next_h==lo else {"start":lo,"end":next_h-1,"last_block":"0x"+previous.hex()}
    return {"schema":"spanharbor.handover/1","network":archive.spec.network,"span":[lo,hi],
            "source_names":[s.name for s in archive.spec.sources],
            "expected_parent":"0x"+anchor.hex(),"accepted_heights":next_h-lo,
            "prefix":frontier,"first_stop":stop,"verdict":stop["outcome"] if stop else "agree"}
