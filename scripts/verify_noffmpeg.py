#!/usr/bin/env python3
"""Fail-closed evidence screening; never grants release or licensing clearance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from urllib.request import url2pathname

# No H264/H265 parser/stub blanket ban: those WebRTC objects can be present without
# the OpenH264/FFmpeg code. External library names and C APIs are distinct.
FORBIDDEN = re.compile(r'(?i)(?<![a-z0-9])(?:lib)?(?:ffmpeg|openh264|avcodec|avformat|avutil|swresample|swscale|avfilter|avdevice)|(?<![a-z0-9])(?:WelsCreateSVCEncoder|WelsCreateDecoder|WelsDestroySVCEncoder|WelsDestroyDecoder|av_packet_[a-z0-9_]+|av_frame_[a-z0-9_]+|av_buffer_[a-z0-9_]+|av_malloc(?:z)?|av_free(?:p)?)(?![a-z0-9])|g\.?722')
MACROS = re.compile(r'(?i)(?:^|\s)[-/]D(?:WEBRTC_USE_H264|RTC_ENABLE_H265)(?:=\S+)?(?:\s|$)')
EXPECTED = {'is_debug':'false', 'is_clang':'true','target_os':'"win"','target_cpu':'"x64"',
 'use_custom_libcxx':'false','is_component_build':'false','rtc_include_tests':'false',
 'rtc_build_examples':'false','rtc_build_tools':'false','rtc_enable_protobuf':'false',
 'rtc_use_h264':'false','rtc_use_h265':'false','proprietary_codecs':'false',
 'rtc_include_opus':'true','rtc_include_builtin_audio_codecs':'true','rtc_build_opus':'true','rtc_build_libvpx':'true',
 'rtc_libvpx_build_vp9':'true','enable_libaom':'true','symbol_level':'0','enable_iterator_debugging':'false'}

# Exactly the six raw COFF names from sealed run 52256404059. The actual
# Microsoft demangler decodes ?AVCodecList@2@ as a class return type within
# webrtc, not FFmpeg AVCodec. No raw prefix, wildcard or generic skip exists.
CODEC_LIST_DEMANGLED = {
 "?GetAudioCodecsForAnswer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@0@Z": "private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetAudioCodecsForAnswer(enum webrtc::RtpTransceiverDirection const &, enum webrtc::RtpTransceiverDirection const &) const",
 "?GetAudioCodecsForOffer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@@Z": "private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetAudioCodecsForOffer(enum webrtc::RtpTransceiverDirection const &) const",
 "?GetVideoCodecsForAnswer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@0@Z": "private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetVideoCodecsForAnswer(enum webrtc::RtpTransceiverDirection const &, enum webrtc::RtpTransceiverDirection const &) const",
 "?GetVideoCodecsForOffer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@@Z": "private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetVideoCodecsForOffer(enum webrtc::RtpTransceiverDirection const &) const",
 "?audio_sendrecv_codecs@CodecVendor@webrtc@@QEBA?AVCodecList@2@XZ": "public: class webrtc::CodecList __cdecl webrtc::CodecVendor::audio_sendrecv_codecs(void) const",
 "?video_sendrecv_codecs@CodecVendor@webrtc@@QEBA?AVCodecList@2@XZ": "public: class webrtc::CodecList __cdecl webrtc::CodecVendor::video_sendrecv_codecs(void) const"
}
CODEC_LIST_SOURCES = {
 'pc/codec_vendor.cc':'194626db1f51f1333276cb27140fd9a171dc97d18ff48e2b57ec1370c090d621',
 'pc/codec_vendor.h':'b2ac8df98e9faecc18227d0ec7d20d69b28ca4896a9333d1276ef21d3b9c9dea',
 'media/base/codec_list.h':'eee749c177715123c22d9198c21e325f3e1083f61b25a933e39349bfae415f7b',
 'media/base/codec_list.cc':'a6ba9b18215288d049487bad5357fefcd82413126940ebe2ab1d094a6ab42262',
}

# Exact local map-only symbol observed in 52263028578. Source pin
# pc/codec_vendor.cc (lines 552–555), Microsoft demangle confirmed independently.
LOCAL_CODEC_MAP_SYMBOL="?MatchCodecPreference@?A0x74333B74@webrtc@@YA?AVCodecList@2@AEBV?$vector@URtpCodecCapability@webrtc@@V?$allocator@URtpCodecCapability@webrtc@@@std@@@std@@AEBV32@1@Z"
LOCAL_CODEC_MAP_DEMANGLED="class webrtc::CodecList __cdecl webrtc::`anonymous namespace'::MatchCodecPreference(class std::vector<struct webrtc::RtpCodecCapability, class std::allocator<struct webrtc::RtpCodecCapability>> const &, class webrtc::CodecList const &, class webrtc::CodecList const &)"
BUNDLE_ALIAS=re.compile(r'libwebrtc_sys-[0-9a-f]{16}')
WRTC_PACKAGE='registry+https://github.com/rust-lang/crates.io-index#webrtc-sys@0.4.2'

G722_SOURCE_SHA={
 'api/audio_codecs/BUILD.gn':(
  '23498914e98652a7e22922dfec144b6e4afcf0ac58d3d937630d9c3f2b021886',
  '9c8314942afc4a8d1dc92b702c208c127d53391a50bfc7e28ee12eb5b9e5d0de'),
 'api/audio_codecs/builtin_audio_decoder_factory.cc':(
  'c2e7e76ed6ec9274d5641a460c7953be91492436c311911043d732c1e9c598ce',
  '4d24cd0ad9fcb85ae3381aa4ef649c5e21c23cfcc27ed4425f6aa8ad1c26fc9f'),
 'api/audio_codecs/builtin_audio_encoder_factory.cc':(
  'df87c93868441058e701c5862ab41868dee5289897023e85e21ff7fe2505a109',
  '1b5330e07141a60ca7d0400b47e760825c022ceed61b0fcc94b803f80eff0066'),
}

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

def source_origin_candidates(out,src,members):
    # Diagnostic mapping only: duplicate basenames are explicitly ambiguous,
    # and only real source files below the pinned source tree are reported.
    root=src.resolve();wanted={m.lower():m for m in members if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}',m)}
    origins={m:set() for m in wanted.values()}
    for path in out.rglob('*.ninja'):
        for line in read(path).splitlines():
            if not line.startswith('build ') or '.obj:' not in line:continue
            match=re.match(r'^build\s+(\S+\.obj):\s+\S+\s+(\S+)',line,re.I)
            if not match:continue
            member=re.split(r'[\\/]',match.group(1))[-1].lower()
            if member not in wanted:continue
            source=(out/match.group(2).replace('$:',':')).resolve()
            if not source.is_file() or not source.is_relative_to(root):continue
            relative=source.relative_to(root).as_posix()
            if source.suffix.lower() not in {'.c','.cc','.cpp','.cxx','.s','.asm','.mm'} or not re.fullmatch(r'[A-Za-z0-9_./+-]{1,300}',relative):continue
            origins[wanted[member]].add(relative)
    return {member:sorted(paths) for member,paths in origins.items()}

def verify_g722_patched_sources(source_root):
    root=source_root.resolve()
    for rel,(_,expected) in G722_SOURCE_SHA.items():
        path=root/rel
        require(path.is_file() and path.resolve()==path,'no-G.722 patched source missing or redirected: '+rel)
        data=path.read_bytes().replace(b'\r\n',b'\n')
        require(hashlib.sha256(data).hexdigest()==expected,'no-G.722 patched source SHA mismatch: '+rel)
        require(not re.search(rb'g\.?722',data,re.I) and re.search(rb'opus',data,re.I) and re.search(rb'g711',data,re.I),'no-G.722 factory source policy differs')

def verify_codec_list_provenance(source_root,gn_out):
    root=source_root.resolve();out=gn_out.resolve()
    require(source_root.is_dir() and out.is_dir() and out.is_relative_to(root),'codec-list source tree or GN output invalid')
    for rel,expected in CODEC_LIST_SOURCES.items():
        path=root/rel
        require(path.is_file() and path.resolve()==path,'codec-list source missing or redirected: '+rel)
        # Git checkout may represent the pinned LF source as CRLF; do not
        # reconstruct or allow any content change beyond that newline form.
        digest=hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
        require(digest==expected,'codec-list source SHA-256 mismatch: '+rel)
    origins=source_origin_candidates(out,root,{'codec_vendor.obj'})
    require(origins=={'codec_vendor.obj':['pc/codec_vendor.cc']},'codec-list source origin absent or ambiguous')

def nm_member(line,current):
    stripped=line.strip()
    wrapped=re.fullmatch(r'.+\(([^()]+\.obj)\):',stripped,re.I)
    header=re.fullmatch(r'(.+?\.obj)\s*:',stripped,re.I)
    if wrapped or header:
        name=re.split(r'[\\/:]',(wrapped or header).group(1))[-1]
        return name if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}',name) else '<redacted>'
    return current

def nm_symbol(line):
    return re.fullmatch(r'\s*(?:[0-9A-Fa-f]+\s+)?([A-Za-z?])\s+(.+?)\s*',line)

def verify_codec_list_demangle(raw,demangled):
    raw_counts={key:0 for key in CODEC_LIST_DEMANGLED};human_counts={name:0 for name in CODEC_LIST_DEMANGLED.values()}
    for text,counts in ((raw,raw_counts),(demangled,human_counts)):
        member='<unknown>'
        for line in text.splitlines():
            member=nm_member(line,member)
            parsed=nm_symbol(line)
            if member=='codec_vendor.obj' and parsed and parsed.group(1) in ('T','W'):
                name=' '.join(parsed.group(2).split())
                if name in counts:counts[name]+=1
        require(all(count==1 for count in counts.values()),'codec-list demangle or exact defined member mismatch')
    return frozenset(CODEC_LIST_DEMANGLED)

def verify_local_map_demangle(raw,demangled):
    for text,expected in ((raw,LOCAL_CODEC_MAP_SYMBOL),(demangled,LOCAL_CODEC_MAP_DEMANGLED)):
        found=0;member='<unknown>'
        for line in text.splitlines():
            member=nm_member(line,member);parsed=nm_symbol(line)
            if member=='codec_vendor.obj' and parsed and parsed.group(1)=='t' and ' '.join(parsed.group(2).split())==expected:found+=1
        require(found==1,'exact local codec-list map symbol absent or ambiguous in actual COFF member and demangle')
    return True

def staged_webrtc_package_id(metadata,project):
    root=project.resolve();manifest=root/'patched-upstream/webrtc-sys-0.4.2/Cargo.toml'
    require(manifest.is_file() and manifest.resolve()==manifest,'staged WebRTC-sys manifest missing or redirected')
    data=json.loads(metadata);rows=[p for p in data.get('packages',[]) if p.get('name')=='webrtc-sys' and p.get('version')=='0.4.2']
    require(len(rows)==1 and rows[0].get('source') is None and Path(rows[0].get('manifest_path','')).resolve()==manifest,'actual locked path WebRTC-sys package not exact staged source')
    package=rows[0].get('id','');require(package.startswith('path+file:'),'staged WebRTC-sys package ID type')
    parsed=urlsplit(package.removeprefix('path+'))
    require(parsed.scheme=='file' and not parsed.netloc and not parsed.query and parsed.fragment in ('webrtc-sys@0.4.2','0.4.2') and Path(url2pathname(parsed.path)).resolve()==manifest.parent,'staged WebRTC-sys package ID/path mismatch')
    return package

def relayhush_rlib(trace,cargo_target,*,package_id=WRTC_PACKAGE):
    # Cargo's exact compiler-artifact message identifies the real bundled Rust
    # archive. No guessed suffix or generic libwebrtc_sys wildcard is authorized.
    target=cargo_target.resolve()/'x86_64-pc-windows-msvc/release/deps'
    require(target.is_dir() and target.resolve()==target,'fresh release deps root absent or redirected')
    paths=[];finished=0
    for line in trace.splitlines():
        if not line.strip():continue
        try:item=json.loads(line)
        except (ValueError,TypeError):raise ReviewError('malformed Cargo JSON build trace')
        require(isinstance(item,dict),'malformed Cargo JSON build record')
        if item.get('reason')=='build-finished':
            require(item.get('success') is True,'Cargo build not successful');finished+=1
        if item.get('reason')!='compiler-artifact' or item.get('package_id')!=package_id:continue
        kind=item.get('target',{})
        if kind.get('name')!='webrtc_sys' or 'lib' not in kind.get('kind',[]):continue
        require(item.get('fresh') is False,'fresh webrtc-sys compilation was not observed')
        for filename in item.get('filenames',[]):
            path=Path(filename)
            if path.suffix=='.rlib':
                require(path.is_file() and path.resolve()==path and path.parent==target and BUNDLE_ALIAS.fullmatch(path.stem),'unreviewed or redirected webrtc-sys release artifact')
                paths.append(path)
    require(finished==1 and len(paths)==1,'exactly one successful webrtc-sys release artifact required')
    return paths[0]

def prove_bundled_codec_member(sdk,rlib,sdk_members,bundle_members,sdk_object,bundle_object):
    require(sdk.is_file() and rlib.is_file() and BUNDLE_ALIAS.fullmatch(rlib.stem),'invalid SDK/bundle artifact')
    for members in (sdk_members,bundle_members):
        require(members.splitlines().count('codec_vendor.obj')==1,'codec_vendor.obj absent or ambiguous in actual archive')
    require(bool(sdk_object) and sdk_object==bundle_object,'linked Rust bundle codec_vendor bytes differ from checked SDK object')
    return rlib.stem,hashlib.sha256(sdk_object).hexdigest()

def validate_reviewed_set(reviewed):
    if reviewed:require(frozenset(reviewed)==frozenset(CODEC_LIST_DEMANGLED),'partial or unrecognized codec-list classification')

def reviewed_symbol_token(symbol):
    # Replace ONLY the known MSVC return-type encoding inside one reviewed
    # whole symbol. Other characters, names, member headers and lines continue
    # through the original FORBIDDEN expression unchanged.
    require(symbol in CODEC_LIST_DEMANGLED,'unrecognized reviewed symbol')
    return symbol.replace('?AVCodecList@2@','?A_V_CodecList@2@',1)

def normalize_nm_evidence(text,reviewed,*,undefined=False):
    validate_reviewed_set(reviewed)
    if not reviewed:return text
    member='<unknown>';normalized=[]
    for line in text.splitlines(keepends=True):
        member=nm_member(line,member);parsed=nm_symbol(line.rstrip('\r\n'))
        if parsed and parsed.group(2) in reviewed and ((undefined and parsed.group(1)=='U') or (not undefined and member=='codec_vendor.obj' and parsed.group(1) in ('T','W'))):
            symbol=parsed.group(2)
            line=line.replace(symbol,reviewed_symbol_token(symbol),1)
        normalized.append(line)
    return ''.join(normalized)

def forbidden_map_findings(text):
    total=0;rows=[]
    for line in text.splitlines():
        matches=list(FORBIDDEN.finditer(line))
        if not matches:continue
        total+=1
        if len(rows)>=24:continue
        tokens=line.split()
        candidates=[token for token in tokens if FORBIDDEN.search(token) and re.fullmatch(r'[A-Za-z0-9_?$@.<>:+~,-]{1,400}',token)]
        objects=[token for token in tokens if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}:[A-Za-z0-9_.-]{1,160}\.obj',token,re.I)]
        rows.append({'identifier':candidates[0] if len(candidates)==1 else '<redacted>',
                     'object':objects[0] if len(objects)==1 else '<unknown>',
                     'line_sha256':hashlib.sha256(line.encode('utf-8')).hexdigest(),
                     'tokens':sorted({x.group(0)[:96] for x in matches})[:8]})
    return total,rows

def normalize_map_evidence(text,reviewed,*,bundle_alias=None,local_reviewed=False):
    validate_reviewed_set(reviewed)
    if bundle_alias is not None:require(BUNDLE_ALIAS.fullmatch(bundle_alias),'invalid proven bundle alias')
    require(not local_reviewed or (bundle_alias and reviewed),'local map signature requires exact proven Rust bundle')
    if not reviewed:return text
    result=[]
    for line in text.splitlines(keepends=True):
        # MSVC /MAP's library:object identity must still name this precise
        # library and object. An identically named symbol from a different
        # object or library is not reviewed.
        tokens=line.split()
        allowed={bundle_alias+':codec_vendor.obj'} if bundle_alias else {'webrtc:codec_vendor.obj','webrtc.lib:codec_vendor.obj'}
        objects=[token for token in tokens if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}:[A-Za-z0-9_.-]{1,160}\.obj',token)]
        if len(objects)==1 and objects[0] in allowed:
            for token in tokens:
                if token in reviewed:line=line.replace(token,reviewed_symbol_token(token),1)
                elif local_reviewed and token==LOCAL_CODEC_MAP_SYMBOL:line=line.replace(token,token.replace('?AVCodecList@2@','?A_V_CodecList@2@',1),1)
        result.append(line)
    return ''.join(result)

def check_undefined_symbols(text,*,reviewed=()):
    clean(normalize_nm_evidence(text,reviewed,undefined=True),'undefined external archive symbols')

def check_symbols(text,*,reviewed=()):
    clean(normalize_nm_evidence(text,reviewed),'defined external archive symbols')
    low=text.lower()
    require('opus_encode' in low and ('vp8' in low and 'vpx_codec' in low),'archive symbols lack Opus/VP8 evidence')

def check_map(text,*,reviewed=(),bundle_alias=None,local_reviewed=False):
    clean(normalize_map_evidence(text,reviewed,bundle_alias=bundle_alias,local_reviewed=local_reviewed),'application link map')
    if bundle_alias:
        # Positive evidence must name members of the same actually inspected SDK
        # bundle, not an unrelated line/linker diagnostic mentioning Opus/VP8.
        members=[]
        for line in text.splitlines():
            for token in line.split():
                match=re.fullmatch(re.escape(bundle_alias)+r':([A-Za-z0-9_.-]+\.obj)',token)
                if match:members.append(match.group(1).lower())
        require(any('opus' in name for name in members) and any('vp8' in name or 'vpx' in name for name in members),'map lacks linked Opus/VP8 evidence within proven native bundle')
    else:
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

def run_tool_bytes(tool,*args):
    p=subprocess.run([str(tool),*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=240)
    require(not p.stderr.strip(),'inspector diagnostics: refusing partial archive or symbol inventory')
    return p.stdout

def run_tool(tool,*args):return run_tool_bytes(tool,*args).decode('utf-8',errors='strict')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk',type=Path,required=True,help='custom Windows release artifact root')
    p.add_argument('--gn-deps',type=Path,required=True,help='fresh gn desc out //:webrtc deps --all')
    p.add_argument('--gn-default-deps',type=Path,required=True,help='fresh gn desc out //:default deps --all')
    p.add_argument('--llvm-ar',type=Path,required=True);p.add_argument('--llvm-nm',type=Path,required=True)
    p.add_argument('--source-root',type=Path,required=True,help='exact verified and patched WebRTC source checkout')
    p.add_argument('--gn-out',type=Path,required=True,help='actual GN output tree, for unique codec_vendor object/source origin')
    p.add_argument('--cargo-artifacts',type=Path,required=True,help='actual fresh optimized desktop Cargo compiler-artifact JSON')
    p.add_argument('--cargo-target',type=Path,required=True,help='actual fresh native desktop Cargo target root')
    p.add_argument('--cargo-metadata',type=Path,help='actual locked staged desktop Cargo metadata')
    p.add_argument('--staged-project',type=Path,help='exact verified staged project root for path-patched WebRTC source')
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
        ar=a.llvm_ar.resolve();sdk_members=run_tool(ar,'t',lib);check_objects(sdk_members)
        verify_g722_patched_sources(a.source_root)
        verify_codec_list_provenance(a.source_root,a.gn_out)
        nm=a.llvm_nm.resolve()
        raw=run_tool(nm,'--defined-only','--extern-only',lib)
        human=run_tool(nm,'--defined-only','--extern-only','--demangle',lib)
        reviewed=verify_codec_list_demangle(raw,human)
        check_symbols(raw,reviewed=reviewed)
        check_undefined_symbols(run_tool(nm,'--undefined-only','--extern-only',lib),reviewed=reviewed)
        require(bool(a.cargo_metadata)==bool(a.staged_project),'staged WebRTC metadata/project must be paired')
        package_id=staged_webrtc_package_id(read(a.cargo_metadata),a.staged_project) if a.staged_project else WRTC_PACKAGE
        rlib=relayhush_rlib(read(a.cargo_artifacts),a.cargo_target,package_id=package_id)
        bundle_members=run_tool(ar,'t',rlib)
        alias,object_sha=prove_bundled_codec_member(lib,rlib,sdk_members,bundle_members,run_tool_bytes(ar,'p',lib,'codec_vendor.obj'),run_tool_bytes(ar,'p',rlib,'codec_vendor.obj'))
        map_text=read(a.map)
        local_reviewed=False
        if LOCAL_CODEC_MAP_SYMBOL in map_text:
            local_reviewed=verify_local_map_demangle(run_tool(nm,'--defined-only',lib),run_tool(nm,'--defined-only','--demangle',lib))
            print('NOFFMPEG_LOCAL_MAP_REVIEW '+LOCAL_CODEC_MAP_SYMBOL+' => '+LOCAL_CODEC_MAP_DEMANGLED)
        check_map(map_text,reviewed=reviewed,bundle_alias=alias,local_reviewed=local_reviewed);check_imports(read(a.imports));check_license(read(sdk/'LICENSE.md'))
        print('NOFFMPEG_MAP_BUNDLE_PROVEN alias='+alias+' unique_codec_vendor_sha256='+object_sha)
        print('Reviewed exactly six verified external class webrtc::CodecList signatures and, if present, one verified local map-only signature in the actual byte-proven Rust bundle; all other symbols retain original forbidden guard.')
        with lib.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
        print('SCREENING PASSED: no identified FFmpeg/OpenH264 references; native license/SBOM/provenance, runtime and independent review still required.')
        print('custom_archive_sha256='+digest)
        return 0
    except (ReviewError,OSError,UnicodeError,subprocess.SubprocessError) as e:
        print('SCREENING FAILED:',str(e) if isinstance(e,ReviewError) else type(e).__name__)
        return 1
if __name__=='__main__': raise SystemExit(main())
