#!/usr/bin/env python3
"""Compute the exact hosted final sibling root, with no glob traversal."""
import argparse
import os
from pathlib import Path
import re

class ArtifactRootError(ValueError):
    pass

def artifact_root(workspace,run_id,*,fixture=False,fresh=False):
    if not isinstance(run_id,str) or not re.fullmatch(r'[0-9]{1,20}',run_id):
        raise ArtifactRootError('invalid hosted run ID')
    project=Path(workspace).resolve(strict=True)
    if not project.is_dir():raise ArtifactRootError('checkout root is not a directory')
    root=project.parent/(('rh-nf-fixture-' if fixture else 'rh-nf-')+run_id)
    # No shell metacharacters, glob pattern, line injection or redirected path.
    if not root.is_absolute() or any(c in str(root) for c in '\n\r &|<>^%!"*?[]') or root.resolve()!=root:
        raise ArtifactRootError('invalid or redirected hosted sibling root')
    if fresh and root.exists():raise ArtifactRootError('hosted sibling root not fresh')
    return root

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture',action='store_true');args=p.parse_args()
    root=artifact_root(os.environ['GITHUB_WORKSPACE'],os.environ['GITHUB_RUN_ID'],fixture=args.fixture,fresh=True)
    with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as out:out.write('root='+str(root)+'\n')

if __name__=='__main__':main()
