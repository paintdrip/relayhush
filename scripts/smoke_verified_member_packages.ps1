# Same-host only, no network/credential/SDK tools; actual native member binaries.
param([Parameter(Mandatory)][string]$Msi,[Parameter(Mandatory)][string]$Portable,[Parameter(Mandatory)][string]$Records,[Parameter(Mandatory)][string]$Output,[switch]$PortableUser,[string]$Scratch,[string]$ExpectedSid)
$ErrorActionPreference='Stop'
function Need($condition,$message){if(!$condition){throw $message}}
. (Join-Path $PSScriptRoot 'windows_portable_terms_ui.ps1')
function Check-Payload($root,$manifest){
    Need (Test-Path -LiteralPath $root -PathType Container) 'missing payload'
    Need (!((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint)) 'payload root is reparse point'
    foreach($d in Get-ChildItem -LiteralPath $root -Directory -Recurse -Force){Need (!($d.Attributes -band [IO.FileAttributes]::ReparsePoint)) 'payload directory is reparse point'}
    foreach($row in $manifest.PSObject.Properties){
        $file=Join-Path $root $row.Name
        $item=Get-Item -LiteralPath $file
        Need (!$item.PSIsContainer -and !($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -and $item.Length -eq $row.Value.size -and (Get-FileHash -LiteralPath $file).Hash -ieq $row.Value.sha256) 'member payload hash mismatch'
    }
    $actual=@(Get-ChildItem -LiteralPath $root -Recurse -Force -File)
    Need ($actual.Count -eq @($manifest.PSObject.Properties).Count) 'unexpected payload file count'
}
function Start-Close($exe,$shortcut=$null,[switch]$AgreePortable,[string]$ExpectedTerms){
    # Actual ordinary GUI launch, not --self-check. No calling/mic/capture action.
    $original=@(Get-Process relayhush-desktop -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    if($shortcut){Start-Process -FilePath $shortcut}else{
        $started=Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe) -PassThru
        if($AgreePortable){Invoke-PortableTerms $started 'Yes' $ExpectedTerms}
    }
    $p=$null
    try{
        $deadline=(Get-Date).AddSeconds(35)
        do {
            Start-Sleep -Milliseconds 250
            $found=@(Get-Process relayhush-desktop -ErrorAction SilentlyContinue | Where-Object {$_.Id -notin $original -and $_.Path -eq $exe})
            Need ($found.Count -le 1) 'multiple new exact client processes'
            if($found.Count){$p=$found[0];$p.Refresh();if($p.MainWindowHandle -ne 0 -and $p.MainWindowTitle -eq 'Relayhush'){break}}
        } until((Get-Date) -ge $deadline)
        Need ($null -ne $p -and !$p.HasExited -and $p.MainWindowHandle -ne 0 -and $p.MainWindowTitle -eq 'Relayhush') 'actual member GUI window unavailable'
        Need ($p.CloseMainWindow()) 'normal GUI close request failed'
        Need ($p.WaitForExit(15000) -and $p.ExitCode -eq 0) 'normal GUI close did not finish'
    }finally{if($p -and !$p.HasExited){$p.Kill();$p.WaitForExit(5000)|Out-Null}}
}
function Snapshot($root){
    $rows=@{};if(Test-Path -LiteralPath $root){foreach($f in Get-ChildItem -LiteralPath $root -Recurse -File){$rows[$f.FullName]=(Get-FileHash -LiteralPath $f.FullName).Hash}}
    return $rows
}
function Keep($rows){foreach($f in $rows.Keys){Need ((Get-FileHash -LiteralPath $f).Hash -eq $rows[$f]) 'profile files changed by uninstall'}}
$payload=Get-Content -LiteralPath $Records -Raw | ConvertFrom-Json
if($PortableUser){
    $id=[Security.Principal.WindowsIdentity]::GetCurrent();$principal=[Security.Principal.WindowsPrincipal]::new($id)
    Need ($id.User.Value -eq $ExpectedSid -and !$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'not actual dedicated standard user'
    $local=[Environment]::GetFolderPath('LocalApplicationData','Create');$roaming=[Environment]::GetFolderPath('ApplicationData','Create')
    $registered=(Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$ExpectedSid").ProfileImagePath
    $registered=[Environment]::ExpandEnvironmentVariables($registered)
    Need ($local -like "$registered\*" -and $roaming -like "$registered\*") 'wrong actual standard user profile'
    $env:APPDATA=$roaming;$env:LOCALAPPDATA=$local
    $dest=Join-Path $local 'Relayhush Portable Private Member Test';Need (!(Test-Path -LiteralPath $dest)) 'portable folder existed'
    Expand-Archive -LiteralPath $Portable -DestinationPath $dest
    Check-Payload $dest $payload.portable
    $exe=Join-Path $dest 'relayhush-desktop.exe'
    $guide=Get-Content -LiteralPath (Join-Path $dest 'WINDOWS-NATIVE-PREVIEW.md') -Raw
    $expectedTerms=($guide.Split(@('<!-- binary-terms:start -->'),[StringSplitOptions]::None)[1].Split(@('<!-- binary-terms:end -->'),[StringSplitOptions]::None)[0]).Trim()
    $receipt=Join-Path $roaming 'Relayhush/windows-binary-terms-2026-12-30-1.txt'
    $prefs=Join-Path $roaming 'Relayhush/gpui-preferences-v1.json'
    Need (!(Test-Path -LiteralPath $receipt) -and !(Test-Path -LiteralPath $prefs)) 'fresh portable profile already used'
    $declined=Start-Process -FilePath $exe -WorkingDirectory $dest -PassThru
    try {Invoke-PortableTerms $declined 'No' $expectedTerms;Need ($declined.WaitForExit(10000) -and $declined.ExitCode -eq 0 -and !(Test-Path -LiteralPath $receipt) -and !(Test-Path -LiteralPath $prefs)) 'portable decline did not prevent startup'}
    finally {if(!$declined.HasExited){$declined.Kill();$declined.WaitForExit()}}
    Start-Close $exe -AgreePortable -ExpectedTerms $expectedTerms
    Need (Test-Path -LiteralPath $receipt -PathType Leaf) 'portable affirmative receipt missing'
    $pin=(Get-FileHash -LiteralPath $receipt).Hash
    Start-Close $exe;Need ((Get-FileHash -LiteralPath $receipt).Hash -ceq $pin) 'portable assent changed on restart'
    Check-Payload $dest $payload.portable
    Need (Test-Path -LiteralPath $prefs -PathType Leaf) 'actual GPUI portable profile settings not saved'
    Need ((Get-Content -LiteralPath $prefs -Raw | ConvertFrom-Json).'relayhush-preferences-v1') 'actual saved GPUI portable preferences missing'
    Write-Output 'MEMBER_ACTUAL_STANDARD_PORTABLE_GUI_PASSED';exit 0
}
Need ($env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_ENVIRONMENT -eq 'github-hosted' -and $env:GITHUB_REF -eq 'refs/heads/media-native-rights-final-20261231-r4' -and $env:GITHUB_RUN_ATTEMPT -eq '1' -and $env:GITHUB_REPOSITORY -eq 'paintdrip/relayhush') 'fixed hosted final run required'
Need (!(Test-Path -LiteralPath $Output)) 'smoke receipt exists'
$install=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Relayhush Program';$exe=Join-Path $install 'relayhush-desktop.exe'
$shortcut=Join-Path ([Environment]::GetFolderPath('Programs')) 'Relayhush\Relayhush.lnk'
Need (!(Test-Path -LiteralPath $install) -and !(Test-Path -LiteralPath $shortcut)) 'existing real member installation: refuse overwrite'
$work=Join-Path $env:PUBLIC "Documents\Relayhush Private Member Smoke $env:GITHUB_RUN_ID";Need (!(Test-Path -LiteralPath $work)) 'private test dir existed';New-Item -ItemType Directory -Path $work|Out-Null
$account="rhm$($env:GITHUB_RUN_ID.Substring([Math]::Max(0,$env:GITHUB_RUN_ID.Length-8)))";$password=ConvertTo-SecureString ('Rh!9'+[guid]::NewGuid().ToString('N')) -AsPlainText -Force
$created=$false;$installed=$false
function Run-Msi($action,$file,$name,[switch]$Agree){
    $log=Join-Path $work "$name.log"
    $assent=if($Agree){'MEMBER_BINARY_TERMS=1'}else{''}
    $args=@($action,('"'+$file+'"'),'/qn','/norestart','/l*v',('"'+$log+'"'))
    if($Agree){$args+=$assent}
    $p=Start-Process "$env:SystemRoot\System32\msiexec.exe" -ArgumentList $args -Wait -PassThru
    return $p.ExitCode
}
try{
    # The current disposable runner is already the runner account; no policy edits or alternate elevated credentials.
    Need ((Run-Msi '/i' $Msi 'decline') -eq 1603 -and !(Test-Path -LiteralPath $exe)) 'silent MSI without explicit assent was not refused'
    Need ((Run-Msi '/i' $Msi 'install' -Agree) -eq 0) 'runner per-user MSI failed';$installed=$true
    Check-Payload $install $payload.msi
    $link=(New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    Need ($link.TargetPath -eq $exe -and $link.WorkingDirectory.TrimEnd('\') -eq $install) 'incorrect ordinary Start Menu target'
    Start-Close $exe $shortcut;Start-Close $exe $shortcut;Check-Payload $install $payload.msi
    $appdata=Join-Path ([Environment]::GetFolderPath('ApplicationData')) 'Relayhush';$prefs=Join-Path $appdata 'gpui-preferences-v1.json'
    Need ((Test-Path -LiteralPath $prefs -PathType Leaf) -and (Get-Content -LiteralPath $prefs -Raw | ConvertFrom-Json).'relayhush-preferences-v1') 'actual GPUI profile settings not saved'
    $saved=Snapshot $appdata
    Need ((Run-Msi '/x' $Msi 'uninstall') -eq 0) 'runner MSI removal failed';$installed=$false
    Need (!(Test-Path -LiteralPath $exe) -and !(Test-Path -LiteralPath $shortcut)) 'installed client or shortcut retained';Keep $saved
    # Separate actual non-admin account for portable. Copy only already approved ZIP/records/script; no build tools, server, token or external service.
    $u=New-LocalUser -Name $account -Password $password -Description 'Disposable private approved member smoke';$created=$true
    $worker=Join-Path $work 'worker.ps1';$zip=Join-Path $work 'client.zip';$r=Join-Path $work 'records.json'
    Copy-Item -LiteralPath $PSCommandPath -Destination $worker;Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'windows_portable_terms_ui.ps1') -Destination $work;Copy-Item -LiteralPath $Portable -Destination $zip;Copy-Item -LiteralPath $Records -Destination $r
    & icacls.exe $work /grant "${account}:(OI)(CI)RX"|Out-Null;Need ($LASTEXITCODE -eq 0) 'disposable user ACL failed'
    $args="-NoProfile -File `"$worker`" -Msi unused -Portable `"$zip`" -Records `"$r`" -Output unused -PortableUser -ExpectedSid $($u.SID.Value)"
    $si=[Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe",$args);$si.UserName=$account;$si.Domain=$env:COMPUTERNAME;$si.Password=$password;$si.LoadUserProfile=$true;$si.WorkingDirectory=$work;$si.UseShellExecute=$false;$si.RedirectStandardOutput=$true;$si.RedirectStandardError=$true
    $child=[Diagnostics.Process]::Start($si);$out=$child.StandardOutput.ReadToEndAsync();$err=$child.StandardError.ReadToEndAsync()
    if(!$child.WaitForExit(160000)){$child.Kill($true);throw 'standard portable GUI timed out'}
    Need ($child.ExitCode -eq 0 -and $out.GetAwaiter().GetResult().Contains('MEMBER_ACTUAL_STANDARD_PORTABLE_GUI_PASSED')) 'standard portable GUI not verified'
    @{status='actual-member-launch-restart-uninstall-passed';msi='existing hosted runner account only';portable='actual dedicated standard account';physical_devices='not exercised';profile_data='actual GPUI gpui-preferences-v1.json plus existing profile file hashes retained at uninstall';binary_terms='MSI refused without assent; portable actual decline, affirmative acceptance and persisted restart'}|ConvertTo-Json|Set-Content -LiteralPath $Output -Encoding UTF8
}finally{if($installed){Run-Msi '/x' $Msi 'cleanup'|Out-Null};if($created){Remove-LocalUser -Name $account};if(Test-Path -LiteralPath $work){Remove-Item -LiteralPath $work -Recurse -Force}}
