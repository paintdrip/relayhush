# Feasibility only: an ordinary Windows process, no RTC/media or host listeners.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows' -or $env:GITHUB_RUN_ATTEMPT -ne '1' -or $env:GITHUB_EVENT_NAME -ne 'push' -or $env:GITHUB_RUN_ID -notmatch '^[1-9][0-9]{0,20}$') { throw 'Scope: fresh project-hosted Windows job required' }
if ((docker info --format '{{.OSType}}') -ne 'windows' -or $LASTEXITCODE) { throw 'No Windows Docker engine' }
$official = 'mcr.microsoft.com/windows/servercore'
$tag = $official + ':ltsc2022'
$digest = 'sha256:bd297a590b34334c6985e02727de43f3bdb9b7e4b0eed94c847321424f7f849a'
$imagejson = docker image inspect $tag
if ($LASTEXITCODE) { throw 'Pinned runner image is not in the local cache; no network fallback' }
$image = @(($imagejson -join [Environment]::NewLine | ConvertFrom-Json))[0]
if (($image.Id -cne $digest -and ($official + '@' + $digest) -cnotin @($image.RepoDigests)) -or $image.Os -cne 'windows' -or $image.Architecture -cne 'amd64' -or $image.Id -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Cached Windows image is not the fixed published runner image; launch refused' }

$body = @'
$ErrorActionPreference = 'Stop'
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
'@
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($body))
$name = 'rh-compartment-' + $env:GITHUB_RUN_ID + '-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$id = $null
try {
    $id = (docker create --pull never --network none --isolation process --user ContainerUser --name $name --entrypoint powershell.exe $image.Id -NoProfile -NonInteractive -EncodedCommand $encoded).Trim()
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
    Write-Output 'COMPARTMENT_PREFLIGHT image=pinned no_ports=true no_mounts=true network=none isolation=process'
    $out = @(docker start --attach $id)
    $rc=$LASTEXITCODE
    $out | ForEach-Object { if ($_ -cmatch '^COMPARTMENT_(SYSTEM_DLL [a-z0-9]+=(True|False)|NO_UPLINK interfaces=[0-9]+ default_routes=0 user_admin=false|LOOPBACK_DATAGRAM_AND_STREAM_PASS)$') { Write-Output $_ } }
    $status = docker container inspect --format '{{.State.ExitCode}}' $id
    if ($rc -ne 0 -or $LASTEXITCODE -ne 0 -or $status -ne '0' -or -not $out.Contains('COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS')) { throw 'Isolated socket/capability probe failed: do not run media on the host' }
} finally {
    if ($id -match '^[a-f0-9]{64}$') { docker container rm --force $id | Out-Null }
}
