#!/usr/bin/env python3
"""Fail closed on unknown direct or delayed DLL imports in text-only Windows executables."""
import argparse
from pathlib import Path
import re

# System DLLs provided by supported Windows 11 installations, plus only the
# official Microsoft Visual C++ Redistributable runtime (not bundled here).
# CoreMessaging.dll is Windows 10 1709+ DispatcherQueue system runtime:
# https://learn.microsoft.com/en-us/windows/win32/api/dispatcherqueue/nf-dispatcherqueue-createdispatcherqueuecontroller
SYSTEM = frozenset('''advapi32 bcrypt bcryptprimitives cfgmgr32 combase comctl32 comdlg32 coremessaging crypt32 cryptbase cryptsp dlgcore dnsapi dwmapi dcomp d3d11 d3d12 dxgi dxguid gdi32 gdi32full hid imm32 iphlpapi kernel32 kernelbase mf mfplat mfreadwrite mmdevapi mpr msimg32 mswsock ncrypt netapi32 normaliz ntdll ole32 oleaut32 opengl32 powrprof propsys psapi rpcrt4 secur32 setupapi shell32 shcore shlwapi sppc sspicli user32 userenv uxtheme version windowscodecs winhttp wininet winmm winspool wintrust wldap32 ws2_32 wtsapi32'''.split())
CRT = frozenset(['ucrtbase','vcruntime140','vcruntime140_1','msvcp140','msvcp140_1','msvcp140_2'])

def dlls(output):
    names = {m.lower() for m in re.findall(r'^\s*([a-zA-Z0-9._-]+\.dll)\s*$', output, flags=re.MULTILINE | re.IGNORECASE)}
    if not names:
        raise ValueError('no DLL names parsed from dumpbin report; investigate before release')
    return names

def verify(dependents, imports):
    names = dlls(dependents) | dlls(imports)
    unknown = {n for n in names if n[:-4] not in SYSTEM | CRT and not re.fullmatch(r'(?:api-ms-win|ext-ms-win)-[a-z0-9-]+\.dll', n)}
    if unknown:
        raise ValueError(f'Unreviewed PE imports: {sorted(unknown)}; do not package')
    return sorted(names)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dependents',type=Path,required=True)
    p.add_argument('--imports',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    names=verify(args.dependents.read_text(encoding='utf-8-sig'),args.imports.read_text(encoding='utf-8-sig'))
    args.out.write_text('\n'.join(names)+'\n',encoding='utf-8')
    print('Reviewed PE imports:', ', '.join(names))

if __name__=='__main__': main()
