# Diagnostic only: builds a separate text-only publisher verifier preview; never uploads.
# This script was reviewed but cannot be executed on the Linux audit host.
param(
    [string]$TargetDir = "target/portable-publisher-lab",
    [string]$AuditDir = "dist/portable-publisher-lab-audit"
)
$ErrorActionPreference = 'Stop'
$target = 'x86_64-pc-windows-msvc'
if ($env:RUSTFLAGS -or $env:CARGO_ENCODED_RUSTFLAGS) {
    throw 'Text preview requires a clean default MSVC CRT configuration (no inherited native RUSTFLAGS).'
}
$project = (Get-Location).Path
$targetPath = [System.IO.Path]::GetFullPath((Join-Path $project $TargetDir))
$auditPath = [System.IO.Path]::GetFullPath((Join-Path $project $AuditDir))
if ((Test-Path $targetPath) -and @(Get-ChildItem -Force $targetPath).Count -ne 0) {
    throw "Nonempty target path: $targetPath. Use an isolated fresh text-preview directory."
}
if (Test-Path $auditPath) { throw "Nonfresh audit path: $auditPath." }
New-Item -ItemType Directory -Force $targetPath,$auditPath | Out-Null
$env:CARGO_TARGET_DIR = $targetPath
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
if (!(Test-Path $vswhere)) { throw 'Visual Studio vswhere is missing.' }
$dumpbin = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'VC\Tools\MSVC\**\bin\Hostx64\x64\dumpbin.exe' | Select-Object -First 1
if (!$dumpbin -or !(Test-Path $dumpbin)) { throw 'MSVC x64 dumpbin unavailable.' }
$forbidden = '(?i)(webrtc\.lib|libwebrtc|ffmpeg|avcodec|avformat|avutil|openh264|livekit[-_]|libvpx|libaom|dav1d)'
foreach ($pkg in @('relayhush-desktop','relayhush-server')) {
    $map = Join-Path $auditPath "$pkg.map"
    $feature = @()
    if ($pkg -eq 'relayhush-desktop') { $feature = @('--features','portable-provenance') }
    & cargo rustc --locked --release --no-default-features @feature --target $target -p $pkg --bin $pkg -- -C "link-arg=/MAP:$map"
    if ($LASTEXITCODE -ne 0) { throw "Build failed for $pkg" }
    $exe = Join-Path $targetPath "$target/release/$pkg.exe"
    if (!(Test-Path $exe) -or !(Test-Path $map)) { throw "Missing PE or linker map for $pkg" }
    & $dumpbin /HEADERS $exe | Out-File (Join-Path $auditPath "$pkg.headers.txt") -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw "dumpbin /HEADERS failed for $pkg" }
    & $dumpbin /DEPENDENTS $exe | Out-File (Join-Path $auditPath "$pkg.dependents.txt") -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw "dumpbin /DEPENDENTS failed for $pkg" }
    & $dumpbin /IMPORTS $exe | Out-File (Join-Path $auditPath "$pkg.imports.txt") -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw "dumpbin /IMPORTS failed for $pkg" }
    if (!(Select-String -Path (Join-Path $auditPath "$pkg.headers.txt") -Pattern '8664 machine \(x64\)' -Quiet)) { throw "PE architecture not x64: $pkg" }
    if (Select-String -Path $map,(Join-Path $auditPath "$pkg.dependents.txt"),(Join-Path $auditPath "$pkg.imports.txt") -Pattern $forbidden -Quiet) {
        throw "Unexpected media library reference in $pkg; no upload, inspect the map/imports."
    }
}
# Inspect actual release EXE, not cargo run's development profile.
$desktop = Join-Path $targetPath "$target/release/relayhush-desktop.exe"
$selfCheck = & $desktop --self-check | Out-String
if ($LASTEXITCODE -ne 0 -or $selfCheck -notmatch 'native voice compiled: false.*OS: windows') { throw 'Release EXE does not report text-only Windows build.' }
$selfCheck | Set-Content (Join-Path $auditPath 'desktop-self-check.txt')
& cargo tree --locked --offline --target $target -p relayhush-desktop -p relayhush-server -p relayhush-updater --no-default-features --features relayhush-desktop/portable-provenance -e normal,build --prefix none --format '{p}' | Out-File (Join-Path $auditPath 'cargo-target-graph.txt') -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Unable to record exact build graph.' }
if (Select-String -Path (Join-Path $auditPath 'cargo-target-graph.txt') -Pattern $forbidden -Quiet) { throw 'Unexpected native media dependency in text graph.' }
Get-FileHash (Join-Path $targetPath "$target/release/relayhush-desktop.exe"),(Join-Path $targetPath "$target/release/relayhush-server.exe") -Algorithm SHA256 | Format-Table -AutoSize | Out-File (Join-Path $auditPath 'build-sha256.txt') -Encoding utf8
python scripts/release_archive_guard.py build-evidence --desktop "$targetPath/$target/release/relayhush-desktop.exe" --server "$targetPath/$target/release/relayhush-server.exe" --out "$auditPath/build-sha256.json"
if ($LASTEXITCODE -ne 0) { throw 'Verified build evidence failed; do not package.' }
Write-Host "Text-scoped PE build, maps and import reports: $auditPath. Inspect imported system/runtime DLLs before public publication."

# Exercise exact release EXEs and collect the independently reviewed optional graph;
# keep the package entirely in this diagnostic runner's scratch directory.
python scripts/smoke_text_package.py --desktop "$targetPath/$target/release/relayhush-desktop.exe" --server "$targetPath/$target/release/relayhush-server.exe"
if ($LASTEXITCODE -ne 0) { throw 'Optional preview actual PE smoke failed' }
foreach ($pkg in @('relayhush-desktop','relayhush-server')) {
    python scripts/verify_pe_imports.py --dependents "$auditPath/$pkg.dependents.txt" --imports "$auditPath/$pkg.imports.txt" --out "$auditPath/$pkg.reviewed-dlls.txt"
    if ($LASTEXITCODE -ne 0) { throw "Unreviewed optional PE imports: $pkg" }
}
$package = Join-Path $auditPath 'scratch-package'
$archive = Join-Path $auditPath 'scratch-package.zip'
$audit = Join-Path $auditPath 'optional-scope-lock.json'
if ((Test-Path $package) -or (Test-Path $archive) -or (Test-Path $audit)) { throw 'Optional package not fresh' }
New-Item -ItemType Directory $package | Out-Null
Copy-Item "$targetPath/$target/release/relayhush-desktop.exe","$targetPath/$target/release/relayhush-server.exe",LICENSE,docs/WINDOWS-TEXT-PREVIEW.md $package
Copy-Item "$auditPath/*.reviewed-dlls.txt" $package
python scripts/collect_portable_provenance_notices.py "$package/third-party" --audit-output $audit
if ($LASTEXITCODE -ne 0) { throw 'Optional provenance notice pack blocked' }
Compress-Archive -Path "$package/*" -DestinationPath $archive
python scripts/release_archive_guard.py text $archive --evidence "$auditPath/build-sha256.json" --audit $audit
if ($LASTEXITCODE -ne 0) { throw 'Optional diagnostic ZIP guard failed' }
Write-Host 'OPTIONAL_PORTABLE_RELEASE_SHAPE_PASS (isolated diagnostic only; not published)'
