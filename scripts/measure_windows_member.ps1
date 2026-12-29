# Read-only, aggregate-only sampling of the application the tester explicitly names.
# No admin, command lines, titles, paths, network, GPU capture, screenshots, IDs in output or process launches.
param(
    [Parameter(Mandatory=$true)][ValidateSet('Relayhush','Discord')][string]$App,
    [Parameter(Mandatory=$true)][ValidateSet('Idle','Duplex','Share720p30')][string]$Scenario,
    [ValidateRange(4,180)][int]$Seconds=60,
    [ValidateRange(0,2147483647)][int]$RootProcessId=0
)
$ErrorActionPreference='Stop'
if($env:OS -ne 'Windows_NT'){throw 'Windows is required.'}
$session=[Diagnostics.Process]::GetCurrentProcess().SessionId
$name=if($App -eq 'Relayhush'){'relayhush-desktop.exe'}else{'Discord.exe'}
$allow=if($App -eq 'Relayhush'){@($name)}else{@($name,'DiscordCrashHandler.exe','DiscordHookHelper.exe','DiscordHookHelper64.exe')}
$props=@('ProcessId','ParentProcessId','CreationDate','Name','SessionId')
function Find-Member([string]$where){
    @(Get-CimInstance -ClassName Win32_Process -Filter "SessionId=$session AND ($where)" -Property $props -ErrorAction Stop)
}
$candidates=@(Find-Member "Name='$name'")
$ids=@($candidates|ForEach-Object {[long]$_.ProcessId})
$roots=@($candidates|Where-Object {$ids -notcontains [long]$_.ParentProcessId})
if($RootProcessId){$roots=@($roots|Where-Object {$_.ProcessId -eq $RootProcessId})}
if($roots.Count -ne 1){throw 'Open exactly one instance of the chosen app in this Windows session; do not select a helper.'}
$chosen=[int]$roots[0].ProcessId
$created=$roots[0].CreationDate
if(!$created){throw 'Creation time unavailable.'}
# Whole-machine denominator: PowerShell/.NET itself may be process-affinity or CPU-quota limited.
$machine=@(Get-CimInstance -ClassName Win32_ComputerSystem -Property NumberOfLogicalProcessors -ErrorAction Stop)
if($machine.Count -ne 1 -or $null -eq $machine[0].NumberOfLogicalProcessors){throw 'Windows logical processor count unavailable.'}
[long]$logical=$machine[0].NumberOfLogicalProcessors
if($logical -lt 1 -or $logical -gt 2048){throw 'Windows logical processor count outside supported bounds.'}
$build=[int](Get-CimInstance -ClassName Win32_OperatingSystem -Property BuildNumber).BuildNumber
function Snapshot-Family {
    $root=@(Find-Member "ProcessId=$chosen AND Name='$name'")
    if($root.Count -ne 1 -or $root[0].CreationDate -ne $created){throw 'Chosen process closed or restarted.'}
    $seen=@{};$seen[[int]$chosen]=$root[0];$front=@($chosen)
    while($front.Count){
        $filter=($front|ForEach-Object {'ParentProcessId='+[int]$_}) -join ' OR '
        $next=@()
        foreach($child in @(Find-Member $filter)){
            $key=[int]$child.ProcessId
            if($allow -notcontains [string]$child.Name -or $seen.ContainsKey($key) -or !$child.CreationDate){
                throw 'Unexpected child in this app tree. Stop the comparison; no unrelated process was measured.'
            }
            $parentKey=[int]$child.ParentProcessId
            if($front -notcontains $parentKey -or !$seen.ContainsKey($parentKey) -or
               [datetime]$child.CreationDate -lt [datetime]$seen[$parentKey].CreationDate){
                throw 'Child predates the selected parent or the parent PID changed. Comparison refused.'
            }
            $seen[$key]=$child
            if($seen.Count -gt 64){throw 'Too many processes for a bounded comparison.'}
            $next+=@($key)
        }
        $front=@($next)
    }
    $keys=@($seen.Keys|Sort-Object)
    $procKeys=@($keys|ForEach-Object {([string]$_)+':'+([datetime]$seen[$_].CreationDate).ToUniversalTime().Ticks})
    # Only basic identity was requested during tree discovery. Query CPU for
    # already-verified members, never for a rejected or unrelated child.
    $pidFilter=($keys|ForEach-Object {'ProcessId='+[int]$_}) -join ' OR '
    $cpuProps=$props+@('KernelModeTime','UserModeTime')
    $ownedCpu=@(Get-CimInstance -ClassName Win32_Process -Filter "SessionId=$session AND ($pidFilter)" -Property $cpuProps -ErrorAction Stop)
    if($ownedCpu.Count -ne $keys.Count){throw 'App family changed before the CPU read.'}
    [double]$cpu=0;$cpuIds=@{}
    foreach($p in $ownedCpu){
        $key=[int]$p.ProcessId
        if(!$seen.ContainsKey($key) -or $cpuIds.ContainsKey($key) -or $p.CreationDate -ne $seen[$key].CreationDate -or
           $p.Name -cne $seen[$key].Name -or $p.ParentProcessId -ne $seen[$key].ParentProcessId -or
           $null -eq $p.KernelModeTime -or $null -eq $p.UserModeTime){throw 'CPU membership changed or counters unavailable.'}
        $cpuIds[$key]=$true;$cpu+=[double]$p.KernelModeTime+[double]$p.UserModeTime
    }
    $perfFilter=($keys|ForEach-Object {'IDProcess='+[int]$_}) -join ' OR '
    $counter=@(Get-CimInstance -ClassName Win32_PerfRawData_PerfProc_Process -Filter $perfFilter -Property IDProcess,WorkingSetPrivate,WorkingSet,PrivateBytes -ErrorAction Stop)
    if($counter.Count -ne $keys.Count){throw 'A process exited or private working-set counters are unavailable.'}
    [long]$privateResident=0;[long]$combined=0;[long]$commit=0;$counterIds=@{}
    foreach($c in $counter){
        $id=[int]$c.IDProcess
        if(!$seen.ContainsKey($id) -or $counterIds.ContainsKey($id) -or $null -eq $c.WorkingSetPrivate -or
           $null -eq $c.WorkingSet -or $null -eq $c.PrivateBytes){throw 'Incomplete process family counters.'}
        $counterIds[$id]=$true
        $privateResident+=[long]$c.WorkingSetPrivate;$combined+=[long]$c.WorkingSet;$commit+=[long]$c.PrivateBytes
    }
    if($privateResident -le 0 -or $privateResident -gt $combined -or $commit -le 0){throw 'Private memory counters not usable.'}
    [pscustomobject]@{memberKey=($procKeys -join ';');members=$keys.Count;cpu=$cpu;resident=$privateResident;ws=$combined;commit=$commit}
}
# Warm the CIM provider once outside measurement. Sampling is clocked against the actual stopwatch.
$null=Snapshot-Family
$timer=[Diagnostics.Stopwatch]::StartNew();$rows=@();$times=@()
for($i=0;$i -le $Seconds;$i++){
    $wait=[int](1000*$i - $timer.Elapsed.TotalMilliseconds)
    if($wait -gt 0){Start-Sleep -Milliseconds $wait}
    $t0=$timer.Elapsed.TotalSeconds;$row=Snapshot-Family
    $times+=@(($t0+$timer.Elapsed.TotalSeconds)/2);$rows+=@($row)
    if($i -and ($row.memberKey -cne $rows[0].memberKey -or $row.cpu -lt $rows[$i-1].cpu)){
        throw 'App process membership or cumulative CPU changed unexpectedly. Warm up and repeat both samples.'
    }
}
$elapsed=$times[-1]-$times[0]
if([Math]::Abs($elapsed-$Seconds) -gt [Math]::Max(1.5,0.10*$Seconds)){throw 'Sampling cadence was not comparable. Retry after warm-up.'}
$oneCore=100.0*($rows[-1].cpu-$rows[0].cpu)/10000000.0/$elapsed
$at=[int][Math]::Ceiling(.95*$rows.Count)-1
function P95([string]$field){[long](@($rows|ForEach-Object {$_.$field}|Sort-Object)[$at])}
[ordered]@{
  schema=1;app=$App;scenario=$Scenario;os_build=$build;logical_processors=$logical;window_seconds=[Math]::Round($elapsed,3)
  nominal_seconds=$Seconds;sample_count=$rows.Count;members=$rows[0].members
  cpu_one_core_mean_pct=[Math]::Round($oneCore,4);cpu_machine_mean_pct=[Math]::Round($oneCore/$logical,4)
  private_resident_p95_bytes=(P95 'resident');summed_working_set_p95_bytes=(P95 'ws');private_committed_p95_bytes=(P95 'commit')
} | ConvertTo-Json -Compress
