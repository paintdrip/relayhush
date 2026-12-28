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
# Inbox .NET Framework Forms can expose a button to UIAutomation without the
# modern Toggle/Invoke pattern. Fall back only to the same already identified
# real Win32 button (same PID, descendant of the owned form, exact caption).
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class RhOwnButton {
    const uint WM_GETTEXT=13, BM_GETCHECK=0x00F0, BM_CLICK=0x00F5, WM_LBUTTONDOWN=0x0201, WM_LBUTTONUP=0x0202;
    delegate bool Scan(IntPtr child, IntPtr context);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,Scan proc,IntPtr data);
    [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
    [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr child);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint process);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr window,StringBuilder cls,int len);
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern IntPtr GetText(IntPtr w,uint msg,UIntPtr size,StringBuilder result,uint flags,uint timeout,out UIntPtr count);
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW",SetLastError=true)]
    static extern IntPtr SendMessageTimeout(IntPtr w,uint msg,UIntPtr wp,IntPtr lp,uint flags,uint timeout,out UIntPtr result);
    static bool Pid(IntPtr window,int pid) {uint actual; return window!=IntPtr.Zero && GetWindowThreadProcessId(window,out actual)!=0 && actual==(uint)pid;}
    static bool Correct(IntPtr root,IntPtr child,int pid) {
        if(!Pid(root,pid)||!Pid(child,pid)||!IsChild(root,child))return false;
        StringBuilder type=new StringBuilder(160); GetClassName(child,type,type.Capacity);
        string c=type.ToString(); return c.Equals("Button",StringComparison.OrdinalIgnoreCase)||c.StartsWith("WindowsForms10.BUTTON.",StringComparison.OrdinalIgnoreCase);
    }
    static string Caption(IntPtr child) {
        StringBuilder text=new StringBuilder(512); UIntPtr count;
        return GetText(child,WM_GETTEXT,(UIntPtr)text.Capacity,text,2,2000,out count)!=IntPtr.Zero ? text.ToString() : "";
    }
    public static IntPtr Find(IntPtr root,int pid,string name) {
        if(!Pid(root,pid)) throw new InvalidOperationException("Not the owned window");
        List<IntPtr> result=new List<IntPtr>();
        EnumChildWindows(root,delegate(IntPtr child,IntPtr unused) {
            if(Correct(root,child,pid)&&Caption(child)==name) result.Add(child); return true;
        },IntPtr.Zero);
        if(result.Count!=1) throw new InvalidOperationException("Missing or ambiguous own native button");
        return result[0];
    }
    public static bool Checked(IntPtr root,IntPtr child,int pid) {
        if(!Correct(root,child,pid))throw new InvalidOperationException("Unexpected control");
        UIntPtr result;
        if(SendMessageTimeout(child,BM_GETCHECK,UIntPtr.Zero,IntPtr.Zero,2,4000,out result)==IntPtr.Zero||result.ToUInt64()>1)
            throw new InvalidOperationException("Unknown consent state");
        return result.ToUInt64()==1;
    }
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int Left,Top,Right,Bottom; }
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr window,out Rect bounds);
    public static void CheckBoxClick(IntPtr root,IntPtr child,int pid) {
        if(!Correct(root,child,pid)||!IsWindowEnabled(child))throw new InvalidOperationException("Not the enabled owned checkbox");
        Rect rect; if(!GetClientRect(child,out rect)||rect.Right<16||rect.Bottom<8)throw new InvalidOperationException("Checkbox has no visible client area");
        // Real left press/release at the checkbox square; not global input or a state setter.
        IntPtr xy=new IntPtr((rect.Bottom/2<<16)|8); UIntPtr result;
        if(SendMessageTimeout(child,WM_LBUTTONDOWN,(UIntPtr)1,xy,2,4000,out result)==IntPtr.Zero ||
           SendMessageTimeout(child,WM_LBUTTONUP,UIntPtr.Zero,xy,2,4000,out result)==IntPtr.Zero)
            throw new InvalidOperationException("Owned checkbox did not accept the click");
    }
    public static void Click(IntPtr root,IntPtr child,int pid) {
        if(!Correct(root,child,pid)||!IsWindowEnabled(child))throw new InvalidOperationException("Not an enabled owned button");
        UIntPtr result;
        if(SendMessageTimeout(child,BM_CLICK,UIntPtr.Zero,IntPtr.Zero,2,4000,out result)==IntPtr.Zero)
            throw new InvalidOperationException("Owned button did not respond");
    }
}
'@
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
    $handle = [RhOwnButton]::Find($app.MainWindowHandle,$app.Id,$name)
    return [PSCustomObject]@{ Element=$control; Handle=$handle }
}
function Is-Enabled($control) {
    return [RhOwnButton]::IsWindowEnabled($control.Handle)
}
function Use-Button($control) {
    if (!(Is-Enabled $control)) { throw 'Refusing to invoke a disabled real setup control' }
    $pattern = $null
    if ($control.Element -and $control.Element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) {
        $pattern.Invoke()
    } else {
        [RhOwnButton]::Click($app.MainWindowHandle,$control.Handle,$app.Id)
    }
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
    if ([RhOwnButton]::Checked($app.MainWindowHandle,$consent.Handle,$app.Id) -or (Is-Enabled $build) -or (Is-Enabled $launch)) {
        throw 'Fresh source unexpectedly allowed build/launch without prerequisite check and opt-in'
    }
    Use-Button $check
    Wait-Until {
        $app.Refresh()
        if ($app.MainWindowTitle -ceq 'Ошибка | Relayhush') {throw 'Actual offline prerequisite scan failed'}
        return $app.MainWindowTitle -ceq 'Инструменты готовы | Relayhush' -and (Is-Enabled $check)
    } 135 'real offline prerequisite scan'
    if ((Is-Enabled $build)) { throw 'Prerequisite scan alone must not grant network consent' }
    'WIZARD_PREREQUISITES_PASSED_BUILD_DISABLED_WITHOUT_CONSENT'
    function Toggle-Consent {
        $toggle=$null
        if ($consent.Element -and $consent.Element.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern,[ref]$toggle)) { $toggle.Toggle() }
        else { [RhOwnButton]::CheckBoxClick($app.MainWindowHandle,$consent.Handle,$app.Id) }
    }
    # The real Build button is the authoritative externally observable consent gate,
    # even when an owner-drawn provider returns a stale BM_GETCHECK value.
    Toggle-Consent
    Wait-Until { Is-Enabled $build } 10 'explicit consent enabled Build and Verify'
    Toggle-Consent
    Wait-Until { !(Is-Enabled $build) } 10 'revoking consent disabled Build and Verify'
    'WIZARD_OPT_IN_REVOCATION_CONFIRMED'
    Toggle-Consent
    Wait-Until { Is-Enabled $build } 10 'user explicitly restored consent before build'
    Use-Button $build
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Wait-Until {
        $app.Refresh()
        if ($app.MainWindowTitle -ceq 'Ошибка | Relayhush') { throw 'Real source build or authorization verification failed; examine the separate CLI verification step' }
        return (Is-Enabled $launch) -and $app.MainWindowTitle -ceq 'Голосовая сборка проверена | Relayhush'
    } 2820 'real pinned private local build and authenticated verification'
    $timer.Stop()
    if (!(Test-Path -LiteralPath $desktopPath -PathType Leaf)) { throw 'Verified ready state with no private native executable' }
    $selfCheck = & $desktopPath --self-check | Out-String
    if ($LASTEXITCODE -ne 0 -or $selfCheck -notmatch 'native voice compiled: true') {throw 'Verified ready state did not yield a real voice executable'}
    # The independent next CI step re-runs actual server/JWT acceptance from this same directory.
    $done = $true
    Write-Output ("WIZARD_SOURCE_BUILD_VERIFIED elapsed_seconds={0} (no desktop launch, no devices, no SFU control server deployment)" -f [int]$timer.Elapsed.TotalSeconds)
    $closing=$null
    if ($window.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$closing)) { $closing.Close() }
    else { $null=$app.CloseMainWindow() }
    if (!$cmd.WaitForExit(15000) -or $cmd.ExitCode -ne 0) {throw 'Owned wizard launcher did not finish cleanly'}
} finally {
    # Never enumerate/stop unrelated sessions. These two explicit process objects belong to this isolated test.
    if($app -and !$app.HasExited){$app.Kill();$app.WaitForExit(10000) | Out-Null}
    if($cmd -and !$cmd.HasExited){$cmd.Kill();$cmd.WaitForExit(10000) | Out-Null}
}
