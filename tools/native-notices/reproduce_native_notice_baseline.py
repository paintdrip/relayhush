#!/usr/bin/env python3
"""Reproduce historical and no-G.722 Windows notices using exact public legal text.

This never builds or extracts native code, creates an approval, or changes any
reviewed record. Supply the official stock Linux LICENSE.md and original
compiler-rt/libc++ texts, or explicitly fetch only immutable official public
legal text. Only individually hash-verified original sections enter the output.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from html import escape,unescape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import urlopen
from native_package_evidence import REFERENCE,headings,notice_headings,read_json,render_generated,require,sha_bytes

CURRENT={'size':104358,'sha256':'02b3ab82192277d4f05725e6173badea7928c5f669a0b84d16d1557bee52cd10'}
HISTORICAL_SIZE=105017
SECTION=re.compile(r'^# ([A-Za-z0-9_.+-]+)\n```\n',re.M)


def stock_sections(stock):
    marks=list(SECTION.finditer(stock));result={};require(marks and marks[0].start()==0,'stock generated section format')
    for i,mark in enumerate(marks):
        name=mark[1];encoded=stock[mark.end():marks[i+1].start() if i+1<len(marks) else len(stock)]
        require(name not in result and encoded.endswith('\n```\n\n'),'duplicate or unclosed stock notice section')
        body=encoded[:-len('\n```\n\n')];original=unescape(body)
        require(escape(original,quote=True)==body,'stock notice HTML escape is not canonical')
        result[name]=original.encode('utf-8')
    require(list(result)==notice_headings(stock),'stock notice heading disagreement')
    return result


def source_primary(stock,bound,explicit):
    stock=stock_sections(stock);primary={}
    require(set(explicit)<=set(bound),'unrecognized explicit legal input')
    for name,digest in bound.items():
        raw=explicit.get(name,stock.get(name));require(raw is not None and sha_bytes(raw)==digest,'original primary notice pin mismatch: '+name)
        if name in stock:require(stock[name]==raw,'stock-derived and separately pinned original differ: '+name)
        primary[name]=[raw]
    return primary


def original_url(row):
    p=urlsplit(row['url']);revision=row['revision'];parts=p.path.split('/')[1:]
    require(p.scheme=='https' and p.hostname and not p.username and not p.password and p.port is None and not p.query and not p.fragment and re.fullmatch(r'[0-9a-f]{40}',revision) and all(x not in ('','.','..') and re.fullmatch(r'[A-Za-z0-9_.+@-]+',x) for x in parts),'unreviewed or unpinned original notice URL')
    if p.hostname=='github.com':
        require(len(parts)>=5 and parts[2:4]==['blob',revision],'unreviewed GitHub original path')
        return 'https://raw.githubusercontent.com/'+'/'.join(parts[:2]+parts[3:]),False
    require(p.hostname in {'chromium.googlesource.com','boringssl.googlesource.com','aomedia.googlesource.com'} and '+' in parts and parts.index('+')+2<len(parts) and parts[parts.index('+')+1]==revision,'unreviewed Gitiles original path')
    return row['url']+'?format=TEXT',True


def fetch_original(row):
    url,encoded=original_url(row)
    with urlopen(url,timeout=30) as response:
        require(urlsplit(response.geturl()).hostname==urlsplit(url).hostname,'original notice redirect to different host')
        raw=response.read(1024*1024+1)
    require(0<len(raw)<=1024*1024,'original notice response outside legal-text bound')
    if encoded:raw=base64.b64decode(b''.join(raw.split()),validate=True)
    require(sha_bytes(raw)==row['sha256'] and b'\0' not in raw,'official original notice bytes differ from pinned source')
    raw.decode('utf-8');return raw


def original_primary(bound,raws):
    require(set(raws)==set(bound),'exact original primary set differs')
    require(all(sha_bytes(raws[name])==digest for name,digest in bound.items()),'original primary source pin mismatch')
    return {name:[raw] for name,raw in raws.items()}


def fetch_reference_primary(reference,bound):
    rows=[(name,next(row for row in reference['components'][name]['files'] if row['generator_primary'])) for name in sorted(bound)]
    extra=[row for row in reference['components']['libc++']['files'] if not row['generator_primary']]
    with ThreadPoolExecutor(max_workers=4) as pool:
        values=list(pool.map(fetch_original,[row for _,row in rows]+extra))
    print('EXACT_LIBCXX_ADDITIONAL_ORIGINALS '+json.dumps([{'path':row['path'],'sha256':sha_bytes(raw),'size':len(raw)} for row,raw in zip(extra,values[len(rows):])],sort_keys=True))
    return original_primary(bound,{name:raw for (name,_),raw in zip(rows,values[:len(rows)])})


def windows_record(primary):
    raw=render_generated(primary).replace('\n','\r\n').encode('utf-8')
    return {'size':len(raw),'sha256':sha_bytes(raw)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock-license',type=Path);p.add_argument('--compiler-rt-license',type=Path);p.add_argument('--libcxx-license',type=Path);p.add_argument('--fetch-pinned-originals',action='store_true');args=p.parse_args()
    paths=(args.stock_license,args.compiler_rt_license,args.libcxx_license)
    require((args.fetch_pinned_originals and not any(paths)) or (not args.fetch_pinned_originals and all(paths)),'choose all local legal texts or explicit official pinned retrieval')
    reference=read_json(REFERENCE);bound={}
    for name in headings(reference):
        records=[row for row in reference['components'][name]['files'] if row['generator_primary']]
        require(len(records)==1,'historical one-primary mapping changed: '+name);bound[name]=records[0]['sha256']
    if args.fetch_pinned_originals:primary=fetch_reference_primary(reference,bound)
    else:
        explicit={'compiler-rt':args.compiler_rt_license.read_bytes(),'libc++':args.libcxx_license.read_bytes()}
        primary=source_primary(args.stock_license.read_text(encoding='utf-8-sig'),bound,explicit)
    old=windows_record(primary);current={k:v for k,v in primary.items() if k!='g722'};new=windows_record(current)
    require(old=={'size':HISTORICAL_SIZE,'sha256':reference['observed_sdk_license_sha256']} and new==CURRENT,'actual historical or current generated Windows notice bytes differ')
    require(set(primary)-set(current)=={'g722'} and 'libc++' in current and set(notice_headings(render_generated(current)))==headings(reference)-{'g722'},'current exact headings differ')
    print('HISTORICAL_AND_CURRENT_NATIVE_NOTICE_REPRODUCED '+json.dumps({'historical':old,'current':new,'historical_headings':len(primary),'current_headings':len(current),'removed':['g722'],'libcxx_original_sha256':bound['libc++'],'status':'source-reconstruction-only-not-approval'},sort_keys=True));return 0

if __name__=='__main__':raise SystemExit(main())
