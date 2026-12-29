"""Spanharbor: offline reconciliation for explicitly scoped block archives."""
from .contract import InputError, read_manifest
from .engine import analyze, open_archive
from .handover import handover
__version__ = "0.1.0"
__all__ = ["InputError", "read_manifest", "analyze", "open_archive", "handover"]
