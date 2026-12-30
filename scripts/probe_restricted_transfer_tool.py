"""Private ordinary hosted-tool receipt, no identity, encryption or export."""
import os
from pathlib import Path
import sys
import tempfile

import build_noffmpeg_windows as builder
import restricted_member_transfer as transfer

def main():
    e=os.environ
    transfer.require(sys.platform=='win32' and all(e.get(k)==v for k,v in {
        'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted',
        'GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_RUN_ATTEMPT':'1'}.items()) and
        e.get('GITHUB_EVENT_NAME') in {'pull_request','workflow_dispatch'},'TRANSFER_TOOL_PROBE_SCOPE')
    with tempfile.TemporaryDirectory(prefix='rh-age-tool-probe-',dir=Path(e['RUNNER_TEMP']).resolve()) as temp:
        tools=transfer.prepare_pinned_tools(Path(temp).resolve()/'exact-tools',transfer.clean_tool_env(builder.clean_env(e)))
        transfer.require(len(tools)==2,'TRANSFER_TOOL_PROBE_COUNT')
        print('RESTRICTED_PQ_AGE_TOOL_PREFLIGHT_PASS version='+transfer.VERSION+' exact_official_windows_archive=1 tools=2 no_key_no_encrypt_no_export',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        label=str(exc) if isinstance(exc,transfer.TransferError) and str(exc).startswith('TRANSFER_') else type(exc).__name__
        raise SystemExit('RESTRICTED_PQ_AGE_TOOL_PREFLIGHT_BLOCKED '+label) from None
