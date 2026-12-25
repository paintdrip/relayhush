# No publication: isolated managed candidate MSVC build, PE/import validation,
# reviewed notices, manifest and ZIP fixture. Existing portable workflow untouched.
$ErrorActionPreference = 'Stop'
$target = 'x86_64-pc-windows-msvc'
if ($env:RUSTFLAGS -or $env:CARGO_ENCODED_RUSTFLAGS) { throw 'Unexpected inherited CRT configuration' }
$project = (Get-Location).Path
$targetPath = Join-Path $project 'target/managed-preview'
$auditPath = Join-Path $project 'dist/managed-preview-audit'
$package = Join-Path $project 'dist/managed-preview-candidate'
foreach ($path in @($targetPath,$auditPath,$package)) {
    if (Test-Path $path) { throw "Managed candidate must use fresh isolated directories: $path" }
}
New-Item -ItemType Directory $targetPath,$auditPath,$package | Out-Null
$env:CARGO_TARGET_DIR = $targetPath
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$dumpbin = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'VC\Tools\MSVC\**\bin\Hostx64\x64\dumpbin.exe' | Select-Object -First 1
if (!$dumpbin -or !(Test-Path $dumpbin)) { throw 'MSVC x64 dumpbin unavailable.' }
$forbidden = '(?i)(webrtc\.lib|libwebrtc|ffmpeg|avcodec|avformat|avutil|openh264|livekit[-_]|libvpx|libaom|dav1d)'
foreach ($pkg in @('relayhush-desktop','relayhush-server','relayhush-manager')) {
    $map = Join-Path $auditPath "$pkg.map"
    $extra = @()
    if ($pkg -eq 'relayhush-desktop') { $extra = @('--features','managed') }
    & cargo rustc --locked --release --no-default-features --target $target -p $pkg --bin $pkg @extra -- -C "link-arg=/MAP:$map"
    if ($LASTEXITCODE -ne 0) { throw "Build failed for $pkg" }
    $exe = Join-Path $targetPath "$target/release/$pkg.exe"
    if (!(Test-Path $exe) -or !(Test-Path $map)) { throw "Missing PE or linker map: $pkg" }
    foreach ($report in @('HEADERS','DEPENDENTS','IMPORTS')) {
        & $dumpbin "/$report" $exe | Out-File (Join-Path $auditPath "$pkg.$($report.ToLowerInvariant()).txt") -Encoding utf8
        if ($LASTEXITCODE -ne 0) { throw "dumpbin /$report failed" }
    }
    if (!(Select-String -Path (Join-Path $auditPath "$pkg.headers.txt") -Pattern '8664 machine \(x64\)' -Quiet)) { throw "PE architecture not x64: $pkg" }
    if (Select-String -Path $map,(Join-Path $auditPath "$pkg.dependents.txt"),(Join-Path $auditPath "$pkg.imports.txt") -Pattern $forbidden -Quiet) { throw "Unexpected native media reference: $pkg" }
    python scripts/verify_pe_imports.py --dependents "$auditPath/$pkg.dependents.txt" --imports "$auditPath/$pkg.imports.txt" --out "$package/$pkg.reviewed-dlls.txt"
    if ($LASTEXITCODE -ne 0) { throw "Unreviewed imports for $pkg" }
    Copy-Item $exe $package
}
Copy-Item LICENSE,docs/WINDOWS-MANAGED-TEXT-PREVIEW.md $package
python scripts/smoke_text_package.py --desktop "$package/relayhush-desktop.exe" --server "$package/relayhush-server.exe"
if ($LASTEXITCODE -ne 0) { throw 'Managed text candidate executable smoke failed' }
python scripts/collect_managed_notices.py "$package/third-party"
if ($LASTEXITCODE -ne 0) { throw 'Managed notices blocked' }
$version = (& python -c "import tomllib; print(tomllib.load(open('Cargo.toml','rb'))['workspace']['package']['version'])").Trim()
if ($LASTEXITCODE -ne 0) { throw 'Unable to resolve exact source version' }
python scripts/build_managed_manifest.py $package --version $version
if ($LASTEXITCODE -ne 0) { throw 'Managed manifest build blocked' }
python scripts/build_managed_manifest.py $package --version $version --verify
if ($LASTEXITCODE -ne 0) { throw 'Managed manifest verify failed' }
$archive = Join-Path $auditPath "relayhush-$version-windows-x64-managed-text-preview.zip"
Compress-Archive -Path "$package/*" -DestinationPath $archive
python -m zipfile -t $archive
if ($LASTEXITCODE -ne 0) { throw 'Managed ZIP fixture failed' }
$env:RELAYHUSH_MANAGED_PACKAGE_FIXTURE = $archive
try {
    cargo test -p relayhush-updater --locked --lib tests::managed_candidate_archive_fixture -- --exact --ignored --nocapture
    if ($LASTEXITCODE -ne 0) { throw 'Real candidate archive rejected by production ZIP validator' }
} finally { Remove-Item Env:RELAYHUSH_MANAGED_PACKAGE_FIXTURE }
Get-FileHash $archive -Algorithm SHA256 | Format-Table -AutoSize
Write-Host 'MANAGED_CANDIDATE_PACKAGE_VERIFIED_NO_UPLOAD'
