#!/usr/bin/env python3
"""Fail-closed evidence screening; never grants release or licensing clearance."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

# No H264/H265 parser/stub blanket ban: those WebRTC objects can be present without
# the OpenH264/FFmpeg code. External library names and C APIs are distinct.
FORBIDDEN = re.compile(r'(?i)(?<![a-z0-9])(?:lib)?(?:ffmpeg|openh264|avcodec|avformat|avutil|swresample|swscale|avfilter|avdevice)|(?<![a-z0-9])(?:WelsCreateSVCEncoder|WelsCreateDecoder|WelsDestroySVCEncoder|WelsDestroyDecoder|av_packet_[a-z0-9_]+|av_frame_[a-z0-9_]+|av_buffer_[a-z0-9_]+|av_malloc(?:z)?|av_free(?:p)?)(?![a-z0-9])')
MACROS = re.compile(r'(?i)(?:^|\s)[-/]D(?:WEBRTC_USE_H264|RTC_ENABLE_H265)(?:=\S+)?(?:\s|$)')
EXPECTED = {'is_debug':'false', 'is_clang':'true','target_os':'"win"','target_cpu':'"x64"',
 'use_custom_libcxx':'false','is_component_build':'false','rtc_include_tests':'false',
 'rtc_build_examples':'false','rtc_build_tools':'false','rtc_enable_protobuf':'false',
 'rtc_use_h264':'false','rtc_use_h265':'false','proprietary_codecs':'false',
 'rtc_include_opus':'true','rtc_build_opus':'true','rtc_build_libvpx':'true',
 'rtc_libvpx_build_vp9':'true','enable_libaom':'true','symbol_level':'0','enable_iterator_debugging':'false'}

class ReviewError(Exception): pass

def require(condition, label):
    if not condition: raise ReviewError(label)

def check_args(text):
    values={}
    for key,value in re.findall(r'^\s*(\w+)\s*=\s*(\S+)\s*(?:#.*)?$',text,re.M):
        require(key not in values, 'duplicate GN argument: '+key)
        values[key]=value
    for key,value in EXPECTED.items():
        require(values.get(key)==value,'GN argument differs/missing: '+key)
    require(values.get('ffmpeg_branding') in (None,'"Chromium"'),'FFmpeg branding unexpectedly enabled')

def clean(text, phase):
    require(bool(text.strip()),phase+' empty')
    require(not FORBIDDEN.search(text),phase+' contains forbidden native dependencies or symbols')

def check_graph(text):
    clean(text,'GN production dependency closure')
    low=text.lower()
    for marker in ('//third_party/opus', '//third_party/libvpx', 'webrtc_vp8'):
        require(marker in low,'GN positive dependency absent: '+marker)

def check_ninja(text):
    clean(text,'webrtc.ninja')
    require(not MACROS.search(text),'H264/H265 build macro present')
    require('webrtc.lib' in text.lower(),'not Windows static archive build manifest')

def check_objects(text):
    clean(text,'archive member list')
    low=text.lower()
    require('opus' in low and 'vp8' in low,'archive members lack Opus or VP8 evidence')

def forbidden_symbol_findings(text):
    """Bounded diagnostic only. Never grants an exception to check_symbols."""
    total=0;rows=[];member='<unknown>'
    for line in text.splitlines():
        stripped=line.strip()
        header=re.fullmatch(r'(.+?\.obj)\s*:',stripped,re.I)
        wrapped=re.fullmatch(r'.+\(([^()]+\.obj)\):',stripped,re.I)
        if wrapped or header:
            raw=(wrapped or header).group(1)
            name=re.split(r'[\\/:]',raw)[-1]
            member=name if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}',name) else '<redacted>'
        matches=list(FORBIDDEN.finditer(line))
        if not matches:continue
        total+=1
        if len(rows)>=24:continue
        parsed=re.fullmatch(r'\s*(?:[0-9A-Fa-f]+\s+)?[A-Za-z?]\s+(\S+)\s*',line)
        raw=parsed.group(1) if parsed else stripped
        safe=raw if parsed and re.fullmatch(r'[A-Za-z0-9_?$@.<>:+~,-]{1,400}',raw) else '<redacted>'
        rows.append({'member':member,'identifier':safe,
                     'identifier_sha256':hashlib.sha256(raw.encode('utf-8')).hexdigest(),
                     'tokens':sorted({x.group(0)[:96] for x in matches})[:8]})
    return total,rows

def check_symbols(text):
    clean(text,'defined external archive symbols')
    low=text.lower()
    require('opus_encode' in low and ('vp8' in low and 'vpx_codec' in low),'archive symbols lack Opus/VP8 evidence')

def check_map(text):
    clean(text,'application link map')
    low=text.lower()
    require('webrtc.lib' in low,'linked WebRTC archive not identified in final map')
    require('opus' in low and ('vp8' in low or 'vpx_codec' in low),'map lacks linked Opus/VP8 object evidence')

def check_imports(text):
    clean(text,'PE imports')
    require('.dll' in text.lower(),'PE import inventory missing')

def check_license(text):
    headings={s.strip().lower() for s in re.findall(r'^# ([^\r\n]+)',text,re.M)}
    require({'webrtc','opus','libvpx'} <= headings,'generated native notices incomplete')
    require(not any(FORBIDDEN.search(heading) for heading in headings),'generated production notices still include gated components; investigate dependency closure')


def read(path): return path.read_text(encoding='utf-8-sig',errors='strict')

def run_tool(tool,*args):
    p=subprocess.run([str(tool),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=240)
    require(not p.stderr.strip(),'inspector diagnostics: refusing partial archive or symbol inventory')
    return p.stdout.decode('utf-8',errors='strict')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk',type=Path,required=True,help='custom Windows release artifact root')
    p.add_argument('--gn-deps',type=Path,required=True,help='fresh gn desc out //:webrtc deps --all')
    p.add_argument('--gn-default-deps',type=Path,required=True,help='fresh gn desc out //:default deps --all')
    p.add_argument('--llvm-ar',type=Path,required=True);p.add_argument('--llvm-nm',type=Path,required=True)
    p.add_argument('--map',type=Path,required=True,help='actual MSVC final app release linker map')
    p.add_argument('--imports',type=Path,required=True,help='actual dumpbin /IMPORTS and /DEPENDENTS output')
    a=p.parse_args()
    try:
        sdk=a.sdk.resolve(); lib=sdk/'lib/webrtc.lib'
        require(lib.is_file() and lib.stat().st_size>1_000_000,'missing actual native archive')
        require((sdk/'include/api/peer_connection_interface.h').is_file(),'SDK headers missing')
        require((sdk/'desktop_capture.ninja').is_file(),'ABI desktop ninja missing')
        check_args(read(sdk/'args.gn'));check_graph(read(a.gn_deps));check_graph(read(a.gn_default_deps));check_ninja(read(sdk/'webrtc.ninja'))
        desktop_ninja=read(sdk/'desktop_capture.ninja');clean(desktop_ninja,'desktop_capture.ninja');require(not MACROS.search(desktop_ninja),'H264/H265 macro in desktop capture manifest')
        check_objects(run_tool(a.llvm_ar.resolve(),'t',lib));check_symbols(run_tool(a.llvm_nm.resolve(),'--defined-only','--extern-only',lib))
        check_map(read(a.map));check_imports(read(a.imports));check_license(read(sdk/'LICENSE.md'))
        with lib.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
        print('SCREENING PASSED: no identified FFmpeg/OpenH264 references; native license/SBOM/provenance, runtime and independent review still required.')
        print('custom_archive_sha256='+digest)
        return 0
    except (ReviewError,OSError,UnicodeError,subprocess.SubprocessError) as e:
        print('SCREENING FAILED:',str(e) if isinstance(e,ReviewError) else type(e).__name__)
        return 1
if __name__=='__main__': raise SystemExit(main())
