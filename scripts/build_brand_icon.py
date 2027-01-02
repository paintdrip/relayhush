"""Rebuild the original icon. Design-time only: Inkscape and Pillow (not runtime deps)."""
import argparse
import io
from pathlib import Path
import struct
import subprocess
from PIL import Image

SIZES = (16,20,24,30,32,36,40,48,60,64,72,80,96,128,256)
ASSETS = Path(__file__).resolve().parents[1] / 'crates' / 'desktop' / 'assets'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ASSETS/'relayhush.ico')
    opt = parser.parse_args()
    # Supersample the source once; a pixel-heavier stroke is optically clearer at 16–24.
    svg = (ASSETS/'relayhush.svg').read_bytes()
    def source(small):
        design = svg.replace(b'stroke-width="9"', b'stroke-width="11"') if small else svg
        png = subprocess.run(['inkscape','--pipe','--export-type=png','--export-width=768','--export-filename=-'],
                             input=design, stdout=subprocess.PIPE, check=True).stdout
        return Image.open(io.BytesIO(png)).convert('RGBA')
    small, large = source(True), source(False)
    pixels, entries = bytearray(), bytearray()
    for n in SIZES:
        im = (small if n<=24 else large).resize((n,n),Image.Resampling.LANCZOS)
        cleaned = Image.frombytes('RGBA',im.size,im.tobytes()) # no profiles, text or timestamps
        buf = io.BytesIO()
        cleaned.save(buf,'PNG',compress_level=9)
        data = buf.getvalue()
        entries.extend(struct.pack('<BBBBHHII', n%256,n%256,0,0,1,32,len(data),6+16*len(SIZES)+len(pixels)))
        pixels.extend(data)
    opt.out.write_bytes(struct.pack('<HHH',0,1,len(SIZES)) + entries + pixels)

if __name__ == '__main__':
    main()
