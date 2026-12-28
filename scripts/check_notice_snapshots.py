#!/usr/bin/env python3
"""Check every checked-in original upstream notice and submodule proof by SHA-256."""
import hashlib
import json
from pathlib import Path

from collect_notices import checked_file, read_registry_snapshot_lock

root = Path(__file__).resolve().parent
entries = json.loads((root/'notice-overrides.json').read_text())['entries']
verified = set()
for row in entries:
    for path_key, hash_key in [('local_path','sha256'),('submodule_evidence','submodule_evidence_sha256')]:
        if path_key not in row:
            continue
        p = checked_file(root, row[path_key])
        if hashlib.sha256(p.read_bytes()).hexdigest() != row[hash_key]:
            raise SystemExit(f'Pinned upstream file checksum mismatch: {row[path_key]} (check Git line endings; do not normalize the pinned bytes)')
        verified.add(row[path_key])
print(f'Verified {len(verified)} pinned byte-identical upstream notice/evidence snapshots')

registry=read_registry_snapshot_lock(root)
print(f'Verified {sum(len(row["files"]) for row in registry.values())} original registry license files across {len(registry)} reviewed registry packages')
