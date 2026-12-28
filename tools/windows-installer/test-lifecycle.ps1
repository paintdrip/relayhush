# Hosted disposable Windows lifecycle fixture only. Never run on a personal PC.
[CmdletBinding()]
param([string]$FixtureRoot, [string]$FixtureAccount, [switch]$AsFixtureUser)
$ErrorActionPreference = 'Stop'
$fixtureName = 'Relayhush Installer Lifecycle Fixture'
function Assert($Condition, [string]$Message) { if (!$Condition) { throw $Message } }
function Invoke-Msi([string]$Action, [string]$File, [int[]]$Expected, [string]$LogName) {
    $log = Join-Path $FixtureRoot "$LogName.log"
    $args = "$Action `"$File`" /qn /norestart /l*v `"$log`""
    $p = Start-Process -FilePath "$env:SystemRoot\System32\msiexec.exe" -ArgumentList $args -Wait -PassThru
    Write-Host "$LogName MSI exit=$($p.ExitCode)"
    if ($p.ExitCode -notin $Expected) { Get-Content -LiteralPath $log -Tail 35 | Write-Host; throw "MSI failed: $LogName" }
}
if ($AsFixtureUser) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    Assert (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) 'Expected a separate standard user, not admin'
    # Start-Process inherits environment variables from the hosted parent; use
    # the actual disposable token and its registered profile, never USERNAME.
    Assert ($identity.Name -eq "$env:COMPUTERNAME\$FixtureAccount") 'Unexpected standard-user token'
    $sid = $identity.User.Value
    $profile = (Get-ItemProperty -LiteralPath "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$sid").ProfileImagePath
    $profile = [Environment]::ExpandEnvironmentVariables($profile)
    $base = [Environment]::GetFolderPath('LocalApplicationData', 'Create')
    $roaming = [Environment]::GetFolderPath('ApplicationData', 'Create')
    $menu = [Environment]::GetFolderPath('Programs', 'Create')
    Write-Host "Disposable token=$($identity.Name); registered profile=$profile; local=$base; roaming=$roaming; programs=$menu"
    Assert ($base -like "$profile\*" -and $roaming -like "$profile\*" -and $menu -like "$profile\*") 'Dedicated user profile not loaded'
    $install = Join-Path $base $fixtureName
    $exe = Join-Path $install 'relayhush-lifecycle.exe'
    $lnk = Join-Path $menu "$fixtureName\$fixtureName.lnk"
    $data = Join-Path $roaming 'Relayhush Installer Fixture Data'
    $signal = Join-Path $data 'launch.txt'
    $settings = Join-Path $data 'settings.txt'
    $db = Join-Path $data 'db-sentinel.sqlite'
    $unmanaged = Join-Path $install 'existing-data.sqlite'
    New-Item -ItemType Directory -Force -Path $data | Out-Null
    Set-Content -LiteralPath $settings -Value 'preserve settings' -NoNewline
    Set-Content -LiteralPath $db -Value 'preserve database bytes' -NoNewline
    $hashSettings = (Get-FileHash -LiteralPath $settings).Hash
    $hashDb = (Get-FileHash -LiteralPath $db).Hash
    function Assert-Data { Assert ((Get-FileHash -LiteralPath $settings).Hash -eq $hashSettings) 'settings changed'; Assert ((Get-FileHash -LiteralPath $db).Hash -eq $hashDb) 'database sentinel changed'; Assert ((Get-Content -LiteralPath $unmanaged -Raw) -eq 'unmanaged database') 'unmanaged database changed' }
    function Assert-Install([int]$Version) {
        Assert (Test-Path -LiteralPath $exe -PathType Leaf) 'installed EXE missing'
        Assert ((Get-FileHash -LiteralPath $exe).Hash -eq (Get-Content -LiteralPath (Join-Path $FixtureRoot "hash$Version.txt") -Raw).Trim()) 'installed bytes differ'
        Assert (Test-Path -LiteralPath $lnk -PathType Leaf) 'Start Menu shortcut missing'
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        Assert ($shortcut.TargetPath -eq $exe -and $shortcut.WorkingDirectory -eq $install) 'incorrect or relative shortcut target/working directory'
        Remove-Item -LiteralPath $signal -ErrorAction SilentlyContinue
        Start-Process -FilePath $lnk
        $deadline = (Get-Date).AddSeconds(15)
        do { Start-Sleep -Milliseconds 250 } until ((Test-Path -LiteralPath $signal) -or (Get-Date) -ge $deadline)
        Assert (Test-Path -LiteralPath $signal) 'actual Start Menu shortcut launch did not write marker'
        $launched = Get-Content -LiteralPath $signal -Raw
        Assert ($launched -eq "1.0.$Version.0|$exe") 'wrong actual launched application/version/path'
        Write-Host "Installed exact fixture version $Version; Start Menu launch succeeded from spaced per-user directory."
    }
    function Installed-Product {
        $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
        @(Get-ItemProperty $key -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -eq $fixtureName })
    }
    $first = Join-Path $FixtureRoot 'Lifecycle fixture 1.msi'
    $second = Join-Path $FixtureRoot 'Lifecycle fixture 2.msi'
    Invoke-Msi /i $first @(0) 'install'
    Assert-Install 1
    Assert ((Installed-Product).Count -eq 1) 'per-user Add/Remove Programs entry missing'
    Set-Content -LiteralPath $unmanaged -Value 'unmanaged database' -NoNewline
    Assert-Data
    Invoke-Msi /i $second @(0) 'upgrade'
    Assert-Install 2
    Assert-Data
    Assert ((Installed-Product).Count -eq 1) 'upgrade left conflicting Add/Remove Programs entries'
    Invoke-Msi /i $first @(1603) 'downgrade-rejected'
    Assert-Install 2
    Assert-Data
    Invoke-Msi /x $second @(0) 'uninstall'
    Assert (!(Test-Path -LiteralPath $exe) -and !(Test-Path -LiteralPath $lnk)) 'uninstall left client or shortcut'
    Assert ((Installed-Product).Count -eq 0) 'uninstall left per-user Add/Remove Programs entry'
    Assert-Data
    Write-Host 'LIFECYCLE_FIXTURE_STANDARD_USER_PASSED: install, exact hash, shortcut launch, upgrade, downgrade rejection, uninstall, data retention; no voice.'
    exit 0
}
Assert ($env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_OS -eq 'Windows') 'This test is restricted to disposable GitHub-hosted Windows'
$FixtureRoot = Join-Path $env:PUBLIC "Documents\Relayhush Installer Fixture $env:GITHUB_RUN_ID-$env:GITHUB_RUN_ATTEMPT"
Assert (!(Test-Path -LiteralPath $FixtureRoot)) 'Fixture directory already exists'
New-Item -ItemType Directory -Path $FixtureRoot | Out-Null
$account = "rhfx$($env:GITHUB_RUN_ID.Substring([Math]::Max(0,$env:GITHUB_RUN_ID.Length-8)))"
$password = ConvertTo-SecureString ("Rh!9"+[guid]::NewGuid().ToString('N')) -AsPlainText -Force
$created = $false
try {
    foreach ($number in 1,2) {
        $payload = Join-Path $FixtureRoot "payload $number"
        New-Item -ItemType Directory -Path $payload | Out-Null
        $src = Join-Path $FixtureRoot "fixture $number.cs"
        @"
using System;
using System.IO;
using System.Reflection;
[assembly: AssemblyVersion("1.0.$number.0")]
[assembly: AssemblyFileVersion("1.0.$number.0")]
public static class Program {
 public static void Main() {
   string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Relayhush Installer Fixture Data");
   Directory.CreateDirectory(data);
   Assembly a = Assembly.GetExecutingAssembly();
   File.WriteAllText(Path.Combine(data, "launch.txt"), a.GetName().Version + "|" + a.Location);
 }
}
"@ | Set-Content -LiteralPath $src -Encoding UTF8
        $exe = Join-Path $payload 'relayhush-lifecycle.exe'
        & "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 "/out:$exe" $src
        Assert (($LASTEXITCODE -eq 0) -and (Test-Path -LiteralPath $exe)) 'fixture compiler failed'
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../../LICENSE') -Destination (Join-Path $payload 'LICENSE.txt')
        $records = @{}
        foreach ($file in Get-ChildItem -LiteralPath $payload -File) {
            $records[$file.Name] = @{sha256=(Get-FileHash -LiteralPath $file.FullName).Hash.ToLowerInvariant();size=$file.Length}
        }
        $inventory = Join-Path $FixtureRoot "inventory $number.json"
        $records | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $inventory -Encoding UTF8
        Set-Content -LiteralPath (Join-Path $FixtureRoot "hash$number.txt") -Value $records['relayhush-lifecycle.exe']['sha256'] -NoNewline
        $wxs = Join-Path $FixtureRoot "fixture $number.wxs"
        python (Join-Path $PSScriptRoot 'package.py') --mode fixture --payload $payload --inventory $inventory --version "1.0.$number" --output $wxs
        Assert ($LASTEXITCODE -eq 0) 'fixture generator failed'
        & (Join-Path $PSScriptRoot 'build-msi.ps1') -Source $wxs -Output (Join-Path $FixtureRoot "Lifecycle fixture $number.msi")
    }
    New-LocalUser -Name $account -Password $password -Description 'Disposable installer smoke test' | Out-Null
    $created = $true
    & icacls.exe $FixtureRoot /grant "${account}:(OI)(CI)M" | Out-Null
    Assert ($LASTEXITCODE -eq 0) 'fixture path ACL failed'
    $worker = Join-Path $FixtureRoot 'standard user test.ps1'
    Copy-Item -LiteralPath $PSCommandPath -Destination $worker
    $arguments = "-NoProfile -File `"$worker`" -FixtureRoot `"$FixtureRoot`" -FixtureAccount $account -AsFixtureUser"
    # Unlike PowerShell Start-Process, do not access/populate EnvironmentVariables:
    # .NET passes a null environment block to CreateProcessWithLogonW, allowing
    # Windows to build the actual fresh user's environment from its loaded profile.
    $startInfo = [System.Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe", $arguments)
    $startInfo.UserName = $account
    $startInfo.Domain = $env:COMPUTERNAME
    $startInfo.Password = $password
    $startInfo.LoadUserProfile = $true
    $startInfo.WorkingDirectory = $FixtureRoot
    $startInfo.UseShellExecute = $false
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $p = [System.Diagnostics.Process]::Start($startInfo)
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    if (!$p.WaitForExit(240000)) { $p.Kill($true); throw 'Standard-user lifecycle timed out' }
    $stdout = $outTask.GetAwaiter().GetResult()
    $stderr = $errTask.GetAwaiter().GetResult()
    Write-Host $stdout
    Write-Host $stderr
    Assert ($p.ExitCode -eq 0) "Standard-user lifecycle failed ($($p.ExitCode))"
    Assert ($stdout.Contains('LIFECYCLE_FIXTURE_STANDARD_USER_PASSED')) 'Missing standard-user lifecycle success marker'
} finally {
    if ($created) { Remove-LocalUser -Name $account }
    # Disposable test files alone; no release upload, no personal user data.
    if (Test-Path -LiteralPath $FixtureRoot) { Remove-Item -LiteralPath $FixtureRoot -Recurse -Force }
}
