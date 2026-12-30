"""Stock SDK diagnostic for its original qualified COFF name; never a final rights gate."""
import hashlib
from pathlib import Path
import verify_noffmpeg as review

STOCK_ARCHIVE_SHA='e689652042882eabab203d3763a2d83095813f9cf62d7cbf0ee0999a431caf86'
STOCK_ARCHIVE_SIZE=89_444_106
STOCK_CODEC_MEMBER='obj/pc/codec_vendor/codec_vendor.obj'
STOCK_CODEC_SIZE=140_619
STOCK_CODEC_SHA='5ea705aab25287a9dbf0fbf733ea6a862a787ea4db30a6b2bf4fcc4a5d9973db'

class StockBundleError(ValueError):pass

def require(ok,label):
    if not ok:raise StockBundleError(label)

def stock_member_names(sdk_members,bundle_members):
    def candidates(text):return [name for name in text.splitlines() if name.replace('\\','/').rsplit('/',1)[-1]=='codec_vendor.obj']
    original=candidates(sdk_members);bundled=candidates(bundle_members)
    require(len(original)==1 and original[0].replace('\\','/')==STOCK_CODEC_MEMBER,'stock exact original qualified codec member absent or ambiguous')
    require(len(bundled)==1 and bundled[0].replace('\\','/') in (STOCK_CODEC_MEMBER,'codec_vendor.obj'),'stock exact bundled codec member absent or ambiguous')
    return original[0],bundled[0]

def prove_stock_bundle_member(ar,lib,rlib):
    lib=Path(lib);rlib=Path(rlib)
    require(lib.is_file() and lib.resolve()==lib and lib.stat().st_size==STOCK_ARCHIVE_SIZE,'stock archive identity refused')
    with lib.open('rb') as f:require(hashlib.file_digest(f,'sha256').hexdigest()==STOCK_ARCHIVE_SHA,'stock archive bytes changed')
    require(rlib.is_file() and rlib.resolve()==rlib and review.BUNDLE_ALIAS.fullmatch(rlib.stem),'stock exact Cargo rlib refused')
    original_name,bundled_name=stock_member_names(review.run_tool(ar,'t',lib),review.run_tool(ar,'t',rlib))
    # LLVM -P matches full archive member names rather than basenames.
    original=review.run_tool_bytes(ar,'pP',lib,original_name)
    bundled=review.run_tool_bytes(ar,'pP',rlib,bundled_name)
    require(len(original)==STOCK_CODEC_SIZE and hashlib.sha256(original).hexdigest()==STOCK_CODEC_SHA and original==bundled,'stock original and bundled object bytes differ')
    return rlib.stem,bundled_name.replace('\\','/'),STOCK_CODEC_SHA
