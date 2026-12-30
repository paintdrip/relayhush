# Hosted disposable Windows lifecycle fixture only. Never run on a personal PC.
[CmdletBinding()]
param([string]$FixtureRoot, [string]$FixtureAccount, [switch]$AsFixtureUser, [switch]$RunnerAccountOnly)
$ErrorActionPreference = 'Stop'
$fixtureName = 'Relayhush Installer Lifecycle Fixture'
function Assert($Condition, [string]$Message) { if (!$Condition) { throw $Message } }
function Invoke-Msi([string]$Action, [string]$File, [int[]]$Expected, [string]$LogName) {
    $log = Join-Path $FixtureRoot "$LogName.log"
    $args = "$Action `"$File`" /qn /norestart /l*v `"$log`""
    $p = Start-Process -FilePath "$env:SystemRoot\System32\msiexec.exe" -ArgumentList $args -Wait -PassThru
    Write-Host "$LogName MSI exit=$($p.ExitCode)"
    if ($p.ExitCode -notin $Expected) {
        $rawLog = Get-Content -LiteralPath $log -Raw
        if (!$RunnerAccountOnly -and $LogName -eq 'install' -and $p.ExitCode -eq 1625 -and
            $rawLog.Contains('Package is marked as LUA installation capable with no elevation required') -and
            $rawLog.Contains('Non-assigned apps are disabled for non-admin users')) {
            Write-Host 'LIFECYCLE_FIXTURE_STANDARD_USER_POLICY_BLOCKED: genuine LUA-capable MSI, hosted Windows policy rejected non-assigned app (1625); policy unchanged.'
            Get-Content -LiteralPath $log -Tail 35 | Write-Host
            exit 25
        }
        Get-Content -LiteralPath $log -Tail 35 | Write-Host
        throw "MSI failed: $LogName"
    }
}
if ($AsFixtureUser) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    $isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (!$RunnerAccountOnly) { Assert (!$isAdmin) 'Expected a separate standard user, not admin' }
    Write-Host "RunnerAccountOnly=$RunnerAccountOnly tokenAdmin=$isAdmin"
    # Start-Process inherits environment variables from the hosted parent; use
    # the actual disposable token and its registered profile, never USERNAME.
    Assert ($identity.Name -eq $FixtureAccount) 'Unexpected fixture execution token'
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
    function Assert-ExactFlavor([string]$Root, [string]$Flavor) {
        $marker = Join-Path $Root 'relayhush-installation.txt'
        Assert ([Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($marker)) -ceq "relayhush-windows-x64-$Flavor-v1`n") 'incorrect installed/decoded flavor marker'
        $manifest = Get-Content -LiteralPath (Join-Path $Root 'PACKAGE-MANIFEST.json') -Raw | ConvertFrom-Json
        Assert ($manifest.schema -eq 1) 'incorrect client payload manifest'
        foreach ($file in $manifest.files.PSObject.Properties) {
            $path = Join-Path $Root $file.Name
            Assert ((Get-Item -LiteralPath $path).Length -eq $file.Value.size -and (Get-FileHash -LiteralPath $path).Hash -ieq $file.Value.sha256) 'installed/decoded manifest payload mismatch'
        }
        Assert (@($manifest.files.PSObject.Properties).Count -eq 3) 'unexpected fixture manifest size'
    }
    function Assert-Install([int]$Version) {
        Assert (Test-Path -LiteralPath $exe -PathType Leaf) 'installed EXE missing'
        Assert ((Get-FileHash -LiteralPath $exe).Hash -eq (Get-Content -LiteralPath (Join-Path $FixtureRoot "hash$Version.txt") -Raw).Trim()) 'installed bytes differ'
        Assert-ExactFlavor $install 'msi'
        Assert (Test-Path -LiteralPath $lnk -PathType Leaf) 'Start Menu shortcut missing'
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        Write-Host "Shortcut target=[$($shortcut.TargetPath)] working=[$($shortcut.WorkingDirectory)] expected=[$exe] [$install]"
        # MSI directory properties commonly include a trailing separator; check
        # resolved absolute target/path identities rather than string formatting.
        Assert ([IO.Path]::IsPathRooted($shortcut.TargetPath) -and [IO.Path]::IsPathRooted($shortcut.WorkingDirectory)) 'shortcut references a relative path'
        $target = [IO.Path]::GetFullPath($shortcut.TargetPath)
        $working = [IO.Path]::GetFullPath($shortcut.WorkingDirectory).TrimEnd('\')
        Assert ($target -eq [IO.Path]::GetFullPath($exe) -and $working -eq [IO.Path]::GetFullPath($install).TrimEnd('\')) 'incorrect shortcut target/working directory'
        Remove-Item -LiteralPath $signal -ErrorAction SilentlyContinue
        Start-Process -FilePath $lnk
        $deadline = (Get-Date).AddSeconds(15)
        do { Start-Sleep -Milliseconds 250 } until ((Test-Path -LiteralPath $signal) -or (Get-Date) -ge $deadline)
        Assert (Test-Path -LiteralPath $signal) 'actual Start Menu shortcut launch did not write marker'
        $launched = Get-Content -LiteralPath $signal -Raw
        Assert ($launched -eq "0.2.$($Version-1).0|$exe") 'wrong actual launched application/version/path'
        Write-Host "Installed exact fixture version $Version; Start Menu launch succeeded from spaced per-user directory."
    }
    # Supported Installer product inventory, not registry-layout assumptions.
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class FixtureMsi {
    [DllImport("msi.dll", CharSet=CharSet.Unicode, ExactSpelling=true)]
    private static extern uint MsiGetProductInfoExW(string product, string sid, uint context,
        string property, StringBuilder value, ref uint length);
    public static uint Query(string product, string sid, uint context, StringBuilder value, ref uint length) {
        return MsiGetProductInfoExW(product, context == 4 ? null : sid, context, "InstalledProductName", value, ref length);
    }
}
'@
    function Installed-Product {
        foreach ($number in 1,2) {
            $code = (Get-Content -LiteralPath (Join-Path $FixtureRoot "product$number.txt") -Raw).Trim()
            foreach ($context in 1,2,4) {
                [uint32]$capacity = 512
                $name = [Text.StringBuilder]::new(512)
                $status = [FixtureMsi]::Query($code,$sid,$context,$name,[ref]$capacity)
                Write-Host "MSI registered product=$code context=$context status=$status name=[$name]"
                if ($status -eq 0) {
                    Assert ($context -eq 2 -and $name.ToString() -eq $fixtureName) 'product is not registered per-user unmanaged'
                    $code
                } else { Assert ($status -eq 1605) "Unexpected MSI product inventory response $status" }
            }
        }
    }
    # Separate harmless portable package path. It is not MSI-policy bypass:
    # only run locally authored allowed EXE under the actual standard token,
    # using the normal OS loader, without elevation, and verify exact bytes.
    if (!$RunnerAccountOnly) {
        foreach ($version in 1,2) {
            $portable = Join-Path $base "Relayhush Portable Lifecycle Fixture $version"
            $zip = Join-Path $FixtureRoot "Lifecycle portable fixture $version.zip"
            Assert (!(Test-Path -LiteralPath $portable)) 'Expected fresh portable directory'
            Expand-Archive -LiteralPath $zip -DestinationPath $portable
            $portableExe = Join-Path $portable 'relayhush-lifecycle.exe'
            Assert ((Get-FileHash -LiteralPath $portableExe).Hash -eq (Get-Content -LiteralPath (Join-Path $FixtureRoot "hash$version.txt") -Raw).Trim()) 'portable EXE differs from exact fixture bytes'
            Assert (@(Get-ChildItem -LiteralPath $portable -Force).Count -eq 4) 'unexpected decoded portable file count'
            Assert-ExactFlavor $portable 'portable'
            foreach ($restart in 1,2) {
                Remove-Item -LiteralPath $signal -ErrorAction SilentlyContinue
                $process = Start-Process -FilePath $portableExe -WorkingDirectory $portable -Wait -PassThru
                Assert ($process.ExitCode -eq 0) 'portable fixture did not execute'
                Assert ((Get-Content -LiteralPath $signal -Raw) -eq "0.2.$($version-1).0|$portableExe") 'wrong decoded/restarted portable executable'
                Assert ((Get-FileHash -LiteralPath $settings).Hash -eq $hashSettings -and (Get-FileHash -LiteralPath $db).Hash -eq $hashDb) 'portable restart changed retained data'
            }
        }
        Write-Host 'LIFECYCLE_FIXTURE_STANDARD_USER_PORTABLE_PASSED: two exact ZIPs decoded into distinct spaced profile folders, restarted both versions, data retained; no voice.'
    }
    $first = Join-Path $FixtureRoot 'Lifecycle fixture 1.msi'
    $second = Join-Path $FixtureRoot 'Lifecycle fixture 2.msi'
    Invoke-Msi /i $first @(0) 'install'
    Assert-Install 1
    Assert (@(Installed-Product).Count -eq 1) 'per-user Add/Remove Programs entry missing'
    Set-Content -LiteralPath $unmanaged -Value 'unmanaged database' -NoNewline
    Assert-Data
    $rollback = Join-Path $FixtureRoot 'Lifecycle fixture rollback.msi'
    Invoke-Msi /i $rollback @(1603) 'intentional-rollback'
    Assert-Install 1
    Assert-Data
    Assert (@(Installed-Product).Count -eq 1) 'failed upgrade did not retain old registration'
    Write-Host 'LIFECYCLE_FIXTURE_ROLLBACK_PASSED: failed 0.2.1 upgrade retained installed 0.2.0 bytes and data.'
    Invoke-Msi /i $second @(0) 'upgrade'
    Assert-Install 2
    Assert-Data
    Assert (@(Installed-Product).Count -eq 1) 'upgrade left conflicting Add/Remove Programs entries'
    Invoke-Msi /i $first @(1603) 'downgrade-rejected'
    Assert-Install 2
    Assert-Data
    Invoke-Msi /x $second @(0) 'uninstall'
    Assert (!(Test-Path -LiteralPath $exe) -and !(Test-Path -LiteralPath $lnk)) 'uninstall left client or shortcut'
    Assert (@(Installed-Product).Count -eq 0) 'uninstall left per-user Add/Remove Programs entry'
    Assert-Data
    if ($RunnerAccountOnly) {
        Write-Host 'LIFECYCLE_FIXTURE_RUNNER_ACCOUNT_PASSED: install, exact hash, shortcut launch, upgrade, downgrade rejection, uninstall, data retention; no voice and no standard-user installation claim.'
    } else {
        Write-Host 'LIFECYCLE_FIXTURE_STANDARD_USER_PASSED: install, exact hash, shortcut launch, upgrade, downgrade rejection, uninstall, data retention; no voice.'
    }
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
[assembly: AssemblyVersion("0.2.$($number-1).0")]
[assembly: AssemblyFileVersion("0.2.$($number-1).0")]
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
        python (Join-Path $PSScriptRoot 'package.py') --mode fixture --payload $payload --inventory $inventory --version "0.2.$($number-1)" --output $wxs
        Assert ($LASTEXITCODE -eq 0) 'fixture generator failed'
        $product = ([xml](Get-Content -LiteralPath $wxs -Raw)).Wix.Product.Id
        Assert ($product -match '^[a-fA-F0-9-]{36}$') 'missing authored fixture ProductCode'
        Set-Content -LiteralPath (Join-Path $FixtureRoot "product$number.txt") -Value ('{'+$product.ToUpperInvariant()+'}') -NoNewline
        & (Join-Path $PSScriptRoot 'build-msi.ps1') -Source $wxs -Output (Join-Path $FixtureRoot "Lifecycle fixture $number.msi")
        python (Join-Path $PSScriptRoot 'package.py') --mode fixture --format portable --payload $payload --inventory $inventory --version "0.2.$($number-1)" --output (Join-Path $FixtureRoot "Lifecycle portable fixture $number.zip")
        Assert ($LASTEXITCODE -eq 0) 'fixture portable exact package generation failed'
        if ($number -eq 2) {
            $rollbackWxs = Join-Path $FixtureRoot 'fixture rollback.wxs'
            python (Join-Path $PSScriptRoot 'package.py') --mode fixture --payload $payload --inventory $inventory --version '0.2.1' --output $rollbackWxs --fixture-fail-upgrade
            Assert ($LASTEXITCODE -eq 0) 'fixture rollback generator failed'
            & (Join-Path $PSScriptRoot 'build-msi.ps1') -Source $rollbackWxs -Output (Join-Path $FixtureRoot 'Lifecycle fixture rollback.msi')
        }
    }
    New-LocalUser -Name $account -Password $password -Description 'Disposable installer smoke test' | Out-Null
    $created = $true
    & icacls.exe $FixtureRoot /grant "${account}:(OI)(CI)M" | Out-Null
    Assert ($LASTEXITCODE -eq 0) 'fixture path ACL failed'
    $worker = Join-Path $FixtureRoot 'standard user test.ps1'
    Copy-Item -LiteralPath $PSCommandPath -Destination $worker
    $arguments = "-NoProfile -File `"$worker`" -FixtureRoot `"$FixtureRoot`" -FixtureAccount `"$env:COMPUTERNAME\$account`" -AsFixtureUser"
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
    function Run-FixtureProcess($info) {
        $p = [System.Diagnostics.Process]::Start($info)
        $outTask = $p.StandardOutput.ReadToEndAsync()
        $errTask = $p.StandardError.ReadToEndAsync()
        if (!$p.WaitForExit(240000)) { $p.Kill($true); throw 'Fixture lifecycle timed out' }
        $stdout = $outTask.GetAwaiter().GetResult()
        $stderr = $errTask.GetAwaiter().GetResult()
        Write-Host $stdout
        Write-Host $stderr
        return @{ExitCode=$p.ExitCode;Stdout=$stdout}
    }
    $result = Run-FixtureProcess $startInfo
    Assert ($result.Stdout.Contains('LIFECYCLE_FIXTURE_STANDARD_USER_PORTABLE_PASSED')) 'Exact standard-user portable decode/restart did not pass'
    if ($result.ExitCode -eq 25 -and $result.Stdout.Contains('LIFECYCLE_FIXTURE_STANDARD_USER_POLICY_BLOCKED')) {
        # Respect the hosted policy. Do not retry under elevated alternate
        # credentials, change the machine/user policy, or impersonate admin.
        # Test only the MSI lifecycle mechanical path on the existing disposable
        # runner account, explicitly excluding any standard-user success claim.
        $runnerIdentity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $runnerArgs = "-NoProfile -File `"$worker`" -FixtureRoot `"$FixtureRoot`" -FixtureAccount `"$runnerIdentity`" -AsFixtureUser -RunnerAccountOnly"
        $runnerInfo = [System.Diagnostics.ProcessStartInfo]::new((Join-Path $PSHOME 'pwsh.exe'), $runnerArgs)
        $runnerInfo.WorkingDirectory = $FixtureRoot
        $runnerInfo.UseShellExecute = $false
        $runnerInfo.RedirectStandardOutput = $true
        $runnerInfo.RedirectStandardError = $true
        $result = Run-FixtureProcess $runnerInfo
        Assert ($result.ExitCode -eq 0 -and $result.Stdout.Contains('LIFECYCLE_FIXTURE_RUNNER_ACCOUNT_PASSED') -and $result.Stdout.Contains('LIFECYCLE_FIXTURE_ROLLBACK_PASSED')) 'Hosted runner-account lifecycle failed'
    } else {
        Assert ($result.ExitCode -eq 0 -and $result.Stdout.Contains('LIFECYCLE_FIXTURE_STANDARD_USER_PASSED')) "Standard-user lifecycle failed ($($result.ExitCode))"
    }

} finally {
    if ($created) { Remove-LocalUser -Name $account }
    # Disposable test files alone; no release upload, no personal user data.
    if (Test-Path -LiteralPath $FixtureRoot) { Remove-Item -LiteralPath $FixtureRoot -Recurse -Force }
}
