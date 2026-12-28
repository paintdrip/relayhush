# The released Windows batch entrypoint, fresh extracted first-party source, actual UI and actual build.
# CI only: no personal desktop, camera, audio endpoint or public SFU is used.
#Requires -Version 7.2
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or $env:GITHUB_ACTIONS -cne 'true' -or
    $env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or !$env:RH_SOURCE_DIR) {
    throw 'GUI build acceptance is restricted to this repository hosted Windows job'
}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = (Get-Item -LiteralPath $env:RH_SOURCE_DIR).FullName
if ((Get-Location).Path -ne $root -or (Test-Path -LiteralPath (Join-Path $root '.git'))) {
    throw 'Run the test only from the isolated, extracted release source directory'
}
$caption = 'Relayhush | Мастер голосовой связи'
$desktopPath = Join-Path $root 'target/voice-assisted/x86_64-pc-windows-msvc/release/relayhush-desktop.exe'
if (Test-Path -LiteralPath $desktopPath) { throw 'Expected no previously built voice EXE' }
$app = $null
$window = $null
$cmd = $null
$done = $false
function Find-OwnControl([string]$id, [string]$name) {
    $idmatch = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::AutomationIdProperty, $id)
    $named = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::NameProperty, $name)
    $filter = [System.Windows.Automation.OrCondition]::new($idmatch, $named)
    $control = $window.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $filter)
    if (!$control) { throw "Own setup control not found: $id" }
    return $control
}
function Use-Button($element) {
    if (!$element.Current.IsEnabled) { throw 'Refusing to invoke a disabled real setup control' }
    $element.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
function Read-Log($element) {
    try {
        $p = $element.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
        return [string]$p.Current.Value
    } catch { return '' }
}
function Wait-Until([scriptblock]$condition,[int]$seconds,[string]$description) {
    $deadline = [DateTime]::UtcNow.AddSeconds($seconds)
    do {
        if (& $condition) { return }
        if ($cmd -and $cmd.HasExited -and !$done) { throw "Owned CMD exited during $description (exit $($cmd.ExitCode))" }
        Start-Sleep -Milliseconds 500
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Timeout: $description"
}
try {
    $exe = Join-Path $env:SystemRoot 'system32/cmd.exe'
    $start = [Diagnostics.ProcessStartInfo]::new($exe)
    $start.WorkingDirectory = $root; $start.UseShellExecute = $false
    $start.Arguments = '/d /c SETUP-VOICE-WINDOWS.cmd'
    $cmd = [Diagnostics.Process]::Start($start)
    Wait-Until {
        $p = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($cmd.Id) AND Name = 'RelayhushVoiceSetup.exe'" | Select-Object -First 1)
        if (!$p.Count) {return $false}
        $script:app = [Diagnostics.Process]::GetProcessById([int]$p[0].ProcessId)
        if (!$app.MainWindowHandle -or $app.MainWindowTitle -cne $caption) {return $false}
        $script:window = [System.Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
        return $null -ne $window -and $window.Current.ProcessId -eq $app.Id
    } 70 'compile the local Windows Forms wizard and open our window'
    $check = Find-OwnControl 'CheckTools' '1. Проверить инструменты'
    $consent = Find-OwnControl 'NetworkConsent' 'Разрешаю скачать официальный SDK (~114 МБ) и зависимости Cargo для этой сборки'
    $build = Find-OwnControl 'BuildAndVerify' '2. Собрать и проверить'
    $launch = Find-OwnControl 'LaunchVerified' '3. Открыть проверенный клиент'
    $log = Find-OwnControl 'BuildLog' 'Журнал текущего запуска'
    $toggle = $consent.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    if ($toggle.Current.ToggleState -ne [System.Windows.Automation.ToggleState]::Off -or $build.Current.IsEnabled -or $launch.Current.IsEnabled) {
        throw 'Fresh source unexpectedly allowed build/launch without prerequisite check and opt-in'
    }
    Use-Button $check
    Wait-Until { (Read-Log $log) -match 'PASS: exact Rust compiler' -and $check.Current.IsEnabled } 135 'real offline prerequisite scan'
    if ($build.Current.IsEnabled) { throw 'Prerequisite scan alone must not grant network consent' }
    'WIZARD_PREREQUISITES_PASSED_BUILD_DISABLED_WITHOUT_CONSENT'
    $toggle.Toggle()
    Wait-Until { $build.Current.IsEnabled } 10 'explicit consent enabled Build and Verify'
    Use-Button $build
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Wait-Until {
        if ($launch.Current.IsEnabled) { return $true }
        if ($timer.Elapsed.TotalSeconds -gt 3 -and $check.Current.IsEnabled) {
            $trace = (Read-Log $log)
            $diag = @($trace -split '[\r\n]+' | Where-Object {$_ -match '(error|fail|отказ|ошиб|not found|cannot|failed)'} | Select-Object -Last 4) -join ' '
            $diag = $diag -replace '[a-zA-Z0-9._-]{64,}', '[omitted]'
            throw ('Owned build/verify ended without verified launch: '+$diag.Substring(0,[Math]::Min(350,$diag.Length)))
        }
        return $false
    } 2820 'real pinned private local build and authenticated verification'
    $timer.Stop()
    $trace = Read-Log $log
    if ($trace -notmatch 'PASS: actual native-feature executable; actual loopback server health; outsider rejected; two invited identities and distinct signed scoped SFU JWTs' -or
        !(Test-Path -LiteralPath $desktopPath -PathType Leaf)) {
        throw 'Visible success did not correspond to native executable and real loopback authorization evidence'
    }
    $done = $true
    Write-Output ("WIZARD_SOURCE_BUILD_VERIFIED elapsed_seconds={0} (no desktop launch, no devices, no SFU control server deployment)" -f [int]$timer.Elapsed.TotalSeconds)
    $window.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()
    if (!$cmd.WaitForExit(15000) -or $cmd.ExitCode -ne 0) {throw 'Owned wizard launcher did not finish cleanly'}
} finally {
    # Never enumerate/stop unrelated sessions. These two explicit process objects belong to this isolated test.
    if($app -and !$app.HasExited){$app.Kill();$app.WaitForExit(10000) | Out-Null}
    if($cmd -and !$cmd.HasExited){$cmd.Kill();$cmd.WaitForExit(10000) | Out-Null}
}
