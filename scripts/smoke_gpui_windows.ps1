param([Parameter(Mandatory=$true)][string]$Executable,[string]$ServerExecutable,[switch]$RequireVoice,[switch]$RequireGain,[switch]$CheckOwnedWgc,[switch]$ExpectLegacyWindowRefusal)
$ErrorActionPreference='Stop'
$exe=(Resolve-Path $Executable).Path
$flavor=(& $exe --self-check) | Out-String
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
  Write-Host ('WINDOWS_GPUI_DIAGNOSTIC phase='+$phase+' exe_bytes='+(Get-Item $exe).Length+' working_set_p95_bytes='+$ws+' private_committed_p95_bytes='+$priv+' cpu_percent_one_core='+$cpu.ToString('F2',$inv)+' elapsed_s='+$seconds.ToString('F2',$inv)+' samples=8 debug_without_symbols; private_commit_is_not_resident_RAM')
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
  [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr h);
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
    if(at==IntPtr.Zero || GetWindowThreadProcessId(at,out owner)==0 || owner!=(uint)target)return -1;
    var dc=GetDC(IntPtr.Zero); if(dc==IntPtr.Zero)return -1;
    try{uint c=GetPixel(dc,x,y);return c==0xffffffff ? -1 : (int)c;}finally{ReleaseDC(IntPtr.Zero,dc);}
  }
  public static bool Close(IntPtr h,int target){return Member(h,target)&&PostMessage(h,0x10,IntPtr.Zero,IntPtr.Zero);}
}
'@
# Interaction below is confined to the ephemeral hosted runner, fresh loopback
# service, and PID-verified app. No screenshots, clipboard contents or binary uploads.
if($CheckOwnedWgc -and (!$RequireVoice -or !$ServerExecutable)){throw 'WGC fixture requires the authenticated real native client'}
$ownedPattern=$null
if($ServerExecutable -and $env:GITHUB_ACTIONS -ne 'true'){throw 'Interactive fixture is gated to an ephemeral Actions runner'}
$ctrl=$null; $fixture=$null
if($ServerExecutable){
  $server=(Resolve-Path $ServerExecutable).Path
  $fixture=Join-Path $env:RUNNER_TEMP ("relayhush-gpui-"+[guid]::NewGuid().ToString("N"))
  $null=New-Item $fixture -ItemType Directory
  $env:APPDATA=Join-Path $fixture 'roaming';$env:LOCALAPPDATA=Join-Path $fixture 'local'
  $null=New-Item $env:APPDATA,$env:LOCALAPPDATA -ItemType Directory
  $addr='http://127.0.0.1:18745'
  $env:RELAYHUSH_BIND='127.0.0.1:18745';$env:RELAYHUSH_DB=Join-Path $fixture 'fixture.sqlite'
  $ctrl=Start-Process -FilePath $server -WorkingDirectory $fixture -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $fixture 'service.log') -RedirectStandardError (Join-Path $fixture 'service.err')
  $until=(Get-Date).AddSeconds(10);$ready=$false
  do{try{$ready=((Invoke-RestMethod "$addr/health" -NoProxy -TimeoutSec 2).status -eq 'ok')}catch{Start-Sleep -Milliseconds 100};if($ctrl.HasExited){throw 'Isolated control service exited'}}while(-not $ready -and (Get-Date) -lt $until)
  if(-not $ready){throw 'Isolated control service did not start'}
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
  $until=(Get-Date).AddSeconds(30); $h=[IntPtr]::Zero
  do {Start-Sleep -Milliseconds 150;$p.Refresh();if($p.HasExited){throw "GPUI exited: $($p.ExitCode)"};$h=[RelayGpuiWindow]::Find($p.Id)}
  while($h -eq [IntPtr]::Zero -and (Get-Date) -lt $until)
  if($h -eq [IntPtr]::Zero){throw 'No visible GPUI top-level window with exact title belonging to this child process'}
  Add-Type -AssemblyName UIAutomationClient
  $element=[System.Windows.Automation.AutomationElement]::FromHandle($h)
  if($element.Current.ProcessId -ne $p.Id -or $element.Current.Name -ne 'Relayhush'){throw 'UIA and HWND ownership disagree'}
  Measure-OwnedFootprint $p 'fresh-window-idle'
  if($ServerExecutable){
    Add-Type -AssemblyName System.Windows.Forms,UIAutomationTypes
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
    ClickOwn 'Настройки' 'ControlType.Button';ClickOwn 'Тема: Тёмная' 'ControlType.Button';ClickOwn 'Язык: Русский' 'ControlType.Button'
    $null=FindOwn 'Theme: Light' 'ControlType.Button'
    'WINDOWS_GPUI_REAL_INVITE_CHAT_AND_SETTINGS_PASS'
    Measure-OwnedFootprint $p 'signed-in-settings-idle'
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
  'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
} finally {if($ownedPattern -and !$ownedPattern.HasExited){$ownedPattern.Kill();$ownedPattern.WaitForExit()};if(-not $p.HasExited){$p.Kill();$p.WaitForExit()};if($ctrl -and -not $ctrl.HasExited){$ctrl.Kill();$ctrl.WaitForExit()};if($ServerExecutable){Set-Clipboard -Value ''}}
