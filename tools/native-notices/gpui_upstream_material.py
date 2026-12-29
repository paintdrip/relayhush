"""Original source-attribution inputs for the exact GPUI registry packages without packaged notices.

The source ledgers were recorded separately from candidate collection. This module cannot add
a grant, approve a legal interpretation, replace a notice, or approve any package for release.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib

REG='registry+https://github.com/rust-lang/crates.io-index'
REFERENCE='973a4049ecc6253e262a597f807ba7082456ec7b97682bc1352f8bcccaf212bc'
SOURCE='d25c324bdd2da6004b775f97cdca44ed63182e80efaeeaec12949a735a0d2c66'
HERE=Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def original(directory, relative, expected):
    root=directory.resolve()
    file=root.joinpath(*relative.split('/'))
    require(file.is_file() and file.resolve()==file and not file.is_symlink(),
            'missing or redirected upstream evidence file')
    raw=file.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==expected,'different original upstream evidence bytes')
    return raw


def load_reference(directory):
    refs=json.loads(original(directory,'gpui-referenced-notices/reference.json',REFERENCE))
    delta=json.loads(original(directory,'gpui-source-delta.json',SOURCE))
    missing={(r['name'],r['version']):r for r in delta['new_registry_sources'] if not r['packaged_notice_inputs']}
    rows={(r['crate'],r['version']):dict(r) for r in refs['crates']}
    require(len(rows)==len(refs['crates'])==9 and set(rows)==set(missing),'unexpected original package evidence scope')
    for key,row in rows.items():
        row.update({name:missing[key][name] for name in ('registry_sha256','spdx_metadata')})
    require({k for k,r in rows.items() if not r['sources']}=={('seahash','4.1.0')},'unexpected unresolved registry notice')
    return rows


def material(*,package,checksum,vcs,packaged,directory,reference):
    key=(package['name'],package['version'])
    if key not in reference:
        return []
    ref=reference[key]
    require(not packaged and package.get('source')==REG and checksum==ref['registry_sha256']
            and package.get('repository')==ref['repository'] and package.get('license')==ref['spdx_metadata'],
            'registry, manifest, archive or legal inputs differ from the separately recorded renderer ledger')
    revision=ref['archive_vcs_commit']
    require(vcs.get('git',{}).get('sha1')==revision and not vcs.get('git',{}).get('dirty',False),
            'crate revision differs from upstream notice revision')
    # Deliberately return nothing for seahash: its original author text was not recovered.
    rows=[]
    for src in ref['sources']:
        repository=ref['repository'];name=src['path'];digest=src['sha256']
        require(name in ('LICENSE','LICENSE-MIT','LICENSE-APACHE') and re.fullmatch(r'[0-9a-f]{64}',digest) and
                re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+',repository),'invalid original upstream record')
        url=repository.replace('github.com','raw.githubusercontent.com')+'/'+revision+'/'+name
        require(url==src['url'],'different immutable upstream location')
        raw=original(directory,'gpui-referenced-notices/'+digest+'.txt',digest)
        rows.append(({'repository':repository,'upstream_path':name,'revision':revision,'url':url,'sha256':digest},raw))
    return rows


def verify_registry_inputs(project, cargo_home):
    # This is a separate source-only smoke. Actual candidate inventory obtains package records
    # from Cargo's real selected graph and calls the same function only after archive verification.
    import inventory
    reference=load_reference(HERE)
    locked={(r['name'],r['version']):r for r in tomllib.loads((project/'Cargo.lock').read_text(encoding='utf-8'))['package']}
    supplied=0;texts=0
    for (name,version),ref in sorted(reference.items()):
        lock=locked[name,version]
        require(lock.get('source')==REG and lock.get('checksum')==ref['registry_sha256'],'working Cargo.lock source mismatch')
        files=list((cargo_home/'registry/src').glob('*/'+name+'-'+version+'/Cargo.toml'))
        require(len(files)==1,'need one exact fetched Cargo archive and source: '+name)
        manifest=files[0].resolve();package=tomllib.loads(manifest.read_text(encoding='utf-8'))['package']
        require((package.get('name'),package.get('version'))==(name,version),'working registry manifest identity mismatch')
        package.update(manifest_path=str(manifest),source=REG)
        _,_,inherited=inventory.registry_author_sources(package,lock['checksum'],HERE,reference)
        supplied+=int(bool(inherited));texts+=len(inherited)
    require((supplied,texts)==(8,13),'unexpected number of verified original texts')
    return supplied,texts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',required=True,type=Path);p.add_argument('--cargo-home',required=True,type=Path)
    opt=p.parse_args();n,texts=verify_registry_inputs(opt.project.resolve(),opt.cargo_home.resolve())
    print(f'GPUI_REGISTRY_ORIGINAL_NOTICE_INPUTS archives=9 source_packages={n} package_notice_entries={texts} unresolved=1 no_decision_or_binary')
