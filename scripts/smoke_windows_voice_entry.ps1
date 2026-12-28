#Requires -Version 7.2
# Actual Rust voice desktop; hosted Windows only. All HWND/GDI access is to our own child or probe.
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or $env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Hosted isolated Windows fixture only' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$exe = Join-Path $root 'target/voice-assisted/x86_64-pc-windows-msvc/release/relayhush-desktop.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Exact helper output missing' }
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies 'System.Drawing','System.Drawing.Common','System.Drawing.Primitives','System.Runtime','System.Runtime.InteropServices','System.Collections' -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Drawing;
using System.Drawing.Imaging;
using System.Collections.Generic;
public static class OwnWindow {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X,Y; }
  [StructLayout(LayoutKind.Sequential)] public struct PFD { public ushort size,version; public uint flags; public byte type,color,red,redshift,green,greenshift,blue,blueshift,alpha,alphashift,accum,accumred,accumgreen,accumblue,accumalpha,depth,stencil,aux,layer,reserved; public uint layerMask,visibleMask,damageMask; }
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out RECT r);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref POINT p);
  [DllImport("user32.dll")] static extern bool SetCursorPos(int x,int y);
  [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
  [DllImport("user32.dll")] static extern void mouse_event(uint flags,uint x,uint y,uint data,UIntPtr extra);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h,uint msg,IntPtr wp,IntPtr lp);
  [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
  [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
  [DllImport("gdi32.dll")] static extern bool BitBlt(IntPtr target,int x,int y,int w,int h,IntPtr source,int sx,int sy,uint op);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowExW(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr inst,IntPtr data);
  [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
  [DllImport("gdi32.dll")] static extern int ChoosePixelFormat(IntPtr dc,ref PFD p);
  [DllImport("gdi32.dll")] static extern bool SetPixelFormat(IntPtr dc,int fmt,ref PFD p);
  [DllImport("opengl32.dll")] static extern IntPtr wglCreateContext(IntPtr dc);
  [DllImport("opengl32.dll")] static extern bool wglMakeCurrent(IntPtr dc,IntPtr gl);
  [DllImport("opengl32.dll")] static extern bool wglDeleteContext(IntPtr gl);
  [DllImport("opengl32.dll")] static extern IntPtr glGetString(uint name);
  [DllImport("d3d11.dll")] static extern int D3D11CreateDevice(IntPtr adapter,int driver,IntPtr software,uint flags,IntPtr levels,uint count,uint sdk,out IntPtr dev,out uint level,out IntPtr ctx);
  public static bool Owned(IntPtr h,int pid) { uint p; return h!=IntPtr.Zero && GetWindowThreadProcessId(h,out p)!=0 && p==(uint)pid; }
  public static string Wgl() {
    var h=CreateWindowExW(0,"STATIC","Relayhush capability probe",0x80000000,0,0,32,32,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
    if(h==IntPtr.Zero)return "own window unavailable";
    var dc=GetDC(h); IntPtr gl=IntPtr.Zero;
    try { var p=new PFD();p.size=(ushort)Marshal.SizeOf<PFD>();p.version=1;p.flags=0x25;p.color=24;p.depth=16; int f=ChoosePixelFormat(dc,ref p);
      if(f==0||!SetPixelFormat(dc,f,ref p))return "pixel format unavailable";
      gl=wglCreateContext(dc);if(gl==IntPtr.Zero||!wglMakeCurrent(dc,gl))return "context unavailable";
      return (Marshal.PtrToStringAnsi(glGetString(0x1F02))??"unknown")+" | "+(Marshal.PtrToStringAnsi(glGetString(0x1F01))??"unknown");
    } finally {wglMakeCurrent(IntPtr.Zero,IntPtr.Zero);if(gl!=IntPtr.Zero)wglDeleteContext(gl);ReleaseDC(h,dc);DestroyWindow(h);}
  }
  public static string Warp() {IntPtr dev,ctx;uint level;int hr=D3D11CreateDevice(IntPtr.Zero,5,IntPtr.Zero,0,IntPtr.Zero,0,7,out dev,out level,out ctx);if(ctx!=IntPtr.Zero)Marshal.Release(ctx);if(dev!=IntPtr.Zero)Marshal.Release(dev);return "HRESULT="+hr.ToString("X8")+" FEATURE_LEVEL="+level.ToString("X");}
  public static void Click(IntPtr h,int pid,int x,int y) {
    if(!Owned(h,pid)||!SetForegroundWindow(h)||GetForegroundWindow()!=h)throw new Exception("own foreground unavailable");
    var p=new POINT{X=x,Y=y};if(!ClientToScreen(h,ref p)||!SetCursorPos(p.X,p.Y)||!Owned(WindowFromPoint(p),pid))throw new Exception("refused non-owned click");
    mouse_event(2,0,0,0,UIntPtr.Zero);mouse_event(4,0,0,0,UIntPtr.Zero);
  }
  public static int Capture(IntPtr h,int pid,string path) {
    if(!Owned(h,pid)||!IsWindowVisible(h))throw new Exception("refused non-owned capture"); RECT r; if(!GetClientRect(h,out r)||r.R<500||r.B<300)throw new Exception("client dimensions too small");
    using(var bitmap=new Bitmap(r.R,r.B,PixelFormat.Format32bppRgb)) { using(var g=Graphics.FromImage(bitmap)) { var dc=g.GetHdc();var source=GetDC(h);try {if(source==IntPtr.Zero||!BitBlt(dc,0,0,r.R,r.B,source,0,0,0xCC0020))throw new Exception("own client BitBlt failed");}finally{if(source!=IntPtr.Zero)ReleaseDC(h,source);g.ReleaseHdc(dc);}}
      var colors=new HashSet<int>();for(int y=0;y<r.B;y+=5)for(int x=0;x<r.R;x+=5)colors.Add(bitmap.GetPixel(x,y).ToArgb());bitmap.Save(path,ImageFormat.Png);return colors.Count;
    }
  }
}
'@
Write-Output "WGL_OWN_PROBE $([OwnWindow]::Wgl())"
Write-Output "D3D11_WARP_OWN_PROBE $([OwnWindow]::Warp())"
$dir = Join-Path $env:RUNNER_TEMP ('rh-native-entry-' + [Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $dir | Out-Null
$out = Join-Path $root 'entry-captures'; New-Item -ItemType Directory -Path $out | Out-Null
$proc = $null
try {
    $psi = [Diagnostics.ProcessStartInfo]::new($exe); $psi.WorkingDirectory=$dir; $psi.UseShellExecute=$false; $psi.RedirectStandardError=$true; $psi.RedirectStandardOutput=$true
    $psi.Environment['APPDATA']=$dir; $psi.Environment['LOCALAPPDATA']=$dir; $psi.Environment['RUST_LOG']='warn'; $psi.Environment['HTTP_PROXY']='http://127.0.0.1:1'; $psi.Environment['HTTPS_PROXY']='http://127.0.0.1:1'
    $proc=[Diagnostics.Process]::Start($psi); $stderr=$proc.StandardError.ReadToEndAsync(); $stdout=$proc.StandardOutput.ReadToEndAsync()
    $deadline=[DateTime]::UtcNow.AddSeconds(35); $hwnd=[IntPtr]::Zero
    do { $proc.Refresh(); if($proc.HasExited){break}; if([OwnWindow]::Owned($proc.MainWindowHandle,$proc.Id) -and $proc.MainWindowTitle -eq 'Relayhush' -and [OwnWindow]::IsWindowVisible($proc.MainWindowHandle)){$hwnd=$proc.MainWindowHandle;break}; Start-Sleep -Milliseconds 250 } while([DateTime]::UtcNow -lt $deadline)
    if($hwnd -eq [IntPtr]::Zero){
        if($proc.HasExited){$raw=$stderr.GetAwaiter().GetResult(); $category=if($raw -match '(?i)WGL|OpenGL|Glutin|pixel format|GL context'){ 'GRAPHICS_CONTEXT' }else{'UNKNOWN'}; Write-Output "NATIVE_MAIN_EXIT code=$($proc.ExitCode) category=$category"; if($category -eq 'GRAPHICS_CONTEXT'){Write-Output (($raw -split "`n" | Where-Object {$_ -match '(?i)WGL|OpenGL|Glutin|pixel format|GL context'} | Select-Object -First 3) -join "`n")}}
        throw 'Ordinary Rust voice entry did not produce visible owned HWND'
    }
    Start-Sleep -Seconds 2
    $r=[OwnWindow+RECT]::new(); [void][OwnWindow]::GetClientRect($hwnd,[ref]$r)
    Write-Output "NATIVE_MAIN_OWN_HWND client=$($r.R)x$($r.B)"
    $first=Join-Path $out 'windows-voice-first.png'; $colors=[OwnWindow]::Capture($hwnd,$proc.Id,$first); if($colors -lt 24){Remove-Item -LiteralPath $first; throw "Own client did not show sufficient painted pixels: $colors"}
    # First launch top-right language control: actual click on our foreground only. Updates is the adjacent button.
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-38),27); Start-Sleep -Milliseconds 700
    $second=Join-Path $out 'windows-voice-language.png'; if([OwnWindow]::Capture($hwnd,$proc.Id,$second) -lt 24){throw 'Language interaction did not paint'}
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-155),27); Start-Sleep -Milliseconds 800
    $settings=Join-Path $out 'windows-voice-update-settings.png'; if([OwnWindow]::Capture($hwnd,$proc.Id,$settings) -lt 24){throw 'Settings interaction did not paint'}
    if((Get-FileHash $first).Hash -eq (Get-FileHash $second).Hash -or (Get-FileHash $second).Hash -eq (Get-FileHash $settings).Hash){throw 'No visible change across owned UI interactions'}
    if(![OwnWindow]::Owned($hwnd,$proc.Id)){throw 'Refused foreign close'}; [void][OwnWindow]::PostMessage($hwnd,0x10,[IntPtr]::Zero,[IntPtr]::Zero)
    if(!$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0){throw 'Native app failed ordinary close'}
    Write-Output 'NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)'
} finally { if($proc -and !$proc.HasExited){$proc.Kill();$proc.WaitForExit(5000)|Out-Null}; Remove-Item -LiteralPath $dir -Recurse -Force }
