"""Generate *inert*, read-only-inspection fixtures: no File or execution sequence tables or installer actions."""
import argparse, ctypes, sys
from pathlib import Path
from ctypes import wintypes

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("out",type=Path);out=parser.parse_args().out
    if sys.platform!="win32":raise RuntimeError("native MSI database API required")
    out.mkdir(exist_ok=False); ms=ctypes.WinDLL("msi");dw=ctypes.c_uint32;pw=ctypes.c_wchar_p
    def fn(name,result,*args):
        f=getattr(ms,name);f.argtypes=args;f.restype=result;return f
    op=fn('MsiOpenDatabaseW',dw,pw,ctypes.c_void_p,ctypes.POINTER(dw)); close=fn('MsiCloseHandle',dw,dw)
    view=fn('MsiDatabaseOpenViewW',dw,dw,pw,ctypes.POINTER(dw)); execute=fn('MsiViewExecute',dw,dw,dw); commit=fn('MsiDatabaseCommit',dw,dw)
    summary=fn('MsiGetSummaryInformationW',dw,dw,pw,dw,ctypes.POINTER(dw));set_prop=fn('MsiSummaryInfoSetPropertyW',dw,dw,dw,dw,ctypes.c_int,ctypes.c_void_p,pw);persist=fn('MsiSummaryInfoPersist',dw,dw)
    def ok(value):
        if value!=0:raise OSError(value,'MSI fixture operation failed')
    def sql(db,q):
        v=dw();ok(view(db,q,ctypes.byref(v)))
        try:ok(execute(v,0))
        finally:close(v)
    for variant in ('good','wrong-family','wrong-product','wrong-company','wrong-arch','per-machine','dual-scope','needs-elevation','no-wordcount'):
        db=dw();ok(op(str(out/(variant+'.msi')),ctypes.c_void_p(3),ctypes.byref(db)))
        try:
            sql(db,'CREATE TABLE `Property` (`Property` CHAR(72) NOT NULL, `Value` CHAR(255) NOT NULL PRIMARY KEY `Property`)')
            rows={'ProductName':'Relayhush','Manufacturer':'Relayhush','ProductVersion':'0.2.1','UpgradeCode':'{AC98289C-74C5-430D-9423-E55D033B0913}'}
            if variant=='wrong-family':rows['UpgradeCode']='{2EC58512-95DB-440C-B391-C8BBCEBDB416}'
            if variant=='wrong-product':rows['ProductName']='Fixture'
            if variant=='wrong-company':rows['Manufacturer']='Fixture'
            if variant=='per-machine':rows['ALLUSERS']='1'
            if variant=='dual-scope':rows['ALLUSERS']='2'
            for key,value in rows.items():sql(db,f"INSERT INTO `Property` (`Property`,`Value`) VALUES ('{key}','{value}')")
            info=dw();ok(summary(db,None,2,ctypes.byref(info)))
            try:
                ok(set_prop(info,7,30,0,None,('Intel' if variant=='wrong-arch' else 'x64')+';1033'))
                if variant!='no-wordcount':ok(set_prop(info,15,3,2 if variant=='needs-elevation' else 10,None,None))
                ok(persist(info))
            finally:close(info)
            ok(commit(db))
        finally:close(db)
    (out/'not-msi.msi').write_text('not a database',encoding='ascii')
if __name__=='__main__':main()
