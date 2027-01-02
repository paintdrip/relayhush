param([Parameter(Mandatory=$true)][string]$Executable,[string]$ServerExecutable,[switch]$RequireVoice,[switch]$RequireGain,[switch]$CheckOwnedWgc,[switch]$MeasureOwnedFamily,[switch]$VerifyShortcutEditor,[switch]$VerifyUnavailableUpdates,[switch]$VerifyUnicodeClipboard,[switch]$VerifyChatAttachments,[switch]$DiagnosticChatPaste,[switch]$ExpectLegacyWindowRefusal,[string]$ExpectedDesktopSha256,[string]$ExpectedServerSha256)
$ErrorActionPreference='Stop'
$familyProblem=$false
$shortcutProblem=$false
$exe=(Resolve-Path $Executable).Path
$server=if($ServerExecutable){(Resolve-Path $ServerExecutable).Path}else{$null}
if([bool]$ExpectedDesktopSha256 -ne [bool]$ExpectedServerSha256){throw 'Both exact PE digests are required together'}
function Confirm-HeldBytes {
  if(!$ExpectedDesktopSha256){return}
  if(!$server -or $ExpectedDesktopSha256 -cnotmatch '^[a-f0-9]{64}$' -or $ExpectedServerSha256 -cnotmatch '^[a-f0-9]{64}$' -or $ExpectedDesktopSha256 -ceq $ExpectedServerSha256){throw 'Refused invalid held pair'}
  if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant() -cne $ExpectedDesktopSha256 -or (Get-FileHash -LiteralPath $server -Algorithm SHA256).Hash.ToLowerInvariant() -cne $ExpectedServerSha256){throw 'Held GPUI application or server bytes changed'}
}
Confirm-HeldBytes
# Inspect the actual constructed app; don't execute a package to find its icon.
& python (Join-Path $PSScriptRoot 'verify_desktop_icon.py') $exe
if($LASTEXITCODE -ne 0){throw 'The built GPUI member EXE has no matching Windows icon'}
# The release GUI subsystem is asynchronous in a PowerShell native pipeline.
# Own the child and both redirected streams until its real exit; otherwise
# stdout can be closed while the Rust process is still printing (Win32 232).
$checkInfo=[Diagnostics.ProcessStartInfo]::new()
$checkInfo.FileName=$exe
$checkInfo.Arguments='--self-check'
$checkInfo.UseShellExecute=$false
$checkInfo.RedirectStandardOutput=$true
$checkInfo.RedirectStandardError=$true
$check=[Diagnostics.Process]::Start($checkInfo)
if(!$check){throw 'Exact GPUI binary self-check could not start'}
try {
  $checkOut=$check.StandardOutput.ReadToEndAsync()
  $checkErr=$check.StandardError.ReadToEndAsync()
  if(!$check.WaitForExit(30000)){throw 'Exact GPUI binary self-check timed out'}
  if(!$checkOut.Wait(5000) -or !$checkErr.Wait(5000)){throw 'Exact GPUI binary self-check streams did not finish'}
  if($check.ExitCode -ne 0 -or $checkErr.Result.Length -ne 0){throw ('Exact GPUI binary self-check failed exit='+$check.ExitCode)}
  $flavor=$checkOut.Result
  if([string]::IsNullOrWhiteSpace($flavor) -or $flavor.Length -gt 8192){throw 'Exact GPUI binary self-check report missing or oversized'}
} finally {
  if(!$check.HasExited){$check.Kill();$null=$check.WaitForExit(5000)}
  $check.Dispose()
}
Confirm-HeldBytes
if($flavor -notlike '*GPUI workbench compiled: true*' -or $flavor -notlike '*Windows GPUI D3D11 renderer selected: true*'){throw 'Wrong renderer'}
if($RequireVoice -and $flavor -notlike '*native voice compiled: true*'){throw 'Expected real native voice feature'}
if($RequireGain -and $flavor -notlike '*Subscriber-local voice/stream gain compiled: true*'){throw 'Expected actual reviewed local receiver gain'}
function Measure-OwnedFootprint([Diagnostics.Process]$process,[string]$phase) {
  $samples=@();$committed=@();$sw=[Diagnostics.Stopwatch]::StartNew();$process.Refresh()
  $start=$process.TotalProcessorTime.TotalSeconds
  for($i=0;$i -lt 8;$i++){
    Start-Sleep -Milliseconds 500;$process.Refresh()
    if($process.HasExited){throw 'Owned process exited during measurement'}
    $samples+=([long]$process.WorkingSet64);$committed+=([long]$process.PrivateMemorySize64)
  }
  $seconds=$sw.Elapsed.TotalSeconds
  if($seconds -lt 3.8){throw 'Invalid measurement duration'}
  $cpu=100.0*($process.TotalProcessorTime.TotalSeconds-$start)/$seconds
  $ws=($samples|Sort-Object)[7];$priv=($committed|Sort-Object)[7]
  $inv=[Globalization.CultureInfo]::InvariantCulture
  Write-Host ('WINDOWS_GPUI_DIAGNOSTIC phase='+$phase+' exe_bytes='+(Get-Item $exe).Length+' working_set_p95_bytes='+$ws+' private_committed_p95_bytes='+$priv+' cpu_percent_one_core='+$cpu.ToString('F2',$inv)+' elapsed_s='+$seconds.ToString('F2',$inv)+' samples=8 observed_process_only; private_commit_is_not_resident_RAM')
}
Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class RelayGpuiWindow {
  private delegate bool WindowVisitor(IntPtr h,IntPtr data);
  [DllImport("user32.dll")] private static extern bool EnumWindows(WindowVisitor run,IntPtr data);
  [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern int GetWindowText(IntPtr h,StringBuilder b,int n);
  [DllImport("user32.dll")] private static extern bool PostMessage(IntPtr h,uint m,IntPtr w,IntPtr l);
  private static bool Member(IntPtr h,int target){
    uint p; if(!IsWindowVisible(h)||GetWindowThreadProcessId(h,out p)==0||p!=(uint)target) return false;
    var b=new StringBuilder(160);GetWindowText(h,b,b.Capacity);return b.ToString()=="Relayhush";
  }
  // The target handle is declared by the synthetic fixture itself. Do not enumerate unrelated HWNDs.
  public static bool ExactFixture(IntPtr h,int target,string nonce){
    if(nonce==null || !System.Text.RegularExpressions.Regex.IsMatch(nonce,@"\A[0-9a-f]{32}\z"))return false;
    uint p; if(h==IntPtr.Zero || !IsWindowVisible(h) || GetWindowThreadProcessId(h,out p)==0 || p!=(uint)target)return false;
    var b=new StringBuilder(160); GetWindowText(h,b,b.Capacity);return b.ToString()=="Relayhush WGC fixture "+nonce;
  }
  public static bool CloseFixture(IntPtr h,int target,string nonce){return ExactFixture(h,target,nonce)&&PostMessage(h,0x10,IntPtr.Zero,IntPtr.Zero);}
  public static IntPtr Find(int target){
    IntPtr result=IntPtr.Zero; EnumWindows((h,d)=>{if(!Member(h,target))return true;result=h;return false;},IntPtr.Zero);return result;
  }
  [StructLayout(LayoutKind.Sequential)] struct Pos {public int x,y;}
  [DllImport("user32.dll")] private static extern IntPtr WindowFromPoint(Pos p);
  [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr h,uint flags);
  [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] private static extern bool OpenClipboard(IntPtr owner);
  [DllImport("user32.dll")] private static extern bool CloseClipboard();
  [DllImport("user32.dll")] private static extern bool IsClipboardFormatAvailable(uint format);
  // Fixed standard format flags only, no clipboard payload, arbitrary format names or sequence.
  public static string SyntheticBitmapFormats(IntPtr h,int target){
    if(!OwnedForeground(h,target))throw new InvalidOperationException("Synthetic clipboard scope unavailable");
    return "Bitmap="+IsClipboardFormatAvailable(2)+" DIB="+IsClipboardFormatAvailable(8)+" DIBV5="+IsClipboardFormatAvailable(17);
  }
  // This hosted fixture holds the clipboard without reading or changing it.
  public static bool HoldPrivateClipboard(IntPtr h,int target){return OwnedForeground(h,target) && OpenClipboard(IntPtr.Zero);}
  public static bool ReleasePrivateClipboard(){return CloseClipboard();}
  [DllImport("user32.dll")] private static extern bool SetCursorPos(int x,int y);
  [DllImport("user32.dll")] private static extern void mouse_event(uint flags,uint x,uint y,uint data,UIntPtr info);
  public static bool OwnedForeground(IntPtr h,int target){uint p;return Member(h,target)&&GetWindowThreadProcessId(GetForegroundWindow(),out p)!=0&&p==(uint)target;}
  public static bool Activate(IntPtr h,int target){return Member(h,target)&&(OwnedForeground(h,target)||SetForegroundWindow(h));}
  public static bool Click(IntPtr top,int target,int x,int y){
    if(!OwnedForeground(top,target))return false;
    var at=WindowFromPoint(new Pos{x=x,y=y});uint owner;
    if(at==IntPtr.Zero || GetWindowThreadProcessId(at,out owner)==0 || owner!=(uint)target||!SetCursorPos(x,y))return false;
    mouse_event(2,0,0,0,UIntPtr.Zero);mouse_event(4,0,0,0,UIntPtr.Zero);return true;
  }
  [DllImport("user32.dll")] private static extern IntPtr GetDC(IntPtr h);
  [DllImport("user32.dll")] private static extern int ReleaseDC(IntPtr h,IntPtr dc);
  [DllImport("gdi32.dll")] private static extern uint GetPixel(IntPtr dc,int x,int y);
  // Read only individual pixels when the foreground, top-level and window at
  // that precise point all belong to the explicitly tracked test app PID.
  public static int OwnedPixel(IntPtr top,int target,int x,int y) {
    if(!OwnedForeground(top,target))return -1;
    var at=WindowFromPoint(new Pos{x=x,y=y});uint owner;
    if(at==IntPtr.Zero || GetAncestor(at,2)!=top || GetWindowThreadProcessId(at,out owner)==0 || owner!=(uint)target)return -1;
    var dc=GetDC(IntPtr.Zero); if(dc==IntPtr.Zero)return -1;
    try{uint c=GetPixel(dc,x,y);return c==0xffffffff || !OwnedForeground(top,target) || WindowFromPoint(new Pos{x=x,y=y})!=at ? -1 : (int)c;}finally{ReleaseDC(IntPtr.Zero,dc);}
  }
  public static bool Close(IntPtr h,int target){return Member(h,target)&&PostMessage(h,0x10,IntPtr.Zero,IntPtr.Zero);}
}
'@
# Interaction below is confined to the ephemeral hosted runner, fresh loopback
# service, and PID-verified app. No screenshots, clipboard contents or binary uploads.
if($CheckOwnedWgc -and (!$RequireVoice -or !$ServerExecutable)){throw 'WGC fixture requires the authenticated real native client'}
$ownedPattern=$null
if($ServerExecutable -and $env:GITHUB_ACTIONS -ne 'true'){throw 'Interactive fixture is gated to an ephemeral Actions runner'}
if($VerifyChatAttachments){
  # WinForms Clipboard.SetImage requires STA. Never interact with an actual user's clipboard.
  # https://learn.microsoft.com/dotnet/api/system.windows.forms.clipboard.setimage
  if(!$ServerExecutable -or $env:GITHUB_ACTIONS -ne 'true'){throw 'Attachment fixture requires a disposable hosted loopback client and server'}
  if([Threading.Thread]::CurrentThread.GetApartmentState().ToString() -ne 'STA'){throw 'Attachment clipboard fixture requires an explicit STA PowerShell process'}
}
if($DiagnosticChatPaste){
  if(!$VerifyChatAttachments -or $env:GITHUB_REF -ne 'refs/heads/diagnostic/windows-chat-paste-20270102' -or $env:GITHUB_ACTIONS -ne 'true'){throw 'Clipboard diagnostics are confined to the named disposable hosted fixture branch'}
  $env:RELAYHUSH_SYNTHETIC_CLIPBOARD_DIAGNOSTICS='1'
}
$ctrl=$null; $fixture=$null
if($ServerExecutable){
  $fixture=Join-Path $env:RUNNER_TEMP ("relayhush-gpui-"+[guid]::NewGuid().ToString("N"))
  $null=New-Item $fixture -ItemType Directory
  $env:APPDATA=Join-Path $fixture 'roaming';$env:LOCALAPPDATA=Join-Path $fixture 'local'
  $null=New-Item $env:APPDATA,$env:LOCALAPPDATA -ItemType Directory
  $listener=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
  $listener.Start();try{$port=$listener.LocalEndpoint.Port}finally{$listener.Stop()}
  $env:RELAYHUSH_BIND="127.0.0.1:${port}";$addr="http://$env:RELAYHUSH_BIND";$env:RELAYHUSH_DB=Join-Path $fixture 'fixture.sqlite'
  $ctrl=Start-Process -FilePath $server -WorkingDirectory $fixture -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $fixture 'service.log') -RedirectStandardError (Join-Path $fixture 'service.err')
  $until=(Get-Date).AddSeconds(10);$ready=$false
  do{try{$ready=((Invoke-RestMethod "$addr/health" -NoProxy -TimeoutSec 2).status -eq 'ok')}catch{Start-Sleep -Milliseconds 100};if($ctrl.HasExited){throw 'Isolated control service exited'}}while(-not $ready -and (Get-Date) -lt $until)
  if(-not $ready){throw 'Isolated control service did not start'}
  $bound=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $port -State Listen -ErrorAction Stop)
  if($bound.Count -ne 1 -or $bound[0].OwningProcess -ne $ctrl.Id){throw 'Expected only the fresh isolated server to own its loopback endpoint'}
  function RequestFixture([string]$path,$token,$body){
    $opts=@{Uri=$addr+$path;NoProxy=$true;TimeoutSec=4}
    if($token){$opts.Headers=@{Authorization='Bearer '+$token}}
    if($null -ne $body){$opts.Method='Post';$opts.ContentType='application/json';$opts.Body=($body|ConvertTo-Json -Compress)}
    Invoke-RestMethod @opts
  }
  $owner=(RequestFixture '/api/register' $null @{name='Fixture host'}).token
  $room=(RequestFixture '/api/spaces' $owner @{name='Night shift'}).id;$path="/api/spaces/$room"
  $null=RequestFixture ($path+'/messages') $owner @{text='Ready when you are.'}
  $invite=$addr+'/invite#'+(RequestFixture ($path+'/invite') $owner @{}).code
}
# -NoNewWindow prevents a debugging console from being mistaken for the GUI.
$p=Start-Process -FilePath $exe -PassThru -NoNewWindow
try {
  function Get-OwnedRoot([Diagnostics.Process]$process) {
    $until=(Get-Date).AddSeconds(30); $hw=[IntPtr]::Zero
    do {Start-Sleep -Milliseconds 150;$process.Refresh();if($process.HasExited){throw "GPUI exited: $($process.ExitCode)"};$hw=[RelayGpuiWindow]::Find($process.Id)}
    while($hw -eq [IntPtr]::Zero -and (Get-Date) -lt $until)
    if($hw -eq [IntPtr]::Zero){throw 'Missing the native GPUI window owned by the exact process'}
    $el=[System.Windows.Automation.AutomationElement]::FromHandle($hw)
    if($el.Current.ProcessId -ne $process.Id -or $el.Current.Name -ne 'Relayhush'){throw 'UIA and HWND ownership disagree'}
    return @{hw=$hw;ui=$el}
  }
  Add-Type -AssemblyName UIAutomationClient
  $owned=Get-OwnedRoot $p;$h=$owned.hw;$element=$owned.ui
  Measure-OwnedFootprint $p 'fresh-window-idle'
  if($ServerExecutable){
    Add-Type -AssemblyName System.Windows.Forms,UIAutomationTypes
    if($VerifyChatAttachments){Add-Type -AssemblyName System.Drawing}
    function FindOwn([string]$label,[string]$controlType){
      $nameCondition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$label)
      $until=(Get-Date).AddSeconds(14)
      do{
        $matches=$element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$nameCondition)
        foreach($n in $matches){if($n.Current.ProcessId -eq $p.Id -and (!$controlType -or $n.Current.ControlType.ProgrammaticName -eq $controlType)){return $n}}
        Start-Sleep -Milliseconds 125
      }while((Get-Date) -lt $until -and -not $p.HasExited)
      throw ('Expected app-owned control did not appear: '+$label)
    }
    function ClickOwn([string]$label,[string]$kind){
      $n=FindOwn $label $kind; $b=$n.Current.BoundingRectangle
      if($b.IsEmpty -or $b.Width -lt 2 -or $b.Height -lt 2 -or $n.Current.IsOffscreen){throw ('No visible hit target: '+$label)}
      $null=[RelayGpuiWindow]::Activate($h,$p.Id);Start-Sleep -Milliseconds 100
      if(-not [RelayGpuiWindow]::Click($h,$p.Id,[int]($b.Left+$b.Width/2),[int]($b.Top+$b.Height/2))){throw 'Refused click outside the confirmed app'}
    }
    function KeysOwn([string]$keys){if(-not [RelayGpuiWindow]::OwnedForeground($h,$p.Id)){throw 'Refused keys outside the confirmed app'};[System.Windows.Forms.SendKeys]::SendWait($keys)}
    function Invoke-OwnedButton([string]$name) {
      $row=FindOwn $name 'ControlType.Button'
      $null=[RelayGpuiWindow]::Activate($h,$p.Id)
      if(![RelayGpuiWindow]::OwnedForeground($h,$p.Id) -or $row.Current.ProcessId -ne $p.Id){throw 'Refused foreign update control'}
      $action=$null
      if($row.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$action) -and $null -ne $action){$action.Invoke()}
      else{
        $row.SetFocus()
        $f=[System.Windows.Automation.AutomationElement]::FocusedElement
        if($null -eq $f -or $f.Current.ProcessId -ne $p.Id -or $f.Current.Name -cne $name){throw 'Refused unfocused update control'}
        KeysOwn ' '
      }
    }
    function Invoke-OwnedSoundSwitch([string]$before,[string]$after) {
      if(!(($before -ceq 'Call sounds: On' -and $after -ceq 'Call sounds: Off') -or ($before -ceq 'Call sounds: Off' -and $after -ceq 'Call sounds: On'))){throw 'Unexpected call sound choice'}
      $row=FindOwn $before 'ControlType.Button'
      $null=[RelayGpuiWindow]::Activate($h,$p.Id)
      if(![RelayGpuiWindow]::OwnedForeground($h,$p.Id) -or $row.Current.ProcessId -ne $p.Id){throw 'Refused foreign call sound preference'}
      $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$before)
      $same=@($element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)|Where-Object {$_.Current.ProcessId -eq $p.Id -and $_.Current.ControlType.ProgrammaticName -ceq 'ControlType.Button'})
      if($same.Count -ne 1){throw 'Call sound preference is not unique inside its real member window'}
      $action=$null
      if(!$row.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$action) -or $null -eq $action){throw 'Owned call sound preference has no native Invoke action'}
      $action.Invoke()
      $null=FindOwn $after 'ControlType.Button'
    }
    function Assert-NoStagedPublisherAction {
      # No helper or installer: inspect only this exact ordinary app's update panel.
      foreach($label in @('Verify this downloaded file','Проверить этот файл')){
        $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$label)
        foreach($n in $element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)){
          if($n.Current.ProcessId -eq $p.Id){throw 'Publisher action available without an owned staged receipt'}
        }
      }
    }
    function Test-OwnedHudChoices([bool]$restarted) {
      # Only use the matching hosted member window; there is no active call.
      Invoke-OwnedButton 'Voice and audio'
      $null=FindOwn 'System devices are used automatically. Join a call to choose a different microphone or output.' ''
      $null=FindOwn 'Hide overlay while sharing: On' 'ControlType.Button'
      if(!$restarted){
        ClickOwn 'In-game status overlay: Off' 'ControlType.Button'
        $null=FindOwn 'In-game status overlay: On' 'ControlType.Button'
        ClickOwn 'Hide overlay while sharing: On' 'ControlType.Button'
        $null=FindOwn 'Hide overlay while sharing: Off' 'ControlType.Button'
        $null=FindOwn 'In-game status overlay: On' 'ControlType.Button'
        ClickOwn 'Hide overlay while sharing: Off' 'ControlType.Button'
      }else{
        $null=FindOwn 'In-game status overlay: On' 'ControlType.Button'
        ClickOwn 'In-game status overlay: On' 'ControlType.Button'
        $null=FindOwn 'In-game status overlay: Off' 'ControlType.Button'
        Write-Host 'WINDOWS_GPUI_HUD_OPTIONS_INDEPENDENT_AND_PERSISTED no_call_no_game'
      }
      $null=FindOwn 'Hide overlay while sharing: On' 'ControlType.Button'
      if($restarted){KeysOwn '{ESC}'}else{ClickOwn 'Back' 'ControlType.Button'}
      $null=FindOwn 'Theme: Light' 'ControlType.Button'
    }
    function Test-UnavailableUpdates([string]$language){
      if(Test-Path -LiteralPath (Join-Path (Split-Path -Parent $exe) 'relayhush-installation.txt')){throw 'Markerless check requires a truly unmarked development build'}
      $ru=$language -ceq 'ru'
      $open=if($ru){'Обновления'}else{'Updates'}
      $status=if($ru){'Для этой сборки нет канала обновлений.'}else{'This build has no update channel.'}
      $back=if($ru){'Настройки'}else{'Settings'}
      # Settings can place this row below the visible scroll area. Invoke only this exact, owned native action.
      Invoke-OwnedButton $open
      $null=FindOwn $status ''
      Assert-NoStagedPublisherAction
      $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button)
      foreach($button in $element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)){
        if($button.Current.ProcessId -ne $p.Id){throw 'Unexpected cross-process update panel control'}
        if($button.Current.Name -match '^(Check for updates|Проверить обновления|Check on startup|Проверять при запуске|Скачать|Download|Загрузка|Загружено|Повторить|Обновление [0-9]|Update [0-9]|Retry update|Verify with the GitHub helper|Проверить с утилитой GitHub|Open download folder|Открыть папку загрузки)'){throw 'Unsupported member build offered an update operation'}
      }
      ClickOwn $back 'ControlType.Button'
    }
    . (Join-Path $PSScriptRoot 'windows_portable_terms_ui.ps1')
    function Test-OrdinaryUpdateFamilies {
      # Same exact prepared PE; neither test copy nor marker leaves this runner or enters packaging.
      # Only the test's own RON UI preference is seeded. Checking is off before process startup.
      if($env:GITHUB_ACTIONS -cne 'true' -or !$fixture -or !$ExpectedDesktopSha256){throw 'Isolated source and held app digest required'}
      $expectedTerms=Get-Content -LiteralPath (Join-Path $PSScriptRoot '../crates/desktop/src/windows_binary_terms.txt') -Raw
      $testRoot=Join-Path $fixture ('update-channels-'+[guid]::NewGuid().ToString('N'))
      $bin=Join-Path $testRoot 'app';$private=Join-Path $testRoot 'profile'
      $null=New-Item $bin,(Join-Path $private 'Relayhush') -ItemType Directory -Force
      $copy=Join-Path $bin 'relayhush-desktop.exe'
      Copy-Item -LiteralPath $exe -Destination $copy -ErrorAction Stop
      $file=Join-Path $private 'Relayhush/gpui-preferences-v1.json'
      $seed=@{'relayhush-preferences-v1'='(check_updates_on_startup:false)'}|ConvertTo-Json -Compress
      [IO.File]::WriteAllText($file,$seed,[Text.UTF8Encoding]::new($false))
      $before=$env:APPDATA;$beforeLocal=$env:LOCALAPPDATA
      try{
        $env:APPDATA=$private;$env:LOCALAPPDATA=Join-Path $testRoot 'local'
        $null=New-Item $env:LOCALAPPDATA -ItemType Directory
        foreach($family in @('portable','msi')){
          if((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash.ToLowerInvariant() -cne $ExpectedDesktopSha256){throw 'Update fixture app differs from original'}
          [IO.File]::WriteAllText((Join-Path $bin 'relayhush-installation.txt'),("relayhush-windows-x64-"+$family+"-v1`n"),[Text.Encoding]::ASCII)
          $receipt=Join-Path $private 'Relayhush/windows-binary-terms-2026-12-30-1.txt'
          if($family -ceq 'portable'){
            if(Test-Path -LiteralPath $receipt){throw 'Fresh portable fixture already assented'}
            $declined=Start-Process -FilePath $copy -WorkingDirectory $bin -PassThru
            try {
              Invoke-PortableTerms $declined 'No' $expectedTerms
              if(!$declined.WaitForExit(10000) -or $declined.ExitCode -ne 0 -or (Test-Path -LiteralPath $receipt)){throw 'Declining portable terms started or persisted acceptance'}
            }finally{if(!$declined.HasExited){$declined.Kill();$declined.WaitForExit()}}
          }
          $p=Start-Process -FilePath $copy -WorkingDirectory $bin -PassThru -NoNewWindow
          try{
            if($family -ceq 'portable'){
              Invoke-PortableTerms $p 'Yes' $expectedTerms
            }
            $owned=Get-OwnedRoot $p;$h=$owned.hw;$element=$owned.ui
            if($family -ceq 'portable' -and !(Test-Path -LiteralPath $receipt -PathType Leaf)){throw 'Missing affirmative local receipt'}
            $null=FindOwn 'Другие способы входа' 'ControlType.Button'
            ClickOwn 'Настройки' 'ControlType.Button';Invoke-OwnedButton 'Обновления'
            $null=FindOwn 'Можно проверить, вышла ли новая версия.' ''
            Assert-NoStagedPublisherAction
            $null=FindOwn 'Проверить обновления' 'ControlType.Button'
            $null=FindOwn 'Проверять при запуске: Выкл.' 'ControlType.Button'
            $expected=if($family -ceq 'portable'){'Переносной ZIP · стабильный канал'}else{'Установщик Windows · стабильный канал'}
            $named=@($element.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition) | Where-Object {$_.Current.ProcessId -eq $p.Id -and $_.Current.Name -cmatch ("^[0-9]+\.[0-9]+\.[0-9]+ · "+[regex]::Escape($expected)+"$")})
            if($named.Count -lt 1){throw 'Expected real version and corresponding stable channel'}
            # Change the ordinary settings control twice. Never press Check, never request a package or helper.
            Invoke-OwnedButton 'Проверять при запуске: Выкл.'
            $null=FindOwn 'Проверять при запуске: Вкл.' 'ControlType.Button'
            Invoke-OwnedButton 'Проверять при запуске: Вкл.'
            $null=FindOwn 'Проверять при запуске: Выкл.' 'ControlType.Button'
            $null=FindOwn 'Можно проверить, вышла ли новая версия.' ''
            if(![RelayGpuiWindow]::Close($h,$p.Id) -or !$p.WaitForExit(10000) -or $p.ExitCode -ne 0){throw 'Fixture member app did not close normally'}
          } finally {if(!$p.HasExited){$p.Kill();$p.WaitForExit()}}
          if($family -ceq 'portable'){
            $pin=(Get-FileHash -LiteralPath $receipt).Hash
            $p=Start-Process -FilePath $copy -WorkingDirectory $bin -PassThru
            try{
              $owned=Get-OwnedRoot $p;$h=$owned.hw;$element=$owned.ui
              $null=FindOwn 'Другие способы входа' 'ControlType.Button'
              if(![RelayGpuiWindow]::Close($h,$p.Id) -or !$p.WaitForExit(10000) -or $p.ExitCode -ne 0 -or (Get-FileHash -LiteralPath $receipt).Hash -cne $pin){throw 'Portable consent restart failed'}
            }finally{if(!$p.HasExited){$p.Kill();$p.WaitForExit()}}
          }
        }
        Write-Output 'WINDOWS_GPUI_REAL_PORTABLE_BOUND_TERMS_DECLINE_ACCEPT_RESTART no_network_or_real_user'
      } finally {$env:APPDATA=$before;$env:LOCALAPPDATA=$beforeLocal}
      'WINDOWS_GPUI_REAL_STABLE_PORTABLE_AND_MSI_CHANNELS explicit_check_not_pressed no_offer_download_or_install_test'
    }
    function Test-ShortcutEditor {
      # The ordinary preferences button may be below the scroll viewport. Invoke its
      # genuine UIA action; never send a fallback click to an unverified position.
      function BeginOwned([string]$action,[string]$caption){
        $n=FindOwn ($action+': '+$caption) 'ControlType.Button'
        $null=[RelayGpuiWindow]::Activate($h,$p.Id)
        if(-not [RelayGpuiWindow]::OwnedForeground($h,$p.Id) -or $n.Current.ProcessId -ne $p.Id){throw 'Refused foreign shortcut target'}
        $pattern=$null
        if($n.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern) -and $null -ne $pattern){
          $pattern.Invoke()
        }else{
          $n.SetFocus()
          $focused=[System.Windows.Automation.AutomationElement]::FocusedElement
          if($null -eq $focused -or $focused.Current.ProcessId -ne $p.Id -or $focused.Current.Name -cne ($action+': '+$caption)){throw 'Refused unfocused shortcut row'}
          KeysOwn ' '
        }
        $null=FindOwn 'Waiting for keys…' ''
      }
      function AssertShortcutEditorClosed {
        $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::AutomationIdProperty,'hotkey-pending-status')
        $until=(Get-Date).AddSeconds(6)
        do {
          $nodes=@($element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)|Where-Object {$_.Current.ProcessId -eq $p.Id})
          if($nodes.Count -eq 0){return}
          Start-Sleep -Milliseconds 100
        }while((Get-Date) -lt $until -and -not $p.HasExited)
        throw 'Owned pending shortcut editor did not close'
      }
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_ASSIGN_MIC'
      BeginOwned 'Mute toggle' 'F9';KeysOwn '^+m'
      $null=FindOwn 'Pending: Ctrl+Shift+M' ''
      $null=FindOwn 'Mute toggle: F9' 'ControlType.Button' # pending is not live
      Invoke-OwnedButton 'Apply';AssertShortcutEditorClosed
      $null=FindOwn 'Mute toggle: Ctrl+Shift+M' 'ControlType.Button'
      Invoke-OwnedButton 'Reset all shortcuts'
      $null=FindOwn 'Mute toggle: F9' 'ControlType.Button'
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      BeginOwned 'Mute toggle' 'F9';KeysOwn '^+m';Invoke-OwnedButton 'Apply'
      $null=FindOwn 'Mute toggle: Ctrl+Shift+M' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_REJECT_DUPLICATE'
      BeginOwned 'Deafen toggle' 'F10';KeysOwn '^m'
      $null=FindOwn 'Already assigned: Mute toggle' '' # primary-key conflict even with distinct modifiers
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_CANCEL_PRESERVES_BINDINGS'
      KeysOwn '{ESC}';AssertShortcutEditorClosed
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      $null=FindOwn 'Mute toggle: Ctrl+Shift+M' 'ControlType.Button'
      BeginOwned 'Deafen toggle' 'F10';KeysOwn '^w'
      $null=FindOwn 'Pending: Ctrl+W' ''
      KeysOwn '{ESC}';AssertShortcutEditorClosed
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_CLEAR_ONE_BINDING'
      BeginOwned 'Deafen toggle' 'F10';KeysOwn '{DELETE}'
      $null=FindOwn 'Pending: Not assigned' ''
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      KeysOwn '{ENTER}';AssertShortcutEditorClosed # explicit keyboard confirmation
      $null=FindOwn 'Deafen toggle: Not assigned' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_RECORD_APP_CLOSE_KEY_WITHOUT_CLOSING'
      BeginOwned 'Deafen toggle' 'Not assigned';KeysOwn '^w'
      $null=FindOwn 'Pending: Ctrl+W' ''
      Invoke-OwnedButton 'Apply';AssertShortcutEditorClosed
      $null=FindOwn 'Deafen toggle: Ctrl+W' 'ControlType.Button'
      BeginOwned 'Deafen toggle' 'Ctrl+W';Invoke-OwnedButton 'Default'
      $null=FindOwn 'Pending: F10' ''
      Invoke-OwnedButton 'Apply';AssertShortcutEditorClosed
      $null=FindOwn 'Deafen toggle: F10' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_SHORTCUT_STEP_ASSIGN_DEAFEN'
      BeginOwned 'Deafen toggle' 'F10';KeysOwn '^+d'
      $null=FindOwn 'Pending: Ctrl+Shift+D' ''
      Invoke-OwnedButton 'Apply';AssertShortcutEditorClosed
      $null=FindOwn 'Deafen toggle: Ctrl+Shift+D' 'ControlType.Button'
      Write-Host 'WINDOWS_GPUI_REAL_SHORTCUT_EDITOR_CHANGED_BOTH_CONFLICT_CANCEL_CLEAR_IN_OWNED_WINDOW'
    }
    function Test-OwnedPalette([string]$kind) {
      # 117 sparse, foreground/HWND/PID-checked samples. Never store a bitmap or inspect a non-app pixel.
      $palette=if($kind -ceq 'dark'){@(0x1d2021,0x242526,0x282828,0x32302f,0x3c3836)}else{@(0xe4d7ba,0xf0e3c6,0xf9eed6,0xfff6e1,0xe2d3b2)}
      # After a true restart the signed-out Settings pane has no wide navigation rail:
      # most of its body is intentionally a single canvas. Sample the horizontal
      # band of the real, accessible Settings button in addition to the body.
      $settingsName=if($kind -ceq 'dark'){'Настройки'}else{'Settings'}
      $navigation=FindOwn $settingsName 'ControlType.Button'
      $until=(Get-Date).AddSeconds(8)
      do {
        $null=[RelayGpuiWindow]::Activate($h,$p.Id);Start-Sleep -Milliseconds 120
        $bounds=$element.Current.BoundingRectangle
        if($element.Current.ProcessId -ne $p.Id -or $bounds.IsEmpty -or $bounds.Width -lt 400 -or $bounds.Height -lt 300){throw 'Missing actual owned GPUI paint area'}
        $navBounds=$navigation.Current.BoundingRectangle
        if($navigation.Current.ProcessId -ne $p.Id -or $navBounds.IsEmpty -or $navigation.Current.IsOffscreen){throw 'Missing the app-owned Settings paint anchor'}
        $bandY=[int]($navBounds.Top+$navBounds.Height/2)
        $count=0;$ownedSamples=0;$seen=[Collections.Generic.HashSet[int]]::new()
        for($iy=1;$iy -le 9;$iy++){for($ix=1;$ix -le 13;$ix++){
          $x=[int]($bounds.Left+$bounds.Width*$ix/14.0);$y=if($iy -eq 1){$bandY}else{[int]($bounds.Top+$bounds.Height*$iy/10.0)}
          $c=[RelayGpuiWindow]::OwnedPixel($h,$p.Id,$x,$y);if($c -lt 0){continue};$ownedSamples++
          $rgb=(($c -band 255) -shl 16) -bor ($c -band 65280) -bor (($c -shr 16) -band 255)
          foreach($tone in $palette){
            $dr=[math]::Abs((($rgb -shr 16) -band 255)-(($tone -shr 16) -band 255))
            $dg=[math]::Abs((($rgb -shr 8) -band 255)-(($tone -shr 8) -band 255))
            $db=[math]::Abs(($rgb -band 255)-($tone -band 255))
            if($dr -le 3 -and $dg -le 3 -and $db -le 3){$count++;$null=$seen.Add($tone);break}
          }
        }}
        if($count -ge 18 -and $seen.Count -ge 2){return $count}
      }while((Get-Date) -lt $until)
      throw ('Expected two actually painted owned Gruvbox surfaces: '+$kind+'; owned_samples='+$ownedSamples+' matching_pixels='+$count+' matching_surfaces='+$seen.Count)
    }
    function PasteOwn([string]$name,[string]$value){
      ClickOwn $name 'ControlType.Edit'
      Set-Clipboard -Value $value
      KeysOwn '^a';KeysOwn '^v'
      Set-Clipboard -Value 'relayhush-independent-copy-check'
      KeysOwn '^a';KeysOwn '^c'
      $until=(Get-Date).AddSeconds(5);$matches=$false
      do {$matches=(Get-Clipboard -Raw) -ceq $value
        if(!$matches){Start-Sleep -Milliseconds 100}
      }while(!$matches -and (Get-Date) -lt $until)
      if(!$matches){throw ('Fixture could not copy the actual named field: '+$name)}
      KeysOwn '{END}'
      Write-Host ('WINDOWS_GPUI_FIELD_CONFIRMED '+$name)
    }
    function Get-OwnedExactControls([string]$name,[string]$kind){
      if($p.HasExited){throw 'Owned client exited during attachment verification'}
      $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$name)
      foreach($n in $element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$condition)){
        try{if($n.Current.ProcessId -eq $p.Id -and (!$kind -or $n.Current.ControlType.ProgrammaticName -eq $kind)){$n}}
        catch [System.Windows.Automation.ElementNotAvailableException]{}
      }
    }
    function Confirm-ComposerFocused {
      $until=(Get-Date).AddSeconds(5);$ok=$false
      do{
        if($p.HasExited -or ![RelayGpuiWindow]::OwnedForeground($h,$p.Id)){throw 'Refused clipboard or keys outside the owned chat window'}
        try{
          $focused=[System.Windows.Automation.AutomationElement]::FocusedElement
          $edits=@(Get-OwnedExactControls 'Написать сообщение' 'ControlType.Edit')
          $ok=$edits.Count -eq 1 -and $null -ne $focused -and $focused.Current.ProcessId -eq $p.Id -and $focused.Current.Name -ceq 'Написать сообщение' -and $focused.Current.ControlType.ProgrammaticName -eq 'ControlType.Edit' -and $focused.Current.HasKeyboardFocus
        }catch [System.Windows.Automation.ElementNotAvailableException]{$ok=$false}
        if(!$ok){Start-Sleep -Milliseconds 100}
      }while(!$ok -and (Get-Date) -lt $until)
      if(!$ok){throw 'The actual owned composer was not keyboard-focused'}
    }
    function Get-PrivateAttachmentRows {
      if($ctrl.HasExited -or $p.HasExited){throw 'Private attachment fixture process exited'}
      try{
        # Invoke-RestMethod emits a top-level JSON array as one pipeline object.
        # Assign it first and enumerate the array explicitly, never project .id
        # over a nested array (PowerShell would return System.Object[]).
        $rows=RequestFixture ($path+'/messages') $owner $null
        if($rows -isnot [array]){throw 'Expected the private room message array'}
        $seen=[System.Collections.Generic.HashSet[long]]::new()
        foreach($row in $rows){
          if($row -isnot [pscustomobject] -or $null -eq $row.PSObject.Properties['id'] -or ($row.id -isnot [int] -and $row.id -isnot [long]) -or [long]$row.id -le 0 -or !$seen.Add([long]$row.id)){throw 'Invalid or duplicate private message identity'}
          $row
        }
      }catch{throw 'The independently authorized private chat observation failed'}
    }
    function Get-RoomSnapshot {
      # Both clients are synthetic accounts in this independently owned loopback room.
      # Only returned numeric message identities and count are retained for negative checks.
      @(Get-PrivateAttachmentRows)|ForEach-Object {[long]$_.id}|Sort-Object
    }
    function Assert-RoomUnchanged([long[]]$baseline){
      $until=(Get-Date).AddMilliseconds(2600)
      do{
        if($p.HasExited -or $ctrl.HasExited){throw 'Private attachment fixture process exited'}
        $now=@(Get-RoomSnapshot)
        if($now.Count -ne $baseline.Count -or (($now -join ',') -cne ($baseline -join ','))){throw 'Private server changed chat before explicit send or after cancel'}
        Start-Sleep -Milliseconds 150
      }while((Get-Date) -lt $until)
    }
    function Assert-ExactlyOneNewMessage([long[]]$baseline,[string]$kind,[string]$plain=''){
      $until=(Get-Date).AddSeconds(12);$verified=$false
      do{
        $rows=@(Get-PrivateAttachmentRows)
        $new=@($rows|Where-Object {$_.id -notin $baseline})
        if($rows.Count -gt $baseline.Count+1 -or $new.Count -gt 1){throw 'More than one private message followed a single explicit send'}
        if(@($rows|Where-Object {$_.id -in $baseline}).Count -ne $baseline.Count){throw 'Existing synthetic room messages changed'}
        if($rows.Count -eq $baseline.Count+1 -and $new.Count -eq 1){
          $m=$new[0]
          if($m.name -cne 'Rook'){throw 'Unexpected synthetic sender'}
          if($kind -ceq 'text'){
            if($m.text -cne $plain -or $null -ne $m.image){throw 'The real client did not send exactly the single plain pasted text'}
          }elseif($kind -ceq 'image'){
            # The server creates this metadata atomically with the authorized PNG row.
            if($m.text -cne '' -or $null -eq $m.image -or $m.image.width -ne 16 -or $m.image.height -ne 12 -or $m.image.bytes -le 0 -or $m.image.bytes -gt 8388608){throw 'The private server did not store the expected synthetic bitmap attachment'}
          }else{throw 'Unknown attachment fixture result kind'}
          $verified=$true
        }
        if(!$verified){Start-Sleep -Milliseconds 150}
      }while(!$verified -and (Get-Date) -lt $until)
      if(!$verified){throw 'The explicit owned chat send was not independently confirmed at the private server'}
      $after=@($rows|ForEach-Object {[long]$_.id}|Sort-Object)
      Assert-RoomUnchanged $after
    }
    function Assert-NoLegacyChatActions {
      $clip=FindOwn 'Прикрепить изображение' 'ControlType.Button'
      $composer=FindOwn 'Написать сообщение' 'ControlType.Edit'
      $cb=$clip.Current.BoundingRectangle;$eb=$composer.Current.BoundingRectangle
      if($clip.Current.IsOffscreen -or !$clip.Current.IsEnabled -or !$clip.Current.IsKeyboardFocusable -or $cb.IsEmpty -or $cb.Width -lt 2 -or $cb.Height -lt 2 -or $composer.Current.IsOffscreen -or $eb.IsEmpty){throw 'Expected visible active attachment control in the actual composer'}
      if([Math]::Abs(($cb.Top+$cb.Height/2)-($eb.Top+$eb.Height/2)) -gt [Math]::Max($cb.Height,$eb.Height)){throw 'Attachment control is not scoped to the composer row'}
      $null=FindOwn 'Действия сообщения · Fixture host' 'ControlType.Button'
      $buttons=$element.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button))
      foreach($button in $buttons){
        if($button.Current.ProcessId -ne $p.Id){continue}
        $label=$button.Current.Name
        if($label -cin @('Выбрать PNG','Вставить изображение','Копировать текст','Choose PNG','Paste image','Copy text')){throw 'Retired chat action remains exposed before the compact message menu is opened'}
        foreach($emoji in @('👍','❤️','😂','🎉','😮')){
          if($label -cmatch ('\A'+[regex]::Escape($emoji)+'(?: [0-9]+)?\z')){throw 'Retired reaction control remains on the actual chat surface'}
        }
      }
    }
    function Set-OwnedFixtureImage([System.Drawing.Bitmap]$bitmap){
      Confirm-ComposerFocused
      # Do not read or restore clipboard contents. This disposable hosted session owns
      # the generated bitmap exclusively. The standard WinForms Bitmap format is used.
      [System.Windows.Forms.Clipboard]::SetImage($bitmap)
      if(![System.Windows.Forms.Clipboard]::ContainsImage()){throw 'Synthetic clipboard image format was not installed'}
      # Fixed platform enum availability and source bitmap bpp only; do not
      # materialize the DIB here (it can change delayed-rendering behaviour).
      Write-Host ('WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_FORMATS '+[RelayGpuiWindow]::SyntheticBitmapFormats($h,$p.Id)+' source_bpp='+[System.Drawing.Image]::GetPixelFormatSize($bitmap.PixelFormat))
      Confirm-ComposerFocused
      if($DiagnosticChatPaste){Write-Host 'WINDOWS_GPUI_SYNTHETIC_BITMAP_FOCUS_CONFIRMED_AFTER_SETIMAGE'}
      KeysOwn '^v'
    }
    function Confirm-SyntheticImagePreview {
      # Stable native image role (English counterpart: Attachment image preview).
      $null=FindOwn 'Предпросмотр изображения' 'ControlType.Image'
      Write-Host 'WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_IMAGE_ROLE'
      $null=FindOwn 'Предпросмотр PNG-вложения · 0.0 MB' ''
      $null=FindOwn 'Отправить изображение' 'ControlType.Button'
      $null=FindOwn 'Отмена' 'ControlType.Button'
      $until=(Get-Date).AddSeconds(10);$confirmed=$false
      do{
        $n=FindOwn 'Предпросмотр изображения' 'ControlType.Image';$b=$n.Current.BoundingRectangle
        if($n.Current.IsOffscreen -or $b.IsEmpty -or $b.Width -lt 32 -or $b.Height -lt 24 -or ![RelayGpuiWindow]::OwnedForeground($h,$p.Id)){throw 'No visible owned draft image preview'}
        # Sample only this owned 16x12 synthetic image's scaled native image node.
        # Do not save an image, report pixel values, or read any foreign window.
        $left=0;$right=0
        foreach($fy in @(0.40,0.50,0.60)){foreach($fx in @(0.20,0.30,0.70,0.80)){
          $value=[RelayGpuiWindow]::OwnedPixel($h,$p.Id,[int]($b.Left+$fx*$b.Width),[int]($b.Top+$fy*$b.Height))
          if($value -lt 0){continue}
          $r=$value -band 255;$g=($value -shr 8) -band 255;$blue=($value -shr 16) -band 255
          if([math]::Abs($r-216) -le 25 -and [math]::Abs($g-49) -le 25 -and [math]::Abs($blue-157) -le 25){$left++}
          if([math]::Abs($r-43) -le 25 -and [math]::Abs($g-167) -le 25 -and [math]::Abs($blue-90) -le 25){$right++}
        }}
        $confirmed=$left -ge 2 -and $right -ge 2
        if(!$confirmed){Start-Sleep -Milliseconds 150}
      }while(!$confirmed -and (Get-Date) -lt $until)
      if(!$confirmed){throw 'Native PNG draft image did not paint both own synthetic colors'}
    }
    function Wait-NoAttachmentPreview {
      $until=(Get-Date).AddSeconds(10);$gone=$false
      do{
        $gone=@(Get-OwnedExactControls 'Предпросмотр изображения' 'ControlType.Image').Count -eq 0 -and @(Get-OwnedExactControls 'Отправить изображение' 'ControlType.Button').Count -eq 0
        if(!$gone){Start-Sleep -Milliseconds 100}
      }while(!$gone -and (Get-Date) -lt $until)
      if(!$gone){throw 'Canceled or sent attachment preview did not disappear'}
    }
    function Confirm-SyntheticComposerValue([string]$expected){
      $until=(Get-Date).AddSeconds(6);$supported=$false;$match=$false
      do{
        Confirm-ComposerFocused
        $n=FindOwn 'Написать сообщение' 'ControlType.Edit';$pattern=$null
        try{
          if($n.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$pattern) -and $null -ne $pattern){
            $supported=$true;$match=([string]$pattern.Current.Value -ceq $expected)
          }else{
            $pattern=$null
            if($n.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$pattern) -and $null -ne $pattern){
              $supported=$true;$match=($pattern.DocumentRange.GetText(256) -ceq $expected)
            }
          }
        }catch [System.Windows.Automation.ElementNotAvailableException]{}
        if(!$match){Start-Sleep -Milliseconds 100}
      }while(!$match -and (Get-Date) -lt $until)
      if(!$supported){throw 'Diagnostic owned composer exposes neither ValuePattern nor TextPattern'}
      if(!$match){throw 'Diagnostic owned composer value did not match the expected synthetic value'}
    }
    function Test-FocusedPlainPasteBeforeBitmap {
      $baseline=@(Get-RoomSnapshot)
      ClickOwn 'Написать сообщение' 'ControlType.Edit';Confirm-ComposerFocused
      KeysOwn '^a';KeysOwn '{BACKSPACE}';Confirm-SyntheticComposerValue ''
      [System.Windows.Forms.Clipboard]::SetText('Relayhush diagnostic synthetic plain 613')
      Confirm-ComposerFocused;KeysOwn '^v'
      Confirm-SyntheticComposerValue 'Relayhush diagnostic synthetic plain 613'
      Assert-RoomUnchanged $baseline;Wait-NoAttachmentPreview
      KeysOwn '^a';KeysOwn '{BACKSPACE}';Confirm-SyntheticComposerValue ''
      Assert-RoomUnchanged $baseline
      Write-Host 'WINDOWS_GPUI_DIAGNOSTIC_PLAIN_PASTE_UIA_ONCE_CLEARED_WITHOUT_SEND'
    }
    function Write-SyntheticClipboardDiagnosticStages {
      if(!$DiagnosticChatPaste){return}
      $log=Join-Path $env:LOCALAPPDATA 'Relayhush/diagnostics.log'
      $allowed='\A[0-9]{1,20} [0-9.]+ ChatClipboard (PasteFocusedScoped|PasteFocusedUnscoped|PasteUnfocused|Text|OwnedPng|OwnedBmp|NativeFallback|Empty|SnapshotRejected|ScopeAccepted|ScopeRejected|PrepareStarted|BeginRejected|BmpRgb|BmpBitfields|BmpOtherCompression|BmpUnreadableHeader|Prepared|Invalid|TooLarge|ReadFailed|Applied|Dropped|Notice)\z'
      if(Test-Path -LiteralPath $log){
        # Never output the log or its arbitrary strings; print only allowlisted enum matches.
        Get-Content -LiteralPath $log -Tail 128 | ForEach-Object {
          if($_ -cmatch $allowed){Write-Host ('WINDOWS_GPUI_DIAGNOSTIC_STAGE '+$Matches[1])}
        }
      }else{Write-Host 'WINDOWS_GPUI_DIAGNOSTIC_STAGE_LOG_ABSENT'}
      try{
        foreach($notice in @(@('Invalid','Выберите корректное статическое PNG-изображение'),@('TooLarge','PNG слишком большой (8 МБ, до 4096 px и 12 Мп)'),@('ReadFailed','Не удалось прочитать PNG или буфер обмена'),@('Preparing','Готовим предпросмотр…'))){
          if(@(Get-OwnedExactControls $notice[1] '').Count -gt 0){Write-Host ('WINDOWS_GPUI_DIAGNOSTIC_UI_NOTICE '+$notice[0])}
        }
        if(@(Get-OwnedExactControls 'Предпросмотр изображения' 'ControlType.Image').Count -gt 0){Write-Host 'WINDOWS_GPUI_DIAGNOSTIC_UI_PREVIEW_PRESENT'}
        else{Write-Host 'WINDOWS_GPUI_DIAGNOSTIC_UI_PREVIEW_ABSENT'}
      }catch{Write-Host 'WINDOWS_GPUI_DIAGNOSTIC_UI_STATE_UNAVAILABLE'}
    }
    function Test-OwnedAttachmentClipboard {
      Assert-NoLegacyChatActions
      Write-Host 'WINDOWS_GPUI_ATTACHMENT_SCOPED_CONTROL_NO_LEGACY_REACTIONS'
      if($DiagnosticChatPaste){Test-FocusedPlainPasteBeforeBitmap}
      $bitmap=[System.Drawing.Bitmap]::new(16,12,[System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
      try{
        for($y=0;$y -lt 12;$y++){for($x=0;$x -lt 16;$x++){
          $color=if($x -lt 8){[System.Drawing.Color]::FromArgb(216,49,157)}else{[System.Drawing.Color]::FromArgb(43,167,90)}
          $bitmap.SetPixel($x,$y,$color)
        }}
        $imageBaseline=@(Get-RoomSnapshot)
        ClickOwn 'Написать сообщение' 'ControlType.Edit';Set-OwnedFixtureImage $bitmap
        Confirm-SyntheticImagePreview;Assert-RoomUnchanged $imageBaseline
        ClickOwn 'Отмена' 'ControlType.Button';Wait-NoAttachmentPreview;Assert-RoomUnchanged $imageBaseline
        Write-Host 'WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_ATTACHMENT_PREVIEW_CANCEL_NO_SEND'

        $plainBaseline=@(Get-RoomSnapshot);$plain='Rook plain Ctrl+V fixture 714'
        ClickOwn 'Написать сообщение' 'ControlType.Edit';Confirm-ComposerFocused
        [System.Windows.Forms.Clipboard]::SetText($plain)
        Confirm-ComposerFocused;KeysOwn '^a';KeysOwn '^v' # exactly one actual paste
        # Keep the text owner while observing the independent server; do not overwrite
        # the clipboard until the app has had time to consume its one paste event.
        Assert-RoomUnchanged $plainBaseline;Wait-NoAttachmentPreview
        Confirm-ComposerFocused;Set-Clipboard -Value 'relayhush-attachment-plain-copy-sentinel'
        KeysOwn '^a';KeysOwn '^c'
        $until=(Get-Date).AddSeconds(5);$matches=$false
        do{
          Confirm-ComposerFocused
          $matches=(Get-Clipboard -Raw) -ceq $plain
          if(!$matches){Start-Sleep -Milliseconds 100}
        }while(!$matches -and (Get-Date) -lt $until)
        if(!$matches){throw 'The actual composer did not contain exactly the one synthetic plain text paste'}
        KeysOwn '{END}';Confirm-ComposerFocused
        Assert-RoomUnchanged $plainBaseline;Confirm-ComposerFocused;KeysOwn '{ENTER}'
        Assert-ExactlyOneNewMessage $plainBaseline 'text' $plain
        Write-Host 'WINDOWS_GPUI_PLAIN_CTRL_V_ONCE_EXPLICIT_ENTER'

        $sendBaseline=@(Get-RoomSnapshot)
        ClickOwn 'Написать сообщение' 'ControlType.Edit';Set-OwnedFixtureImage $bitmap
        Confirm-SyntheticImagePreview;Assert-RoomUnchanged $sendBaseline
        ClickOwn 'Отправить изображение' 'ControlType.Button'
        Assert-ExactlyOneNewMessage $sendBaseline 'image';Wait-NoAttachmentPreview
        Assert-NoLegacyChatActions
        Write-Host 'WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_IMAGE_EXPLICIT_SEND_ONE_ROW'
      }finally{
        try{[System.Windows.Forms.Clipboard]::Clear()}finally{$bitmap.Dispose()}
      }
    }
    function Test-TwoOwnedInvitations {
      # Only the PID-verified synthetic UI and its independently verified loopback server;
      # no guest bearer, invitation, clipboard text, or URL is emitted or followed.
      $codes=[System.Collections.Generic.List[string]]::new()
      $pattern='\A'+[regex]::Escape($addr)+'/invite#([A-Za-z0-9_-]{43})\z'
      ClickOwn 'Создать группу' 'ControlType.Button';PasteOwn 'Название группы' 'Rook team';ClickOwn 'Создать' 'ControlType.Button'
      foreach($number in 1,2){
        ClickOwn 'Пригласить' 'ControlType.Button';$null=FindOwn 'Скопировать ссылку' 'ControlType.Button'
        if(-not [RelayGpuiWindow]::OwnedForeground($h,$p.Id)){throw 'Refused clipboard access outside the owned invite window'}
        Set-Clipboard -Value ('relayhush-distinct-invite-'+$number)
        if($number -eq 1 -and $VerifyUnicodeClipboard){
          if(![RelayGpuiWindow]::HoldPrivateClipboard($h,$p.Id)){throw 'Could not hold fixture clipboard'}
          try{
            ClickOwn 'Скопировать ссылку' 'ControlType.Button'
            $null=FindOwn 'Не удалось скопировать приглашение. Нажмите «Скопировать ссылку» ещё раз.' ''
            $null=FindOwn 'Скопировать ссылку' 'ControlType.Button'
          }finally{if(![RelayGpuiWindow]::ReleasePrivateClipboard()){throw 'Could not release fixture clipboard'}}
          if((Get-Clipboard -Raw) -cne ('relayhush-distinct-invite-'+$number)){throw 'Rejected copy changed private clipboard'}
        }
        ClickOwn 'Скопировать ссылку' 'ControlType.Button'
        # Wait on the app's *OS-accepted* disposition before our independent clipboard reader opens it.
        $null=FindOwn 'Пригласить' 'ControlType.Button'
        $until=(Get-Date).AddSeconds(5);$code=$null
        do {
          if(-not [RelayGpuiWindow]::OwnedForeground($h,$p.Id)){throw 'Lost ownership of the invitation window'}
          $text=Get-Clipboard -Raw
          if($text -is [string] -and $text.Length -le 180){
            $match=[regex]::Match($text,$pattern)
            if($match.Success){$code=$match.Groups[1].Value}
          }
          if(!$code){Start-Sleep -Milliseconds 100}
        }while(!$code -and (Get-Date) -lt $until)
        if(!$code){throw 'The expected fixed-origin invitation did not reach the private clipboard'}
        $codes.Add($code)
      }
      if($codes[0] -ceq $codes[1]){throw 'The second friend received the same one-use invitation'}
      $groupIds=@()
      foreach($n in 0,1){
        $guest=(RequestFixture '/api/register' $null @{name=('Invite Guest '+($n+1))}).token
        $joined=RequestFixture '/api/join' $guest @{code=$codes[$n]}
        if($joined.name -cne 'Rook team' -or $joined.id -le 0){throw 'Invitation reached a different owner group'}
        $groupIds+=$joined.id
        $replay=$null
        try{$null=RequestFixture '/api/join' $guest @{code=$codes[$n]}}
        catch {if($null -ne $_.Exception.Response){$replay=[int]$_.Exception.Response.StatusCode}}
        if($replay -ne 409){throw 'Expected the server to reject this used invitation'}
      }
      if($groupIds[0] -ne $groupIds[1] -or $groupIds[0] -eq $room){throw 'Recipients were not admitted to the same new group'}
      Set-Clipboard -Value ''
      ClickOwn 'Night shift' 'ControlType.Button'
      if($VerifyUnicodeClipboard){Write-Host 'WINDOWS_GPUI_BUSY_CLIPBOARD_KEPT_INVITE_EXPLICIT_RETRY_ACCEPTED'}
      Write-Host 'WINDOWS_GPUI_TWO_DISTINCT_FRIEND_INVITATIONS_SAME_GROUP_REPLAY_REFUSED'
    }
    $null=FindOwn 'Другие способы входа' 'ControlType.Button'
    PasteOwn 'Ссылка-приглашение' $invite;PasteOwn 'Ваше имя' 'Rook'
    # Enabled variant is keyboard-focusable; .NET Framework automation clients
    # do not register the newer FullDescriptionProperty even on a modern OS.
    $until=(Get-Date).AddSeconds(6)
    do {$ready=(FindOwn 'Войти в группу' 'ControlType.Button').Current.IsKeyboardFocusable
        if(!$ready){Start-Sleep -Milliseconds 100}
    }while(!$ready -and (Get-Date) -lt $until)
    if(!$ready){throw 'Join control did not validate the invitation and name'}
    ClickOwn 'Войти в группу' 'ControlType.Button';ClickOwn 'Night shift' 'ControlType.Button'
    PasteOwn 'Написать сообщение' 'On my way.';KeysOwn '{ENTER}'
    $sent=$false;$until=(Get-Date).AddSeconds(12)
    do {$list=RequestFixture ($path+'/messages') $owner $null; $sent=@($list|Where-Object {$_.name -eq 'Rook' -and $_.text -eq 'On my way.'}).Count -eq 1;if(!$sent){Start-Sleep -Milliseconds 150}}while(!$sent -and (Get-Date) -lt $until)
    if(!$sent){throw 'Authenticated message from the real GPUI client did not reach the private server'}
    if($VerifyUnicodeClipboard){
      # Entirely invented test value on this disposable hosted Windows profile. The member app
      # must paste, select and copy using its actual field; the private server is independent.
      $plain='Рысь • café 🎧'
      PasteOwn 'Написать сообщение' $plain;KeysOwn '{ENTER}'
      $received=$false;$until=(Get-Date).AddSeconds(12)
      do {$rows=RequestFixture ($path+'/messages') $owner $null
          $received=@($rows|Where-Object {$_.name -ceq 'Rook' -and $_.text -ceq $plain}).Count -eq 1
          if(!$received){Start-Sleep -Milliseconds 150}
      }while(!$received -and (Get-Date) -lt $until)
      if(!$received){throw 'Private server did not receive the exact Unicode clipboard text from the verified member'}
      'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT'
    }
    Test-TwoOwnedInvitations
    if($VerifyChatAttachments){
      try{Test-OwnedAttachmentClipboard}finally{Write-SyntheticClipboardDiagnosticStages}
    }
    ClickOwn 'Настройки' 'ControlType.Button'
    $null=FindOwn 'Тема: Тёмная' 'ControlType.Button';$darkHits=Test-OwnedPalette 'dark'
    if($VerifyUnavailableUpdates){Test-UnavailableUpdates 'ru'}
    ClickOwn 'Тема: Тёмная' 'ControlType.Button';ClickOwn 'Язык: Русский' 'ControlType.Button'
    $null=FindOwn 'Theme: Light' 'ControlType.Button';$lightHits=Test-OwnedPalette 'light'
    if($VerifyUnavailableUpdates){Test-UnavailableUpdates 'en';'WINDOWS_GPUI_MARKERLESS_UPDATE_NO_OFFER_OR_HELPER_RU_EN'}
    'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS'
    Measure-OwnedFootprint $p 'signed-in-settings-idle'
    if($MeasureOwnedFamily){
      try{
        $report=(& (Join-Path $PSScriptRoot 'measure_windows_member.ps1') -App Relayhush -Scenario Idle -Seconds 30 -RootProcessId $p.Id) | ConvertFrom-Json
        if($report.schema -ne 1 -or $report.app -cne 'Relayhush' -or $report.scenario -cne 'Idle' -or $report.sample_count -ne 31 -or $report.members -lt 1 -or $report.private_resident_p95_bytes -le 0 -or $report.private_resident_p95_bytes -gt $report.summed_working_set_p95_bytes){throw 'Incomplete aggregate'}
        Write-Host ('WINDOWS_GPUI_OWNED_FAMILY phase=settings-idle members='+$report.members+' private_resident_p95_bytes='+$report.private_resident_p95_bytes+' summed_working_set_p95_bytes='+$report.summed_working_set_p95_bytes+' private_committed_p95_bytes='+$report.private_committed_p95_bytes+' cpu_one_core_mean_pct='+$report.cpu_one_core_mean_pct+' cpu_machine_mean_pct='+$report.cpu_machine_mean_pct+' logical_processors='+$report.logical_processors+' window_seconds='+$report.window_seconds+' samples='+$report.sample_count+'; hosted_not_physical_no_Discord')
      }catch{
        $familyProblem=$true
        Write-Host 'WINDOWS_GPUI_OWNED_FAMILY_REFUSED (continue independent GUI checks)'
      }
    }
    if($VerifyShortcutEditor){
      if($RequireVoice){Test-OwnedHudChoices $false;Invoke-OwnedSoundSwitch 'Call sounds: On' 'Call sounds: Off'}
      try{Test-ShortcutEditor}catch{
        $shortcutProblem=$true;Write-Host 'WINDOWS_GPUI_SHORTCUT_EDITOR_REFUSED (continue independent GUI checks)'
        # Esc previously left Settings unexpectedly. Return to this owned surface
        # only for unrelated hardware/UI checks; the shortcut failure remains failed.
        ClickOwn 'Settings' 'ControlType.Button';$null=FindOwn 'Theme: Light' 'ControlType.Button'
      }
    }
    if($CheckOwnedWgc){
      $nonce=[guid]::NewGuid().ToString('N'); $caption="Relayhush WGC fixture $nonce"
      $patternSource=(Resolve-Path (Join-Path $PSScriptRoot 'windows_gpui_owned_pattern.cs')).Path
      $fixtureExe=Join-Path $fixture 'synthetic-owned-window.exe'
      & "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /r:System.Windows.Forms.dll /r:System.Drawing.dll "/out:$fixtureExe" $patternSource
      if($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $fixtureExe -PathType Leaf)){throw 'Private synthetic Windows GUI fixture compilation failed'}
      $ownedPattern=Start-Process -FilePath $fixtureExe -WorkingDirectory $fixture -PassThru -ArgumentList $nonce
      $marker=Join-Path $fixture ($nonce+'.hwnd');$sourceHandle=[IntPtr]::Zero;$sourceReady=$false
      $until=(Get-Date).AddSeconds(12)
      do {
        $ownedPattern.Refresh();if($ownedPattern.HasExited){throw "Private WinForms fixture exited before showing: $($ownedPattern.ExitCode)"}
        if(Test-Path -LiteralPath $marker -PathType Leaf){
          try{$declared=(Get-Content -LiteralPath $marker -Raw -ErrorAction Stop).Trim();if($declared -match '^[1-9][0-9]{0,18}$'){$sourceHandle=[IntPtr]::new([int64]$declared)}}catch [System.IO.IOException]{}
          $sourceReady=[RelayGpuiWindow]::ExactFixture($sourceHandle,$ownedPattern.Id,$nonce)
        }
        if(!$sourceReady){Start-Sleep -Milliseconds 125}
      }while(!$sourceReady -and (Get-Date) -lt $until)
      if(!$sourceReady){throw 'Private synthetic capture window failed exact declared HWND/PID/nonce-title verification'}
      ClickOwn 'Preview a window locally' 'ControlType.Button'
      ClickOwn 'Choose a window or monitor' 'ControlType.Button'
      # No monitor, arbitrary screen, existing app, title substring or fallback target.
      $ownedPattern.Refresh();if($ownedPattern.HasExited -or ![RelayGpuiWindow]::ExactFixture($sourceHandle,$ownedPattern.Id,$nonce)){throw 'Owned source changed before explicit capture'}
      ClickOwn $caption 'ControlType.Button'
      $hostBuild=[Environment]::OSVersion.Version.Build
      if($ExpectLegacyWindowRefusal){
        if($hostBuild -ge 26100){throw 'Legacy refusal lab requires an actual pre-26100 Windows host'}
        $null=FindOwn 'This version of Windows cannot isolate the selected window. Nothing was captured.' ''
        foreach($forbidden in @('Local preview','Share selected source','Stop local preview')){
          $testName=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$forbidden)
          if($element.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$testName)){throw 'Capture, pixels or publication were offered despite absent OS window isolation'}
        }
        if(![RelayGpuiWindow]::CloseFixture($sourceHandle,$ownedPattern.Id,$nonce) -or !$ownedPattern.WaitForExit(6000)){throw 'Genuine owned-source close required'}
        "WINDOWS_GPUI_LEGACY_WINDOW_SCOPE_REFUSED build=$hostBuild no pixels, publishing or wider fallback"
      } else {
      if($hostBuild -lt 26100){throw 'Actual isolated-window pixels require Windows build 26100 or higher'}
      $null=FindOwn 'Local preview' 'ControlType.Image'
      $until=(Get-Date).AddSeconds(12);$confirmed=$false
      while(!$confirmed -and (Get-Date) -lt $until){
        $n=FindOwn 'Local preview' 'ControlType.Image'
        $b=$n.Current.BoundingRectangle
        if($n.Current.ProcessId -ne $p.Id -or $b.Width -lt 100 -or $b.Height -lt 80){throw 'Expected app-owned preview image bounds'}
        $null=[RelayGpuiWindow]::Activate($h,$p.Id);Start-Sleep -Milliseconds 140
        $magenta=0;$green=0
        foreach($fy in @(0.3,0.5,0.7)){foreach($fx in @(0.20,0.28,0.36,0.44,0.56,0.64,0.72,0.80)){
          $value=[RelayGpuiWindow]::OwnedPixel($h,$p.Id,[int]($b.Left+$fx*$b.Width),[int]($b.Top+$fy*$b.Height))
          if($value -lt 0){continue}
          $r=$value -band 255;$g=($value -shr 8) -band 255;$bl=($value -shr 16) -band 255
          if([math]::Abs($r-216) -le 25 -and [math]::Abs($g-49) -le 25 -and [math]::Abs($bl-157) -le 25){$magenta++}
          if([math]::Abs($r-43) -le 25 -and [math]::Abs($g-167) -le 25 -and [math]::Abs($bl-90) -le 25){$green++}
        }}
        $confirmed=$magenta -ge 3 -and $green -ge 3
      }
      if(!$confirmed){throw 'Did not see both distinctive fixture colors inside the actual GPUI preview'}
      $buttonName=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Share selected source')
      if($element.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$buttonName)){throw 'Publish was offered without an active call'}
      if(![RelayGpuiWindow]::CloseFixture($sourceHandle,$ownedPattern.Id,$nonce)){throw 'Refused to close unverified fixture'};if(!$ownedPattern.WaitForExit(6000)){throw 'Fixture source must genuinely close'}
      $imgName=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Local preview')
      $until=(Get-Date).AddSeconds(12)
      do {$p.Refresh();if($p.HasExited){throw 'App exited during source revocation'};$remaining=@($element.FindAll([System.Windows.Automation.TreeScope]::Descendants,$imgName)|Where-Object {$_.Current.ControlType.ProgrammaticName -eq 'ControlType.Image'}).Count
        if($remaining){Start-Sleep -Milliseconds 150}
      }while($remaining -and (Get-Date) -lt $until)
      if($remaining){throw 'Actual GPUI preview did not disappear after source revocation'}
      'WINDOWS_GPUI_REAL_OWNED_WGC_PIXELS_AND_CLOSE_PASS (local-only before call, no WAN or received remote video claim)'
      }
    }
    Set-Clipboard -Value ''
  }
  if(-not [RelayGpuiWindow]::Close($h,$p.Id) -or -not $p.WaitForExit(10000) -or $p.ExitCode -ne 0){throw 'Ordinary WM_CLOSE did not produce a clean shutdown'}
  if($ServerExecutable){
    Confirm-HeldBytes
    $p=Start-Process -FilePath $exe -PassThru -NoNewWindow
    $owned=Get-OwnedRoot $p;$h=$owned.hw;$element=$owned.ui
    $null=FindOwn 'Other sign-in options' 'ControlType.Button';ClickOwn 'Settings' 'ControlType.Button'
    $null=FindOwn 'Theme: Light' 'ControlType.Button';$restartHits=Test-OwnedPalette 'light'
    if($VerifyShortcutEditor -and -not $shortcutProblem){
      try{
        $null=FindOwn 'Mute toggle: Ctrl+Shift+M' 'ControlType.Button'
        $null=FindOwn 'Deafen toggle: Ctrl+Shift+D' 'ControlType.Button'
        Write-Host 'WINDOWS_GPUI_SHORTCUTS_PERSISTED_AFTER_RESTART no_call_or_global_in_game_claim'
        if($RequireVoice){
          Test-OwnedHudChoices $true
          $null=FindOwn 'Call sounds: Off' 'ControlType.Button'
          Invoke-OwnedSoundSwitch 'Call sounds: Off' 'Call sounds: On'
          Write-Host 'WINDOWS_GPUI_PERSISTED_DISABLED_CUES_REENABLED_BY_REAL_SETTINGS no_physical_audio_claim'
        }
      }catch{$shortcutProblem=$true;Write-Host 'WINDOWS_GPUI_SHORTCUT_PERSISTENCE_REFUSED'}
    }
    if(-not [RelayGpuiWindow]::Close($h,$p.Id) -or -not $p.WaitForExit(10000) -or $p.ExitCode -ne 0){throw 'Restarted exact GPUI did not close normally'}
    if($VerifyUnavailableUpdates){Test-OrdinaryUpdateFamilies}
    "WINDOWS_GPUI_PAINTED_PALETTES_AND_RESTART_PASS dark_hits=$darkHits light_hits=$lightHits restart_hits=$restartHits"
  }
  Confirm-HeldBytes
  if($ExpectedDesktopSha256){"WINDOWS_GPUI_EXACT_HELD_DESKTOP_SERVER_PASS desktop=$ExpectedDesktopSha256 server=$ExpectedServerSha256"}
  'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
} finally {if($ownedPattern -and !$ownedPattern.HasExited){$ownedPattern.Kill();$ownedPattern.WaitForExit()};if(-not $p.HasExited){$p.Kill();$p.WaitForExit()};if($ctrl -and -not $ctrl.HasExited){$ctrl.Kill();$ctrl.WaitForExit()};if($ServerExecutable){Set-Clipboard -Value ''}}
if($familyProblem){throw 'Aggregate-only comparison sampler failed; independent Windows GUI checks ran separately.'}
if($shortcutProblem){throw 'GPUI shortcut editor or persistence failed on the actual member client.'}
