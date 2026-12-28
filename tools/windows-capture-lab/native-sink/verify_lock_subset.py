"""Ensure the standalone lab uses only exact external packages from the project lock."""
import sys
import tomllib
from pathlib import Path


def entries(path):
    with Path(path).open("rb") as stream:
        return {(p["name"], p["version"], p.get("source"), p.get("checksum"))
                for p in tomllib.load(stream)["package"] if "source" in p}


root, lab = map(entries, sys.argv[1:])
assert lab and lab <= root, "lab external lock is not an exact subset of production lock"
for name, version in (("livekit", "0.15.0"), ("libwebrtc", "0.5.2"), ("webrtc-sys", "0.4.2")):
    assert any(p[:2] == (name, version) for p in lab), f"missing pinned {name}"
print("WGC_NATIVE_SINK_EXTERNAL_LOCK_SUBSET_VERIFIED")
