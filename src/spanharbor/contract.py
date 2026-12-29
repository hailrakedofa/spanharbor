"""Strict versioned manifest. No probing URLs, guessing fields or parsing floats."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

MAX_HEIGHT = 2**63 - 1
MAX_LINE = 1024 * 1024
MAX_MANIFEST = 256 * 1024
PROFILES = {
    "canonical": ("height", "block_id", "parent_id"),
    "dune-hex": ("number", "hash", "parent_hash"),
    "warehouse-hex": ("block_number", "block_hash", "parent_hash"),
}
LABEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._ -]{0,63}\Z")
HEX_ID = re.compile(r"(?:0[xX])?([0-9a-fA-F]{64})\Z")
DECIMAL = re.compile(r"0|[1-9][0-9]{0,18}\Z")


class InputError(ValueError):
    """The input contract was not met; no data verdict may be trusted."""


def fail(message):
    raise InputError(message)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            fail("duplicate JSON key")
        result[key] = value
    return result


def strict_json(value):
    try:
        return json.loads(value, object_pairs_hook=_unique,
                          parse_constant=lambda _: fail("non-finite JSON number"))
    except (json.JSONDecodeError, UnicodeError, RecursionError, ValueError) as exc:
        raise InputError("malformed or ambiguous JSON") from exc


def exact_keys(obj, names, label):
    if not isinstance(obj, dict) or set(obj) != set(names):
        fail(f"{label}: expected fields {', '.join(names)}")


def integer_height(value):
    if type(value) is int:
        n = value
    elif isinstance(value, str) and DECIMAL.fullmatch(value):
        n = int(value)
    else:
        fail("height must be a plain nonnegative decimal integer")
    if not 0 <= n <= MAX_HEIGHT:
        fail("height exceeds signed 64-bit range")
    return n


def identifier(value):
    m = HEX_ID.fullmatch(value) if isinstance(value, str) else None
    if not m:
        fail("block and parent identifiers must be exactly 32 hex bytes")
    return bytes.fromhex(m[1])


@dataclass(frozen=True)
class Source:
    name: str
    fields: tuple[str, str, str]
    paths: tuple[Path, ...]


@dataclass(frozen=True)
class Manifest:
    network: str
    start: int
    end: int
    sources: tuple[Source, Source]


def read_manifest(path):
    supplied = Path(path)
    if not supplied.is_file():
        fail("manifest must be a local regular file")
    here = supplied.resolve().parent
    with supplied.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        fail("manifest is larger than 256 KiB")
    try:
        cfg = strict_json(raw.decode("utf-8-sig"))
    except UnicodeError as exc:
        raise InputError("manifest is not UTF-8") from exc
    exact_keys(cfg, ("version", "network", "span", "sources"), "manifest")
    if type(cfg["version"]) is not int or cfg["version"] != 1:
        fail("unsupported manifest version")
    if not isinstance(cfg["network"], str) or not LABEL.fullmatch(cfg["network"]):
        fail("invalid network label")
    if not isinstance(cfg["span"], list) or len(cfg["span"]) != 2:
        fail("span must be [inclusive_start, inclusive_end]")
    lo, hi = map(integer_height, cfg["span"])
    if hi < lo:
        fail("empty or reversed span")
    if not isinstance(cfg["sources"], list) or len(cfg["sources"]) != 2:
        fail("exactly two ordered sources required")
    sources = []
    for s in cfg["sources"]:
        if not isinstance(s, dict):
            fail("source must be an object")
        selector = "profile" if "profile" in s else "fields"
        exact_keys(s, ("name", "network", "files", selector), "source")
        if s["network"] != cfg["network"]:
            fail("declared networks differ")
        if not isinstance(s["name"], str) or not LABEL.fullmatch(s["name"]):
            fail("invalid source name")
        if selector == "profile":
            if not isinstance(s["profile"], str) or s["profile"] not in PROFILES:
                fail("unknown column profile")
            fields = PROFILES[s["profile"]]
        else:
            exact_keys(s["fields"], ("height", "block", "parent"), "fields")
            fields = tuple(s["fields"][k] for k in ("height", "block", "parent"))
            if not all(isinstance(k, str) and 0 < len(k) <= 128 for k in fields) or len(set(fields)) != 3:
                fail("expected three distinct column names")
        files = s["files"]
        if not isinstance(files, list) or not 1 <= len(files) <= 256:
            fail("expected 1 to 256 local files per source")
        paths = []
        for file in files:
            if not isinstance(file, str) or not file or "\x00" in file:
                fail("invalid input filename")
            rel = Path(file)
            if rel.is_absolute() or ".." in rel.parts or "\\" in file or ":" in file:
                fail("use relative paths below the manifest directory")
            actual = (here / rel).resolve()
            if not actual.is_relative_to(here) or not actual.is_file():
                fail("missing, non-regular or out-of-tree input file")
            if not any(actual.name.endswith(ext) for ext in (".csv", ".jsonl", ".csv.gz", ".jsonl.gz")):
                fail("unsupported file extension; use csv/jsonl, optionally .gz")
            if actual in paths:
                fail("same input path listed twice in one source")
            paths.append(actual)
        sources.append(Source(s["name"], fields, tuple(paths)))
    if sources[0].name == sources[1].name:
        fail("source names must differ")
    return Manifest(cfg["network"], lo, hi, tuple(sources))
