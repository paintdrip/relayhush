#!/usr/bin/env python3
"""Emit a narrowly scoped WiX MSI source only after exact file validation.

Fixture and native product identities are distinct. Native mode has no approval
in this branch and deliberately refuses any self-reported candidate marker.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import shutil
import zipfile
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

NS = 'http://schemas.microsoft.com/wix/2006/wi'
ET.register_namespace('', NS)
IDENTITIES = {
    'fixture': ('Relayhush Installer Lifecycle Fixture', 'relayhush-lifecycle.exe', '150e969d-8fe1-417c-b6bf-96c44f022f51'),
    'native': ('Relayhush', 'relayhush-desktop.exe', 'ac98289c-74c5-430d-9423-e55d033b0913'),
}
REVIEW_LOCK = Path(__file__).with_name('approved-native-installer.json')
SAFE = re.compile(r'[a-zA-Z0-9._+@() -]+')
RESERVED = re.compile(r'(?i)^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)')
HEX = re.compile(r'[0-9a-f]{64}')
MAX_FILE = 256 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024


def require(value, message):
    if not value:
        raise ValueError(message)


def safe_path(name):
    require(isinstance(name, str) and 0 < len(name) < 200, 'unsafe payload path')
    require(all(SAFE.fullmatch(part) and not part.endswith(('.', ' ')) and not RESERVED.match(part)
                for part in name.split('/')), f'unsafe payload path: {name}')
    return name


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inspect_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
            f'nonregular or reparse payload file: {path}')
    require(0 < info.st_size <= MAX_FILE, f'invalid payload file size: {path}')
    return {'size': info.st_size, 'sha256': sha(path)}


def validate_payload(root, manifest):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink() and not getattr(root.lstat(), 'st_file_attributes', 0) & 0x400,
            'payload root must be a real ordinary directory')
    require(isinstance(manifest, dict) and 0 < len(manifest) <= 10000, 'invalid payload inventory')
    aliases = {}
    for name in manifest:
        safe_path(name)
        for part in [name, *['/'.join(name.split('/')[:i]) for i in range(1, len(name.split('/')))]]:
            require(part.casefold() not in aliases or aliases[part.casefold()] == part, 'case-colliding payload paths')
            aliases[part.casefold()] = part
    actual = {}
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        safe_path(name)
        info = path.lstat()
        require(not path.is_symlink() and not getattr(info, 'st_file_attributes', 0) & 0x400, f'reparse payload path: {name}')
        if path.is_dir():
            require(any(n.startswith(name + '/') for n in manifest), f'unexpected payload directory: {name}')
        else:
            require(name in manifest, f'unexpected payload file: {name}')
            actual[name] = inspect_file(path)
            require(actual[name] == manifest[name], f'payload digest/size mismatch: {name}')
    require(actual == manifest and sum(item['size'] for item in actual.values()) <= MAX_TOTAL, 'missing or excessive payload')
    return sorted(actual)


def fixture_paths(paths):
    require(set(paths) == {'relayhush-lifecycle.exe', 'LICENSE.txt'}, 'fixture has unexpected payload')
    return sorted(paths)


def native_paths(root, candidate, review=None, expected_graph=None, review_support=None, product_version=None):
    require(REVIEW_LOCK.is_file(), 'Native installer blocked: no checked-in independent review approval for exact candidate.')
    # The reviewed repository lock, NOT a build's own result or command-line
    # boolean, pins the complete candidate and private native package review.
    lock = read_json(REVIEW_LOCK)
    return _validate_locked_native_paths(root,candidate,review,expected_graph,review_support,product_version,lock,review_support / 'installer-toolchain-review.json')

def _validate_locked_native_paths(root,candidate,review,expected_graph,review_support,product_version,lock,tool_review_path,*,env=None):
    # Internal only: caller must authenticate the review record independently.
    keys = {'schema', 'candidate_inventory_sha256', 'source_commit', 'native_review_sha256',
            'expected_graph_sha256', 'installer_toolchain_review_sha256', 'product_version'}
    require(set(lock) == keys, 'unrecognized independent review lock schema')
    require(lock['schema'] == 'relayhush-native-installer-review-v1' and
            all(HEX.fullmatch(lock[k]) for k in keys if k.endswith('_sha256')), 'unrecognized independent review')
    require(re.fullmatch(r'[0-9a-f]{40}', lock['source_commit']), 'invalid reviewed source revision')
    require(lock['product_version'] == product_version and re.fullmatch(r'\d+\.\d+\.\d+', product_version or ''), 'MSI version does not match approved native release')
    require(review and expected_graph and review_support, 'native review, expected graph and private review support are mandatory')
    for path, key in [(candidate, 'candidate_inventory_sha256'), (review, 'native_review_sha256'),
                      (expected_graph, 'expected_graph_sha256'),
                      (tool_review_path, 'installer_toolchain_review_sha256')]:
        require(path.is_file() and sha(path) == lock[key], f'exact native/installer review mismatch: {key}')
    tool_review = read_json(tool_review_path)
    require(tool_review.get('wix_toolchain_lock_sha256') == sha(Path(__file__).with_name('wix-toolchain-lock.json')),
            'installer review does not bind actual pinned WiX tool bytes')
    actual = read_json(candidate)
    require(actual.get('checkout') == lock['source_commit'], 'candidate source differs from approved checkout')
    versions = {row['name']: row['version'] for row in actual['rust_inventory']['workspace']}
    require(versions.get('relayhush-desktop') == versions.get('relayhush-server') == product_version, 'native EXEs are not the approved numbered product version')
    verifier = Path(__file__).resolve().parents[1] / 'native-notices' / 'native_package_evidence.py'
    require(verifier.is_file(), 'independent native package verifier absent: merge reviewed gate first')
    # Re-run the exact separate complete native/codec/notice/package gate against
    # both actual candidate binaries. No ZIP is requested or emitted.
    subprocess.run([sys.executable, str(verifier), 'verify-private-package', '--stage', str(root),
                    '--inventory', str(candidate), '--review', str(review), '--expected-graph', str(expected_graph),
                    '--review-support', str(review_support)], check=True, env=env)
    files = read_json(review)['package_files']
    paths = validate_payload(root, files)
    require('relayhush-desktop.exe' in paths and 'relayhush-server.exe' in paths and
            'LICENSE' in paths and 'BUILD-INFO.json' in paths, 'native payload lacks exact binaries/license/build identity')
    require(files['relayhush-desktop.exe'] == actual['executables']['relayhush-desktop.exe'], 'client differs from exact accepted native build')
    # Server is administered independently; keep the exact reviewed notice/
    # build-info/complete-candidate manifest (which also records the server).
    return [name for name in paths if name not in {'relayhush-server.exe', 'sbom-server.cdx.json'}]


def read_json(path):
    def no_duplicates(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'duplicate JSON key: ' + key)
            result[key] = value
        return result
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=no_duplicates)


def derive_payload(root, names, records, dest, mode, flavor):
    """Re-stage only independently accepted client files plus deterministic markers.

    Never mutate the verified candidate or fake a new native approval. Preserve
    its full original manifest under an explicit metadata-only name.
    """
    require(mode in IDENTITIES and flavor in ('msi', 'portable'), 'unknown package flavor')
    require(not dest.exists() and not dest.resolve().is_relative_to(root.resolve()), 'derived payload must be a fresh separate directory')
    dest.mkdir()
    derived = {}
    for original in names:
        name = 'CANDIDATE-PACKAGE-MANIFEST.json' if mode == 'native' and original == 'PACKAGE-MANIFEST.json' else original
        require(name not in ('relayhush-installation.txt','PACKAGE-MANIFEST.json') and name not in derived, 'approved input collides with derived client manifest')
        src = root / original
        target = dest / safe_path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        derived[name] = inspect_file(target)
        require(derived[name] == records[original], 'approved client file changed during staging: ' + original)
    marker = 'relayhush-installation.txt'
    (dest/marker).write_bytes(('relayhush-windows-x64-'+flavor+'-v1\n').encode('ascii'))
    derived[marker] = inspect_file(dest/marker)
    manifest = 'PACKAGE-MANIFEST.json'
    (dest/manifest).write_bytes((json.dumps({'schema':1,'files':derived}, sort_keys=True, indent=2)+'\n').encode('utf-8'))
    derived[manifest] = inspect_file(dest/manifest)
    return validate_payload(dest, derived)


def write_portable(root, names, output):
    require(not output.exists() and output.suffix.lower() == '.zip' and not output.resolve().is_relative_to(root.resolve()), 'output must be a fresh separate .zip')
    originals = {name:inspect_file(root/name) for name in names}
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(root/name, name)
    with zipfile.ZipFile(output) as archive:
        require(sorted(archive.namelist()) == names and len(archive.infolist()) == len(names), 'portable ZIP file inventory drift')
        for name in names:
            require(archive.getinfo(name).file_size == originals[name]['size'], 'portable ZIP size mismatch')
            with archive.open(name) as entry:
                require(hashlib.file_digest(entry,'sha256').hexdigest() == originals[name]['sha256'], 'portable ZIP actual member hash mismatch')
    print('PORTABLE ZIP EXACT SHA256', sha(output))


def ident(prefix, key):
    return prefix + hashlib.sha256(key.encode('utf-8')).hexdigest()[:20]


BINARY_TERMS_GUIDE = Path(__file__).resolve().parents[2] / 'docs' / 'WINDOWS-NATIVE-PREVIEW.md'

def binary_terms():
    guide=BINARY_TERMS_GUIDE.read_text(encoding='utf-8')
    start='<!-- binary-terms:start -->'
    end='<!-- binary-terms:end -->'
    require(guide.count(start)==guide.count(end)==1,'missing or ambiguous binary agreement')
    terms=guide.split(start,1)[1].split(end,1)[0].strip()
    canonical=(BINARY_TERMS_GUIDE.parents[1]/'crates/desktop/src/windows_binary_terms.txt').read_text(encoding='ascii').strip()
    require(terms==canonical,'guide and native portable agreement differ')
    require(terms.startswith('Windows binary terms 2026-12-30/1\n') and
            0<len(terms)<2200 and 'MIT' in terms and terms.isascii(),
            'unreviewed or missing exact binary terms')
    return terms

def render_wix(payload, names, version, mode, fail_upgrade=False, *, terms_fixture=False):
    require(re.fullmatch(r'(?:0|[1-9]\d{0,2})\.(?:0|[1-9]\d{0,2})\.(?:0|[1-9]\d{0,4})', version), 'use a numeric MSI product version major.minor.build')
    major, minor, build = map(int, version.split('.'))
    require(major <= 255 and minor <= 255 and build <= 65535, 'MSI version out of range')
    require(mode in IDENTITIES, 'unknown installer stage')
    require(not fail_upgrade or mode == 'fixture', 'intentional rollback failure allowed only in isolated fixture')
    require(not terms_fixture or (mode=='fixture' and not fail_upgrade),'terms fixture must remain distinct and inert')
    needs_terms=mode=='native' or terms_fixture
    name, exe, upgrade = IDENTITIES[mode]
    require(exe in names, 'client executable missing')
    ns = uuid.UUID(upgrade)
    wix = ET.Element(f'{{{NS}}}Wix')
    def add(parent, tag, body=None, **attrs):
        element = ET.SubElement(parent, f'{{{NS}}}{tag}', {k: str(v) for k,v in attrs.items()})
        element.text = body
        return element
    prod = add(wix, 'Product', Id=str(uuid.uuid5(ns, version)), Name=name, Language='1033', Version=version,
               Manufacturer='Relayhush', UpgradeCode=upgrade)
    add(prod, 'Package', InstallerVersion='500', Compressed='yes', InstallScope='perUser', InstallPrivileges='limited', Platform='x64')
    add(prod, 'MediaTemplate', EmbedCab='yes')
    add(prod, 'MajorUpgrade', Schedule='afterInstallInitialize', DowngradeErrorMessage='A newer version is installed. Remove it only if you really need to downgrade.')
    add(prod, 'Condition', 'Installed OR (VersionNT64 AND NOT ALLUSERS)',
        Message='This Relayhush installer requires 64-bit Windows and must be run for the current user only.')
    # No public INSTALLDIR property: ordinary users always get a current-user directory.
    target = add(prod, 'Directory', Id='TARGETDIR', Name='SourceDir')
    local = add(target, 'Directory', Id='LocalAppDataFolder')
    # Use one product-owned directory directly below LocalAppData; never claim
    # ownership/removal of the shared Programs directory (ICE64).
    app = add(local, 'Directory', Id='installFolder', Name=name if mode == 'fixture' else 'Relayhush Program')
    dirs = {'': app}
    component_ids = []
    for file in names:
        safe_path(file)
        parts = file.split('/')
        for i in range(1, len(parts)):
            key = '/'.join(parts[:i])
            if key not in dirs:
                dirs[key] = add(dirs['/'.join(parts[:i-1])], 'Directory', Id=ident('d', key), Name=parts[i-1])
        parent = '/'.join(parts[:-1])
        comp_id = ident('c', file)
        comp = add(dirs[parent], 'Component', Id=comp_id, Guid=str(uuid.uuid5(ns, 'file:' + file)), Win64='yes')
        add(comp, 'File', Id='clientexe' if file == exe else ident('f', file), Source=str((payload / file).resolve()), Name=parts[-1])
        add(comp, 'RegistryValue', Root='HKCU', Key='Software\\Relayhush\\Installer\\' + mode, Name=comp_id,
            Type='integer', Value='1', KeyPath='yes')
        component_ids.append(comp_id)
    for key, directory in dirs.items():
        cid = ident('clean', key)
        comp = add(directory, 'Component', Id=cid, Guid=str(uuid.uuid5(ns, 'directory:' + key)), Win64='yes')
        add(comp, 'RemoveFolder', Id=ident('rm', key), On='uninstall')
        add(comp, 'RegistryValue', Root='HKCU', Key='Software\\Relayhush\\Installer\\' + mode, Name=cid,
            Type='integer', Value='1', KeyPath='yes')
        component_ids.append(cid)
    menu = add(target, 'Directory', Id='ProgramMenuFolder')
    menuapp = add(menu, 'Directory', Id='menuFolder', Name=name)
    comp = add(menuapp, 'Component', Id='shortcutComponent', Guid=str(uuid.uuid5(ns, 'shortcut')), Win64='yes')
    add(comp, 'Shortcut', Id='startShortcut', Name=name, Target='[#clientexe]', WorkingDirectory='installFolder', Advertise='no')
    add(comp, 'RemoveFolder', Id='removeMenuDirectory', On='uninstall')
    add(comp, 'RegistryValue', Root='HKCU', Key='Software\\Relayhush\\Installer\\' + mode, Name='shortcut', Type='integer', Value='1', KeyPath='yes')
    feat = add(prod, 'Feature', Id='ProductFeature', Title=name, Level='1', Absent='disallow')
    for cid in component_ids + ['shortcutComponent']:
        add(feat, 'ComponentRef', Id=cid)
    if mode == 'native':
        # The non-advertised shortcut targets the EXE's primary icon. ARP instead
        # consumes an Icon table stream; supply our original icon, not the EXE.
        icon = Path(__file__).resolve().parents[2] / 'crates/desktop/assets/relayhush.ico'
        add(prod, 'Icon', Id='Relayhush.ico', SourceFile=str(icon))
        add(prod, 'Property', Id='ARPPRODUCTICON', Value='Relayhush.ico')
    add(prod, 'Property', Id='ARPNOMODIFY', Value='1')
    if needs_terms:
        # No additional custom action or external code. UI passes its explicit
        # public secure choice; a silent install must supply it intentionally.
        add(prod,'Property',Id='MEMBER_BINARY_TERMS',Value='0',Secure='yes')
        add(prod,'Condition','Installed OR MEMBER_BINARY_TERMS = "1"',
            Message='Read the Windows binary terms and explicitly accept before installing.')
        add(add(prod,'InstallUISequence'),'LaunchConditions',Suppress='yes')
        add(add(prod,'InstallExecuteSequence'),'LaunchConditions','1')

    add(prod, 'Property', Id='DefaultUIFont', Value='MemberFont')
    add(prod, 'Property', Id='ErrorDialog', Value='MemberError')
    add(prod, 'EnsureTable', Id='ListBox')
    # Type 18 immediate EXE action: installed first-party file, local user, no
    # shell or elevation. Reachable only from successful interactive Finish.
    add(prod, 'CustomAction', Id='LaunchClient', FileKey='clientexe', ExeCommand='', Execute='immediate', Return='asyncNoWait', Impersonate='yes')
    if fail_upgrade:
        add(prod, 'CustomAction', Id='FixtureAbort', Error='Intentional fixture-only rollback test failure.')
        sequence = add(prod, 'InstallExecuteSequence')
        add(sequence, 'Custom', 'NOT Installed', Action='FixtureAbort', After='InstallFiles')
    member_ui(prod, add, name, needs_terms)
    return ET.tostring(wix, encoding='unicode')


def member_ui(prod, add, name, needs_terms):
    """Original, text-only Relayhush dialogs using Windows Installer controls.

    No WixUIExtension, images, bound UI assets, foreign custom actions or copied
    stock UI authoring. Dialog/control semantics follow the Windows Installer
    schema and ICE20 requirements, while copy/layout are first-party.
    """
    ui = add(prod,'UI')
    add(ui,'TextStyle',Id='MemberFont',FaceName='Segoe UI',Size='9')
    add(ui,'TextStyle',Id='MemberTitle',FaceName='Segoe UI',Size='13',Bold='yes')
    def dialog(id, title, *, width=360, height=205, **attrs):
        return add(ui,'Dialog',Id=id,Width=str(width),Height=str(height),Title=title,**attrs)
    def text(d,id,x,y,width,height,copy,**attrs):
        return add(d,'Control',Id=id,Type='Text',X=str(x),Y=str(y),Width=str(width),Height=str(height),Text=copy,**attrs)
    def button(d,id,label,x,y=173,*,width=68,default=False,cancel=False,event='EndDialog',value='Return',condition='1'):
        attrs={'Default':'yes'} if default else {}
        if cancel:attrs['Cancel']='yes'
        control=add(d,'Control',Id=id,Type='PushButton',X=str(x),Y=str(y),Width=str(width),Height='18',Text=label,**attrs)
        add(control,'Publish',condition,Event=event,Value=value)
        return control
    def heading(d,copy,body):
        text(d,'Heading',18,17,324,27,'{\\MemberTitle}'+copy)
        text(d,'Detail',18,53,324,86,body)
    title=name+' Setup'
    if needs_terms:
        welcome=dialog('MemberWelcome',title,height=268)
        text(welcome,'Heading',18,12,324,26,'{\\MemberTitle}Install '+name)
        text(welcome,'Detail',18,43,324,188,binary_terms())
        agree=add(welcome,'Control',Id='Install',Type='PushButton',X='158',Y='236',Width='112',Height='18',Text='Agree & Install')
        add(agree,'Publish','1',Property='MEMBER_BINARY_TERMS',Value='1',Order='1')
        add(agree,'Publish','1',Event='EndDialog',Value='Return',Order='2')
        button(welcome,'Cancel','Cancel',278,236,default=True,cancel=True,event='SpawnDialog',value='MemberCancel')
    else:
        welcome=dialog('MemberWelcome',title)
        heading(welcome,'Install '+name,'Install the desktop client for your Windows account. The application uses your existing private server. No service is installed and no administrator access is requested. Close any running client before continuing.')
        button(welcome,'Install','Install',198,default=True)
        button(welcome,'Cancel','Cancel',278,cancel=True,event='SpawnDialog',value='MemberCancel')
    already=dialog('MemberAlreadyInstalled',title)
    heading(already,'This version is already installed','Use Windows Settings to uninstall, or start a newer setup file to update. This installer will not overwrite an identical installed version.')
    button(already,'Close','Close',278,default=True,cancel=True,value='Exit')
    remove=dialog('MemberRemove',title)
    heading(remove,'Remove '+name,'Remove the installed client and its Start menu shortcut? Settings and private server data remain untouched.')
    button(remove,'Remove','Remove',198,default=True)
    button(remove,'Cancel','Cancel',278,cancel=True,event='SpawnDialog',value='MemberCancel')
    progress=dialog('MemberProgress',title,Modeless='yes')
    heading(progress,'Working on your installation','Please wait while Windows Installer completes the requested operation.')
    bar=add(progress,'Control',Id='ProgressBar',Type='ProgressBar',X='18',Y='116',Width='324',Height='12')
    add(bar,'Subscribe',Event='SetProgress',Attribute='Progress')
    button(progress,'Cancel','Cancel',278,cancel=True,event='SpawnDialog',value='MemberCancel')
    cancel=dialog('MemberCancel','Cancel setup?',width=285,height=125)
    text(cancel,'Question',16,15,253,45,'Cancel the current operation? Windows Installer will undo incomplete changes.')
    button(cancel,'Continue','Keep going',120,90,default=True,cancel=True,value='Return')
    button(cancel,'CancelSetup','Cancel setup',197,90,value='Exit')
    finish=dialog('MemberFinish',title)
    heading(finish,'Setup completed','Windows Installer completed the requested operation. Your settings and private server data remain separate from application files.')
    opt=add(finish,'Control',Id='OpenClient',Type='CheckBox',X='18',Y='126',Width='324',Height='18',Property='MEMBER_LAUNCH',CheckBoxValue='1',Text='Open '+name)
    add(opt,'Condition','Installed',Action='hide');add(opt,'Condition','NOT Installed',Action='show')
    done=add(finish,'Control',Id='Finish',Type='PushButton',X='278',Y='173',Width='68',Height='18',Text='Finish',Default='yes',Cancel='yes')
    add(done,'Publish','MEMBER_LAUNCH = 1 AND NOT Installed',Event='DoAction',Value='LaunchClient',Order='1')
    add(done,'Publish','1',Event='EndDialog',Value='Return',Order='2')
    for id,headline,body in [('MemberCancelled','Setup cancelled','The operation was cancelled. No new installation was completed.'),('MemberFatal','Setup could not complete','Windows Installer reported a failure. Close the setup and resolve the reported problem before trying again.'),('MemberAdminDone','Operation completed','Windows Installer completed the requested operation.')]:
        d=dialog(id,title);heading(d,headline,body);button(d,'Close','Close',278,default=True,cancel=True)
    files=dialog('FilesInUse',title)
    text(files,'Occupied',18,16,324,35,'Close the applications using the files below, then select Retry. You can also cancel the operation.')
    add(files,'Control',Id='OpenProcesses',Type='ListBox',X='18',Y='55',Width='324',Height='95',Property='FileInUseProcess')
    button(files,'Ignore','Continue',122,value='Ignore')
    button(files,'Retry','Retry',198,default=True,value='Retry')
    button(files,'Exit','Cancel',278,cancel=True,value='Exit')
    # ICE20-required system error button IDs. MSI displays and positions the
    # applicable responses; all have identical width, height and Y coordinate.
    error=dialog('MemberError','Windows Installer',width=330,height=145,ErrorDialog='yes')
    text(error,'ErrorText',16,12,298,80,'Windows Installer reported a problem.',TabSkip='no')
    for id,label,arg in [('A','Abort','ErrorAbort'),('C','Cancel','ErrorCancel'),('I','Ignore','ErrorIgnore'),('N','No','ErrorNo'),('O','OK','ErrorOk'),('R','Retry','ErrorRetry'),('Y','Yes','ErrorYes')]:
        button(error,id,label,16,112,width=56,value=arg)
    sequence=add(ui,'InstallUISequence')
    for id,condition in [('MemberWelcome','NOT Installed'),('MemberRemove','Installed AND REMOVE = "ALL"'),('MemberAlreadyInstalled','Installed AND NOT (REMOVE = "ALL")')]:
        add(sequence,'Show',condition,Dialog=id,After='CostFinalize')
    add(sequence,'Show','1',Dialog='MemberProgress',Before='ExecuteAction')
    for result,id in [('success','MemberFinish'),('cancel','MemberCancelled'),('error','MemberFatal')]:
        add(sequence,'Show','1',Dialog=id,OnExit=result)
    admin=add(ui,'AdminUISequence')
    for result,id in [('success','MemberAdminDone'),('cancel','MemberCancelled'),('error','MemberFatal')]:
        add(admin,'Show','1',Dialog=id,OnExit=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=IDENTITIES, required=True)
    parser.add_argument('--format', choices=('msi','portable'), default='msi')
    parser.add_argument('--payload', type=Path, required=True)
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--review', type=Path)
    parser.add_argument('--expected-graph', type=Path)
    parser.add_argument('--review-support', type=Path)
    parser.add_argument('--fixture-fail-upgrade', action='store_true')
    args = parser.parse_args()
    require(not args.fixture_fail_upgrade or args.mode == 'fixture' and args.format == 'msi', 'rollback failure only allowed in private MSI fixture')
    if args.mode == 'native':
        names = native_paths(args.payload, args.inventory, args.review, args.expected_graph, args.review_support, args.version)
        records = read_json(args.review)['package_files']
    else:
        records = read_json(args.inventory)
        names = fixture_paths(validate_payload(args.payload, records))
    require(not args.output.exists(), 'refusing to overwrite client package output')
    # Validate product version before creating any derived files in either flavor.
    source = render_wix(args.payload, names, args.version, args.mode, fail_upgrade=args.fixture_fail_upgrade)
    dest = args.output.with_suffix('.'+args.format+'.payload')
    names = derive_payload(args.payload,names,records,dest,args.mode,args.format)
    if args.format == 'portable':
        write_portable(dest,names,args.output)
    else:
        source = render_wix(dest, names, args.version, args.mode, fail_upgrade=args.fixture_fail_upgrade)
        args.output.write_text(source, encoding='utf-8')
    print(f'{args.mode}: exact {len(names)} client payload files validated; {args.format} generated locally, not a release.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f'Installer refused: {exc}', file=sys.stderr)
        sys.exit(1)
