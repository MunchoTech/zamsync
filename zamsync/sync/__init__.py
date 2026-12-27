"""The four sync designs compared. Each one exposes session(sim, dev, t)."""

from .batch import BatchSync
from .delta import DeltaSync
from .digest import DigestSync
from .fullstate import FullStateSync

METHODS = {m.name: m for m in (BatchSync(), FullStateSync(), DeltaSync(), DigestSync())}

__all__ = ["METHODS", "BatchSync", "FullStateSync", "DeltaSync", "DigestSync"]
