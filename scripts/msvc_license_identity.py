"""Exact installed VS edition and original bounded REDIST list identity.
Facts only: no product key, raw path, proprietary list body or legal approval.
"""
import hashlib,json,re,subprocess
from pathlib import Path

EDITIONS={'Enterprise','Professional','Community','BuildTools'}
LIBS={'libcmt.lib','libcpmt.lib','libvcruntime.lib','libucrt.lib','msvcrt.lib','vcruntime.lib'}
VERSION=re.compile(r'\d{1,5}(?:\.\d{1,6}){1,4}')
NAMES={'redist.txt','other-dist.txt'}
VS_ARGS=['-latest','-products','*','-version','[17.0,18.0)','-requires',
         'Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-format','json','-utf8']

def require(ok):
    if not ok:raise ValueError('MSVC_LICENSE_IDENTITY_REFUSED')

def project(rows,vs,compiler):
    require(isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict))
    row=rows[0];product=row.get('productId','');prefix='Microsoft.VisualStudio.Product.'
    edition=product.removeprefix(prefix);version=row.get('installationVersion','')
    display=row.get('catalog',{}).get('productDisplayVersion','')
    require(product==prefix+edition and edition in EDITIONS and
            VERSION.fullmatch(version) and VERSION.fullmatch(compiler.name) and
            (not display or VERSION.fullmatch(display)) and row.get('isComplete') is True and
            not row.get('isPrerelease',False) and Path(row['installationPath']).resolve()==vs and
            compiler.parent==vs/'VC/Tools/MSVC')
    files=[]
    for base in (vs,vs/'VC',compiler):
        if not base.is_dir():continue
        for path in sorted(base.iterdir()):
            if path.name.casefold() not in NAMES:continue
            require(path.resolve()==path and path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=1024*1024)
            raw=path.read_bytes()
            if raw.startswith((b'\xff\xfe',b'\xfe\xff')):body=raw.decode('utf-16')
            else:body=raw.decode('utf-8-sig',errors='replace')
            files.append({'relative_path':path.relative_to(vs).as_posix(),'size':len(raw),
                'sha256':hashlib.sha256(raw).hexdigest(),
                'mentioned_static_libraries':sorted({name for name in LIBS if re.search(r'(?i)\b'+re.escape(name)+r'\b',body)})})
    return checked({'edition':edition,'installation_version':version,'product_display_version':display,
        'compiler_default_version':compiler.name,'installed_lists':files})

def checked(value):
    keys={'edition','installation_version','product_display_version','compiler_default_version','installed_lists'}
    require(isinstance(value,dict) and set(value)==keys and value['edition'] in EDITIONS and
            VERSION.fullmatch(value['installation_version']) and VERSION.fullmatch(value['compiler_default_version']) and
            (not value['product_display_version'] or VERSION.fullmatch(value['product_display_version'])) and
            isinstance(value['installed_lists'],list) and len(value['installed_lists'])<=6)
    seen=set()
    for row in value['installed_lists']:
        require(isinstance(row,dict) and set(row)=={'relative_path','size','sha256','mentioned_static_libraries'})
        path=row['relative_path'];parts=path.split('/')
        require(path.casefold() not in seen and parts[-1].casefold() in NAMES and
                parts[:-1] in ([],['VC'],['VC','Tools','MSVC',value['compiler_default_version']]) and
                isinstance(row['size'],int) and 0<row['size']<=1024*1024 and re.fullmatch(r'[a-f0-9]{64}',row['sha256']) and
                isinstance(row['mentioned_static_libraries'],list) and sorted(set(row['mentioned_static_libraries']))==row['mentioned_static_libraries'] and
                set(row['mentioned_static_libraries'])<=LIBS)
        seen.add(path.casefold())
    return value

def observe(vswhere,vs,compiler,env):
    raw=subprocess.check_output([str(vswhere),*VS_ARGS],env=env,timeout=30)
    require(0<len(raw)<=1024*1024)
    return project(json.loads(raw.decode('utf-8-sig')),vs.resolve(),compiler.resolve())
