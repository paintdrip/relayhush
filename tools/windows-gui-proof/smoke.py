#!/usr/bin/env python3
"""One-pass Windows-hosted sign-in window proof; never read screen/other-window pixels."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import uuid
import zlib


def require(value, message):
    if not value:
        raise RuntimeError(message)


require(sys.platform == 'win32' and c.sizeof(c.c_void_p) == 8 and
        os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RELAYHUSH_GUI_LAB') == '1' and
        os.environ.get('RUNNER_OS') == 'Windows', 'isolated hosted x64 lab only')
ROOT = Path(os.environ['RELAYHUSH_GUI_LAB_ROOT']).resolve(strict=True)
RUNNER = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
require(ROOT.parent == RUNNER and ROOT.name.startswith('relayhush-gui-proof-'), 'unexpected lab root')
APP = (ROOT / 'app').resolve(strict=True)
EXE = APP / 'relayhush-desktop.exe'
USER = c.WinDLL('user32', use_last_error=True)
GDI = c.WinDLL('gdi32', use_last_error=True)
KERNEL = c.WinDLL('kernel32', use_last_error=True)


def bind(dll, name, args, rest):
    fn = getattr(dll, name); fn.argtypes = args; fn.restype = rest
    return fn


open_process = bind(KERNEL, 'OpenProcess', [w.DWORD, w.BOOL, w.DWORD], w.HANDLE)
close_handle = bind(KERNEL, 'CloseHandle', [w.HANDLE], w.BOOL)
query_path = bind(KERNEL, 'QueryFullProcessImageNameW', [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)], w.BOOL)
modules = bind(KERNEL, 'K32EnumProcessModulesEx', [w.HANDLE, c.POINTER(w.HMODULE), w.DWORD, c.POINTER(w.DWORD), w.DWORD], w.BOOL)
module_path = bind(KERNEL, 'K32GetModuleFileNameExW', [w.HANDLE, w.HMODULE, w.LPWSTR, w.DWORD], w.DWORD)
window_pid = bind(USER, 'GetWindowThreadProcessId', [w.HWND, c.POINTER(w.DWORD)], w.DWORD)
is_visible = bind(USER, 'IsWindowVisible', [w.HWND], w.BOOL)
get_title = bind(USER, 'GetWindowTextW', [w.HWND, w.LPWSTR, c.c_int], c.c_int)
get_rect = bind(USER, 'GetClientRect', [w.HWND, c.POINTER(w.RECT)], w.BOOL)
CALLBACK = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
enum_windows = bind(USER, 'EnumWindows', [CALLBACK, w.LPARAM], w.BOOL)


def samepath(left, right):
    return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve()))


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_module_set(pid, require_app_exe=True):
    manifest = {}
    for line in (ROOT / 'dll-sha256.tsv').read_text(encoding='ascii').splitlines():
        name, digest, package = line.split('\t')
        require(name.lower() not in manifest, 'duplicate DLL name')
        manifest[name.lower()] = (digest, package)
    proc = open_process(0x0400 | 0x0010 | 0x1000, False, pid)
    require(proc, 'cannot inspect own process')
    found = set()
    try:
        if require_app_exe:
            buf = c.create_unicode_buffer(32768); size = w.DWORD(len(buf))
            require(query_path(proc, 0, buf, c.byref(size)) and samepath(buf.value, EXE), 'unexpected target executable')
        arr = (w.HMODULE * 2048)(); needed = w.DWORD()
        require(modules(proc, arr, c.sizeof(arr), c.byref(needed), 3) and needed.value <= c.sizeof(arr), 'module enumeration failed')
        for handle in arr[:needed.value//c.sizeof(w.HMODULE)]:
            buf = c.create_unicode_buffer(32768)
            n = module_path(proc, handle, buf, len(buf)); require(0 < n < len(buf), 'module path failed')
            path = Path(buf.value); name = path.name.lower()
            if name in manifest:
                # Any matching known module must come from the lab, not a system or foreign folder.
                require(samepath(path.parent, APP), 'reviewed module resolved outside lab: '+name)
                digest, package = manifest[name]
                require(sha(path) == digest, 'loaded DLL hash mismatch: '+name)
                found.add(name)
                print(f'LOADED_VERIFIED_MODULE {name} sha256={digest} package={package}')
        require({'opengl32.dll','libgallium_wgl.dll'} <= found, 'both paired Mesa DLLs not actually loaded')
        print(f'LOADED_MESA_MODULES_VERIFIED {len(found)}')
    finally:
        close_handle(proc)


def own_window(pid, hwnd):
    p = w.DWORD(); title = c.create_unicode_buffer(64)
    return (hwnd and window_pid(hwnd, c.byref(p)) and p.value == pid and is_visible(hwnd)
            and get_title(hwnd, title, len(title)) and title.value == 'Relayhush')


def find_window(pid):
    found=[]
    @CALLBACK
    def collect(hwnd, unused):
        if own_window(pid, hwnd): found.append(hwnd)
        return True
    enum_windows(collect, 0)
    require(len(found) <= 1, 'ambiguous own window')
    return found[0] if found else None


class PFD(c.Structure):
    _fields_ = [('size', w.WORD), ('version', w.WORD), ('flags', w.DWORD)] + [(n,c.c_ubyte) for n in ('pixel','color','red','redshift','green','greenshift','blue','blueshift','alpha','alphashift','accum','accumred','accumgreen','accumblue','accumalpha','depth','stencil','aux','layer','reserved')] + [('mask',w.DWORD),('visible',w.DWORD),('damage',w.DWORD)]


def probe():
    # Separate, owned, hidden scratch HWND and actual WGL context from the exact Mesa DLLs.
    cookie = os.add_dll_directory(str(APP))
    gl = c.WinDLL(str(APP/'opengl32.dll'), use_last_error=True)
    create = bind(USER,'CreateWindowExW',[w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,c.c_int,c.c_int,c.c_int,c.c_int,w.HWND,w.HMENU,w.HINSTANCE,c.c_void_p],w.HWND)
    destroy = bind(USER,'DestroyWindow',[w.HWND],w.BOOL)
    getdc = bind(USER,'GetDC',[w.HWND],w.HDC)
    release = bind(USER,'ReleaseDC',[w.HWND,w.HDC],c.c_int)
    try:
        choose = bind(gl,'wglChoosePixelFormat',[w.HDC,c.POINTER(PFD)],c.c_int)
        setformat = bind(gl,'wglSetPixelFormat',[w.HDC,c.c_int,c.POINTER(PFD)],w.BOOL)
    except AttributeError:
        choose = bind(GDI,'ChoosePixelFormat',[w.HDC,c.POINTER(PFD)],c.c_int)
        setformat = bind(GDI,'SetPixelFormat',[w.HDC,c.c_int,c.POINTER(PFD)],w.BOOL)
    make = bind(gl,'wglMakeCurrent',[w.HDC,w.HANDLE],w.BOOL)
    newcontext = bind(gl,'wglCreateContext',[w.HDC],w.HANDLE)
    delete = bind(gl,'wglDeleteContext',[w.HANDLE],w.BOOL)
    string = bind(gl,'glGetString',[w.UINT],c.c_char_p)
    hwnd = create(0,'STATIC','Relayhush WGL test',0x80000000,0,0,128,128,None,None,None,None)
    require(hwnd,'probe HWND create failed'); dc=None; ctx=None
    try:
        dc=getdc(hwnd);require(dc,'probe device context failed')
        fmt=PFD();fmt.size=c.sizeof(PFD);fmt.version=1;fmt.flags=0x25;fmt.color=32;fmt.depth=24
        index=choose(dc,c.byref(fmt));require(index > 0 and setformat(dc,index,c.byref(fmt)),'probe pixel format failed')
        ctx=newcontext(dc);require(ctx and make(dc,ctx),'probe WGL context failed')
        values={k:(string(v) or b'').decode('ascii','replace') for k,v in [('VENDOR',0x1F00),('RENDERER',0x1F01),('VERSION',0x1F02)]}
        require('llvmpipe' in values['RENDERER'].lower() and int(values['VERSION'].split('.')[0]) >= 2, 'expected OpenGL software renderer not obtained')
        verify_module_set(os.getpid(),require_app_exe=False)
        for k,v in values.items():print(f'PROBE_GL_{k}={v}')
    finally:
        if ctx: make(None,None);delete(ctx)
        if dc: release(hwnd,dc)
        destroy(hwnd);cookie.close()


class BITMAPINFOHEADER(c.Structure):
    _fields_=[('size',w.DWORD),('width',w.LONG),('height',w.LONG),('planes',w.WORD),('bitcount',w.WORD),('compression',w.DWORD),('image_size',w.DWORD),('xppm',w.LONG),('yppm',w.LONG),('used',w.DWORD),('important',w.DWORD)]


def png(rgb,width,height,path):
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    scan=b''.join(b'\0'+rgb[y*width*3:(y+1)*width*3] for y in range(height))
    temporary=path.with_suffix('.tmp')
    temporary.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scan,6))+chunk(b'IEND',b''))
    temporary.replace(path)


def capture(pid, hwnd, output):
    # No GetDesktopWindow, screen DC BitBlt, screen coordinates, or any fallback.
    require(output.parent.resolve()==(ROOT/'capture').resolve(),'capture output outside lab')
    verify_module_set(pid)
    require(own_window(pid,hwnd),'capture target is not exact owned visible HWND')
    rect=w.RECT();require(get_rect(hwnd,c.byref(rect)),'client geometry unavailable')
    width,height=rect.right-rect.left,rect.bottom-rect.top
    require(300<=width<=2400 and 300<=height<=1800,'unexpected client geometry')
    mem=bind(GDI,'CreateCompatibleDC',[w.HDC],w.HDC)(None);require(mem,'memory DC failed')
    delete_dc=bind(GDI,'DeleteDC',[w.HDC],w.BOOL)
    delete_obj=bind(GDI,'DeleteObject',[w.HANDLE],w.BOOL)
    select=bind(GDI,'SelectObject',[w.HDC,w.HANDLE],w.HANDLE)
    create_dib=bind(GDI,'CreateDIBSection',[w.HDC,c.c_void_p,w.UINT,c.POINTER(c.c_void_p),w.HANDLE,w.DWORD],w.HBITMAP)
    printwindow=bind(USER,'PrintWindow',[w.HWND,w.HDC,w.UINT],w.BOOL)
    info=BITMAPINFOHEADER();info.size=c.sizeof(info);info.width=width;info.height=-height;info.planes=1;info.bitcount=32
    ptr=c.c_void_p();bitmap=None;previous=None
    try:
        bitmap=create_dib(mem,c.byref(info),0,c.byref(ptr),None,0);require(bitmap and ptr,'DIB failed')
        previous=select(mem,bitmap);require(previous,'select memory bitmap failed')
        require(own_window(pid,hwnd),'window ownership changed before capture')
        # PW_CLIENTONLY|PW_RENDERFULLCONTENT; target application owns all output pixels.
        require(printwindow(hwnd,mem,3),'owned-window PrintWindow unsupported')
        require(own_window(pid,hwnd),'window ownership changed during capture')
        raw=c.string_at(ptr,width*height*4)
        colors=set();mint=dark=0
        for y in range(10,height-10,4):
            for x in range(10,width-10,4):
                b,g,r,_=raw[(y*width+x)*4:(y*width+x)*4+4]
                colors.add((r,g,b));mint+=g>r+22 and g>100 and b>r+5;dark+=max(r,g,b)<65
        require(len(colors)>=30 and mint>=10 and dark>=100,'capture did not show recognizable native palette; no image retained')
        rgb=bytearray(width*height*3);rgb[0::3]=raw[2::4];rgb[1::3]=raw[1::4];rgb[2::3]=raw[0::4]
        png(rgb,width,height,output)
        print(f'OWNED_CLIENT_PNG {width}x{height} sha256={sha(output)}')
    finally:
        if previous:select(mem,previous)
        if bitmap:delete_obj(bitmap)
        delete_dc(mem)


def known_roaming():
    shell=c.WinDLL('shell32');ole=c.WinDLL('ole32')
    get=bind(shell,'SHGetKnownFolderPath',[c.c_void_p,w.DWORD,w.HANDLE,c.POINTER(c.c_void_p)],c.c_long)
    free=bind(ole,'CoTaskMemFree',[c.c_void_p],None)
    guid=(c.c_ubyte*16).from_buffer_copy(uuid.UUID('3EB685DB-65F9-4CF6-A03A-E3EF65729F3D').bytes_le)
    result=c.c_void_p();require(get(c.byref(guid),0,None,c.byref(result))==0 and result,'roaming app data unavailable')
    try:return Path(c.wstring_at(result)).resolve()
    finally:free(result)


def main():
    require(EXE.is_file(),'test executable missing')
    env={k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_') or k in ('RELAYHUSH_GUI_LAB','RELAYHUSH_GUI_LAB_ROOT')}
    env.update(GALLIUM_DRIVER='llvmpipe',LIBGL_ALWAYS_SOFTWARE='true',GLUTIN_WGL_OPENGL_DLL=str(APP/'opengl32.dll'),HTTP_PROXY='http://127.0.0.1:9',HTTPS_PROXY='http://127.0.0.1:9',ALL_PROXY='http://127.0.0.1:9',NO_PROXY='127.0.0.1,localhost')
    env['PATH']=str(APP)+';'+env['PATH']
    require('native voice compiled: false' in subprocess.check_output([EXE,'--self-check'],cwd=APP,env=env,text=True,timeout=10),'unexpected executable flavor')
    print(f'TEXT_ONLY_PE_SHA256 {sha(EXE)}')
    script=str(Path(__file__).resolve())
    try:
        probe_code=subprocess.run([sys.executable,script,'--probe'],cwd=APP,env=env,timeout=20).returncode
    except subprocess.TimeoutExpired:
        probe_code=124
    print(f'WGL_PROBE_EXIT {probe_code}')
    profile=known_roaming()/'Relayhush'
    require(samepath(profile.parent,os.environ['APPDATA']) and not profile.exists(),'runner synthetic profile must be new')
    profile.mkdir();(profile/'data').mkdir()
    (profile/'data'/'app.ron').write_text('{"relayhush-preferences-v1":"(language:English,check_updates_on_startup:false,dark_theme:true)"}',encoding='utf-8')
    out=ROOT/'capture';out.mkdir()
    proc=None
    try:
        with open(ROOT/'app-stderr.log','wb') as err:
            proc=subprocess.Popen([EXE],cwd=APP,env=env,stdout=subprocess.DEVNULL,stderr=err)
        hwnd=None
        for _ in range(100):
            if proc.poll() is not None:break
            hwnd=find_window(proc.pid)
            if hwnd:break
            time.sleep(.2)
        if not hwnd or proc.poll() is not None:
            error=(ROOT/'app-stderr.log').read_text(errors='replace')[-1200:]
            for s in [str(ROOT),str(Path(os.environ['GITHUB_WORKSPACE']))]:error=error.replace(s,'[lab]')
            print('GUI_START_DIAGNOSTIC',error, 'exit=',proc.poll())
            raise RuntimeError('real app did not create its visible HWND')
        time.sleep(2);require(proc.poll() is None and own_window(proc.pid,hwnd),'real GUI did not stay visible')
        verify_module_set(proc.pid)
        rect=w.RECT();require(get_rect(hwnd,c.byref(rect)),'window geometry unavailable')
        print(f'OWNED_RELAYHUSH_HWND_VISIBLE pid={proc.pid} hwnd={int(hwnd)} client={rect.right}x{rect.bottom}')
        try:
            capture_result=subprocess.run([sys.executable,script,'--capture',str(proc.pid),str(int(hwnd)),str(out/'windows-signin.png')],cwd=APP,env=env,timeout=20)
            if capture_result.returncode!=0:print('OWNED_WINDOW_CAPTURE_NOT_VERIFIED; no PNG retained')
        except subprocess.TimeoutExpired:print('OWNED_WINDOW_CAPTURE_TIMEOUT; no fallback')
        require(probe_code==0,'owned HWND present but independent renderer context not verified')
        print('WINDOWS_GUI_SMOKE_OWN_HWND_AND_TEST_MESA_PROBE_PASS')
    finally:
        if proc and proc.poll() is None:
            proc.terminate();proc.wait(timeout=10)
        shutil.rmtree(profile)


if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1]=='--probe':probe()
    elif len(sys.argv)==5 and sys.argv[1]=='--capture':capture(int(sys.argv[2]),int(sys.argv[3]),Path(sys.argv[4]))
    elif len(sys.argv)==1:main()
    else:raise SystemExit('invalid lab invocation')
