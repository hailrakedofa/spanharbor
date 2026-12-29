"""Read projected header records without interpreting contracts, fees or signatures."""
from __future__ import annotations

import csv
import gzip
import hashlib
import zlib
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from .contract import MAX_LINE, InputError, identifier, integer_height, strict_json


@dataclass
class FileAudit:
    shard: int
    rows: int = 0
    selected: int = 0
    decoded_bytes: int = 0
    sha256_decoded: str = ""


def _csv(line):
    try:
        return next(csv.reader([line], strict=True))
    except (csv.Error, StopIteration) as exc:
        raise InputError("malformed CSV or unsupported multi-line field") from exc


def read_shard(path: Path, fields, audit):
    compressed = path.suffix == ".gz"
    fmt = path.with_suffix("").suffix if compressed else path.suffix
    digest = hashlib.sha256()
    first = True
    header = None
    i = 0
    try:
        with ExitStack() as stack:
            f = stack.enter_context(path.open("rb"))
            if compressed:
                # GzipFile treats a missing first member as EOF. A real empty
                # member has a header and trailer; peek without consuming either.
                if not f.peek(1):
                    raise InputError("gzip shard has no member")
                f = stack.enter_context(gzip.GzipFile(fileobj=f, mode="rb"))
            while raw := f.readline(MAX_LINE + 1):
                i += 1
                if len(raw) > MAX_LINE:
                    raise InputError("physical line exceeds 1 MiB")
                digest.update(raw)
                audit.decoded_bytes += len(raw)
                line = raw.decode("utf-8-sig" if first else "utf-8").rstrip("\n").removesuffix("\r")
                first = False
                if fmt == ".csv":
                    cells = _csv(line)
                    if header is None:
                        if len(set(cells)) != len(cells) or not set(fields) <= set(cells):
                            raise InputError("CSV header: repeated or missing mapped column")
                        header = (len(cells), tuple(cells.index(k) for k in fields))
                        continue
                    if len(cells) != header[0]:
                        raise InputError("CSV row has wrong column count")
                    vals = [cells[j] for j in header[1]]
                else:
                    obj = strict_json(line)
                    if not isinstance(obj, dict) or not set(fields) <= set(obj):
                        raise InputError("record missing projected column")
                    vals = [obj[k] for k in fields]
                h, b, p = integer_height(vals[0]), identifier(vals[1]), identifier(vals[2])
                audit.rows += 1
                yield h, b, p, i
            if fmt == ".csv" and header is None:
                raise InputError("CSV shard requires a header")
            audit.sha256_decoded = digest.hexdigest()
    except (InputError, OSError, EOFError, zlib.error, UnicodeError) as exc:
        reason = str(exc) if isinstance(exc, InputError) else type(exc).__name__
        raise InputError(f"shard {audit.shard}, physical line {max(1,i)}: {reason}") from exc
