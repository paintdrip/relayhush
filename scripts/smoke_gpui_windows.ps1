param([Parameter(Mandatory=$true)][string]$Executable,[string]$ServerExecutable)
$ErrorActionPreference='Stop'
$exe=(Resolve-Path $Executable).Path
if (((& $exe --self-check) | Out-String) -notlike '*GPUI workbench compiled: true*') { throw 'Wrong renderer' }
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
  public static bool Close(IntPtr h,int target){return Member(h,target)&&PostMessage(h,0x10,IntPtr.Zero,IntPtr.Zero);}
}
'@
# Interaction below is confined to the ephemeral hosted runner, fresh loopback
# service, and PID-verified app. No screenshots, clipboard contents or binary uploads.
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
    # AccessKit maps description to UIA_FullDescriptionPropertyId; not legacy HelpText.
    $fullDescription=[System.Windows.Automation.AutomationProperty]::LookupById(30159)
    if($null -eq $fullDescription){throw 'UIA FullDescription property unavailable'}
    $until=(Get-Date).AddSeconds(6)
    do {$ready=(FindOwn 'Войти в группу' 'ControlType.Button').GetCurrentPropertyValue($fullDescription) -eq 'Приглашение и имя готовы'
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
    Set-Clipboard -Value ''
  }
  if(-not [RelayGpuiWindow]::Close($h,$p.Id) -or -not $p.WaitForExit(10000) -or $p.ExitCode -ne 0){throw 'Ordinary WM_CLOSE did not produce a clean shutdown'}
  'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
} finally {if(-not $p.HasExited){$p.Kill();$p.WaitForExit()};if($ctrl -and -not $ctrl.HasExited){$ctrl.Kill();$ctrl.WaitForExit()};if($ServerExecutable){Set-Clipboard -Value ''}}
