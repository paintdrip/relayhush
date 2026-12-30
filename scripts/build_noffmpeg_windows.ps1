$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:GITHUB_REF -ne 'refs/heads/media-native-sdk-20261228' -or $env:GITHUB_EVENT_NAME -ne 'push' -or $env:GITHUB_RUN_ATTEMPT -ne '1') { throw 'NOFFMPEG_BUILD_REFUSED' }
& "$PSScriptRoot/preflight_windows_noffmpeg.ps1" -MinimumGiB 60
& python "$PSScriptRoot/build_noffmpeg_windows.py"
if ($LASTEXITCODE -ne 0) { throw 'NOFFMPEG_BUILD_FAILED: see fixed phase label; no upload' }
