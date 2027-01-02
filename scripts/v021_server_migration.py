#!/usr/bin/env python3
"""Synthetic, exact-source Linux server migration. No deployment or data export."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import tomllib
import zlib

ROOT=Path(__file__).resolve().parents[1]
OLD='0c50f5da0ffff5f65174d32a9fc7f5f063bcb784'
OLD_TREE='1ecbe06fb8d4cc392b46576cd25b09f47150e605'
NEW='fcde0dd876de8e903a91bff33a4ef3dd608128fb'
NEW_TREE='846c0bb5846abd16cb7798d005db50f0ba755a09'
BRANCH='refs/heads/diagnostic/v021-server-migration-fcde0dd'
TARGET='x86_64-unknown-linux-gnu'
TOOLCHAIN='1.101.0'
RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'
URL='https://github.com/paintdrip/relayhush.git'
FILES={'scripts/v021_server_migration.py','scripts/test_v021_server_migration.py','.github/workflows/v021-server-migration.yml','docs/V021-SERVER-MIGRATION-REHEARSAL.md','AGENTS.md','README.md'}
PHASES={'scope','old_build','new_build','old_seed','backup','upgrade','restart','rollback','readback'}
PHASE='scope'
MAX_REPLY=1_000_000
PIXEL=bytes((18,83,151,255))
WIDTH,HEIGHT=16,12
FAILURE_LABELS=frozenset({
    'anchor response','artifact identity','backup path','backup sidecars',
    'backup timeout','binary readback','cargo pin','cold',
    'command','dirty','distinct accounts','distinct binary',
    'elf','event','event bound','file',
    'finished','fixture original counts','fresh dirs','friend presence',
    'friend response','harness clean','harness exact parent and paths','health',
    'history','host','http scope','identity',
    'image post response','image privacy','image readback','independent copies intact',
    'join response','live consistent backup','migration preserves exact records','modern friend presence online',
    'modern friend presence unknown','new exact storage','new image id','new row counts',
    'old friend presence absent','old history','old message response','old no image read',
    'old no image upload','old no pin','old no presence','old registration response',
    'old token old history','one server','original records persist','outsider anchor refusal',
    'outsider upload','phase','pin denial response','pin owner response',
    'pin summary','pinned context','png crc','png dimensions',
    'png filter','png format','png pixels','png raster bound',
    'png structure','postbackup account absent','presence not persisted','presence privacy',
    'presence response','presence restored','presence state','registration',
    'response bound','response status','restart exact records','restore bytes',
    'restore fresh','rollback exact original','room response','rust pin',
    'server exited','snapshot bound','source','sqlite extended integrity',
    'sqlite integrity','standalone backup','summary bound','token',
    'trace bound','version',
})
class Refused(ValueError):
    def __init__(self,label):
        self.label=label if type(label) is str and label in FAILURE_LABELS else 'unexpected'
        super().__init__(self.label)

def failure_marker(exc,stage):
    code=exc.label if isinstance(exc,Refused) and exc.label in FAILURE_LABELS else (
        'json_error' if isinstance(exc,json.JSONDecodeError) else
        'sqlite_error' if isinstance(exc,sqlite3.Error) else
        'http_error' if isinstance(exc,http.client.HTTPException) else
        'timeout' if isinstance(exc,(TimeoutError,subprocess.TimeoutExpired)) else
        'os_error' if isinstance(exc,OSError) else 'unexpected')
    return 'V021_SERVER_MIGRATION_BLOCKED phase='+ (stage if stage in PHASES else 'scope')+' label='+code.replace(' ','_')

def require(c,code):
    if not c:raise Refused(code)

def phase(name):
    global PHASE
    require(name in PHASES,'phase');PHASE=name

def clean_env(work):
    # Deliberately refuse inherited tokens/media configuration: only ordinary
    # compiler paths and OS environment; public Git/crates reads, never write.
    keep={'PATH','SYSTEMROOT','HOME','USER','LOGNAME','SHELL','LANG','LC_ALL','RUSTUP_HOME'}
    e={k:v for k,v in os.environ.items() if k in keep}
    e.update(HOME=str(work/'home'),CARGO_HOME=str(work/'cargo-home'),RUSTUP_TOOLCHAIN=TOOLCHAIN,
             GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_SYSTEM=os.devnull,GIT_CONFIG_NOSYSTEM='1',
             GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='credential.helper',GIT_CONFIG_VALUE_0='',
             GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never',CARGO_TERM_COLOR='never',
             CARGO_INCREMENTAL='0',CARGO_BUILD_JOBS='4',PYTHONDONTWRITEBYTECODE='1')
    # Rustup is provisioned by the pinned public action, not by an arbitrary
    # user's HOME. Use its explicit root if present, otherwise original runner.
    e['RUSTUP_HOME']=os.environ.get('RUSTUP_HOME',str(Path(os.environ['HOME'])/'.rustup'))
    (work/'home').mkdir(exist_ok=True)
    return e

def command(args,cwd,env,seconds=60,stdout=None,stderr=None):
    proc=subprocess.Popen([str(a) for a in args],cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE if stdout is None else stdout,
                          stderr=subprocess.DEVNULL if stderr is None else stderr,start_new_session=True)
    try:
        out,_=proc.communicate(timeout=seconds)
        require(proc.returncode==0,'command')
        return out
    finally:
        if proc.poll() is None:
            with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)
            proc.wait(timeout=5)

def git(root,env,*args):return command(['git','-C',root,*args],root,env).decode('utf-8','strict').strip()
def exact_source(path,commit,tree,env):
    require(path.resolve()==path and git(path,env,'rev-parse','HEAD')==commit and git(path,env,'rev-parse','HEAD^{tree}')==tree,'source')
    require(not git(path,env,'status','--porcelain','--untracked-files=all','--ignored'),'dirty')

def verify_scope(env,event,head,system,machine):
    expect={'GITHUB_ACTIONS':'true','RUNNER_OS':'Linux','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush',
       'GITHUB_REPOSITORY_ID':'1511597455','GITHUB_REPOSITORY_OWNER_ID':'108071652','GITHUB_ACTOR':'paintdrip','GITHUB_ACTOR_ID':'108071652',
       'GITHUB_TRIGGERING_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REF':BRANCH,'GITHUB_SHA':head,
       'GITHUB_WORKFLOW_SHA':head,'GITHUB_WORKFLOW_REF':'paintdrip/relayhush/.github/workflows/v021-server-migration.yml@'+BRANCH}
    require(system=='linux' and machine=='x86_64' and re.fullmatch('[0-9a-f]{40}',head) and all(env.get(k)==v for k,v in expect.items()),'host')
    require(not any(env.get(k) for k in ('GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL')),'token')
    require(event.get('ref')==BRANCH and event.get('before')=='0'*40 and event.get('after')==head and event.get('created') is True and event.get('forced') is False and event.get('deleted') is False,'event')
    repo=event.get('repository',{});sender=event.get('sender',{})
    require(repo.get('private') is False and repo.get('id')==1511597455 and repo.get('full_name')=='paintdrip/relayhush' and repo.get('owner',{}).get('id')==108071652 and sender.get('id')==108071652,'identity')

def file_pin(path):
    require(path.is_file() and not path.is_symlink() and path.resolve()==path and 0<path.stat().st_size<=100_000_000,'file')
    with path.open('rb') as f:return {'sha256':hashlib.file_digest(f,'sha256').hexdigest(),'size':path.stat().st_size}

def elf_pin(path):
    pin=file_pin(path)
    with path.open('rb') as f:b=f.read(64)
    require(b[:6]==b'\x7fELF\x02\x01' and len(b)==64 and struct.unpack_from('<H',b,18)[0]==62 and struct.unpack_from('<H',b,16)[0] in (2,3),'elf')
    return pin

def trace_check(trace,source,target,version,exe):
    require(0<trace.stat().st_size<=100_000_000,'trace bound');rows=[json.loads(line) for line in trace.read_text(encoding='utf-8').splitlines() if line]
    require(rows[-1]=={'reason':'build-finished','success':True} and sum(row.get('reason')=='build-finished' for row in rows)==1,'finished')
    artifacts=[r for r in rows if r.get('reason')=='compiler-artifact']
    require(artifacts and all(r.get('fresh') is False for r in artifacts),'cold')
    apps=[r for r in artifacts if r.get('target',{}).get('name')=='relayhush-server' and r['target']['kind']==['bin']]
    require(len(apps)==1,'one server');a=apps[0]
    require(a['package_id'].startswith('path+file:') and a['package_id'].endswith('#relayhush-server@'+version) and
            Path(a['target']['src_path']).resolve()==source/'crates/server/src/main.rs' and
            Path(a['manifest_path']).resolve()==source/'crates/server/Cargo.toml' and a['features']==['sfu-gateway'] and
            Path(a['executable']).resolve()==exe and exe.is_relative_to(target),'artifact identity')
    return len(artifacts)

def build(source,commit,tree,version,work,env):
    exact_source(source,commit,tree,env)
    require(tomllib.loads((source/'Cargo.toml').read_text())['workspace']['package']['version']==version,'version')
    target=work/'target';intermediate=work/'build-dir';require(not target.exists() and not intermediate.exists(),'fresh dirs')
    e=env|{'CARGO_HOME':str(work/'registry'),'CARGO_TARGET_DIR':str(target),'CARGO_BUILD_BUILD_DIR':str(intermediate)}
    trace=work/'trace.jsonl'
    with trace.open('xb') as out,(work/'build.stderr').open('xb') as err:
        command(['cargo','build','--locked','--release','--target',TARGET,'-p','relayhush-server','--bin','relayhush-server',
                 '--no-default-features','--features','sfu-gateway','--message-format=json'],source,e,seconds=1000,stdout=out,stderr=err)
    exe=target/TARGET/'release/relayhush-server';count=trace_check(trace,source,target,version,exe)
    exact_source(source,commit,tree,env)
    return exe,{'commit':commit,'tree':tree,'workspace_version':version,'elf':elf_pin(exe),'compiler_artifacts':count}

@contextlib.contextmanager
def running(exe,db,work):
    # Actual server gets only its fresh private SQLite path and an OS-selected
    # loopback listener. No SFU/TURN config, proxy, tokens, or host environment.
    env={'RELAYHUSH_BIND':'127.0.0.1:0','RELAYHUSH_DB':str(db),'LANG':'C.UTF-8'}
    ef=work/'server.stderr'
    with ef.open('xb') as err:
        proc=subprocess.Popen([str(exe)],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=err,start_new_session=True)
        try:
            limit=time.monotonic()+15;port=None
            while time.monotonic()<limit:
                require(proc.poll() is None,'server exited')
                lines=ef.read_bytes()[:4096].splitlines()
                for line in lines:
                    m=re.fullmatch(rb'Relayhush listening locally on 127\.0\.0\.1:(\d{1,5})',line)
                    if m:port=int(m.group(1));break
                if port:
                    try:
                        if request(port,'GET','/health')[0]==200:break
                    except (OSError,http.client.HTTPException):pass
                time.sleep(.05)
            else:raise Refused('health')
            yield port
            require(proc.poll() is None,'server exited')
        finally:
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    with contextlib.suppress(ProcessLookupError):os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait(timeout=5)

def request(port,method,path,token=None,body=None,modern=False):
    require(type(port) is int and 0<port<65536 and path.startswith('/') and not path.startswith('//') and method in ('GET','POST'),'http scope')
    headers={}
    if token:headers['Authorization']='Bearer '+token
    if modern:headers['X-Relayhush-Presence']='1'
    if isinstance(body,bytes):headers['Content-Type']='image/png'
    elif body is not None:headers['Content-Type']='application/json';body=json.dumps(body).encode()
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
    try:
        c.request(method,path,body=body,headers=headers);r=c.getresponse();data=r.read(MAX_REPLY+1);require(len(data)<=MAX_REPLY,'response bound')
        return r.status,data,r.getheader('Content-Type'),r.getheader('Cache-Control')
    finally:c.close()

def api(port,method,path,token=None,body=None,modern=False,status=200,*,failure='response status'):
    require(failure in FAILURE_LABELS,'response status')
    r=request(port,method,path,token,body,modern);require(r[0]==status,failure)
    return json.loads(r[1]) if status==200 else None

def register(port,name):
    x=api(port,'POST','/api/register',body={'name':name},failure='old registration response');require(type(x['user_id']) is int and isinstance(x['token'],str) and len(x['token'])==43,'registration');return x['user_id'],x['token']

QUERIES={'users':'SELECT id,name,token_hash,expires FROM users ORDER BY id','spaces':'SELECT id,name,owner FROM spaces ORDER BY id','members':'SELECT space,user FROM members ORDER BY space,user','friendships':'SELECT low,high FROM friendships ORDER BY low,high','messages':'SELECT id,space,user,text,created FROM messages ORDER BY id','invites':'SELECT code_hash,space,expires FROM invites ORDER BY code_hash'}

def readonly(path):return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
def inspect_db(path):
    with contextlib.closing(readonly(path)) as c:
        require(c.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and c.execute('PRAGMA foreign_key_check').fetchall()==[],'sqlite integrity')
        return {name:c.execute(query).fetchall() for name,query in QUERIES.items()}

def inspect_extended(path):
    with contextlib.closing(readonly(path)) as c:
        require(c.execute('PRAGMA integrity_check').fetchall()==[('ok',)] and c.execute('PRAGMA foreign_key_check').fetchall()==[],'sqlite extended integrity')
        return {'pins':c.execute('SELECT message,pinned_at FROM message_pins ORDER BY message').fetchall(),
                'room_pins':c.execute('SELECT room,message,pinned_at FROM room_message_pins ORDER BY room,message').fetchall(),
                'images':c.execute('SELECT message,png,thumbnail,width,height FROM message_images ORDER BY message').fetchall()}

def backup(src,dst):
    require(src.is_file() and src.resolve()==src and src!=dst and not dst.exists() and dst.parent==src.parent,'backup path')
    deadline=time.monotonic()+30
    def progress(*_):require(time.monotonic()<deadline,'backup timeout')
    fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    with contextlib.closing(readonly(src)) as live,contextlib.closing(sqlite3.connect(dst,timeout=5)) as saved:
        live.backup(saved,pages=32,progress=progress,sleep=.05)
        require(saved.execute('PRAGMA journal_mode=DELETE').fetchone()==('delete',),'standalone backup')
    require(not Path(str(dst)+'-wal').exists() and not Path(str(dst)+'-shm').exists(),'backup sidecars')
    return inspect_db(dst)

def copy_snapshot(src,dst):
    require(not dst.exists(),'restore fresh');raw=src.read_bytes();require(len(raw)<=10_000_000,'snapshot bound')
    with dst.open('xb') as f:f.write(raw)
    require(file_pin(src)==file_pin(dst),'restore bytes')

def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
def fixture_png():
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',WIDTH,HEIGHT,8,6,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+PIXEL*WIDTH)*HEIGHT))+chunk(b'IEND',b'')

def decode_fixture_png(data):
    require(33<=len(data)<=65536 and data[:8]==b'\x89PNG\r\n\x1a\n','png format');pos=8;compressed=b'';seen=[]
    while pos<len(data):
        n=struct.unpack_from('>I',data,pos)[0];kind=data[pos+4:pos+8];body=data[pos+8:pos+8+n];end=pos+12+n
        require(end<=len(data) and zlib.crc32(kind+body)&0xffffffff==struct.unpack_from('>I',data,pos+8+n)[0],'png crc')
        if not seen:require(kind==b'IHDR' and body==struct.pack('>IIBBBBB',WIDTH,HEIGHT,8,6,0,0,0),'png dimensions')
        if kind==b'IDAT':compressed+=body
        seen.append(kind);pos=end
        if kind==b'IEND':break
    require(pos==len(data) and seen[-1]==b'IEND' and compressed,'png structure')
    n=(WIDTH*4+1)*HEIGHT;dec=zlib.decompressobj();buf=dec.decompress(compressed,n+1)
    require(len(buf)==n and dec.eof and not dec.unused_data and not dec.unconsumed_tail,'png raster bound')
    prev=bytearray(WIDTH*4);pixels=bytearray();stride=WIDTH*4
    for y in range(HEIGHT):
        start=y*(stride+1);f=buf[start];require(f<=4,'png filter');row=bytearray(buf[start+1:start+1+stride])
        for i in range(stride):
            a=row[i-4] if i>=4 else 0;b=prev[i];c=prev[i-4] if i>=4 else 0
            p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c);paeth=a if pa<=pb and pa<=pc else b if pb<=pc else c
            bias=(0,a,b,(a+b)//2,paeth)[f];row[i]=(row[i]+bias)&255
        pixels.extend(row);prev=row
    require(bytes(pixels)==PIXEL*WIDTH*HEIGHT,'png pixels')
    return True

def pin_summary(port,path,token,old_id,image_id):
    x=api(port,'GET',path+'?include_pins=true',token)
    require([p['id'] for p in x['pinned']]==[old_id] and x['pinned'][0]['has_image'] is False,'pin summary')
    by_id={m['id']:m for m in x['messages']};require(by_id[old_id]['pinned'] is True and by_id[image_id]['image']['width']==WIDTH and by_id[image_id]['image']['height']==HEIGHT,'history')

def images(port,path,token,outsider,image_id):
    for suffix in ('image','thumbnail'):
        url=f'{path}/{image_id}/{suffix}';r=request(port,'GET',url,token)
        require(r[0]==200 and r[2]=='image/png' and r[3]=='no-store' and decode_fixture_png(r[1]),'image readback')
        require(request(port,'GET',url,outsider)[0]==403 and request(port,'GET',url)[0]==401,'image privacy')

def require_friend_presence(friends,state):
    """The modern API serializes Option::None to JSON null, not omission."""
    require(state in ('absent','unknown','online'),'presence state')
    label={'absent':'old friend presence absent','unknown':'modern friend presence unknown','online':'modern friend presence online'}[state]
    require(isinstance(friends,list) and len(friends)==1 and isinstance(friends[0],dict),label)
    row=friends[0]
    if state=='absent':require('online' not in row,label)
    elif state=='unknown':require('online' in row and row['online'] is None,label)
    else:require('online' in row and row['online'] is True,label)

def old_history(port,path,at,bt,old_id):
    for token in (at,bt):
        x=api(port,'GET',path,token);require(len(x)==1 and x[0]['id']==old_id and x[0]['text']=='synthetic before migration','old history')
    require(request(port,'POST',f'{path}/{old_id}/pin',at,{'pinned':True})[0]==404,'old no pin')
    require(request(port,'GET',f'{path}/{old_id}/image',at)[0]==404,'old no image read')
    require(request(port,'POST',path+'/image',at,fixture_png())[0]==400,'old no image upload')
    require_friend_presence(api(port,'GET','/api/friends',at,modern=True,failure='presence response')['friends'],'absent')

def migration(old,new,work):
    db=work/'old.sqlite';snap=work/'backup.sqlite';up=work/'upgraded.sqlite';rollback=work/'rollback.sqlite'
    def run_folder(name):p=work/name;p.mkdir();return p
    phase('old_seed')
    with running(old,db,run_folder('old-run')) as port:
        aid,at=register(port,'Synthetic Alpha');bid,bt=register(port,'Synthetic Beta')
        require(aid!=bid and at!=bt,'distinct accounts')
        api(port,'POST','/api/friends/request',at,{'user_id':bid},failure='friend response');api(port,'POST','/api/friends/respond',bt,{'user_id':aid,'accept':True},failure='friend response')
        room=api(port,'POST','/api/spaces',at,{'name':'Synthetic Room'},failure='room response')['id'];path=f'/api/spaces/{room}/messages'
        code=api(port,'POST',f'/api/spaces/{room}/invite',at,{})['code'];api(port,'POST','/api/join',bt,{'code':code},failure='join response')
        old_id=api(port,'POST',path,bt,{'text':'synthetic before migration'},failure='old message response')['id'];old_history(port,path,at,bt,old_id)
        phase('backup');original=inspect_db(db);require(tuple(map(len,(original['users'],original['spaces'],original['members'],original['friendships'],original['messages'])))==(2,1,2,1,1),'fixture original counts')
        require(backup(db,snap)==original,'live consistent backup');snapshot_pin=file_pin(snap)
    copy_snapshot(snap,up);copy_snapshot(snap,rollback)
    phase('upgrade')
    with running(new,up,run_folder('new-run')) as port:
        require(inspect_db(up)==original,'migration preserves exact records')
        for token in (at,bt):require(api(port,'GET',path,token)[0]['id']==old_id,'old token old history')
        _,outsider=register(port,'Synthetic Outsider')
        for token in (bt,outsider):api(port,'POST',f'{path}/{old_id}/pin',token,{'pinned':True},status=403,failure='pin denial response')
        api(port,'POST',f'{path}/{old_id}/pin',at,{'pinned':True},failure='pin owner response');api(port,'GET',path+'?include_pins=true',outsider,status=403)
        require(request(port,'POST',path+'/image',outsider,fixture_png())[0]==403,'outsider upload')
        image_id=api(port,'POST',path+'/image',at,fixture_png(),failure='image post response')['id'];require(image_id!=old_id,'new image id')
        pin_summary(port,path,bt,old_id,image_id);images(port,path,bt,outsider,image_id)
        ctx=api(port,'GET',f'{path}/{old_id}/pinned-context',bt,failure='anchor response');require(ctx['anchor_id']==old_id and any(m['id']==old_id for m in ctx['messages']),'pinned context')
        api(port,'GET',f'{path}/{old_id}/pinned-context',outsider,status=403,failure='outsider anchor refusal')
        api(port,'GET','/api/me',at,modern=True,failure='presence response');require_friend_presence(api(port,'GET','/api/friends',bt,modern=True,failure='presence response')['friends'],'online')
        require(api(port,'GET','/api/friends',outsider,modern=True,failure='presence response')['friends']==[],'presence privacy')
        require_friend_presence(api(port,'GET','/api/friends',bt,failure='presence response')['friends'],'absent')
        after=inspect_db(up);require(all(set(rows)<=set(after[name]) for name,rows in original.items()),'original records persist')
        require(len(after['users'])==3 and len(after['messages'])==2,'new row counts')
        extended=inspect_extended(up);require(len(extended['pins'])==len(extended['room_pins'])==len(extended['images'])==1 and extended['pins'][0][0]==old_id and extended['room_pins'][0][:2]==(room,old_id) and extended['images'][0][0]==image_id,'new exact storage')
    phase('restart')
    with running(new,up,run_folder('new-restart')) as port:
        require(inspect_db(up)==after and inspect_extended(up)==extended,'restart exact records');pin_summary(port,path,bt,old_id,image_id);images(port,path,bt,outsider,image_id)
        require_friend_presence(api(port,'GET','/api/friends',bt,modern=True,failure='presence response')['friends'],'unknown')
        api(port,'GET','/api/me',at,modern=True,failure='presence response');require_friend_presence(api(port,'GET','/api/friends',bt,modern=True,failure='presence response')['friends'],'online')
    phase('rollback');upgraded_pin=file_pin(up)
    with running(old,rollback,run_folder('rollback-run')) as port:
        require(inspect_db(rollback)==original,'rollback exact original');old_history(port,path,at,bt,old_id)
        require(request(port,'GET','/api/spaces',outsider)[0]==401,'postbackup account absent')
    phase('readback');require(inspect_db(rollback)==original and inspect_db(db)==original and inspect_db(up)==after and inspect_extended(up)==extended and file_pin(up)==upgraded_pin and file_pin(snap)==snapshot_pin,'independent copies intact')
    return {'original_accounts':2,'original_members':2,'original_friendships':1,'original_messages':1,'post_upgrade_messages':2,'restored_messages':1,'private_outsider_denied':True,'snapshot_integrity_fk':True,'restart_pin_png_presence':True,'postbackup_writes_preserved_on_rollback':False}

def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='rh-v021-server-migration-',dir=os.environ['RUNNER_TEMP']) as td:
        root=Path(td).resolve();env=clean_env(root);head=git(ROOT,env,'rev-parse','HEAD');event_path=Path(os.environ['GITHUB_EVENT_PATH']);require(0<event_path.stat().st_size<=2_000_000,'event bound');event=json.loads(event_path.read_bytes())
        verify_scope(os.environ,event,head,sys.platform,os.uname().machine)
        require(git(ROOT,env,'show','-s','--format=%P',head)==NEW and git(ROOT,env,'rev-parse',NEW+'^{tree}')==NEW_TREE and set(git(ROOT,env,'diff','--name-only',NEW,head).splitlines())==FILES,'harness exact parent and paths')
        require(not git(ROOT,env,'status','--porcelain','--untracked-files=all','--ignored'),'harness clean')
        rust=command(['rustc','-Vv'],ROOT,env).decode();require('host: '+TARGET in rust.splitlines() and 'commit-hash: '+RUST_COMMIT in rust.splitlines() and 'release: '+TOOLCHAIN in rust.splitlines(),'rust pin')
        require(command(['cargo','-V'],ROOT,env).decode().startswith('cargo '+TOOLCHAIN+' '),'cargo pin')
        # Independent exact checkouts in the disposable root, no write or
        # reference update in GitHub; initialize fresh Git and fetch only commits.
        builds=[]
        for label,commit,tree,version in (('old',OLD,OLD_TREE,'0.2.0'),('new',NEW,NEW_TREE,'0.2.1')):
            phase(label+'_build');work=root/label;work.mkdir();source=work/'source';source.mkdir()
            git(source,env,'init','--quiet');git(source,env,'fetch','--no-tags','--depth=1',URL,commit);git(source,env,'checkout','--detach','--quiet',commit)
            builds.append(build(source,commit,tree,version,work,env))
        (old,old_record),(new,new_record)=builds;require(old_record['elf']['sha256']!=new_record['elf']['sha256'],'distinct binary')
        lab=root/'lab';lab.mkdir();result=migration(old,new,lab)
        require(elf_pin(old)==old_record['elf'] and elf_pin(new)==new_record['elf'],'binary readback')
        summary={'scope':'synthetic-loopback-two-real-linux-servers-only','old':old_record,'new':new_record,'checks':result,'release_clearance':False,'deployment':False}
        raw=json.dumps(summary,sort_keys=True,separators=(',',':'));require(len(raw)<=4096,'summary bound')
    print('V021_SERVER_MIGRATION_PASS '+raw,flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:raise SystemExit(failure_marker(exc,PHASE)) from None
