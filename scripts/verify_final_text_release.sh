#!/usr/bin/env bash
# Shared exact pre-attestation release gate, also executed in isolated adoption CI.
set -euo pipefail
cd "${1:?stage directory required}"
# Refuse even a stray file/directory instead of using a permissive publish glob.
python -c 'from pathlib import Path; import re; entries=list(Path(".").iterdir()); expected={"relayhush-0.1.0-alpha.3-source.zip","relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip","SHA256-TEXT.txt","BUILD-PE-EVIDENCE.json"}; exit(0 if {p.name for p in entries}==expected and all(p.is_file() and not p.is_symlink() for p in entries) and re.fullmatch(r"[a-f0-9]{64}  relayhush-0\.1\.0-alpha\.3-windows-x64-text-preview\.zip\n",Path("SHA256-TEXT.txt").read_text(encoding="ascii")) else "unexpected publish staging/checksum manifest")'
sha256sum -c SHA256-TEXT.txt
rm SHA256-TEXT.txt
python ../scripts/release_archive_guard.py source relayhush-0.1.0-alpha.3-source.zip --prefix relayhush-0.1.0-alpha.3
python ../scripts/release_archive_guard.py text relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip --evidence BUILD-PE-EVIDENCE.json --portable-provenance
unzip -t relayhush-0.1.0-alpha.3-source.zip
unzip -t relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip >/dev/null
unzip -Z1 relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip | grep -Fx 'relayhush-desktop.exe'
unzip -Z1 relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip | grep -Fx 'relayhush-server.exe'
sha256sum BUILD-PE-EVIDENCE.json
rm BUILD-PE-EVIDENCE.json # Internal CI evidence, not a public release asset.
sha256sum relayhush-0.1.0-alpha.3-source.zip relayhush-0.1.0-alpha.3-windows-x64-text-preview.zip > SHA256SUMS.txt
