#Requires -Version 7.2
[CmdletBinding()]
param(
    [ValidateSet('Build','Run','Verify','Check')][string]$Action = 'Build',
    [string]$SdkArchive,
    [switch]$DownloadSdk,
    [switch]$AllowNetwork,
    [switch]$WindowsNativeRenderer
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
. (Join-Path $PSScriptRoot 'member-flavour.ps1')
$work = if ($WindowsNativeRenderer) { Join-Path $root 'target/voice-assisted-legacy-dx12' } else { Join-Path $root 'target/voice-assisted' }
$triple = 'x86_64-pc-windows-msvc'
$toolchain = '1.101.0-' + $triple
$sdkUrl = 'https://github.com/livekit/rust-sdks/releases/download/webrtc-a6e4448/webrtc-win-x64-release.zip'
$sdkHash = '464c2aff2ff84f78e08c205a21cff82ef093a2532cf0bd800bb34347a0f0360c'
$desktop = Join-Path $work "$triple/release/relayhush-desktop.exe"
$server = Join-Path $work "$triple/release/relayhush-server.exe"

function Assert-SdkArchive([string]$Path) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw 'SDK archive not found' }
    $actual = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actual -ne $sdkHash) { throw 'SDK checksum mismatch: delete the bad download and obtain the exact official archive' }
}
function Assert-Binaries {
    if (!(Test-Path -LiteralPath $desktop -PathType Leaf) -or !(Test-Path -LiteralPath $server -PathType Leaf)) {
        throw 'Local voice executables unavailable. Successfully run -Action Build first.'
    }
    $output = & $desktop --self-check | Out-String
    if ($LASTEXITCODE -ne 0 -or !(Test-VoiceSourceSelfCheck $output ([bool]$WindowsNativeRenderer))) {
        throw 'The local executable is not the selected native UI/voice flavour. Rebuild from this source. No text-only or legacy substitution.'
    }
    Write-Host $output.Trim()
    Write-Host ("PRIVATE_VOICE_WINDOWS_RELEASE_BYTES desktop={0} server={1} (EXEs only; not ZIP or install size)" -f (Get-Item -LiteralPath $desktop).Length,(Get-Item -LiteralPath $server).Length)
}
function Assert-Prerequisites {
    if (!(Get-Command rustup -ErrorAction SilentlyContinue)) {
        throw 'Install Rustup and the exact x64 MSVC Rust toolchain from rust-lang.org, plus the official MSVC C++ build tools'
    }
    $installed = & rustup toolchain list | Out-String
    if ($LASTEXITCODE -ne 0 -or $installed -notmatch [regex]::Escape($toolchain)) {
        throw "Install the exact toolchain manually: rustup toolchain install $toolchain"
    }
    $rust = & rustup run $toolchain rustc -Vv | Out-String
    if ($LASTEXITCODE -ne 0 -or $rust -notmatch 'commit-hash: 4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25' -or
        $rust -notmatch 'host: x86_64-pc-windows-msvc') {
        throw 'Exact reviewed Rust compiler hash/host not found'
    }
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
    if (!(Test-Path -LiteralPath $vswhere -PathType Leaf)) { throw 'Official Visual Studio C++ Build Tools/vswhere not found' }
    $vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($LASTEXITCODE -ne 0 -or !$vs) { throw 'Visual Studio MSVC x64 C++ component missing; use the official Visual Studio Installer' }
    $sdkHeaders = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10/Include'
    if (!(Test-Path -LiteralPath $sdkHeaders -PathType Container)) { throw 'Windows SDK headers not found; install Windows SDK in Visual Studio Installer' }
    if (!(Get-Command cmake -ErrorAction SilentlyContinue)) { Write-Warning 'CMake not found on PATH; some native dependencies may require the official CMake tool.' }
    if (!(Get-Command nasm -ErrorAction SilentlyContinue)) { Write-Warning 'NASM not found on PATH; some native dependencies may require it. See AWS-LC Windows prerequisites.' }
    $driveRoot = [IO.Path]::GetPathRoot($root)
    try {
        $drive = [IO.DriveInfo]::new($driveRoot)
        Write-Host ('Available volume space: {0:N1} GiB' -f ($drive.AvailableFreeSpace / 1GB))
        if ($drive.AvailableFreeSpace -lt 15GB) { Write-Warning 'Reserve approximately 15 GiB for the SDK and full optimized build; exact needs vary.' }
    } catch { Write-Warning 'Could not estimate workspace volume free space.' }
    if (!$WindowsNativeRenderer) {
        $binRoot = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10/bin'
        $fxc = @(Get-ChildItem -LiteralPath $binRoot -Directory -ErrorAction SilentlyContinue | Where-Object {
            $_.Name -match '^10\.0\.\d+\.\d+$' -and (Test-Path -LiteralPath (Join-Path $_.FullName 'x64/fxc.exe') -PathType Leaf)
        })
        if (!$fxc.Count) { Write-Warning 'No fxc.exe in the standard Windows SDK x64 path. GPUI also searches the registered SDK. If the build cannot find fxc.exe, add Windows SDK in Visual Studio Installer.' }
    }
    Write-Host 'PASS: exact Rust compiler, MSVC x64 component and Windows SDK headers found. Build remains the final toolchain check.'
}
function Invoke-LocalBuild {
    if ([bool]$SdkArchive -eq [bool]$DownloadSdk) { throw 'Choose exactly one: -SdkArchive <file> or -DownloadSdk' }
    if ($DownloadSdk -and !$AllowNetwork) { throw 'Explicit -AllowNetwork is required for downloading the SDK' }
    if ($SdkArchive) {
        $script:SdkArchive = (Resolve-Path -LiteralPath $SdkArchive).Path
        Assert-SdkArchive $SdkArchive
    }
    Assert-Prerequisites
    # Compilation intentionally uses the reviewed native CRT configuration only.
    foreach ($name in @('CARGO_ENCODED_RUSTFLAGS','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTC','CARGO_BUILD_TARGET','GPUI_SHADERS_DIR','GPUI_FXC_PATH')) {
        if ([Environment]::GetEnvironmentVariable($name,'Process')) {
            throw "Unexpected build override $name; use a clean developer PowerShell."
        }
    }
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    $scratch = Join-Path $work ('sdk-' + [Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $scratch | Out-Null
    $previous = @{}
    foreach ($name in @('RUSTFLAGS','LK_CUSTOM_WEBRTC','CARGO_TARGET_DIR')) {
        $previous[$name] = [Environment]::GetEnvironmentVariable($name,'Process')
    }
    Push-Location $root
    try {
        $archive = $SdkArchive
        if ($DownloadSdk) {
            $archive = Join-Path $scratch 'webrtc-win-x64-release.zip'
            Write-Host "Direct download from the official LiveKit release (114 MB): $sdkUrl"
            Invoke-WebRequest -Uri $sdkUrl -OutFile $archive -TimeoutSec 900
            Assert-SdkArchive $archive
        }
        else { Assert-SdkArchive $archive }
        $extract = Join-Path $scratch 'extracted'
        Expand-Archive -LiteralPath $archive -DestinationPath $extract
        $sdk = Join-Path $extract 'win-x64-release'
        $license = Join-Path $sdk 'LICENSE.md'
        if (!(Test-Path -LiteralPath $license -PathType Leaf) -or
            (Get-FileHash -LiteralPath $license).Hash.ToLowerInvariant() -ne '118329b312ed24efd1ae1a7b16c1ce51f7890d30ddc7e7075a04a9cd30c096c2') {
            throw 'Unexpected pinned SDK layout or notice bytes'
        }
        if (!$WindowsNativeRenderer) {
            $notice = Join-Path $work 'WebRTC-LICENSE.md'
            if (!(Test-Path -LiteralPath $notice)) { [IO.File]::Copy($license,$notice,$false) }
            if ((Get-FileHash -LiteralPath $notice).Hash -cne (Get-FileHash -LiteralPath $license).Hash) {
                throw 'Mismatched existing SDK notice. Use a fresh source directory.'
            }
        }
        $env:LK_CUSTOM_WEBRTC = $sdk
        $env:RUSTFLAGS = '-C target-feature=+crt-static'
        $env:CARGO_TARGET_DIR = $work
        if ($AllowNetwork) {
            Write-Host 'Fetching exact Cargo.lock dependencies via Cargo. No installer or admin privileges.'
            & rustup run $toolchain cargo fetch --locked --target $triple
            if ($LASTEXITCODE -ne 0) { throw 'Locked Cargo dependency fetch failed' }
        }
        Write-Host 'Compiling native Rust desktop with voice + local control server. This can take many minutes.'
        $features = Get-VoiceSourceFeatures ([bool]$WindowsNativeRenderer)
        & rustup run $toolchain cargo build --frozen --no-default-features --target $triple --release -p relayhush-desktop --features "$features,relayhush-server/sfu-gateway" -p relayhush-server
        if ($LASTEXITCODE -ne 0) { throw 'Local build failed; check official MSVC/SDK prerequisites and Cargo output' }
        Assert-Binaries
        Write-Host "Private build ready: $work. Do not redistribute linked executables."
    } finally {
        Pop-Location
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process')
        }
        Remove-Item -LiteralPath $scratch -Recurse -Force
    }
}
function Local-Server([int]$Port,[string]$Database,[string]$Url,[string]$Key,[string]$Secret) {
    $psi = [Diagnostics.ProcessStartInfo]::new($server)
    $psi.UseShellExecute = $false
    $psi.WorkingDirectory = Split-Path -Parent $Database
    $psi.Environment['RELAYHUSH_BIND'] = "127.0.0.1:$Port"
    $psi.Environment['RELAYHUSH_DB'] = $Database
    $psi.Environment['RELAYHUSH_LIVEKIT_URL'] = "ws://127.0.0.1:$Port"
    $psi.Environment['RELAYHUSH_LIVEKIT_UPSTREAM'] = $Url
    $psi.Environment['RELAYHUSH_LIVEKIT_KEY'] = $Key
    $psi.Environment['RELAYHUSH_LIVEKIT_SECRET'] = $Secret
    return [Diagnostics.Process]::Start($psi)
}
function Stop-OwnProcess($Process) {
    if ($null -ne $Process) {
        if (!$Process.HasExited) { $Process.Kill(); $Process.WaitForExit() }
        $Process.Dispose()
    }
}
function Wait-Health($Process,[int]$Port) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($clock.Elapsed.TotalSeconds -lt 20) {
        if ($Process.HasExited) { throw 'Local control server exited before health check; check occupied port or configuration' }
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -NoProxy -TimeoutSec 2
            if ($health.status -eq 'ok' -and !$Process.HasExited) { return }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    throw 'Local control server health timeout'
}
function Assert-LocalSfu {
    if ($env:RELAYHUSH_LIVEKIT_UPSTREAM -notmatch '^ws://127\.0\.0\.1:[1-9][0-9]{0,4}$') {
        throw 'Run mode requires explicit loopback LiveKit URL ws://127.0.0.1:<port>; no public deployment'
    }
    if (([uri]$env:RELAYHUSH_LIVEKIT_UPSTREAM).Port -gt 65535 -or
        [string]::IsNullOrWhiteSpace($env:RELAYHUSH_LIVEKIT_KEY) -or
        [string]::IsNullOrWhiteSpace($env:RELAYHUSH_LIVEKIT_SECRET) -or
        [Text.Encoding]::UTF8.GetByteCount($env:RELAYHUSH_LIVEKIT_SECRET) -lt 32) {
        throw 'Set the matching operator LiveKit key and >=32-byte secret in this shell'
    }
}
function Assert-PortFree([int]$Port) {
    $check = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$Port)
    try { $check.Start() } catch { throw "Local port $Port is occupied. No existing process will be stopped." }
    finally { $check.Stop() }
}
function Encode-Base64Url([byte[]]$Bytes) {
    return [Convert]::ToBase64String($Bytes).TrimEnd('=').Replace('+','-').Replace('/','_')
}
function Assert-SfuReady {
    $id = [Guid]::NewGuid().ToString()
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $header = Encode-Base64Url ([Text.Encoding]::UTF8.GetBytes('{"alg":"HS256","typ":"JWT"}'))
    $body = ConvertTo-Json -Compress -Depth 4 @{iss=$env:RELAYHUSH_LIVEKIT_KEY;sub="probe-$id";nbf=($now-5);exp=($now+60);video=@{roomJoin=$true;room="probe-$id"}}
    $payload = Encode-Base64Url ([Text.Encoding]::UTF8.GetBytes($body))
    $signed = "$header.$payload"
    $hmac = [Security.Cryptography.HMACSHA256]::new([Text.Encoding]::UTF8.GetBytes($env:RELAYHUSH_LIVEKIT_SECRET))
    try { $signature = Encode-Base64Url ($hmac.ComputeHash([Text.Encoding]::ASCII.GetBytes($signed))) }
    finally { $hmac.Dispose() }
    $uri = $env:RELAYHUSH_LIVEKIT_UPSTREAM.Replace('ws://','http://') + '/rtc/validate'
    try {
        $response = Invoke-WebRequest -Uri $uri -Headers @{Authorization="Bearer $signed.$signature"} -NoProxy -TimeoutSec 5 -SkipHttpErrorCheck -MaximumRedirection 0
    } catch {
        throw 'Local LiveKit unreachable or invalid HTTP response. Start the official isolated SFU and check its port.'
    }
    if ($response.StatusCode -ne 200) { throw "Local LiveKit token validation failed (HTTP $($response.StatusCode)); verify API key and secret match. No token logged." }
    Write-Host 'Local LiveKit accepted a short-lived signed probe JWT. This is signaling authorization, not ICE or media verification.'
}
function Start-LocalGui {
    Assert-LocalSfu
    Assert-Binaries
    Assert-SfuReady
    Assert-PortFree 8080
    $data = Join-Path $work 'local-data'
    New-Item -ItemType Directory -Force -Path $data | Out-Null
    $instance = $null
    $gui = $null
    try {
        $instance = Local-Server 8080 (Join-Path $data 'relayhush.sqlite') $env:RELAYHUSH_LIVEKIT_UPSTREAM $env:RELAYHUSH_LIVEKIT_KEY $env:RELAYHUSH_LIVEKIT_SECRET
        Wait-Health $instance 8080
        # Member process does not inherit local server storage, SFU configuration or the operator's long-lived relay secret.
        $psi = [Diagnostics.ProcessStartInfo]::new($desktop)
        $psi.UseShellExecute = $false
        $psi.WorkingDirectory = $data
        foreach ($name in @('RELAYHUSH_BIND','RELAYHUSH_DB','RELAYHUSH_LIVEKIT_URL','RELAYHUSH_LIVEKIT_UPSTREAM','RELAYHUSH_LIVEKIT_KEY','RELAYHUSH_LIVEKIT_SECRET','RELAYHUSH_TURN_URL','RELAYHUSH_TURN_SHARED_SECRET')) {
            [void]$psi.Environment.Remove($name)
        }
        Write-Host 'Native GUI is launching against http://127.0.0.1:8080. Open the same local EXE separately for a second identity.'
        Write-Host 'Control server will stop when this launcher-owned GUI closes. SFU must already be running.'
        $gui = [Diagnostics.Process]::Start($psi)
        $gui.WaitForExit()
        if ($gui.ExitCode -ne 0) { throw 'Native GUI exited with an error' }
    } finally {
        Stop-OwnProcess $gui
        Stop-OwnProcess $instance
    }
}
function Verify-NativeLocalBuild {
    Assert-Binaries
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('relayhush-voice-smoke-' + [Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $tmp | Out-Null
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
    $listener.Start()
    $port = $listener.LocalEndpoint.Port
    $listener.Stop()
    $key = 'test-' + [Guid]::NewGuid().ToString()
    $secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    $url = 'ws://127.0.0.1:7880'
    $endpoint = "http://127.0.0.1:$port"
    $expectedGateway = "ws://127.0.0.1:$port"
    $instance = $null
    try {
        $instance = Local-Server $port (Join-Path $tmp 'smoke.sqlite') $url $key $secret
        Wait-Health $instance $port
        function Post([string]$Path,$Body,[string]$Token = '') {
            $headers = @{}
            if ($Token) { $headers.Authorization = "Bearer $Token" }
            Invoke-RestMethod -Uri ($endpoint + $Path) -Method Post -ContentType 'application/json' -Headers $headers -Body (ConvertTo-Json -Compress $Body) -NoProxy -TimeoutSec 5
        }
        $aliceAccount = Post '/api/register' @{name='Assisted Alice'}
        $bobAccount = Post '/api/register' @{name='Assisted Bob'}
        $alice = $aliceAccount.token
        $bob = $bobAccount.token
        $space = (Post '/api/spaces' @{name='Assisted room'} $alice).id
        $base = "/api/spaces/$space"
        $status = 0
        $null = Invoke-RestMethod -Uri "$endpoint$base/call/join" -Method Post -ContentType 'application/json' -Body '{}' -Headers @{Authorization="Bearer $bob"} -NoProxy -TimeoutSec 5 -SkipHttpErrorCheck -StatusCodeVariable status
        if ($status -ne 403) { throw 'Outsider call authorization not denied' }
        $invite = (Post "$base/invite" @{} $alice).code
        $null = Post '/api/join' @{code=$invite} $bob
        $a = Post "$base/call/join" @{} $alice
        $b = Post "$base/call/join" @{} $bob
        $one = Post "$base/call/token" @{lease=$a.lease;mode='sfu'} $alice
        $two = Post "$base/call/token" @{lease=$b.lease;mode='sfu'} $bob
        $subjects = @()
        $expected = @(
            @{response=$one; lease=$a.lease; user=$aliceAccount.user_id},
            @{response=$two; lease=$b.lease; user=$bobAccount.user_id}
        )
        foreach ($item in $expected) {
            $tokenResponse = $item.response
            if ($tokenResponse.url -cne $expectedGateway) { throw 'Unexpected or private upstream exposed as member token endpoint' }
            $parts = $tokenResponse.token.Split('.')
            if ($parts.Length -ne 3) { throw 'Invalid JWT format' }
            $hmac = [Security.Cryptography.HMACSHA256]::new([Text.Encoding]::UTF8.GetBytes($secret))
            try { $signature = [Convert]::ToBase64String($hmac.ComputeHash([Text.Encoding]::ASCII.GetBytes("$($parts[0]).$($parts[1])"))).TrimEnd('=').Replace('+','-').Replace('/','_') }
            finally { $hmac.Dispose() }
            if ($signature -cne $parts[2]) { throw 'JWT signature mismatch' }
            $encoded = $parts[1].Replace('-','+').Replace('_','/')
            while ($encoded.Length % 4) { $encoded += '=' }
            $claims = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encoded)) | ConvertFrom-Json
            if ($claims.iss -ne $key -or $claims.video.room -ne "space-$space" -or !$claims.video.roomJoin -or $claims.video.canPublishData) {
                throw 'Unexpected authenticated room grants'
            }
            $leaseHash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes([string]$item.lease))).ToLowerInvariant().Substring(0,32)
            $expectedSubject = "user-$($item.user).$leaseHash"
            if ($claims.sub -cne $expectedSubject) { throw 'Signed SFU identity does not bind the exact current user and lease' }
            $subjects += $claims.sub
        }
        if ($subjects[0] -eq $subjects[1]) { throw 'Participant identities must differ' }
        Write-Host 'PASS: actual native-feature executable; actual loopback server health; outsider rejected; two invited identities and distinct signed scoped SFU JWTs. No SFU packets or devices tested.'
    } finally {
        Stop-OwnProcess $instance
        Remove-Item -LiteralPath $tmp -Recurse -Force
    }
}
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne [Runtime.InteropServices.Architecture]::X64) {
    throw 'This helper supports native Windows x64 only'
}
switch ($Action) {
    'Build' { Invoke-LocalBuild }
    'Run' { Start-LocalGui }
    'Verify' { Verify-NativeLocalBuild }
    'Check' { Assert-Prerequisites }
}
