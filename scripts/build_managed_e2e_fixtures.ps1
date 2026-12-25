# Actual isolated Windows managed lifecycle fixture builder; no publishing.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_OS -cne 'Windows' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or $env:GITHUB_REF -cne 'refs/heads/managed-desktop-e2e-lab' -or $env:GITHUB_EVENT_NAME -cne 'push' -or $env:GITHUB_RUN_ATTEMPT -cne '1') { throw 'MANAGED_E2E_HOST_SCOPE_REFUSED' }
$project = (Get-Location).Path
if ([IO.Path]::GetFullPath($env:GITHUB_WORKSPACE) -ne [IO.Path]::GetFullPath($project)) { throw 'MANAGED_E2E_WORKSPACE_SCOPE_REFUSED' }
if ($env:RUSTFLAGS -or $env:CARGO_ENCODED_RUSTFLAGS -or $env:RELAYHUSH_MANAGED_E2E_ALLOWED) { throw 'MANAGED_E2E_UNEXPECTED_INHERITED_CONFIGURATION' }
$target = 'x86_64-pc-windows-msvc'
$oldVersion = '0.1.0-alpha.2'
$nextVersion = '0.1.0-alpha.3'
$badVersion = '0.1.0-alpha.4'
$manifestPath = Join-Path $project 'Cargo.toml'
$lockPath = Join-Path $project 'Cargo.lock'
$fixtureRoot = Join-Path $project 'dist/managed-e2e-fixtures'
$baselinePackage = Join-Path $project 'dist/managed-preview-candidate'
$baselineAudit = Join-Path $project 'dist/managed-preview-audit'
$targetPath = Join-Path $project 'target/managed-preview'
foreach ($path in @($fixtureRoot,$baselinePackage,$baselineAudit,$targetPath)) { if (Test-Path -LiteralPath $path) { throw 'MANAGED_E2E_EXPECTED_FRESH_DIRECTORIES' } }
$sourceVersion = (& python -c "import tomllib; print(tomllib.load(open('Cargo.toml','rb'))['workspace']['package']['version'])").Trim()
if ($LASTEXITCODE -ne 0 -or $sourceVersion -cne $oldVersion) { throw 'MANAGED_E2E_BASELINE_SOURCE_VERSION_REFUSED' }
$manifestOriginal = [IO.File]::ReadAllBytes($manifestPath)
$lockOriginal = [IO.File]::ReadAllBytes($lockPath)
$manifestHash = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash
$lockHash = (Get-FileHash -LiteralPath $lockPath -Algorithm SHA256).Hash

# Baseline invokes the existing full MSVC PE/import/link map + smoke + notices +
# manifest + production ZIP gate. Its outputs are copied before any version bump.
& (Join-Path $project 'scripts/build_and_verify_managed_pe.ps1')
$baselineZip = Join-Path $baselineAudit "relayhush-$oldVersion-windows-x64-managed-text-preview.zip"
if (!(Test-Path -LiteralPath $baselineZip -PathType Leaf) -or !(Test-Path -LiteralPath $baselinePackage -PathType Container)) { throw 'MANAGED_E2E_BASELINE_BUILD_MISSING' }
New-Item -ItemType Directory -Path $fixtureRoot | Out-Null
$oldPackage = Join-Path $fixtureRoot 'old-package'
$nextPackage = Join-Path $fixtureRoot 'next-package'
$badPackage = Join-Path $fixtureRoot 'bad-package'
$oldZip = Join-Path $fixtureRoot "relayhush-$oldVersion-windows-x64-managed-text-preview.zip"
$nextZip = Join-Path $fixtureRoot "relayhush-$nextVersion-windows-x64-managed-text-preview.zip"
$badZip = Join-Path $fixtureRoot "relayhush-$badVersion-windows-x64-managed-text-preview.zip"
Copy-Item -LiteralPath $baselineZip -Destination $oldZip
if ((Get-FileHash -LiteralPath $oldZip -Algorithm SHA256).Hash -cne (Get-FileHash -LiteralPath $baselineZip -Algorithm SHA256).Hash) { throw 'MANAGED_E2E_BASELINE_ZIP_COPY_MISMATCH' }
Copy-Item -LiteralPath $baselinePackage -Destination $oldPackage -Recurse
Copy-Item -LiteralPath $baselinePackage -Destination $nextPackage -Recurse
& python scripts/managed_e2e_fixtures.py self-check (Join-Path $oldPackage 'relayhush-desktop.exe') $oldVersion
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_BASELINE_REAL_VERSION_REFUSED' }
Write-Host 'MANAGED_E2E_BASELINE_PACKAGE_COPIED'

# Reuse the actual baseline release dependency cache. Temporarily bump only
# nine local workspace package versions, never a registry dependency or source.
# Restore original manifest/lock bytes in finally, even on a failed build.
$env:CARGO_TARGET_DIR = $targetPath
$nextAudit = Join-Path $fixtureRoot 'next-desktop-audit'
New-Item -ItemType Directory -Path $nextAudit | Out-Null
$map = Join-Path $nextAudit 'relayhush-desktop.map'
try {
    & python scripts/managed_e2e_fixtures.py bump $project
    if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_LOCAL_VERSION_BUMP_REFUSED' }
    & cargo rustc --locked --offline --release --no-default-features --target $target -p relayhush-desktop --bin relayhush-desktop --features managed -- -C "link-arg=/MAP:$map"
    if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA3_DESKTOP_BUILD_FAILED' }
    $exe = Join-Path $targetPath "$target/release/relayhush-desktop.exe"
    if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or !(Test-Path -LiteralPath $map -PathType Leaf)) { throw 'MANAGED_E2E_ALPHA3_PE_MAP_MISSING' }
    # Copy the newly compiled actual desktop into the copied stable package;
    # manager and server remain byte-identical actual baseline executables.
    Copy-Item -LiteralPath $exe -Destination (Join-Path $nextPackage 'relayhush-desktop.exe') -Force
} finally {
    [IO.File]::WriteAllBytes($manifestPath,$manifestOriginal)
    [IO.File]::WriteAllBytes($lockPath,$lockOriginal)
    if ((Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash -cne $manifestHash -or (Get-FileHash -LiteralPath $lockPath -Algorithm SHA256).Hash -cne $lockHash) { throw 'MANAGED_E2E_SOURCE_RESTORE_FAILED' }
    Write-Host 'MANAGED_E2E_EXACT_SOURCE_MANIFESTS_RESTORED'
}

# Audit alpha3's actual new PE and map independently, not the baseline report.
$nextExe = Join-Path $nextPackage 'relayhush-desktop.exe'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$dumpbin = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'VC\Tools\MSVC\**\bin\Hostx64\x64\dumpbin.exe' | Select-Object -First 1
if (!$dumpbin -or !(Test-Path -LiteralPath $dumpbin -PathType Leaf)) { throw 'MANAGED_E2E_MSVC_DUMPBIN_MISSING' }
$forbidden = '(?i)(webrtc\.lib|libwebrtc|ffmpeg|avcodec|avformat|avutil|openh264|livekit[-_]|libvpx|libaom|dav1d)'
foreach ($report in @('HEADERS','DEPENDENTS','IMPORTS')) {
    & $dumpbin "/$report" $nextExe | Out-File (Join-Path $nextAudit "relayhush-desktop.$($report.ToLowerInvariant()).txt") -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA3_DUMPBIN_FAILED' }
}
$headers = Join-Path $nextAudit 'relayhush-desktop.headers.txt'
$depends = Join-Path $nextAudit 'relayhush-desktop.dependents.txt'
$imports = Join-Path $nextAudit 'relayhush-desktop.imports.txt'
if (!(Select-String -LiteralPath $headers -Pattern '8664 machine \(x64\)' -Quiet)) { throw 'MANAGED_E2E_ALPHA3_PE_NOT_X64' }
if (Select-String -LiteralPath $map,$depends,$imports -Pattern $forbidden -Quiet) { throw 'MANAGED_E2E_ALPHA3_NATIVE_MEDIA_REFUSED' }
$reviewed = Join-Path $nextPackage 'relayhush-desktop.reviewed-dlls.txt'
Remove-Item -LiteralPath $reviewed
& python scripts/verify_pe_imports.py --dependents $depends --imports $imports --out $reviewed
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA3_IMPORTS_REFUSED' }
& python scripts/managed_e2e_fixtures.py self-check $nextExe $nextVersion
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA3_REAL_VERSION_REFUSED' }
Write-Host 'MANAGED_E2E_ALPHA3_REAL_PE_IMPORTS_VERIFIED'

# Build alpha3 manifest and intentional alpha4 mismatch: identical previous
# alpha3 desktop bytes, same stable manager/server/notices; only manifest varies.
Remove-Item -LiteralPath (Join-Path $nextPackage 'managed-package.json')
& python scripts/build_managed_manifest.py $nextPackage --version $nextVersion
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA3_MANIFEST_REFUSED' }
Copy-Item -LiteralPath $nextPackage -Destination $badPackage -Recurse
Remove-Item -LiteralPath (Join-Path $badPackage 'managed-package.json')
& python scripts/build_managed_manifest.py $badPackage --version $badVersion
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_ALPHA4_MISMATCH_MANIFEST_REFUSED' }
Compress-Archive -Path "$nextPackage/*" -DestinationPath $nextZip
Compress-Archive -Path "$badPackage/*" -DestinationPath $badZip
& python scripts/managed_e2e_fixtures.py verify $oldPackage $oldZip $nextPackage $nextZip $badPackage $badZip
if ($LASTEXITCODE -ne 0) { throw 'MANAGED_E2E_FIXTURE_INVENTORY_REFUSED' }

# Genuine production structural ZIP validator: all three exact package bytes;
# source has already been restored to the baseline before compiling tests.
try {
    foreach ($zip in @($oldZip,$nextZip,$badZip)) {
        $env:RELAYHUSH_MANAGED_PACKAGE_FIXTURE = (Resolve-Path -LiteralPath $zip).Path
        $report = & cargo test -p relayhush-updater --locked --offline --lib tests::managed_candidate_archive_fixture -- --exact --ignored --nocapture 2>&1
        $result = $LASTEXITCODE
        $report | ForEach-Object { Write-Host $_ }
        $text = $report -join "`n"
        if ($result -ne 0 -or $text -notmatch 'MANAGED_REAL_ZIP_POLICY_PASS_NO_INSTALL' -or $text -notmatch 'test result: ok\. 1 passed; 0 failed') { throw 'MANAGED_E2E_PRODUCTION_ZIP_POLICY_REFUSED' }
    }
} finally { Remove-Item Env:RELAYHUSH_MANAGED_PACKAGE_FIXTURE -ErrorAction SilentlyContinue }
Write-Host 'MANAGED_E2E_ALL_THREE_ACTUAL_ARCHIVES_POLICY_VERIFIED'

# Test-only fixture bootstrap, never a production publisher token. All paths
# absolute and digest pins computed only after actual archive verification.
try {
    $env:RELAYHUSH_E2E_OLD_ZIP = (Resolve-Path -LiteralPath $oldZip).Path
    $env:RELAYHUSH_E2E_NEXT_ZIP = (Resolve-Path -LiteralPath $nextZip).Path
    $env:RELAYHUSH_E2E_BAD_ZIP = (Resolve-Path -LiteralPath $badZip).Path
    $env:RELAYHUSH_E2E_OLD_SHA256 = (Get-FileHash -LiteralPath $oldZip -Algorithm SHA256).Hash.ToLowerInvariant()
    $env:RELAYHUSH_E2E_NEXT_SHA256 = (Get-FileHash -LiteralPath $nextZip -Algorithm SHA256).Hash.ToLowerInvariant()
    $env:RELAYHUSH_E2E_BAD_SHA256 = (Get-FileHash -LiteralPath $badZip -Algorithm SHA256).Hash.ToLowerInvariant()
    $digests = @($env:RELAYHUSH_E2E_OLD_SHA256,$env:RELAYHUSH_E2E_NEXT_SHA256,$env:RELAYHUSH_E2E_BAD_SHA256)
    if (@($digests | Select-Object -Unique).Count -ne 3) { throw 'MANAGED_E2E_DISTINCT_FIXTURE_DIGESTS_REQUIRED' }
    Write-Host "MANAGED_E2E_OLD_SHA256 $env:RELAYHUSH_E2E_OLD_SHA256"
    Write-Host "MANAGED_E2E_NEXT_SHA256 $env:RELAYHUSH_E2E_NEXT_SHA256"
    Write-Host "MANAGED_E2E_BAD_SHA256 $env:RELAYHUSH_E2E_BAD_SHA256"
    $env:RELAYHUSH_MANAGED_E2E_ALLOWED = '1'
    $report = & cargo test -p relayhush-manager --locked --offline --lib runtime::e2e::actual_managed_desktop_lifecycle -- --exact --ignored --nocapture 2>&1
    $result = $LASTEXITCODE
    $report | ForEach-Object { Write-Host $_ }
    $text = $report -join "`n"
    if ($result -ne 0 -or $text -notmatch 'MANAGED_DESKTOP_E2E_PASS' -or $text -notmatch 'test result: ok\. 1 passed; 0 failed') { throw 'MANAGED_E2E_ACTUAL_LIFECYCLE_NOT_VERIFIED' }
} finally {
    foreach ($key in @('RELAYHUSH_E2E_OLD_ZIP','RELAYHUSH_E2E_NEXT_ZIP','RELAYHUSH_E2E_BAD_ZIP','RELAYHUSH_E2E_OLD_SHA256','RELAYHUSH_E2E_NEXT_SHA256','RELAYHUSH_E2E_BAD_SHA256','RELAYHUSH_MANAGED_E2E_ALLOWED')) { Remove-Item "Env:$key" -ErrorAction SilentlyContinue }
}
Write-Host 'MANAGED_E2E_ACTUAL_LIFECYCLE_FIXTURES_COMPLETE_NO_UPLOAD'
