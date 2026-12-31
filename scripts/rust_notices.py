"""Original copyright files shipped by rustc 1.101.0 x86_64-pc-windows-msvc."""
import hashlib
from pathlib import Path

# static.rust-lang.org/dist/2026-12-24/rustc-1.101.0-x86_64-pc-windows-msvc.tar.xz
# SHA-256 53cc02e86e43f2c41a73a12f4e585ba17421cb3dab492c88cf92152d0a74ac6e
# rustc installs both originals directly in share/doc/rust, even with minimal.
ORIGINALS = {
    'COPYRIGHT-library.html': {
        'size': 2599602,
        'sha256': '6ff267b906703be75054cd9148037ad347f3afa78f189108e60bd9933a0e3766',
    },
    'COPYRIGHT.html': {
        'size': 15119285,
        'sha256': '52bbaa39ec86b32565e411ba7240111acc0a48c4fc38037bcc1776e500f8f7d3',
    },
}


def read_originals(sysroot):
    root = Path(sysroot).resolve()
    folder = root
    for part in ('share', 'doc', 'rust'):
        folder = folder / part
        if (not folder.is_dir() or folder.is_symlink() or
                getattr(folder, 'is_junction', lambda: False)() or folder.resolve() != folder):
            raise ValueError('PINNED_RUST_COPYRIGHT_DIRECTORY')
    for name, pin in ORIGINALS.items():
        path = folder / name
        if (not path.is_file() or path.is_symlink() or path.resolve() != path or
                path.stat().st_size != pin['size']):
            raise ValueError('PINNED_RUST_COPYRIGHT_PATH_OR_SIZE')
        with path.open('rb') as stream:
            raw = stream.read(pin['size'] + 1)
        if (len(raw) != pin['size'] or hashlib.sha256(raw).hexdigest() != pin['sha256']
                or b'\0' in raw):
            raise ValueError('PINNED_RUST_COPYRIGHT_BYTES')
        raw.decode('utf-8-sig')
        yield name, raw
