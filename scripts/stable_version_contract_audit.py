#!/usr/bin/env python3
"""Read only the known version-bearing source contracts; never approve release."""
import argparse
import ast
import json
from pathlib import Path
import re
import sys
import tomllib

LIMIT = 8 * 1024 * 1024
VERSION = re.compile(r'(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,4})')
PRODUCTS = {f'relayhush-{n}' for n in ('core', 'desktop', 'server', 'platform', 'media', 'appaudio', 'updater')}


def read(root, rel):
    path = root / rel
    if path.resolve() != path or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError('missing, aliased or oversized source')
    return path.read_text(encoding='utf-8')


def assignment(tree, name):
    matches = [node.value for node in tree.body if isinstance(node, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)]
    if len(matches) != 1:
        raise ValueError('missing or ambiguous assignment')
    return ast.literal_eval(matches[0])


def literals(nodes):
    values = [ast.literal_eval(node) for node in nodes]
    if not values:
        raise ValueError('missing literal')
    return values


def compare_versions(tree):
    return literals(node.comparators[0] for node in ast.walk(tree) if isinstance(node, ast.Compare)
                    and isinstance(node.left, ast.Subscript)
                    and isinstance(node.left.slice, ast.Constant)
                    and node.left.slice.value == 'product_version'
                    and len(node.comparators) == 1 and isinstance(node.ops[0], ast.Eq))


def dictionary_versions(tree):
    return literals(value for node in ast.walk(tree) if isinstance(node, ast.Dict)
                    for key, value in zip(node.keys, node.values)
                    if isinstance(key, ast.Constant) and key.value == 'product_version')


def call_argument(tree, name, index):
    return literals(node.args[index] for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute) and node.func.attr == name)


def workflow_assets(source):
    # Narrow recognizer for the existing literal YAML upload stanza. Reject
    # unavailable/dynamic/aliased path lists rather than evaluate workflow YAML.
    lines = source.splitlines()
    starts = [i for i, line in enumerate(lines) if line == '          name: native-member-restricted-age-ciphertext']
    if len(starts) != 1 or lines[starts[0]+1] != '          path: |':
        raise ValueError('unrecognized ciphertext upload stanza')
    entries = []
    prefix = '            ${{ steps.artifact-root.outputs.root }}/member-restricted-transfer/'
    for line in lines[starts[0]+2:]:
        if not line.startswith('            '):
            break
        if not line.startswith(prefix):
            raise ValueError('unrecognized ciphertext upload path')
        entries.append(line[len(prefix):])
    return sorted(entries)


def audit(root, version):
    mismatches = []
    def check(field, path, expected, get):
        try:
            observed = get()
            if isinstance(observed, set):
                observed = sorted(observed)
            if observed == expected:
                return
            # Do not echo arbitrary checkout text, dictionaries or non-JSON
            # literals. Observations are limited to compact version/asset tokens.
            def public_token(value):
                return type(value) is bool or (isinstance(value, str) and
                    re.fullmatch(r'[A-Za-z0-9._-]{1,160}', value) is not None)
            if not (public_token(observed) or (isinstance(observed, list) and
                    len(observed) <= 16 and all(public_token(v) for v in observed))):
                raise ValueError('unrecognized source value')
        except (OSError, ValueError, SyntaxError, KeyError, TypeError, IndexError, AttributeError):
            observed = '<missing or unrecognized static contract>'
        mismatches.append({'field': field, 'path': path, 'expected': expected, 'observed': observed})

    def toml(path):
        return tomllib.loads(read(root, path))

    def tree(path):
        return ast.parse(read(root, path))

    cargo = 'Cargo.toml'
    check('workspace.version', cargo, version, lambda: toml(cargo)['workspace']['package']['version'])
    # These are product crates, not every local patch: from_variants keeps its
    # upstream compatibility version intentionally and is not a product crate.
    for name in sorted(PRODUCTS):
        path = 'crates/' + name.removeprefix('relayhush-') + '/Cargo.toml'
        def manifest_version():
            package = toml(path)['package']
            if package['name'] != name:
                raise ValueError('unexpected product name')
            v = package['version']
            return toml(cargo)['workspace']['package']['version'] if v == {'workspace': True} else v
        check('manifest.' + name, path, version, manifest_version)
        def lock_version():
            rows = [p for p in toml('Cargo.lock')['package'] if p['name'] == name and 'source' not in p]
            if len(rows) != 1:
                raise ValueError('missing/ambiguous first-party package')
            return rows[0]['version']
        check('lock.' + name, 'Cargo.lock', version, lock_version)

    package = 'scripts/build_verified_member_packages.py'
    final = 'scripts/final_native_candidate.py'
    review = 'scripts/final_native_review_rendezvous.py'
    transfer = 'scripts/restricted_member_transfer.py'
    workflow = '.github/workflows/native-media-final.yml'
    names = sorted(f'relayhush-{version}-windows-x64-client.{ext}' for ext in ('msi','zip'))
    check('FINAL_VERSION', final, version, lambda: assignment(tree(final), 'FINAL_VERSION'))
    check('PUBLIC_FILES', package, names, lambda: assignment(tree(package), 'PUBLIC_FILES'))
    check('transfer.ASSETS', transfer, names, lambda: assignment(tree(transfer), 'ASSETS'))
    check('ciphertext.assets', workflow, sorted([n + '.age' for n in names] + ['transfer-manifest.json']),
          lambda: workflow_assets(read(root, workflow)))
    check('installer.review_candidate.version', package, [version], lambda: compare_versions(tree(package)))
    check('installer.review_lock.version', package, [version], lambda: dictionary_versions(tree(package)))
    check('installer.validate_native_paths.version', package, [version],
          lambda: call_argument(tree(package), '_validate_locked_native_paths', 5))
    check('installer.render_wix.version', package, [version],
          lambda: call_argument(tree(package), 'render_wix', 2))
    check('installer.output_names', package, names, lambda: sorted(
        node.right.value for node in ast.walk(tree(package))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
        and isinstance(node.left, ast.Name) and node.left.id == 'export'
        and isinstance(node.right, ast.Constant) and isinstance(node.right.value, str)
        and node.right.value.startswith('relayhush-')))
    check('review.product_version', review, [version], lambda: compare_versions(tree(review)))

    # Recognize the existing dynamic version semantics (not a Rust interpreter).
    # If unfamiliar source is encountered, manual review, never a green guess.
    def presence(path, snippets):
        source = read(root, path)
        # Discard full-line comments and simple block comments. This is a
        # deliberately narrow witness of known source forms, not proof of
        # executable Rust control flow or an authorizing semantic checker.
        source = re.sub(r'/\*.*?\*/', '', source, flags=re.DOTALL)
        source = '\n'.join(line for line in source.splitlines()
                           if not line.lstrip().startswith(('//', '#')))
        return all(snippet in source for snippet in snippets)
    installer = 'tools/windows-installer/package.py'
    check('installer.dynamic_product_binding', installer, True, lambda: presence(installer, (
        "lock['product_version'] == product_version",
        "versions.get('relayhush-desktop') == versions.get('relayhush-server') == product_version",
        "major <= 255 and minor <= 255 and build <= 65535",
        "Language='1033', Version=version,")))
    desktop = 'crates/desktop/src/update_ui.rs'
    check('updater.current_workspace_version', desktop, True, lambda: presence(desktop, (
        'const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");',
        'check_for_update_cancellable(CURRENT_VERSION, flavor, flavor.channel(), cancel)')))
    updater = 'crates/updater/src/lib.rs'
    check('updater.stable_tag_and_asset', updater, True, lambda: presence(updater, (
        'r.tag_name.strip_prefix(\'v\')', 'Version::parse(raw)',
        'Channel::Stable => v.pre.is_empty() && v.build.is_empty()',
        'v <= current || v.to_string() != raw',
        'format!("relayhush-{version}-windows-x64-client.msi")',
        'let name = flavor.asset_name(&v);',
        'stable_msi::verify(path, offer.version())')))
    msi = 'crates/updater/src/stable_msi.rs'
    check('updater.msi_expected_product_version', msi, True, lambda: presence(msi, (
        'fn verify(path: &Path, expected: &str)', '("ProductVersion", expected)',
        'property(&db, key)?.as_deref() != Some(value)')))
    return mismatches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    version = args.version
    if not VERSION.fullmatch(version) or any(v > maxv for v, maxv in zip(map(int, version.split('.')), (255,255,65535))):
        result = {'verdict': 'invalid stable version, not distribution authorization', 'mismatches': []}
        code = 2
    else:
        mismatches = audit(args.repo.resolve(), version)
        result = {'verdict': ('version-mismatch' if mismatches else 'version-consistent') +
                  ', not distribution authorization', 'mismatches': mismatches}
        code = int(bool(mismatches))
    result.update(expected_version=version, distribution_authorized=False)
    print(json.dumps(result, indent=2, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
