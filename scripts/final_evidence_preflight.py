#!/usr/bin/env python3
"""Early source-only prerequisites for the exact Windows evidence host."""
import hashlib,json,os
from pathlib import Path
import re,subprocess,tempfile,time,sys
import build_noffmpeg_windows as builder
import final_windows_media_evidence as contained
import rust_notices

MARKER='WINDOWS_POWERSHELL_HOST_PRECHECK_PASS x64-5.1 system-modules actual-inert-sha256'
class PreflightError(ValueError):pass

def require(c,label):
    if not c:raise PreflightError(label)

def run_ordinary_probe(operation, label):
    """CLI boundary. No exception bodies, arguments, or paths in Actions logs."""
    try:
        operation()
    except Exception as exc:
        from final_native_review_rendezvous import RendezvousError
        reason = str(exc)
        facts = {'class':type(exc).__name__,
                 'private_reason_sha256':hashlib.sha256(reason.encode('utf-8', 'replace')).hexdigest()}
        if isinstance(exc, (PreflightError, builder.BuildError, ValueError)) and re.fullmatch(
                r'(?:ORDINARY|PINNED_RUST|FULL_|RIGHTS_|EXACT_|RUST_)[A-Z0-9_]{1,110}', reason):
            facts['code'] = reason
        if isinstance(exc, RendezvousError) and reason in {
                'PUBLIC_GN_EMPTY_GRAPH','PUBLIC_GN_INDEX_PIN_OR_SIZE','PUBLIC_GN_INPUT_CHANGED',
                'PUBLIC_GN_INPUT_INDEPENDENT_PIN_MISSING','PUBLIC_GN_INPUT_PIN_OR_SIZE',
                'PUBLIC_EVIDENCE_SCHEMA','PUBLIC_EVIDENCE_SENSITIVE_PATTERN','PUBLIC_STAGE_FILE_LIMIT',
                'PUBLIC_LINK_INPUT_RECORD_SCHEMA','PUBLIC_LINK_INPUT_ROLE_SET',
                'PUBLIC_LINK_RUNTIME_BINDING_MISMATCH','PUBLIC_SOURCE_BOUND_MEMBER_PROJECTION_BLOCKED',
                'UNSAFE_PUBLIC_IDENTIFIER','UNSAFE_PUBLIC_RELATIVE_PATH','UNSAFE_PUBLIC_STATUS_TEXT'}:
            facts['code'] = reason
        print(label + '_BLOCKED ' + json.dumps(facts, sort_keys=True), flush=True)
        return 1
    return 0

ORDINARY_BRANCH='native-runtime-evidence-recovery-20261231'

def ordinary_scope(env,platform,event):
    require(platform=='win32' and all(env.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'pull_request','GITHUB_HEAD_REF':ORDINARY_BRANCH,'GITHUB_BASE_REF':'main','GITHUB_RUN_ATTEMPT':'1','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows'}.items()),'ORDINARY_EVIDENCE_HOST_SCOPE')
    head=event.get('pull_request',{}).get('head',{});base=event.get('pull_request',{}).get('base',{})
    require(event.get('repository',{}).get('full_name')=='paintdrip/relayhush' and head.get('repo',{}).get('full_name')=='paintdrip/relayhush' and head.get('ref')==ORDINARY_BRANCH and base.get('ref')=='main' and re.fullmatch(r'[0-9a-f]{40}',head.get('sha','')) and re.fullmatch(r'[0-9a-f]{40}',base.get('sha','')),'ORDINARY_EVIDENCE_EVENT_SCOPE')
    return head['sha'],base['sha']

def ordinary_checkout():
    env=os.environ;heads=ordinary_scope(env,sys.platform,json.loads(Path(env['GITHUB_EVENT_PATH']).read_text(encoding='utf-8-sig')));source=Path(env['GITHUB_WORKSPACE']).resolve()
    head=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True,timeout=30).strip()
    if head!=heads[0]:
        parents=[line[7:] for line in subprocess.check_output(['git','-C',str(source),'cat-file','-p','HEAD'],text=True,timeout=30).splitlines() if line.startswith('parent ')]
        require(head==env.get('GITHUB_SHA') and parents==[heads[1],heads[0]],'ORDINARY_EVIDENCE_MERGE_CHECKOUT')
    require(not subprocess.check_output(['git','-C',str(source),'status','--porcelain','--untracked-files=no'],text=True,timeout=30).strip(),'ORDINARY_EVIDENCE_DIRTY_CHECKOUT')
    return source

def rust_install_args(*,with_docs):
    args=['rustup','toolchain','install',builder.RUST,'--profile','minimal','--target',builder.TARGET]
    if with_docs:args+=['--component','rust-docs']
    return args

def rust_notice_files(sysroot):
    return {name:dict(rust_notices.ORIGINALS[name]) for name, _ in rust_notices.read_originals(sysroot)}

def rust_version_and_root(env):
    version=subprocess.check_output(['rustc','+'+builder.RUST,'-Vv'],env=env,timeout=30,stderr=subprocess.PIPE).decode('utf-8-sig')
    require('commit-hash: '+builder.RUST_COMMIT in version and 'host: '+builder.TARGET in version,'PINNED_RUST_COMPILER_IDENTITY')
    root=Path(subprocess.check_output(['rustc','+'+builder.RUST,'--print','sysroot'],env=env,timeout=30,stderr=subprocess.PIPE).decode('utf-8-sig').strip()).resolve()
    return version,root

def install_rust_notices(project,env,end):
    result=subprocess.run(rust_install_args(with_docs=True),cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(300,end-time.monotonic()))
    require(result.returncode==0,'PINNED_RUST_DOCS_INSTALL_FAILED')
    version,root=rust_version_and_root(env);facts=rust_notice_files(root)
    print('FINAL_PINNED_RUST_COPYRIGHT_ORIGINALS '+json.dumps({'compiler_commit':builder.RUST_COMMIT,'files':facts},sort_keys=True),flush=True)
    return facts

def powershell_probe(project,temp,base,*,fixed):
    env=contained.windows_powershell_env(base) if fixed else dict(base)
    with tempfile.TemporaryDirectory(prefix='rh-inert-powershell-',dir=temp) as d:
        path=Path(d).resolve()/'probe.txt';raw=b'Relayhush inert Windows PowerShell SHA prerequisite\n';path.write_bytes(raw)
        argv=[contained.windows_powershell(env),'-NoProfile','-NonInteractive','-File',contained.regular(project/'scripts/verify_windows_powershell_child.ps1'),'-ProbeFile',path,'-ExpectedSha256',hashlib.sha256(raw).hexdigest()]
        if not fixed:argv+=['-LegacyAmbient']
        result=subprocess.run(argv,cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        lines=result.stdout.decode('utf-8-sig',errors='strict').splitlines();status=result.returncode==0 and lines.count(MARKER)==1
        error_text=result.stderr.decode('utf-16-le' if b'\0' in result.stderr else 'utf-8-sig',errors='replace')
        known={'Get-FileHash','ConvertFrom-Json','ConvertTo-Json','Add-Type','Write-Output','Start-Sleep','Select-Object','Get-Item','Resolve-Path','Test-Path','Get-Service','Start-Service','Wait-Process','New-Item','Remove-Item','Copy-Item','Get-Content','Where-Object','ForEach-Object','Get-Command','Import-Module'}
        known.update({'Split-Path','Join-Path','Set-Content','Sort-Object','Compare-Object','Out-Null'})
        missing = lines.count('RH_PS_MISSING Get-FileHash') == 1
        phases=[line for line in lines if line in {'RH_PS_STAGE explicit-system-import','RH_PS_STAGE inert-Get-FileHash'} or line.startswith('RH_PS_CMD ') and line[10:] in known]
        return status,{'exit':result.returncode,'stderr_sha256':hashlib.sha256(result.stderr).hexdigest(),'command_not_found':'CommandNotFoundException' in error_text,'known_missing_command':'Get-FileHash' if missing else None,'phases':phases,'stdout_sha256':hashlib.sha256(result.stdout).hexdigest()}

def early_final_prerequisites(project,end):
    env=builder.clean_env(os.environ);temp=Path(os.environ['RUNNER_TEMP']).resolve();ok,facts=powershell_probe(project,temp,env,fixed=True)
    require(ok,'FINAL_WINDOWS_POWERSHELL_CHILD_PREFLIGHT_FAILED')
    print(MARKER,flush=True)
    install_rust_notices(project,env,end)
