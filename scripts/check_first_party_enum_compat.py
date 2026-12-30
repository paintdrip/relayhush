#!/usr/bin/env python3
"""Compile the two unmodified upstream LiveKit data crates against Relayhush's in-tree derive. No SDK or network."""
from pathlib import Path
import json, os, subprocess, tempfile, tomllib
ROOT=Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory(prefix='relayhush-enum-compat-') as tmp:
        scratch=Path(tmp);(scratch/'src').mkdir();(scratch/'src/lib.rs').write_text('// Compile the pinned crates and their real enum conversions.\n')
        patch=json.dumps(str(ROOT/'crates/relayhush-enum-compat'))
        (scratch/'Cargo.toml').write_text('[package]\nname="relayhush-enum-consumer-check"\nversion="0.0.0"\nedition="2024"\npublish=false\n[workspace]\n[dependencies]\nlivekit-data-stream="=0.3.4"\nlivekit-datatrack="=0.5.0"\n[patch.crates-io]\nfrom_variants={path='+patch+'}\n')
        (scratch/'Cargo.lock').write_bytes((ROOT/'Cargo.lock').read_bytes())
        command=['cargo'] + ([os.environ['RELAYHUSH_RUSTUP_TOOLCHAIN']] if os.environ.get('RELAYHUSH_RUSTUP_TOOLCHAIN') else [])
        subprocess.run(command+['check','--offline','--quiet'],cwd=scratch,check=True)
        resolved=tomllib.loads((scratch/'Cargo.lock').read_text())['package']
        official={(p['name'],p['version'],p.get('checksum')) for p in tomllib.loads((ROOT/'Cargo.lock').read_text())['package'] if 'source' in p}
        local=[p for p in resolved if p['name']=='from_variants']; assert len(local)==1 and 'source' not in local[0]
        assert not any(p['name']=='from_variants_impl' for p in resolved)
        assert all((p['name'],p['version'],p.get('checksum')) in official for p in resolved if 'source' in p)
        print('FIRST_PARTY_ENUM_COMPAT_PASS actual pinned livekit-data-stream + livekit-datatrack; original external macros absent; remaining registry checksums match the workspace')
if __name__=='__main__':main()
