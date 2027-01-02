"""Verify the exact app-owned group 1 and all bitmaps in a built PE32+ (no execution)."""
from pathlib import Path
import struct
import sys

def verify(image, ico):
    def u16(p): return struct.unpack_from('<H', image, p)[0]
    def u32(p): return struct.unpack_from('<I', image, p)[0]
    def must(v):
        if not v: raise ValueError('Windows icon resources do not match the reviewed artwork')
    pe = u32(60)
    must(image[:2]==b'MZ' and image[pe:pe+4]==b'PE\0\0' and u16(pe+4)==0x8664)
    optional=pe+24
    must(u16(optional)==0x20b and u32(optional+108)>2)
    res=u32(optional+112+2*8)
    sec=optional+u16(pe+20)
    sections=[]
    for i in range(u16(pe+6)):
        p=sec+i*40
        sections.append((u32(p+12),u32(p+16),u32(p+20)))
    def rva(addr,length=1):
        for start,count,raw in sections:
            if start<=addr and addr+length<=start+count and raw+addr-start+length<=len(image):
                return raw+addr-start
        raise ValueError('invalid resource RVA')
    base=rva(res)
    def entries(at):
        n = u16(at+12)+u16(at+14)
        return [struct.unpack_from('<II',image,at+16+8*i) for i in range(n)]
    def directory(at,key):
        match=[v for k,v in entries(at) if k==key]
        must(len(match)==1 and match[0]&0x80000000)
        return base+(match[0]&0x7fffffff)
    def resource(kind,ident):
        variants=entries(directory(directory(base,kind),ident))
        # One locale for each of our original images; allow neutral linker fallback.
        must(len(variants)==1 and not variants[0][1]&0x80000000)
        at=base+variants[0][1]
        ptr,length=struct.unpack_from('<II',image,at)
        pos=rva(ptr,length)
        return image[pos:pos+length]
    grp=resource(14,1)
    number=struct.unpack_from('<H',ico,4)[0]
    must(grp[:6]==ico[:6] and len(grp)==6+14*number)
    for i in range(number):
        p=6+14*i
        original=6+16*i
        must(grp[p:p+12]==ico[original:original+12])
        icon_id=struct.unpack_from('<H',grp,p+12)[0]
        size,where=struct.unpack_from('<II',ico,original+8)
        must(resource(3,icon_id)==ico[where:where+size])
    return number

if __name__=='__main__':
    source = Path(__file__).resolve().parents[1]/'crates/desktop/assets/relayhush.ico'
    n=verify(Path(sys.argv[1]).read_bytes(),source.read_bytes())
    print(f'WINDOWS_MEMBER_BRAND_PASS group=1 sizes={n}')
