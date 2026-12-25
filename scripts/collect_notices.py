#!/usr/bin/env python3
"""Collect actual packaged crate notice files and SDK artifact LICENSE files for a diagnostic build.

Not a binary-level SBOM or a license/patent/legal clearance; fails if SDK native notices are absent.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("destination", type=Path)
parser.add_argument("--platform", required=True)
parser.add_argument("--target-dir", type=Path, default=Path("target"))
args = parser.parse_args()
metadata = json.loads(subprocess.check_output(["cargo", "metadata", "--locked", "--all-features", "--format-version", "1", "--filter-platform", args.platform]))
root = args.destination
root.mkdir(parents=True, exist_ok=True)
rows = []
for package in metadata["packages"]:
    if not package.get("source"):
        continue
    directory = Path(package["manifest_path"]).parent
    crate = root / "rust" / f'{package["name"]}-{package["version"]}'
    candidates = [p for p in directory.iterdir() if p.is_file() and p.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "COPYRIGHT"))]
    if package.get("license_file"):
        extra = directory / package["license_file"]
        if extra.is_file() and extra not in candidates:
            candidates.append(extra)
    if candidates:
        crate.mkdir(parents=True, exist_ok=True)
        for path in candidates:
            shutil.copyfile(path, crate / path.name)
    rows.append({"name": package["name"], "version": package["version"], "license_expression": package.get("license"), "notice_files": sorted(p.name for p in candidates)})
native = [path for path in args.target_dir.rglob("LICENSE.md") if "livekit_webrtc" in path.parts]
if not native:
    raise SystemExit("No native LiveKit WebRTC artifact license found; do not package the binaries")
native_dir = root / "native-webrtc"
native_dir.mkdir(exist_ok=True)
for i,path in enumerate(native):
    shutil.copyfile(path,native_dir / f"LICENSE-{i+1}.md")
(root / "crate-notice-index.json").write_text(json.dumps({"scope":"Cargo metadata for compiled target and all features; native SDK notices separately included; full binary audit still required", "packages":rows},indent=2)+"\n", encoding="utf-8")
