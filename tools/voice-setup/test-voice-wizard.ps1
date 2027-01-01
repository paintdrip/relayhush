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
    [DllImport("user32.dll",EntryPoint="PostMessageW",SetLastError=true)]
    static extern bool PostMessage(IntPtr h,uint msg,UIntPtr wp,IntPtr lp);
    const uint SYNCHRONIZE=0x100000, PROCESS_QUERY_LIMITED_INFORMATION=0x1000;
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern Microsoft.Win32.SafeHandles.SafeProcessHandle OpenProcess(uint rights,bool inherit,uint pid);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern uint GetProcessId(Microsoft.Win32.SafeHandles.SafeProcessHandle p);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern uint WaitForSingleObject(Microsoft.Win32.SafeHandles.SafeProcessHandle p,uint ms);
    [DllImport("kernel32.dll", SetLastError=true)]
    static extern bool GetExitCodeProcess(Microsoft.Win32.SafeHandles.SafeProcessHandle p,out uint code);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    public static Microsoft.Win32.SafeHandles.SafeProcessHandle PinMember(int pid) {
        if(pid<=0)throw new InvalidOperationException("Unknown member");
        var p=OpenProcess(SYNCHRONIZE|PROCESS_QUERY_LIMITED_INFORMATION,false,(uint)pid);
        if(p==null || p.IsInvalid || GetProcessId(p)!=(uint)pid) {
            if(p!=null)p.Dispose(); throw new InvalidOperationException("Cannot hold verified child");
        }
        return p;
    }
    public static bool CloseMember(IntPtr h,int target) {
        return Pid(h,target) && GetAncestor(h,2)==h && IsWindowVisible(h) && Caption(h)=="Relayhush" && PostMessage(h,0x10,UIntPtr.Zero,IntPtr.Zero);
    }
    public static uint ExitFrom(Microsoft.Win32.SafeHandles.SafeProcessHandle p,int target) {
        if(p==null||p.IsInvalid||p.IsClosed||GetProcessId(p)!=(uint)target)throw new InvalidOperationException("Unconfirmed child handle");
        uint wait=WaitForSingleObject(p,15000),code;
        if(wait==258)throw new TimeoutException("Owned GPUI member stayed running after native close");
        if(wait!=0||!GetExitCodeProcess(p,out code))throw new InvalidOperationException("Could not read the owned child exit status");
        return code;
    }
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
$member = $null
$safeMember = $null
$childTop = $null
$serverPath = Join-Path (Split-Path -Parent $desktopPath) 'relayhush-server.exe'
$memberProfile = Join-Path $env:RUNNER_TEMP ('rh-wizard-member-'+[Guid]::NewGuid().ToString('N'))
$roaming = Join-Path $memberProfile 'roaming'
$local = Join-Path $memberProfile 'local'
$null = New-Item -ItemType Directory -Path $memberProfile,$roaming,$local
function Test-HeldIdentity([string]$path, [bool]$mustBeHeld) {
    $stream=$null; $blocked=$false
    try {
        # Open-only, never write, truncate, rename or delete even one byte.
        $stream=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::Write,([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
    } catch {
        $base=$_.Exception.GetBaseException()
        # ERROR_SHARING_VIOLATION, not an arbitrary permission or missing-file error.
        if (!($base -is [IO.IOException]) -or (($base.HResult -band 65535) -ne 32)) { throw }
        $blocked=$true
    } finally { if ($stream) { $stream.Dispose() } }
    if ($blocked -ne $mustBeHeld) { throw 'Unexpected write-share status of exact fixture output' }
}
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
    # The brand-new member account must only see this disposable app preferences directory.
    $start.EnvironmentVariables['APPDATA']=$roaming
    $start.EnvironmentVariables['LOCALAPPDATA']=$local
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
    $portable = Find-OwnControl 'CreatePortable' 'Создать Portable ZIP'
    if (Is-Enabled $portable) { throw 'Personal export enabled before verification' }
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
    . (Join-Path $PSScriptRoot 'member-flavour.ps1')
    $selfCheck = & $desktopPath --self-check | Out-String
    if ($LASTEXITCODE -ne 0 -or !(Test-VoiceSourceSelfCheck $selfCheck $false)) {throw 'Ready state did not yield GPUI with native voice'}
    $ExpectedDesktopHash=(Get-FileHash -LiteralPath $desktopPath -Algorithm SHA256).Hash
    foreach ($exact in @($desktopPath,$serverPath)) { Test-HeldIdentity $exact $true }
    $extract = Join-Path $memberProfile 'Personal copy'
    $isolated = Join-Path $memberProfile 'Unused roaming'
    $null = New-Item -ItemType Directory -Path $isolated
    foreach ($entry in @('first','existing','portable','moved')) {
        $private = $entry -in @('portable','moved')
        $expectedPath=$desktopPath
        $parentId=$app.Id
        if ($entry -eq 'first') {
            Use-Button $launch
        } elseif ($private) {
            if ($entry -eq 'portable') {
                $zip = Join-Path (Split-Path -Parent $desktopPath) 'Relayhush-Portable-Local.zip'
                if (Test-Path -LiteralPath $zip) { throw 'Stale export' }
                Use-Button $portable
                Wait-Until {
                    $app.Refresh()
                    if ($app.MainWindowTitle -ceq 'Ошибка | Relayhush') { throw 'Personal ZIP export failed' }
                    return $app.MainWindowTitle -ceq 'ZIP готов | Relayhush' -and (Is-Enabled $portable)
                } 90 'create the verified personal ZIP'
                $archive = [IO.Compression.ZipFile]::OpenRead($zip)
                try {
                    $expected = @('LICENSE','README.txt','Relayhush.exe','Relayhush.local.txt','WebRTC-LICENSE.md')
                    if (Compare-Object -CaseSensitive $expected @($archive.Entries.FullName)) { throw 'Unexpected personal ZIP contents' }
                } finally { $archive.Dispose() }
                Expand-Archive -LiteralPath $zip -DestinationPath $extract
            } else {
                Rename-Item -LiteralPath $extract -NewName 'Перенос клиента'
                $extract = Join-Path $memberProfile 'Перенос клиента'
                if ((Get-FileHash -LiteralPath (Join-Path $extract 'Relayhush.settings.json')).Hash -cne $profileHash) { throw 'Profile missing after move' }
            }
            $expectedPath = Join-Path $extract 'Relayhush.exe'
            if ((Get-FileHash -LiteralPath $expectedPath).Hash -cne $ExpectedDesktopHash) { throw 'Wrong exported client' }
            $parentId=$PID
            $direct=[Diagnostics.ProcessStartInfo]::new($expectedPath)
            $direct.UseShellExecute=$false
            $direct.WorkingDirectory=$memberProfile
            $direct.EnvironmentVariables['APPDATA']=$isolated
            $direct.EnvironmentVariables['LOCALAPPDATA']=$local
            $direct.EnvironmentVariables['PATH']="$env:SystemRoot\System32;$env:SystemRoot"
            foreach ($key in @($direct.EnvironmentVariables.Keys)) {
                if ($key -like 'RELAYHUSH_*') { $direct.EnvironmentVariables.Remove($key) }
            }
            $script:member=[Diagnostics.Process]::Start($direct)
            $script:safeMember=[RhOwnButton]::PinMember($member.Id)
        } else {
            Toggle-Consent
            Wait-Until { !(Is-Enabled $build) } 10 'no download consent on repeat launch'
            $repeat = Find-OwnControl 'VerifyExisting' 'Проверить и открыть'
            if (!(Is-Enabled $repeat)) {throw 'Verified local client missing'}
            Use-Button $repeat
        }
        $labels = if ($entry -eq 'moved') { @('Invitation link','Your name') } else { @('Ссылка-приглашение','Ваше имя') }
        $expectedName=Split-Path -Leaf $expectedPath
        Wait-Until {
            $children=@(Get-CimInstance Win32_Process -Filter "ParentProcessId = $parentId AND Name = '$expectedName'")
            if ($children.Count -gt 1) {throw 'Wizard launched more than one desktop'}
            if ($children.Count -eq 0) {return $false}
            if (!$children[0].ExecutablePath -or ![string]::Equals($children[0].ExecutablePath,$expectedPath,[StringComparison]::OrdinalIgnoreCase)) {throw 'Unexpected member path'}
            $id=[int]$children[0].ProcessId
            if (!$script:member) {
                $script:safeMember=[RhOwnButton]::PinMember($id)
                $script:member=[Diagnostics.Process]::GetProcessById($id)
            }
            if ($script:member.Id -ne $id -or $script:member.HasExited) {throw 'Launched member process changed or exited'}
            $byPid=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ProcessIdProperty,$id)
            $byName=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Relayhush')
            $both=[System.Windows.Automation.AndCondition]::new($byPid,$byName)
            $tops=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,$both)
            if ($tops.Count -gt 1) {throw 'Ambiguous member window'}
            if ($tops.Count -ne 1 -or $tops[0].Current.NativeWindowHandle -eq 0) {return $false}
            $top=$tops[0]
            foreach ($label in $labels) {
                $name=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$label)
                $kind=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
                $field=$top.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.AndCondition]::new($name,$kind))
                if ($field.Count -ne 1 -or $field[0].Current.ProcessId -ne $id -or $field[0].Current.IsOffscreen -or $field[0].Current.BoundingRectangle.IsEmpty) {return $false}
            }
            $script:childTop=$top
            return $true
        } 65 "same-file GPUI child and two localized first-run editors ($entry)"
        if ((Get-FileHash -LiteralPath $member.MainModule.FileName -Algorithm SHA256).Hash -cne $ExpectedDesktopHash) {throw 'Launched program does not match held/verified bytes'}
        # AccessKit may expose WindowPattern without supporting its Close method. Use the same
        # ordinary titlebar WM_CLOSE and positive exited-zero proof as the standalone smoke.
        "WIZARD_OBSERVED_EXACT_GPUI_INVITE_WINDOW held_image two_visible_fields $entry"
        if (![RhOwnButton]::CloseMember([IntPtr]$childTop.Current.NativeWindowHandle,$member.Id)) {throw 'Failed to post native close to the verified visible member window'}
        $memberExit=[RhOwnButton]::ExitFrom($safeMember,$member.Id)
        if ($memberExit -ne 0) {throw "Owned GPUI member exited with nonzero code $memberExit"}
        "WIZARD_OPENED_EXACT_GPUI_INVITE_WINDOW same_verified_image two_visible_fields no_credentials_no_devices $entry"
        if ($entry -eq 'existing') { 'WIZARD_REPEAT_VERIFIED_LAUNCH_PASS no_download_consent' }
        $safeMember.Dispose()
        $safeMember=$null
        $member.Dispose()
        $member=$null
        if ($private) {
            if (Test-Path -LiteralPath (Join-Path $isolated 'Relayhush/gpui-preferences-v1.json')) { throw 'Personal preferences leaked to APPDATA' }
            $settings=Join-Path $extract 'Relayhush.settings.json'
            $values=Get-Content -LiteralPath $settings -Raw | ConvertFrom-Json
            if (!$values.'relayhush-preferences-v1') { throw 'No persisted personal preferences' }
            if ($entry -eq 'portable') {
                # A non-default preference must change the real UI after relocation.
                $values.'relayhush-preferences-v1'='(language:English)'
                [IO.File]::WriteAllText($settings,($values | ConvertTo-Json -Compress))
            } elseif ($values.'relayhush-preferences-v1' -cnotmatch 'language:\s*English') {
                throw 'Moved profile was reset'
            }
            $profileHash=(Get-FileHash -LiteralPath $settings).Hash
            if ($entry -eq 'moved') { "WIZARD_PORTABLE_MOVED_PASS bytes=$((Get-Item -LiteralPath $zip).Length) two_real_launches isolated_profile" }
        }
    }
    # The independent next CI step re-runs actual server/JWT acceptance from this same directory.
    $done = $true
    Write-Output ("WIZARD_SOURCE_BUILD_VERIFIED elapsed_seconds={0} (actual normal GPUI first run; no call or installation)" -f [int]$timer.Elapsed.TotalSeconds)
    $closing=$null
    if ($window.TryGetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern,[ref]$closing)) { $closing.Close() }
    else { $null=$app.CloseMainWindow() }
    if (!$cmd.WaitForExit(15000) -or $cmd.ExitCode -ne 0) {throw 'Owned wizard launcher did not finish cleanly'}
    foreach ($exact in @($desktopPath,$serverPath)) { Test-HeldIdentity $exact $false }
} finally {
    # Never enumerate/stop unrelated sessions. These two explicit process objects belong to this isolated test.
    if($member -and !$member.HasExited){$member.Kill();$member.WaitForExit(10000) | Out-Null}
    if($safeMember){$safeMember.Dispose()}
    if($app -and !$app.HasExited){$app.Kill();$app.WaitForExit(10000) | Out-Null}
    if($cmd -and !$cmd.HasExited){$cmd.Kill();$cmd.WaitForExit(10000) | Out-Null}
}
