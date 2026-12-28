param([Parameter(Mandatory=$true)][string]$Executable)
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
  public static bool Close(IntPtr h,int target){return Member(h,target)&&PostMessage(h,0x10,IntPtr.Zero,IntPtr.Zero);}
}
'@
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
  if(-not [RelayGpuiWindow]::Close($h,$p.Id) -or -not $p.WaitForExit(10000) -or $p.ExitCode -ne 0){throw 'Ordinary WM_CLOSE did not produce a clean shutdown'}
  'WINDOWS_GPUI_REAL_WINDOW_OPEN_CLOSE_PASS (not real hardware media)'
} finally {if(-not $p.HasExited){$p.Kill();$p.WaitForExit()}}
