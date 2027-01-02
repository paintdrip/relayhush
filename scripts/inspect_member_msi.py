#!/usr/bin/env python3
"""Read-only inspection of actual MSI identity and every embedded Binary stream."""
import argparse, ctypes as C, hashlib, json, sys
from pathlib import Path

def require(c,m):
    if not c:raise ValueError(m)

def check(code):require(code==0,'MSI read-only API error '+str(code))

def inspect(path,*,include_icon=False,_icon_only=False):
    require(sys.platform=='win32','Windows Installer API required');api=C.WinDLL('msi.dll');U=C.c_uint;P=C.POINTER(U);W=C.c_wchar_p
    def fn(name,args):
        f=getattr(api,name);f.argtypes=args;f.restype=U;return f
    op=fn('MsiOpenDatabaseW',[W,W,P]);close=fn('MsiCloseHandle',[U]);view=fn('MsiDatabaseOpenViewW',[U,W,P]);execute=fn('MsiViewExecute',[U,U]);fetch=fn('MsiViewFetch',[U,P]);string=fn('MsiRecordGetStringW',[U,U,W,P]);stream=fn('MsiRecordReadStream',[U,U,C.c_void_p,P]);summ=fn('MsiGetSummaryInformationW',[U,W,U,P]);prop=fn('MsiSummaryInfoGetPropertyW',[U,U,P,C.POINTER(C.c_int),C.c_void_p,W,P]);h=U();check(op(str(path),None,C.byref(h)))
    def text(rec,i):
        n=U(1);buf=C.create_unicode_buffer(1);code=string(rec,i,buf,C.byref(n));require(code in (0,234),'MSI string failed');require(n.value<=65536,'MSI string too long');n=U(n.value+1);buf=C.create_unicode_buffer(n.value);check(string(rec,i,buf,C.byref(n)));return buf.value
    def rows(sql,n,binary=False):
        v=U();check(view(h,sql,C.byref(v)));out=[]
        try:
            check(execute(v,0))
            while True:
                rec=U();code=fetch(v,C.byref(rec));
                if code==259:break
                check(code)
                try:
                    row=[text(rec,i) for i in range(1,n+1)]
                    if binary:
                        digest=hashlib.sha256();size=0
                        while True:
                            block=C.create_string_buffer(65536);num=U(len(block));check(stream(rec,n+1,block,C.byref(num)))
                            if not num.value:break
                            size+=num.value;require(size<=16*1024*1024,'MSI embedded stream oversized');digest.update(block.raw[:num.value])
                        row.append({'size':size,'sha256':digest.hexdigest()})
                    out.append(row);require(len(out)<=15000,'MSI row limit')
                finally:close(rec)
        finally:close(v)
        return out
    try:
        names={r[0] for r in rows('SELECT `Name` FROM `_Tables`',1)}
        def icon_streams():
            icons=rows('SELECT `Name`,`Data` FROM `Icon`',1,True) if 'Icon' in names else []
            require(len(icons)==len({r[0] for r in icons}),'duplicate MSI icon stream name')
            return dict(icons)
        if _icon_only:
            props=dict(rows('SELECT `Property`,`Value` FROM `Property`',2))
            return {'tables':sorted(names),'properties':{'ARPPRODUCTICON':props.get('ARPPRODUCTICON')},'icon_streams':icon_streams()}
        props=dict(rows('SELECT `Property`,`Value` FROM `Property`',2));dirs=rows('SELECT `Directory`,`Directory_Parent`,`DefaultDir` FROM `Directory`',3)
        actions=rows('SELECT `Action`,`Type`,`Source`,`Target` FROM `CustomAction`',4);files=rows('SELECT `File`,`FileName` FROM `File`',2)
        embedded=dict(rows('SELECT `Name`,`Data` FROM `Binary`',1,True)) if 'Binary' in names else {}
        custom_names={row[0] for row in actions}
        launch_controls=[row for row in rows('SELECT `Dialog_`,`Control_`,`Event`,`Argument`,`Condition` FROM `ControlEvent`',5) if row[2] in {'DoAction','MsiLaunchApp'}]
        scheduled=[[table,*row] for table in sorted(names & {'InstallExecuteSequence','InstallUISequence','AdminExecuteSequence','AdminUISequence','AdvtExecuteSequence'}) for row in rows('SELECT `Action`,`Condition` FROM `'+table+'`',2) if row[0] in custom_names]
        launch_conditions=rows('SELECT `Condition`,`Description` FROM `LaunchCondition`',2) if 'LaunchCondition' in names else []
        terms_events=[row for row in rows('SELECT `Dialog_`,`Control_`,`Event`,`Argument`,`Condition`,`Ordering` FROM `ControlEvent`',6) if row[:2]==['MemberWelcome','Install']]
        controls={r[0]:r[1:] for r in rows("SELECT `Control`,`Text`,`Attributes` FROM `Control` WHERE `Dialog_` = 'MemberWelcome'",3)}
        defaults=rows("SELECT `Control_Default` FROM `Dialog` WHERE `Dialog` = 'MemberWelcome'",1)
        terms_control={'label':controls['Install'][0],'body':controls['Detail'][0],'attributes':int(controls['Install'][1]),
                       'default':defaults[0][0]} if 'Install' in controls and 'Detail' in controls and len(defaults)==1 else {}
        terms_sequence={table:[row for row in rows('SELECT `Action`,`Condition`,`Sequence` FROM `'+table+'`',3) if row[0]=='LaunchConditions'] for table in ('InstallExecuteSequence','InstallUISequence') if table in names}
        media=rows('SELECT `Cabinet` FROM `Media`',1);s=U();check(summ(h,None,0,C.byref(s)))
        try:
            def summary(i):
                typ=U();val=C.c_int();buf=C.create_unicode_buffer(1024);n=U(1024);check(prop(s,i,C.byref(typ),C.byref(val),None,buf,C.byref(n)));return val.value if typ.value in (2,3) else buf.value
            summarydata={'template':summary(7),'word_count':summary(15),'page_count':summary(14)}
        finally:close(s)
        result={'properties':props,'directories':dirs,'actions':sorted(actions),'launch_controls':sorted(launch_controls),'scheduled_custom_actions':sorted(scheduled),'files':files,'binary_streams':embedded,'media':media,'summary':summarydata,'tables':sorted(names),'launch_conditions':launch_conditions,'terms_events':terms_events,'terms_control':terms_control,'terms_sequence':terms_sequence}
        if include_icon:result['icon_streams']=icon_streams()
        return result
    finally:close(h)

def expected_terms():
    guide=(Path(__file__).resolve().parents[1]/'docs/WINDOWS-NATIVE-PREVIEW.md').read_text(encoding='utf-8')
    text=guide.split('<!-- binary-terms:start -->',1)[1].split('<!-- binary-terms:end -->',1)[0].strip()
    require(text==(Path(__file__).resolve().parents[1]/'crates/desktop/src/windows_binary_terms.txt').read_text(encoding='ascii').strip(),'binary agreement source and package guide differ')
    return text

def verify_terms(data):
    props=data['properties'];require(props.get('MEMBER_BINARY_TERMS')=='0' and
        'MEMBER_BINARY_TERMS' in props.get('SecureCustomProperties','').split(';'),'MSI assent must be explicit, secure and off by default')
    require('Installed OR MEMBER_BINARY_TERMS = "1"' in {row[0] for row in data['launch_conditions']},'MSI absent required assent launch condition')
    seq=data['terms_sequence'];execute=seq.get('InstallExecuteSequence',[])
    require(not seq.get('InstallUISequence') and len(execute)==1 and execute[0][0]=='LaunchConditions' and
            execute[0][1] in ('','1') and int(execute[0][2])>0,'MSI assent must be evaluated after UI and in silent execute sequence')
    require(sorted(data['terms_events'])==sorted([['MemberWelcome','Install','[MEMBER_BINARY_TERMS]','1','1','1'],
                       ['MemberWelcome','Install','EndDialog','Return','1','2']]),'MSI affirmative button must commit terms before continuing')
    control=data['terms_control'];require(control.get('label')=='Agree & Install' and control.get('body','').replace('\r\n','\n')==expected_terms() and
        control.get('default')=='Cancel','MSI exact terms or non-accepting default missing')

def _verify_common(data,proof,*,version,product_code,allow_exact_icon=False):
    verify_terms(data)
    p=data['properties'];require(p.get('ProductName')=='Relayhush' and p.get('Manufacturer')=='Relayhush' and p.get('ProductVersion')==version and p.get('UpgradeCode','').lower()=='{ac98289c-74c5-430d-9423-e55d033b0913}' and p.get('ProductCode','').lower()==product_code and not p.get('ALLUSERS'),'MSI exact per-user product identity mismatch')
    s=data['summary'];require(s['template'].lower()=='x64;1033' and s['word_count']&10==10 and s['page_count']>=500,'MSI architecture or LUA summary mismatch')
    require(any(r[0]=='installFolder' and r[1]=='LocalAppDataFolder' and r[2].split('|')[-1]=='Relayhush Program' for r in data['directories']),'MSI install path mismatch')
    require(any(r[0]=='clientexe' and r[1].split('|')[-1]=='relayhush-desktop.exe' for r in data['files']) and not any(r[1].split('|')[-1].lower().endswith(('.dll','.exe')) and r[0]!='clientexe' for r in data['files']),'MSI unexpected executable')
    require(data['binary_streams']==proof['binary_streams']=={},'first-party member MSI must have zero embedded Binary streams')
    require(any(r[0]=='LaunchClient' and r[1]=='210' and r[2]=='clientexe' and not r[3] for r in data['actions']) and not any(r[0]=='FixtureAbort' for r in data['actions']),'MSI unexpected launch identity or fixture fault')
    require(sorted(data['actions'])==proof['custom_actions']==[['LaunchClient','210','clientexe','']],'only first-party installed file launch is permitted')
    require(data['scheduled_custom_actions']==[],'automatic MSI custom-action scheduling forbidden')
    require(data['launch_controls']==[['MemberFinish','Finish','DoAction','LaunchClient','MEMBER_LAUNCH = 1 AND NOT Installed']],'client launch must require the optional interactive Finish checkbox')
    banned={'ServiceInstall','ServiceControl','RemoveRegistry','Environment','IniFile','MoveFile','Icon','MsiEmbeddedChainer'}
    if allow_exact_icon:banned.remove('Icon')
    require(all(row[0].startswith('#') for row in data['media']) and not banned.intersection(data['tables']),'MSI unsupported install behavior')


def verify(data,proof):
    # Historical .0 API/CLI remains exact and refuses Icon as before.
    _verify_common(data,proof,version='0.2.0',product_code='{c13d2f84-951a-5473-ab63-a9ced515d518}')


def inspect_icon_only(path):
    """Read the same actual MSI icon stream without asserting any product scope."""
    return inspect(path,_icon_only=True)


def verify_v021_icon(data):
    from v021_installer_preflight import ICON
    # The current product authors a single first-party Icon. Never remove the
    # table blindly or allow unknown streams merely because they are icons.
    require('Icon' in data['tables'] and data['properties'].get('ARPPRODUCTICON')=='Relayhush.ico' and
            data.get('icon_streams')=={'Relayhush.ico':ICON},'MSI exact first-party icon stream mismatch')


def verify_v021(data,proof):
    from v021_installer_preflight import PRODUCT_CODE
    verify_v021_icon(data)
    _verify_common(data,proof,version='0.2.1',product_code=PRODUCT_CODE,allow_exact_icon=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--msi',type=Path,required=True);p.add_argument('--proof',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();d=inspect(a.msi);verify(d,json.loads(a.proof.read_text(encoding='utf-8-sig')))
    with a.output.open('x',encoding='utf-8') as f:json.dump(d,f,sort_keys=True,indent=2)
