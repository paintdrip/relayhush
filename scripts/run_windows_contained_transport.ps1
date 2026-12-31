# Exact consumer device-free transport evidence; no media is ever started on the host.
param([Parameter(Mandatory=$true)][string]$DesktopExe,[Parameter(Mandatory=$true)][string]$ServerExe,[Parameter(Mandatory=$true)][string]$LiveKitExe,[Parameter(Mandatory=$true)][string]$ExpectedDesktopSha256,[Parameter(Mandatory=$true)][string]$ExpectedServerSha256,[Parameter(Mandatory=$true)][string]$ExpectedLiveKitSha256,[ValidateSet('servercore','server-full')][string]$ImageFamily='servercore',[string]$EvidencePath='',[switch]$OrdinaryStockDiagnostic)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or $env:GITHUB_RUN_ATTEMPT -ne '1' -or $env:GITHUB_RUN_ID -notmatch '^[1-9][0-9]{0,20}$') { throw 'Scope: fresh project-hosted Windows job required' }
if($OrdinaryStockDiagnostic){
    if($env:GITHUB_EVENT_NAME -ne 'pull_request' -or $env:GITHUB_ACTOR -cne 'paintdrip' -or $env:GITHUB_HEAD_REF -cne 'native-runtime-evidence-recovery-20261231' -or $env:GITHUB_BASE_REF -cne 'main' -or !$EvidencePath -or ![IO.Path]::GetFullPath($EvidencePath).StartsWith([IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Exact ordinary stock containment scope required'}
} elseif($env:GITHUB_EVENT_NAME -ne 'push'){throw 'Exact hosted push scope required'}
. ([IO.Path]::Combine($PSScriptRoot,'windows_ps51_system_modules.ps1'))
# Only the already installed local Windows engine on this scoped hosted runner.
# A previous fresh runner had docker.exe but its named pipe was unavailable.
$localPipe = 'npipe:////./pipe/docker_engine'
if (($env:DOCKER_HOST -and $env:DOCKER_HOST -cne $localPipe) -or ($env:DOCKER_CONTEXT -and $env:DOCKER_CONTEXT -cne 'default')) { throw 'Different Docker endpoint refused' }
$activeContext = @(docker context show 2>$null)
if ($LASTEXITCODE -or $activeContext.Count -ne 1 -or $activeContext[0] -cne 'default') { throw 'Different Docker context refused' }
$contextEndpoint = @(docker context inspect default --format '{{.Endpoints.docker.Host}}' 2>$null)
if ($LASTEXITCODE -or $contextEndpoint.Count -ne 1 -or $contextEndpoint[0] -cne $localPipe) { throw 'Different Docker context endpoint refused' }
function Test-LocalWindowsEngine {
    try {
        $kind = @(docker --host $localPipe info --format '{{.OSType}}' 2>$null)
        return ($LASTEXITCODE -eq 0 -and $kind.Count -eq 1 -and $kind[0] -ceq 'windows')
    } catch { return $false }
}
if (!(Test-LocalWindowsEngine)) {
    $service = Get-Service -Name 'docker' -ErrorAction SilentlyContinue
    if ($null -eq $service) { throw 'No Windows Docker engine' }
    if ($service.Status -eq 'Stopped') { Start-Service -Name 'docker' -ErrorAction Stop }
    elseif ($service.Status -notin @('Running','StartPending')) { throw 'No Windows Docker engine' }
    $service.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Running,[TimeSpan]::FromSeconds(20))
    $ready = $false
    $until = [DateTime]::UtcNow.AddSeconds(25)
    while ([DateTime]::UtcNow -lt $until) {
        if (Test-LocalWindowsEngine) { $ready=$true;break }
        Start-Sleep -Seconds 1
    }
    if (!$ready) { throw 'No Windows Docker engine' }
    Write-Output 'HOSTED_LOCAL_WINDOWS_DOCKER_READY_AFTER_SERVICE_CHECK'
}
if (!(Test-LocalWindowsEngine)) { throw 'No Windows Docker engine' }
$DesktopExe=(Resolve-Path -LiteralPath $DesktopExe).Path; $ServerExe=(Resolve-Path -LiteralPath $ServerExe).Path; $LiveKitExe=(Resolve-Path -LiteralPath $LiveKitExe).Path
$hashes=@{desktop=(Get-FileHash -LiteralPath $DesktopExe -Algorithm SHA256).Hash;server=(Get-FileHash -LiteralPath $ServerExe -Algorithm SHA256).Hash;livekit=(Get-FileHash -LiteralPath $LiveKitExe -Algorithm SHA256).Hash}
foreach($expected in @($ExpectedDesktopSha256,$ExpectedServerSha256,$ExpectedLiveKitSha256)){
    if($expected -notmatch '^[0-9a-fA-F]{64}$'){throw 'Exact held input SHA required'}
}
if($EvidencePath){
    if(-not [IO.Path]::IsPathRooted($EvidencePath) -or (Test-Path -LiteralPath $EvidencePath)){throw 'Fresh absolute evidence path required'}
    $parent=Split-Path -Parent $EvidencePath
    if(-not (Test-Path -LiteralPath $parent -PathType Container)){throw 'Evidence parent must already exist'}
    if((Get-Item -LiteralPath $parent).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Evidence parent must not be a reparse point'}
}
if($hashes.desktop -ine $ExpectedDesktopSha256 -or $hashes.server -ine $ExpectedServerSha256 -or $hashes.livekit -ine $ExpectedLiveKitSha256){throw 'Exact held input digest mismatch'}
Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class HostCompartment { [DllImport("iphlpapi.dll")] public static extern uint GetCurrentThreadCompartmentId(); }'
$hostCompartment=[HostCompartment]::GetCurrentThreadCompartmentId()
$official = 'mcr.microsoft.com/windows/servercore'
$tag = $official + ':ltsc2022'
$digest = 'sha256:bd297a590b34334c6985e02727de43f3bdb9b7e4b0eed94c847321424f7f849a'
if($ImageFamily -eq 'server-full'){
    # Exact MCR platform manifest independently checked 2026-12-28:
    # AMD64 Windows 10.0.20348.6019, 4,454,823,683 compressed bytes.
    $official='mcr.microsoft.com/windows/server'
    $digest='sha256:0258e144bdbd9cb969434d8e8f6ea602baec6eb57bef2aa05bb60edf1548fcb0'
    $tag=$official+'@'+$digest
    $configDigest='sha256:bd33e715113e22c112ed909930a3f973389973e1a5427e918f50889598cb3d05'
    $dockerRoot=(docker info --format '{{.DockerRootDir}}')
    if($LASTEXITCODE -or $dockerRoot -notmatch '^[A-Za-z]:\\'){throw 'Cannot determine actual Docker storage volume'}
    $drive=[IO.DriveInfo]::new((Split-Path -Qualifier $dockerRoot)+'\')
    Write-Output ("FULL_IMAGE_DOCKER_STORAGE_FREE_BYTES {0}" -f $drive.AvailableFreeSpace)
    if($drive.AvailableFreeSpace -lt 20GB){throw 'FULL_IMAGE_INSUFFICIENT_STANDARD_RUNNER_SPACE_NO_PULL'}
    # Only official, exact vendor image, before creating any media process.
    docker pull --platform=windows/amd64 $tag
    if($LASTEXITCODE){throw 'Pinned vendor image download failed; no alternate image'}
}
$imagejson = docker image inspect $tag
if ($LASTEXITCODE) { throw 'Pinned runner image unavailable; no unpinned fallback' }
$image = @(($imagejson -join [Environment]::NewLine | ConvertFrom-Json))[0]
if (($image.Id -cne $digest -and ($official + '@' + $digest) -cnotin @($image.RepoDigests)) -or $image.Os -cne 'windows' -or $image.Architecture -cne 'amd64' -or $image.Id -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Windows image is not the fixed published image; launch refused' }
if($ImageFamily -eq 'server-full' -and ($image.Id -cne $configDigest -or $image.OsVersion -cne '10.0.20348.6019')){throw 'Full vendor image config/build mismatch; launch refused'}

$body = @'
$ErrorActionPreference = 'Stop'
trap {
    # No raw failure text, path, account, endpoint or credentials leave this process.
    [Console]::WriteLine('RH_CONTAINER_FAILURE line=' + $_.InvocationInfo.ScriptLineNumber)
    break
}
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if ($identity.Name -notmatch '(?i)(^|\\)ContainerUser$' -or $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Non-administrative ContainerUser required' }
$interfaces = @([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces())
foreach ($iface in $interfaces) {
    $ips = $iface.GetIPProperties()
    if ($iface.OperationalStatus -eq 'Up' -and $iface.NetworkInterfaceType -ne 'Loopback') { throw 'Active nonloopback adapter before test: refused' }
    foreach ($u in $ips.UnicastAddresses) { if (-not [Net.IPAddress]::IsLoopback($u.Address)) { throw 'Nonloopback interface address before test: refused' } }
    foreach ($g in $ips.GatewayAddresses) { if ($null -ne $g.Address) { throw 'Gateway before test: refused' } }
}
$route4args = @('print','-4')
$route6args = @('print','-6')
$r4 = @(& "$env:SystemRoot\System32\route.exe" @route4args)
if ($LASTEXITCODE -ne 0 -or -not ($r4 -match '127\.0\.0\.1') -or ($r4 -match '^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+')) { throw 'IPv4 loopback-only positive route check failed' }
$r6 = @(& "$env:SystemRoot\System32\route.exe" @route6args)
if ($LASTEXITCODE -ne 0 -or -not ($r6 -match '::1/128') -or ($r6 -match '^\s*\d+\s+\d+\s+::/0\s')) { throw 'IPv6 loopback-only positive route check failed' }

$loop = [Net.IPAddress]::Loopback
$payload = [Text.Encoding]::ASCII.GetBytes('relayhush-loop-1')
$udpA = [Net.Sockets.UdpClient]::new([Net.IPEndPoint]::new($loop,0))
$udpB = [Net.Sockets.UdpClient]::new([Net.IPEndPoint]::new($loop,0))
try {
    $udpB.Client.ReceiveTimeout = 3000
    [void]$udpA.Send($payload,$payload.Length,$udpB.Client.LocalEndPoint)
    $peer = [Net.IPEndPoint]::new($loop,0)
    $got = $udpB.Receive([ref]$peer)
    if (-not $peer.Equals($udpA.Client.LocalEndPoint) -or [Convert]::ToBase64String($got) -cne [Convert]::ToBase64String($payload)) { throw 'UDP loopback receipt mismatch' }
} finally { $udpA.Dispose(); $udpB.Dispose() }
$tcp = [Net.Sockets.TcpListener]::new($loop,0)
$client = [Net.Sockets.TcpClient]::new([Net.IPEndPoint]::new($loop,0))
$accepted = $null
try {
    $tcp.Start(1)
    $client.Connect($loop,$tcp.LocalEndpoint.Port)
    $accepted = $tcp.AcceptTcpClient()
    if (-not $accepted.Client.RemoteEndPoint.Equals($client.Client.LocalEndPoint)) { throw 'Unexpected loopback TCP endpoint' }
    $accepted.ReceiveTimeout=3000
    $client.GetStream().WriteByte(91)
    if ($accepted.GetStream().ReadByte() -ne 91) { throw 'TCP receipt mismatch' }
} finally { if ($accepted) { $accepted.Dispose() }; $client.Dispose(); $tcp.Stop() }
$modules=@('d3d11','d3d12','dxgi','user32','mfplat','mmdevapi','avrt','winmm')
foreach ($n in $modules) { Write-Output ("COMPARTMENT_SYSTEM_DLL {0}={1}" -f $n,(Test-Path -LiteralPath ("$env:SystemRoot\System32\"+$n+'.dll') -PathType Leaf)) }
Write-Output ("COMPARTMENT_NO_UPLINK interfaces={0} default_routes=0 user_admin=false" -f $interfaces.Count)
Write-Output 'COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS'
# No secrets or runner environment inherited; synthetic identities created here only.
$hashes=@{desktop='__DESKTOP_SHA__';server='__SERVER_SHA__';livekit='__LIVEKIT_SHA__'}
$hostCompartment=__HOST_COMPARTMENT__
$root=Join-Path $env:TEMP ('rh-evidence-'+[Guid]::NewGuid().ToString('N')); New-Item -ItemType Directory -Path $root | Out-Null
foreach($kind in @('desktop','server','livekit')){
    $input=Join-Path 'C:\rh-input' ($kind+'.exe');$dest=Join-Path $root ($kind+'.exe')
    if((Get-FileHash -LiteralPath $input -Algorithm SHA256).Hash -cne $hashes[$kind]){throw 'EXACT_INPUT_HASH_MISMATCH'}
    Copy-Item -LiteralPath $input -Destination $dest
    if((Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash -cne $hashes[$kind]){throw 'EXACT_PRIVATE_COPY_HASH_MISMATCH'}
}
function Start-Own([string]$exe,[string]$arguments,[hashtable]$extra){
    $psi=New-Object Diagnostics.ProcessStartInfo; $psi.FileName=$exe;$psi.Arguments=$arguments;$psi.WorkingDirectory=$root;$psi.UseShellExecute=$false;$psi.RedirectStandardOutput=$true;$psi.RedirectStandardError=$true
    foreach($key in $extra.Keys){$psi.EnvironmentVariables[$key]=[string]$extra[$key]}
    $p=[Diagnostics.Process]::Start($psi);$stdout=$p.StandardOutput.ReadToEndAsync();$stderr=$p.StandardError.ReadToEndAsync();return @{p=$p;out=$stdout;err=$stderr}
}
# Early loader probe: Server Core may not contain the exact consumer's imported Mfplat/Avrt DLLs.
try{$check=Start-Own (Join-Path $root 'desktop.exe') '--self-check' @{}}
catch{
    $ex=$_.Exception
    while($ex.InnerException){$ex=$ex.InnerException}
    if($ex -is [ComponentModel.Win32Exception]){Write-Output ("EXACT_DESKTOP_CONTAINER_LOADER_WIN32_ERROR code={0}" -f $ex.NativeErrorCode)}
    throw 'LOADER_BLOCKED_NO_MEDIA_STARTED'
}
if(!$check.p.WaitForExit(12000)){ $check.p.Kill(); throw 'EXACT_DESKTOP_CONTAINER_LOADER_TIMEOUT'}
if($check.p.ExitCode -ne 0){Write-Output ("EXACT_DESKTOP_CONTAINER_LOADER_BLOCKED exit={0}" -f $check.p.ExitCode);throw 'LOADER_BLOCKED_NO_MEDIA_STARTED'}
$printed=$check.out.GetAwaiter().GetResult()
if($printed -notmatch 'native voice compiled: true' -or $printed -notmatch 'isolated media evidence compiled: true'){throw 'EXACT_DESKTOP_FEATURE_MISMATCH'}
Write-Output 'EXACT_DESKTOP_CONTAINER_LOADER_AND_VOICE_FEATURE_PASS'
Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class LocalCompartment { [DllImport("iphlpapi.dll")] public static extern uint GetCurrentThreadCompartmentId(); }'
$local=[LocalCompartment]::GetCurrentThreadCompartmentId()
if(!$local -or $local -eq $hostCompartment){Write-Output 'COMPARTMENT_ID_NOT_DISTINCT_NO_MEDIA_STARTED';throw 'COMPARTMENT_ID_NOT_DISTINCT_NO_MEDIA_STARTED'}
$processes=@()
function API([string]$path,$data=$null,[string]$token=''){
    $h=@{};if($token){$h.Authorization='Bearer '+$token};$u='http://127.0.0.1:8080'+$path
    try{if($null -eq $data){return Invoke-RestMethod -Uri $u -Headers $h -TimeoutSec 4};return Invoke-RestMethod -Uri $u -Headers $h -Method Post -ContentType 'application/json' -Body ($data|ConvertTo-Json -Compress) -TimeoutSec 4}catch{throw 'PRIVATE_API_REQUEST_FAILED'}
}
try{
    $key='API'+[Guid]::NewGuid().ToString('N');$secret=[Guid]::NewGuid().ToString('N')+[Guid]::NewGuid().ToString('N')
    $cfg=@{port=7880;bind_addresses=@('127.0.0.1');rtc=@{tcp_port=7881;udp_port=7882;use_external_ip=$false;enable_loopback_candidate=$true;ips=@{includes=@('127.0.0.1/32')}};turn=@{enabled=$false};logging=@{level='error'};keys=@{$key=$secret}}
    $cfg|ConvertTo-Json -Depth 6|Set-Content -LiteralPath (Join-Path $root 'sfucfg.json') -Encoding ascii
    $sf=Start-Own (Join-Path $root 'livekit.exe') '--config sfucfg.json --bind 127.0.0.1 --node-ip 127.0.0.1 --rtc.enable_loopback_candidate' @{};$processes+=@($sf.p)
    $sv=Start-Own (Join-Path $root 'server.exe') '' @{RELAYHUSH_BIND='127.0.0.1:8080';RELAYHUSH_DB=(Join-Path $root 'test.sqlite');RELAYHUSH_LIVEKIT_URL='ws://127.0.0.1:8080';RELAYHUSH_LIVEKIT_UPSTREAM='ws://127.0.0.1:7880';RELAYHUSH_LIVEKIT_KEY=$key;RELAYHUSH_LIVEKIT_SECRET=$secret};$processes+=@($sv.p)
    $deadline=[DateTime]::UtcNow.AddSeconds(25);$ready=$false
    while([DateTime]::UtcNow -lt $deadline){
        if($sv.p.HasExited -or $sf.p.HasExited){
            if($sv.p.HasExited){[Console]::WriteLine('RH_CONTAINER_EXIT role=server code=' + $sv.p.ExitCode)}
            if($sf.p.HasExited){[Console]::WriteLine('RH_CONTAINER_EXIT role=sfu code=' + $sf.p.ExitCode)}
            throw 'PRIVATE_SERVER_EXIT'
        }
        try{
            $health=API '/health'
            $sfhealth=Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:7880/' -TimeoutSec 2
            if($health.status -eq 'ok' -and $sfhealth.StatusCode -eq 200){$ready=$true;break}
        }catch{}
        Start-Sleep -Milliseconds 250
    }
    if(!$ready){throw 'PRIVATE_SFU_OR_APP_SERVER_NOT_READY'}
    $a=API '/api/register' @{name='Fixture A'};$b=API '/api/register' @{name='Fixture B'}
    $space=API '/api/spaces' @{name='Isolated evidence'} $a.token;$invite=API ('/api/spaces/'+$space.id+'/invite') @{} $a.token;[void](API '/api/join' @{code=$invite.code} $b.token)
    $voice=API ('/api/spaces/'+$space.id+'/channels') @{name='Fixture voice';kind='voice'} $a.token
    foreach($role in @('a','b')){
        if($role -eq 'a'){$own=$a;$peer=$b}else{$own=$b;$peer=$a}
        $fixture=@{role=$role;endpoint='http://127.0.0.1:8080';token=$own.token;user=[int64]$own.user_id;peer=[int64]$peer.user_id;space=[int64]$voice.id;host_identity=[uint64]$hostCompartment;local_identity=[uint64]$local;loopback_only=$true}
        $fixture|ConvertTo-Json -Compress|Set-Content -LiteralPath (Join-Path $root ($role+'.json')) -Encoding ascii
    }
    $pa=Start-Own (Join-Path $root 'desktop.exe') '--isolated-media-evidence a.json' @{RELAYHUSH_ISOLATED_MEDIA_EVIDENCE='1'};$processes+=@($pa.p)
    $pb=Start-Own (Join-Path $root 'desktop.exe') '--isolated-media-evidence b.json' @{RELAYHUSH_ISOLATED_MEDIA_EVIDENCE='1'};$processes+=@($pb.p)
    $deadline=[DateTime]::UtcNow.AddSeconds(30)
    while(!(Test-Path (Join-Path $root 'a-joined')) -or !(Test-Path (Join-Path $root 'b-joined'))){
        if($pa.p.HasExited -or $pb.p.HasExited){
            foreach($proc in @($pa,$pb)){
                if($proc.p.HasExited -and $proc.err.IsCompleted){
                    foreach($line in ($proc.err.GetAwaiter().GetResult() -split '\r?\n')){
                        if($line -cmatch '^EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED [A-Z_]{1,48}$'){Write-Output $line}
                    }
                }
            }
            throw 'EXACT_DESKTOP_JOIN_EXIT'
        }
        if([DateTime]::UtcNow -ge $deadline){throw 'EXACT_DESKTOP_JOIN_TIMEOUT'}
        Start-Sleep -Milliseconds 100
    }
    New-Item -ItemType File -Path (Join-Path $root 'start') | Out-Null
    $deadline=[DateTime]::UtcNow.AddSeconds(75);while(!$pa.p.HasExited -or !$pb.p.HasExited){if([DateTime]::UtcNow -ge $deadline){throw 'EXACT_DESKTOP_MEDIA_DEADLINE'};Start-Sleep -Milliseconds 200}
    foreach($proc in @($pa,$pb)){
        if($proc.p.ExitCode -ne 0){$lines=($proc.err.GetAwaiter().GetResult() -split "`n") | Where-Object {$_ -match '^EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED [A-Z_]+\s*$'}; $lines|ForEach-Object{Write-Output $_.Trim()};throw 'EXACT_DESKTOP_ROLE_FAILED'}
    }
    $ea=Get-Content -LiteralPath (Join-Path $root 'a-evidence.json') -Raw|ConvertFrom-Json;$eb=Get-Content -LiteralPath (Join-Path $root 'b-evidence.json') -Raw|ConvertFrom-Json
    foreach($e in @($ea,$eb)){if(!$e.actual_server_lease -or !$e.device_free -or !$e.local_ice_dtls -or $e.opus_sent_packets -le 0 -or $e.opus_received_packets -le 0 -or $e.decoded_audio_amplitude -le 40 -or !$e.revoked_local_source_blocked){throw 'ACTUAL_EVIDENCE_SCHEMA_FAILED'}}
    if($ea.role -cne 'a' -or $eb.role -cne 'b' -or $ea.vp8_sent_packets -le 0 -or $eb.vp8_received_packets -le 0 -or !$eb.decoded_changing_screen -or !$eb.remote_revoke_silent){throw 'ACTUAL_VP8_OR_REVOKE_FAILED'}
    foreach($kind in @('desktop','server','livekit')){if((Get-FileHash -LiteralPath (Join-Path $root ($kind+'.exe')) -Algorithm SHA256).Hash -cne $hashes[$kind]){throw 'EXACT_EXE_CHANGED'}}
    Write-Output ("EXACT_WINDOWS_MEDIA_ROLE_EVIDENCE "+(@($ea,$eb)|ConvertTo-Json -Compress -Depth 3))
    Write-Output 'EXACT_WINDOWS_DESKTOP_TWO_PROCESS_AUTH_OPUS_VP8_REVOKE_PASS'
}finally{foreach($p in $processes){if(!$p.HasExited){$p.Kill();$p.WaitForExit(3000)|Out-Null}};Remove-Item -LiteralPath $root -Recurse -Force}

'@
$body=$body.Replace('__DESKTOP_SHA__',$hashes.desktop).Replace('__SERVER_SHA__',$hashes.server).Replace('__LIVEKIT_SHA__',$hashes.livekit).Replace('__HOST_COMPARTMENT__',[string]$hostCompartment)
$name = 'rh-compartment-' + $env:GITHUB_RUN_ID + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$id = $null
try {
    $id = (docker create --pull never --network none --isolation process --user ContainerUser --name $name --entrypoint powershell.exe $image.Id -NoProfile -NonInteractive -File 'C:\rh-input\run.ps1').Trim()
    if ($LASTEXITCODE -or $id -notmatch '^[a-f0-9]{64}$') { throw 'A named no-network process container was not created' }
    $raw = docker container inspect $id
    if ($LASTEXITCODE) { throw 'Cannot inspect fresh container before launch' }
    $c = @(($raw -join [Environment]::NewLine | ConvertFrom-Json))[0]
    $hc=$c.HostConfig
    if ($c.Id -cne $id -or $c.Name -cne ('/'+$name) -or $c.Image -cne $image.Id -or $c.Config.User -cne 'ContainerUser' -or $c.State.Running -or $hc.NetworkMode -cne 'none' -or $hc.Isolation -cne 'process' -or $hc.Privileged -or $hc.PublishAllPorts -or $hc.Binds -or $hc.Links -or $hc.VolumesFrom -or $hc.Devices -or @($c.Mounts | Where-Object { $_ }).Count -gt 0 -or @($hc.PortBindings.PSObject.Properties | Where-Object { $_.MemberType -eq 'NoteProperty' }).Count -gt 0) { throw 'Unexpected container scope/mount/port/capability' }
    foreach ($network in $c.NetworkSettings.Networks.PSObject.Properties) {
        if ($network.MemberType -eq 'NoteProperty' -and ($network.Name -cne 'none' -or $network.Value.IPAddress -or $network.Value.Gateway -or $network.Value.GlobalIPv6Address -or $network.Value.IPv6Gateway)) { throw 'Unexpected network attachment' }
    }
    foreach ($envstr in $c.Config.Env) { if ($envstr -match '^(?i:GITHUB_|ACTIONS_|RUNNER_|.*(?:TOKEN|PASSWORD|SECRET|PROXY)=)') { throw 'Runner credentials/proxy environment must not be inherited' } }
    Write-Output ('COMPARTMENT_PREFLIGHT image=pinned no_ports=true no_mounts=true network=none isolation=process family='+$ImageFamily)
    $inputs=Join-Path $env:RUNNER_TEMP ('rh-exact-input-'+[Guid]::NewGuid().ToString('N')); New-Item -ItemType Directory -Path $inputs|Out-Null
    try{Set-Content -LiteralPath (Join-Path $inputs 'run.ps1') -Value $body -Encoding UTF8;Copy-Item -LiteralPath $DesktopExe -Destination (Join-Path $inputs 'desktop.exe');Copy-Item -LiteralPath $ServerExe -Destination (Join-Path $inputs 'server.exe');Copy-Item -LiteralPath $LiveKitExe -Destination (Join-Path $inputs 'livekit.exe');docker cp $inputs ($id+':C:\rh-input');if($LASTEXITCODE){throw 'Private exact EXE copy failed'}}finally{Remove-Item -LiteralPath $inputs -Recurse -Force}
    $out = @(docker start --attach $id)
    $rc=$LASTEXITCODE
    foreach($line in $out){
        if($line -cmatch '^RH_CONTAINER_(FAILURE line=[0-9]{1,4}|EXIT role=(server|sfu) code=-?[0-9]{1,10})$'){Write-Output $line}
    }
    $out | ForEach-Object { $_=$_.Trim(); if ($_ -cmatch '^(COMPARTMENT_(SYSTEM_DLL [a-z0-9]+=(True|False)|NO_UPLINK interfaces=[0-9]+ default_routes=0 user_admin=false|LOOPBACK_DATAGRAM_AND_STREAM_PASS)|EXACT_DESKTOP_CONTAINER_LOADER_BLOCKED exit=-?[0-9]+|EXACT_DESKTOP_CONTAINER_LOADER_WIN32_ERROR code=[0-9]+|EXACT_DESKTOP_CONTAINER_LOADER_AND_VOICE_FEATURE_PASS|COMPARTMENT_ID_NOT_DISTINCT_NO_MEDIA_STARTED|EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED [A-Z_]+|EXACT_WINDOWS_DESKTOP_TWO_PROCESS_AUTH_OPUS_VP8_REVOKE_PASS)$') { Write-Output $_ } }
    $status = docker container inspect --format '{{.State.ExitCode}}' $id
    $inspect=$LASTEXITCODE
    if ($rc -ne 0 -or $inspect -ne 0 -or $status -ne '0' -or -not $out.Contains('EXACT_WINDOWS_DESKTOP_TWO_PROCESS_AUTH_OPUS_VP8_REVOKE_PASS')) {
        if ($status -cmatch '^-?[0-9]{1,10}$'){Write-Output "RH_CONTAINER_EXIT attach=$rc inspect=$inspect status=$status"}
        throw 'Exact contained transport gate failed: do not run media on the host'
    }
    $rows=@($out | ForEach-Object {$_.Trim()} | Where-Object {$_ -cmatch '^EXACT_WINDOWS_MEDIA_ROLE_EVIDENCE \[.*\]$'})
    if($rows.Count -ne 1 -or $rows[0].Length -gt 8192){throw 'Missing unique bounded role evidence'}
    $roles=@(($rows[0].Substring('EXACT_WINDOWS_MEDIA_ROLE_EVIDENCE '.Length)|ConvertFrom-Json))
    if($roles.Count -ne 2){throw 'Unexpected role count'}
    $expectedKeys=@('role','actual_server_lease','device_free','local_ice_dtls','opus_sent_packets','opus_received_packets','vp8_sent_packets','vp8_received_packets','decoded_audio_amplitude','decoded_changing_screen','revoked_local_source_blocked','remote_revoke_silent')
    foreach($e in $roles){
        if(@(Compare-Object ($expectedKeys|Sort-Object) (@($e.PSObject.Properties.Name)|Sort-Object)).Count){throw 'Unexpected role fields'}
        foreach($k in @('actual_server_lease','device_free','local_ice_dtls','revoked_local_source_blocked')){if($e.$k -isnot [bool] -or !$e.$k){throw 'Required role truth missing'}}
        foreach($k in @('decoded_changing_screen','remote_revoke_silent')){if($e.$k -isnot [bool]){throw 'Wrong role flag type'}}
        foreach($k in @('opus_sent_packets','opus_received_packets','vp8_sent_packets','vp8_received_packets')){if(($e.$k -isnot [int] -and $e.$k -isnot [long]) -or $e.$k -lt 0 -or $e.$k -gt 10000000){throw 'Invalid packet count'}}
        # The in-box Windows PowerShell JSON reader returns Decimal for plain fractional literals.
        # Compare the original numeric value: do not coerce strings, round a boundary, or infer packets.
        if(($e.decoded_audio_amplitude -isnot [double] -and $e.decoded_audio_amplitude -isnot [int] -and $e.decoded_audio_amplitude -isnot [long] -and $e.decoded_audio_amplitude -isnot [decimal]) -or [double]::IsNaN([double]$e.decoded_audio_amplitude) -or [double]::IsInfinity([double]$e.decoded_audio_amplitude) -or $e.opus_sent_packets -le 0 -or $e.opus_received_packets -le 0 -or $e.decoded_audio_amplitude -le 40 -or $e.decoded_audio_amplitude -gt 65536){throw 'Actual decoded duplex evidence failed'}
    }
    if($roles[0].role -cne 'a' -or $roles[1].role -cne 'b' -or $roles[0].vp8_sent_packets -le 0 -or $roles[1].vp8_received_packets -le 0 -or !$roles[1].decoded_changing_screen -or !$roles[1].remote_revoke_silent){throw 'Actual remote VP8/revoke evidence failed'}
    if((Get-FileHash -LiteralPath $DesktopExe -Algorithm SHA256).Hash -ine $ExpectedDesktopSha256 -or (Get-FileHash -LiteralPath $ServerExe -Algorithm SHA256).Hash -ine $ExpectedServerSha256 -or (Get-FileHash -LiteralPath $LiveKitExe -Algorithm SHA256).Hash -ine $ExpectedLiveKitSha256){throw 'Held EXE modified before proof output'}
    if($EvidencePath){
        $summary=[ordered]@{schema=1;desktop_sha256=$hashes.desktop.ToLowerInvariant();server_sha256=$hashes.server.ToLowerInvariant();livekit_sha256=$hashes.livekit.ToLowerInvariant();image_manifest_sha256=$digest;image_config_sha256=$image.Id;image_family=$ImageFamily;no_uplink=$true;unprivileged=$true;exact_loader_pass=$true;roles=$roles}
        $data=[Text.Encoding]::UTF8.GetBytes(($summary|ConvertTo-Json -Compress -Depth 4))
        $stream=[IO.File]::Open($EvidencePath,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        try{$stream.Write($data,0,$data.Length)}finally{$stream.Dispose()}
    }

} finally {
    if ($id -match '^[a-f0-9]{64}$') { docker container rm --force $id | Out-Null }
    if((Get-FileHash -LiteralPath $DesktopExe -Algorithm SHA256).Hash -ine $ExpectedDesktopSha256 -or (Get-FileHash -LiteralPath $ServerExe -Algorithm SHA256).Hash -ine $ExpectedServerSha256 -or (Get-FileHash -LiteralPath $LiveKitExe -Algorithm SHA256).Hash -ine $ExpectedLiveKitSha256){throw 'Held EXE modified during private runtime'}
}
