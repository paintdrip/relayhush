#Requires -Version 7.2
# Actual Rust voice desktop; hosted Windows only. All HWND/GDI access is to our own child or probe.
param([switch]$ProbeOnly,[string]$DesktopExe,[string]$ServerExe,[string]$ExpectedDesktopSha256,[string]$CaptureDir,[string]$WgcExe)
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or $env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'paintdrip/relayhush' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Hosted isolated Windows fixture only' }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (!$DesktopExe) { $DesktopExe = Join-Path $root 'target/voice-assisted/x86_64-pc-windows-msvc/release/relayhush-desktop.exe' }
$exe=$DesktopExe
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.IO;
using System.Collections.Generic;
public static class OwnWindow {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L,T,R,B; }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X,Y; }
  [StructLayout(LayoutKind.Sequential)] struct MONITORINFO { public uint size; public RECT monitor,work; public uint flags; }
  [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr h,uint flags);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool GetMonitorInfoW(IntPtr monitor,ref MONITORINFO info);
  [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int cx,int cy,uint flags);
  public static void Fit(IntPtr h,int pid) {
    if(!Owned(h,pid))throw new Exception("refused non-owned resize");var info=new MONITORINFO{size=(uint)Marshal.SizeOf<MONITORINFO>()};
    if(!GetMonitorInfoW(MonitorFromWindow(h,2),ref info))throw new Exception("monitor work area unavailable");
    var r=info.work; if(!SetWindowPos(h,IntPtr.Zero,r.L+4,r.T+4,r.R-r.L-8,r.B-r.T-8,0x0044))throw new Exception("owned window could not fit work area");
    SetForegroundWindow(h);
  }
  static bool ClientOwnedAt(IntPtr h,int pid,int x,int y){var q=new POINT{X=x,Y=y};return ClientToScreen(h,ref q)&&Owned(WindowFromPoint(q),pid);}

  [StructLayout(LayoutKind.Sequential)] public struct PFD { public ushort size,version; public uint flags; public byte type,color,red,redshift,green,greenshift,blue,blueshift,alpha,alphashift,accum,accumred,accumgreen,accumblue,accumalpha,depth,stencil,aux,layer,reserved; public uint layerMask,visibleMask,damageMask; }
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out RECT r);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref POINT p);
  [DllImport("user32.dll")] static extern bool SetCursorPos(int x,int y);
  [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h,uint msg,IntPtr wp,IntPtr lp);
  [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
  [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h,IntPtr dc);
  [StructLayout(LayoutKind.Sequential)] struct BMI { public uint Size; public int Width,Height; public ushort Planes,BitCount; public uint Compression,SizeImage; public int XPels,YPels; public uint ClrUsed,ClrImportant; }
  [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
  [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
  [DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr dc,ref BMI bmi,uint usage,out IntPtr pixels,IntPtr section,uint offset);
  [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc,IntPtr obj);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
  [DllImport("gdi32.dll")] static extern bool GdiFlush();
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
  [DllImport("dxgi.dll")] static extern int CreateDXGIFactory1(ref Guid iid,out IntPtr factory);
  [DllImport("d3d12.dll")] static extern int D3D12CreateDevice(IntPtr adapter,uint feature,ref Guid iid,out IntPtr device);
  [UnmanagedFunctionPointer(CallingConvention.StdCall)] delegate int EnumWarp(IntPtr self,ref Guid iid,out IntPtr adapter);
  public static string Warp12() {
    var factoryId=new Guid("1bc6ea02-ef36-464f-bf0c-21ca39e5168a"); var adapterId=new Guid("2411e7e1-12ac-4ccf-bd14-9798e8534dc0"); var deviceId=new Guid("189819f1-1db6-4b57-be54-1821339b85f7");
    IntPtr factory=IntPtr.Zero,adapter=IntPtr.Zero,device=IntPtr.Zero;
    try {int hr=CreateDXGIFactory1(ref factoryId,out factory);if(hr<0)return "FACTORY_HRESULT="+hr.ToString("X8");
      IntPtr fn=Marshal.ReadIntPtr(Marshal.ReadIntPtr(factory),27*IntPtr.Size);var enumerate=Marshal.GetDelegateForFunctionPointer<EnumWarp>(fn);
      hr=enumerate(factory,ref adapterId,out adapter);if(hr<0)return "ENUM_WARP_HRESULT="+hr.ToString("X8");
      hr=D3D12CreateDevice(adapter,0xB000,ref deviceId,out device);return "HRESULT="+hr.ToString("X8")+" REQUESTED_FEATURE_LEVEL=B000";
    } finally {if(device!=IntPtr.Zero)Marshal.Release(device);if(adapter!=IntPtr.Zero)Marshal.Release(adapter);if(factory!=IntPtr.Zero)Marshal.Release(factory);}
  }
  public static string Warp() {IntPtr dev,ctx;uint level;int hr=D3D11CreateDevice(IntPtr.Zero,5,IntPtr.Zero,0,IntPtr.Zero,0,7,out dev,out level,out ctx);if(ctx!=IntPtr.Zero)Marshal.Release(ctx);if(dev!=IntPtr.Zero)Marshal.Release(dev);return "HRESULT="+hr.ToString("X8")+" FEATURE_LEVEL="+level.ToString("X");}
  public static void Click(IntPtr h,int pid,int x,int y) {
    if(!Owned(h,pid))throw new Exception("own foreground unavailable"); if(GetForegroundWindow()!=h)SetForegroundWindow(h);if(GetForegroundWindow()!=h)throw new Exception("own foreground unavailable");
    var p=new POINT{X=x,Y=y};if(!ClientToScreen(h,ref p)||!SetCursorPos(p.X,p.Y)||!Owned(WindowFromPoint(p),pid))throw new Exception("refused non-owned click");
    // The hosted interactive desktop can suppress global injected input. Use ordinary
    // Win32 mouse messages strictly to the confirmed owned HWND (not process injection).
    var lp=new IntPtr((y<<16)|(x&0xFFFF));
    if(!PostMessage(h,0x0200,IntPtr.Zero,lp))throw new Exception("own mouse move failed");
    System.Threading.Thread.Sleep(60);
    if(!PostMessage(h,0x0201,new IntPtr(1),lp))throw new Exception("own mouse down failed");
    System.Threading.Thread.Sleep(120);
    if(!PostMessage(h,0x0202,IntPtr.Zero,lp))throw new Exception("own mouse up failed");
  }

  [DllImport("user32.dll")] static extern uint MapVirtualKeyW(uint code,uint type);
  public static void Key(IntPtr h,int pid,uint vk) {
    if(!Owned(h,pid)||GetForegroundWindow()!=h)throw new Exception("own keyboard foreground unavailable");
    var scan=MapVirtualKeyW(vk,0);
    if(scan==0)throw new Exception("key scancode unavailable");
    var down=new IntPtr((int)(1|(scan<<16)));
    var up=new IntPtr(unchecked((int)(0xC0000001|(scan<<16))));
    if(!PostMessage(h,0x0100,new IntPtr(vk),down))throw new Exception("own key down failed");
    System.Threading.Thread.Sleep(120);
    if(!Owned(h,pid)||GetForegroundWindow()!=h)throw new Exception("own keyboard foreground changed");
    if(!PostMessage(h,0x0101,new IntPtr(vk),up))throw new Exception("own key up failed");
    System.Threading.Thread.Sleep(300);
  }
  public static int Capture(IntPtr h,int pid,string path) {
    if(!Owned(h,pid)||!IsWindowVisible(h))throw new Exception("refused non-owned capture"); RECT r; if(!GetClientRect(h,out r)||r.R<500||r.B<300)throw new Exception("client dimensions too small");
    if(GetForegroundWindow()!=h)throw new Exception("refused occluded/nonforeground capture");
    for(int y=1;y<r.B;y+=Math.Max(1,r.B/8))for(int x=1;x<r.R;x+=Math.Max(1,r.R/8))if(!ClientOwnedAt(h,pid,x,y))throw new Exception("refused obscured client capture");
    if(!ClientOwnedAt(h,pid,r.R-2,r.B-2)||!ClientOwnedAt(h,pid,r.R-2,1)||!ClientOwnedAt(h,pid,1,r.B-2))throw new Exception("refused clipped client capture");
    var source=GetDC(h); IntPtr dc=IntPtr.Zero, bitmap=IntPtr.Zero, old=IntPtr.Zero, pixels=IntPtr.Zero;
    try { if(source==IntPtr.Zero)throw new Exception("own client DC unavailable");dc=CreateCompatibleDC(source);
      var info=new BMI{Size=40,Width=r.R,Height=r.B,Planes=1,BitCount=32};bitmap=CreateDIBSection(source,ref info,0,out pixels,IntPtr.Zero,0);
      if(dc==IntPtr.Zero||bitmap==IntPtr.Zero||pixels==IntPtr.Zero)throw new Exception("own client DIB unavailable");old=SelectObject(dc,bitmap);
      if(old==IntPtr.Zero||!BitBlt(dc,0,0,r.R,r.B,source,0,0,0xCC0020)||!GdiFlush())throw new Exception("own client BitBlt failed");
      byte[] raw=new byte[checked(r.R*r.B*4)];Marshal.Copy(pixels,raw,0,raw.Length);var colors=new HashSet<int>();for(int y=0;y<r.B;y+=5)for(int x=0;x<r.R;x+=5){int j=(y*r.R+x)*4;colors.Add(raw[j]|raw[j+1]<<8|raw[j+2]<<16);}
      if(colors.Count>=24){using(var w=new BinaryWriter(File.Create(path))){w.Write((ushort)0x4D42);w.Write(54+raw.Length);w.Write(0);w.Write(54);w.Write(40);w.Write(r.R);w.Write(r.B);w.Write((ushort)1);w.Write((ushort)32);w.Write(0);w.Write(raw.Length);w.Write(0);w.Write(0);w.Write(0);w.Write(0);w.Write(raw);}}
      return colors.Count;
    } finally {if(old!=IntPtr.Zero)SelectObject(dc,old);if(bitmap!=IntPtr.Zero)DeleteObject(bitmap);if(dc!=IntPtr.Zero)DeleteDC(dc);if(source!=IntPtr.Zero)ReleaseDC(h,source);}
  }
}
'@
Write-Output "WGL_OWN_PROBE $([OwnWindow]::Wgl())"
Write-Output "D3D11_WARP_OWN_PROBE $([OwnWindow]::Warp())"
Write-Output "D3D12_EXPLICIT_WARP_PROBE $([OwnWindow]::Warp12())"
if($ProbeOnly){return}
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Exact helper output missing' }
if(!$ServerExe){$ServerExe=Join-Path (Split-Path -Parent $exe) 'relayhush-server.exe'}
$server=$ServerExe
$exe=(Resolve-Path -LiteralPath $exe).Path; $server=(Resolve-Path -LiteralPath $server).Path
if(!$ExpectedDesktopSha256 -or (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ine $ExpectedDesktopSha256){throw 'Private voice executable SHA-256 mismatch or missing expected hash'}
$feature= & $exe --self-check | Out-String
if($LASTEXITCODE -ne 0 -or $feature -notmatch 'native voice compiled: true'){throw 'Exact staged executable is not the native voice build'}
Write-Output 'EXACT_STAGED_VOICE_HASH_AND_FEATURE_PASS'
Write-Output "HOSTED_UI_SESSION id=$([Diagnostics.Process]::GetCurrentProcess().SessionId) interactive=$([Environment]::UserInteractive)"
$dbytes = (Get-Item -LiteralPath $exe).Length; $sbytes = (Get-Item -LiteralPath $server).Length
Write-Output "PRIVATE_WINDOWS_RELEASE_EXE_BYTES desktop=$dbytes server=$sbytes combined=$($dbytes+$sbytes) (not SDK/build-tree/installed total)"
Add-Type -AssemblyName System.Drawing
# Changes must reach the central UI, not merely a hovered header button.
function Changed-ClientBody([string]$before,[string]$after){
    $a=[System.Drawing.Bitmap]::new($before);$b=[System.Drawing.Bitmap]::new($after)
    try {
        if($a.Width -ne $b.Width -or $a.Height -ne $b.Height){throw 'Unexpected client resize between interaction captures'}
        $changed=0
        for($y=[int]($a.Height*.15);$y -lt [int]($a.Height*.85);$y+=3){
            for($x=[int]($a.Width*.22);$x -lt [int]($a.Width*.78);$x+=3){
                $p=$a.GetPixel($x,$y);$q=$b.GetPixel($x,$y)
                if(([Math]::Abs([int]$p.R-[int]$q.R)+[Math]::Abs([int]$p.G-[int]$q.G)+[Math]::Abs([int]$p.B-[int]$q.B)) -gt 30){$changed++}
            }
        }
        return $changed
    }finally{$a.Dispose();$b.Dispose()}
}
function Capture-Png([IntPtr]$h,[int]$ownerPid,[string]$path){
    if(![OwnWindow]::Owned($h,$ownerPid)){throw 'Refused foreign WGC capture'}
    if(!$WgcExe -or !(Test-Path -LiteralPath $WgcExe -PathType Leaf)){throw 'Exact WGC witness missing'}
    $bmp=Join-Path $env:RUNNER_TEMP ('rh-owned-wgc-'+[Guid]::NewGuid().ToString()+'.bmp')
    $p=[Diagnostics.ProcessStartInfo]::new($WgcExe)
    $p.UseShellExecute=$false;$p.RedirectStandardOutput=$true;$p.RedirectStandardError=$true
    $p.Environment['RELAYHUSH_WGC_OWN_WINDOW']='1'
    $p.ArgumentList.Add($h.ToInt64().ToString());$p.ArgumentList.Add($ownerPid.ToString());$p.ArgumentList.Add($bmp)
    $w=[Diagnostics.Process]::Start($p);$wo=$w.StandardOutput.ReadToEndAsync();$we=$w.StandardError.ReadToEndAsync()
    try {
        if(!$w.WaitForExit(20000)){throw 'Exact WGC witness timed out'}
        if($w.ExitCode -ne 0){
            Write-Host ('OWN_WGC_FAILED exit='+$w.ExitCode)
            # Fixed diagnostics only, no screenshot content or external data.
            Write-Host ($we.GetAwaiter().GetResult() -replace '[\r\n]+',' ')
            throw 'Exact WGC witness failed'
        }
        $log=$wo.GetAwaiter().GetResult().Trim()
        if($log -notmatch '^OWN_WGC_GPU_BGRA_PASS dimensions=\d+x\d+ colors=(\d+)$'){throw 'Expected actual WGC GPU readback marker'}
        $colors=[int]$Matches[1];Write-Host $log
        $img=[System.Drawing.Bitmap]::new($bmp)
        try{$img.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)}finally{$img.Dispose()}
        return $colors
    }finally{
        if(!$w.HasExited){$w.Kill();$w.WaitForExit(5000)|Out-Null}
        $w.Dispose()
        if(Test-Path -LiteralPath $bmp){Remove-Item -LiteralPath $bmp -Force}
    }
}

$dir = Join-Path $env:RUNNER_TEMP ('rh-native-entry-' + [Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $dir | Out-Null
if(!$CaptureDir){$CaptureDir=Join-Path $root 'entry-captures'}
$out=[IO.Path]::GetFullPath($CaptureDir)
$runnerTemp=[IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')+'\'
$defaultCapture=[IO.Path]::GetFullPath((Join-Path $root 'entry-captures'))
if($out -ine $defaultCapture -and !$out.StartsWith($runnerTemp,[StringComparison]::OrdinalIgnoreCase)){throw 'Capture directory must be private runner temp or exact fixture default'}
if(Test-Path -LiteralPath $out){throw 'Capture directory must be fresh'}
$ancestor=Split-Path -Parent $out
while(!(Test-Path -LiteralPath $ancestor)){$ancestor=Split-Path -Parent $ancestor}
if((Get-Item -LiteralPath $ancestor).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Capture ancestor is a reparse point'}
New-Item -ItemType Directory -Path $out | Out-Null
# eframe 0.31.1 resolves FOLDERID_RoamingAppData via SHGetKnownFolderPath, not APPDATA env.
# The standard hosted runner is disposable. Refuse any pre-existing app state;
# inspect only the exact file newly produced by our signed-out child.
$knownRoaming=[Environment]::GetFolderPath([Environment+SpecialFolder]::ApplicationData)
$fixtureStorage=Join-Path $knownRoaming 'Relayhush'
$fixturePreferences=Join-Path $fixtureStorage 'data/app.ron'
if(Test-Path -LiteralPath $fixtureStorage){throw 'Refusing pre-existing native app preferences on hosted runner'}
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
    [OwnWindow]::Fit($hwnd,$proc.Id)
    Start-Sleep -Seconds 2
    $r=[OwnWindow+RECT]::new(); [void][OwnWindow]::GetClientRect($hwnd,[ref]$r)
    Write-Output "NATIVE_MAIN_OWN_HWND client=$($r.R)x$($r.B)"
    $first=Join-Path $out 'windows-voice-first.png'; $colors=(Capture-Png $hwnd $proc.Id $first); if($colors -lt 24){throw "Own client did not show sufficient painted pixels: $colors"}
    # Bounded idle-only process measurements; do not sample if renderer never launched.
    Start-Sleep -Seconds 20
    $cpuCount = [Environment]::ProcessorCount; $rss=@();$private=@();$cpu=@()
    $proc.Refresh(); $lastCpu=$proc.TotalProcessorTime.TotalSeconds; $watch=[Diagnostics.Stopwatch]::StartNew(); $lastTime=$watch.Elapsed.TotalSeconds
    for($i=0;$i -lt 30;$i++){
        Start-Sleep -Seconds 1; $proc.Refresh(); if($proc.HasExited){throw 'GUI exited during idle measurement'}
        $now=$watch.Elapsed.TotalSeconds; $ticks=$proc.TotalProcessorTime.TotalSeconds
        $rss+=($proc.WorkingSet64); $private+=($proc.PrivateMemorySize64); $cpu+=(100*($ticks-$lastCpu)/($now-$lastTime)/$cpuCount)
        $lastTime=$now; $lastCpu=$ticks
    }
    $rssSorted=@($rss|Sort-Object);$privateSorted=@($private|Sort-Object);$cpuMean=($cpu|Measure-Object -Average).Average
    Write-Output "WINDOWS_IDLE_VOICE_GUI samples=30 seconds~=30 warmup=20 logical_cpus=$cpuCount ws_p95_bytes=$($rssSorted[28]) private_p95_bytes=$($privateSorted[28]) normalized_cpu_mean_pct=$([Math]::Round($cpuMean,4)) (own process; no call, game, devices)"
    # First launch may select either language; try the opposite header control if needed.
    $second=Join-Path $out 'windows-voice-language.png'
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-35),27); Start-Sleep -Milliseconds 1000
    if((Capture-Png $hwnd $proc.Id $second) -lt 24){throw 'Language interaction did not paint'}
    $changed=Changed-ClientBody $first $second
    if($changed -lt 20){
        $prefsFile=@(Get-Item -LiteralPath $fixturePreferences -ErrorAction SilentlyContinue)
        if($prefsFile.Count -eq 1){
            $prefText=[IO.File]::ReadAllText($prefsFile[0].FullName)
            if($prefText -match 'relayhush-preferences-v1' -and $prefText -match 'language\s*:\s*English'){
                Write-Output 'OWN_ENGLISH_PERSISTED_BUT_WGC_BODY_UNCHANGED'
            }
        }
        throw 'No genuine WGC central visual language transition'
    }
    if($changed -lt 20){throw 'No visible central UI language change from owned native interaction'}
    Write-Output "OWN_WGC_LANGUAGE_BODY_CHANGED pixels=$changed"
    $settings=Join-Path $out 'windows-voice-update-settings.png'
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-130),27); Start-Sleep -Milliseconds 1200
    if((Capture-Png $hwnd $proc.Id $settings) -lt 24){throw 'Settings interaction did not paint'}
    $changed=Changed-ClientBody $second $settings
    if($changed -lt 100){throw 'No visible central settings modal change from owned native interaction'}
    Write-Output "OWN_WGC_SETTINGS_BODY_CHANGED pixels=$changed"
    if(![OwnWindow]::Owned($hwnd,$proc.Id)){throw 'Refused foreign close'}; [void][OwnWindow]::PostMessage($hwnd,0x10,[IntPtr]::Zero,[IntPtr]::Zero)
    if(!$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0){throw 'Native app failed ordinary close'}
    if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ine $ExpectedDesktopSha256){throw 'Native executable changed during test'}
    $renderer = $stderr.GetAwaiter().GetResult() -split "`n" | Where-Object {$_ -match '^RELAYHUSH_RENDERER_DX12 (DiscreteGpu|IntegratedGpu|VirtualGpu|Cpu|Other)\s*$'} | Select-Object -First 1
    if(!$renderer){throw 'DX12 backend and real adapter type not proven by ordinary Main'}
    Write-Output $renderer.Trim()
    $prefsFile=@(Get-Item -LiteralPath $fixturePreferences -ErrorAction SilentlyContinue)
    if($prefsFile.Count -ne 1){throw 'Expected one fresh fixture preference file after ordinary close'}
    $prefText=[IO.File]::ReadAllText($prefsFile[0].FullName)
    if($prefText -notmatch 'relayhush-preferences-v1' -or $prefText -notmatch 'language\s*:\s*English'){throw 'Ordinary close did not persist actual English preference'}
    Write-Output 'OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS'
    $proc=[Diagnostics.Process]::Start($psi);$stderr2=$proc.StandardError.ReadToEndAsync();$stdout2=$proc.StandardOutput.ReadToEndAsync()
    $deadline=[DateTime]::UtcNow.AddSeconds(35);$hwnd=[IntPtr]::Zero
    do {$proc.Refresh();if($proc.HasExited){break};if([OwnWindow]::Owned($proc.MainWindowHandle,$proc.Id) -and $proc.MainWindowTitle -eq 'Relayhush' -and [OwnWindow]::IsWindowVisible($proc.MainWindowHandle)){$hwnd=$proc.MainWindowHandle;break};Start-Sleep -Milliseconds 250}while([DateTime]::UtcNow -lt $deadline)
    if($hwnd -eq [IntPtr]::Zero){throw 'Normal restart did not reach owned GUI'}
    [OwnWindow]::Fit($hwnd,$proc.Id);Start-Sleep -Seconds 2
    $restart=Join-Path $out 'windows-voice-restart.png'
    if((Capture-Png $hwnd $proc.Id $restart) -lt 24){throw 'Restart GUI paint missing'}
    $againstEnglish=Changed-ClientBody $second $restart
    $againstRussian=Changed-ClientBody $first $restart
    if($againstRussian -lt 20 -or $againstEnglish -ge $againstRussian){throw 'Restart central UI did not retain English compared to original Russian'}
    if(![OwnWindow]::Owned($hwnd,$proc.Id)){throw 'Refused foreign restart close'};[void][OwnWindow]::PostMessage($hwnd,0x10,[IntPtr]::Zero,[IntPtr]::Zero)
    if(!$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0){throw 'Restart failed ordinary close'}
    Write-Output "OWN_WGC_ENGLISH_RESTART_BODY_PASS diff_english=$againstEnglish diff_russian=$againstRussian"
    Write-Output 'NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)'
} finally { if($proc -and !$proc.HasExited){$proc.Kill();$proc.WaitForExit(5000)|Out-Null}; Remove-Item -LiteralPath $dir -Recurse -Force }
){throw 'Expected actual WGC GPU readback marker'}
        $colors=[int]$Matches[1];Write-Host $log
        $img=[System.Drawing.Bitmap]::new($bmp)
        try{$img.Save($path,[System.Drawing.Imaging.ImageFormat]::Png)}finally{$img.Dispose()}
        return $colors
    }finally{
        if(!$w.HasExited){$w.Kill();$w.WaitForExit(5000)|Out-Null}
        $w.Dispose()
        if(Test-Path -LiteralPath $bmp){Remove-Item -LiteralPath $bmp -Force}
    }
}

$dir = Join-Path $env:RUNNER_TEMP ('rh-native-entry-' + [Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $dir | Out-Null
if(!$CaptureDir){$CaptureDir=Join-Path $root 'entry-captures'}
$out=[IO.Path]::GetFullPath($CaptureDir)
$runnerTemp=[IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')+'\'
$defaultCapture=[IO.Path]::GetFullPath((Join-Path $root 'entry-captures'))
if($out -ine $defaultCapture -and !$out.StartsWith($runnerTemp,[StringComparison]::OrdinalIgnoreCase)){throw 'Capture directory must be private runner temp or exact fixture default'}
if(Test-Path -LiteralPath $out){throw 'Capture directory must be fresh'}
$ancestor=Split-Path -Parent $out
while(!(Test-Path -LiteralPath $ancestor)){$ancestor=Split-Path -Parent $ancestor}
if((Get-Item -LiteralPath $ancestor).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Capture ancestor is a reparse point'}
New-Item -ItemType Directory -Path $out | Out-Null
# eframe 0.31.1 resolves FOLDERID_RoamingAppData via SHGetKnownFolderPath, not APPDATA env.
# The standard hosted runner is disposable. Refuse any pre-existing app state;
# inspect only the exact file newly produced by our signed-out child.
$knownRoaming=[Environment]::GetFolderPath([Environment+SpecialFolder]::ApplicationData)
$fixtureStorage=Join-Path $knownRoaming 'Relayhush'
$fixturePreferences=Join-Path $fixtureStorage 'data/app.ron'
if(Test-Path -LiteralPath $fixtureStorage){throw 'Refusing pre-existing native app preferences on hosted runner'}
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
    [OwnWindow]::Fit($hwnd,$proc.Id)
    Start-Sleep -Seconds 2
    $r=[OwnWindow+RECT]::new(); [void][OwnWindow]::GetClientRect($hwnd,[ref]$r)
    Write-Output "NATIVE_MAIN_OWN_HWND client=$($r.R)x$($r.B)"
    $first=Join-Path $out 'windows-voice-first.png'; $colors=(Capture-Png $hwnd $proc.Id $first); if($colors -lt 24){throw "Own client did not show sufficient painted pixels: $colors"}
    # Bounded idle-only process measurements; do not sample if renderer never launched.
    Start-Sleep -Seconds 20
    $cpuCount = [Environment]::ProcessorCount; $rss=@();$private=@();$cpu=@()
    $proc.Refresh(); $lastCpu=$proc.TotalProcessorTime.TotalSeconds; $watch=[Diagnostics.Stopwatch]::StartNew(); $lastTime=$watch.Elapsed.TotalSeconds
    for($i=0;$i -lt 30;$i++){
        Start-Sleep -Seconds 1; $proc.Refresh(); if($proc.HasExited){throw 'GUI exited during idle measurement'}
        $now=$watch.Elapsed.TotalSeconds; $ticks=$proc.TotalProcessorTime.TotalSeconds
        $rss+=($proc.WorkingSet64); $private+=($proc.PrivateMemorySize64); $cpu+=(100*($ticks-$lastCpu)/($now-$lastTime)/$cpuCount)
        $lastTime=$now; $lastCpu=$ticks
    }
    $rssSorted=@($rss|Sort-Object);$privateSorted=@($private|Sort-Object);$cpuMean=($cpu|Measure-Object -Average).Average
    Write-Output "WINDOWS_IDLE_VOICE_GUI samples=30 seconds~=30 warmup=20 logical_cpus=$cpuCount ws_p95_bytes=$($rssSorted[28]) private_p95_bytes=$($privateSorted[28]) normalized_cpu_mean_pct=$([Math]::Round($cpuMean,4)) (own process; no call, game, devices)"
    # First launch may select either language; try the opposite header control if needed.
    $second=Join-Path $out 'windows-voice-language.png'
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-35),27); Start-Sleep -Milliseconds 1000
    if((Capture-Png $hwnd $proc.Id $second) -lt 24){throw 'Language interaction did not paint'}
    $changed=Changed-ClientBody $first $second
    if($changed -lt 20){
        # Inspect actual stored preferences independently before retrying.
        $prefsFile=@(Get-Item -LiteralPath $fixturePreferences -ErrorAction SilentlyContinue)
        if($prefsFile.Count -eq 1){
            $prefText=[IO.File]::ReadAllText($prefsFile[0].FullName)
            if($prefText -match 'relayhush-preferences-v1' -and $prefText -match 'language\s*:\s*English'){
                Write-Output 'OWN_ENGLISH_PERSISTED_BUT_GDI_BODY_UNCHANGED'
                throw 'Independent persistence indicates stale visual surface; WGC observation required'
            }
        }
        # Fresh profile starts Russian. Move focus through the signed-out controls;
        # never send Enter to an unknown/text field. First Tab selects first
        # focusable header control (EN); verify actual focused visual change first.
        [OwnWindow]::Key($hwnd,$proc.Id,9)
        $focus=Join-Path $out 'windows-voice-focus.png'
        if((Capture-Png $hwnd $proc.Id $focus) -lt 24){throw 'Keyboard focus capture failed'}
        # A visible focus change must occur within EN's bounded header region.
        $a=[System.Drawing.Bitmap]::new($second);$b=[System.Drawing.Bitmap]::new($focus)
        try {
            $headerChanged=0
            for($y=12;$y -lt 42;$y++){for($x=($r.R-53);$x -lt ($r.R-19);$x++){
                $p=$a.GetPixel($x,$y);$q=$b.GetPixel($x,$y)
                if(([Math]::Abs([int]$p.R-[int]$q.R)+[Math]::Abs([int]$p.G-[int]$q.G)+[Math]::Abs([int]$p.B-[int]$q.B)) -gt 30){$headerChanged++}
            }}
        }finally{$a.Dispose();$b.Dispose()}
        if($headerChanged -lt 10){throw 'No independently visible focus transition on EN; refusing keyboard activation'}
        [OwnWindow]::Key($hwnd,$proc.Id,13)
        if((Capture-Png $hwnd $proc.Id $second) -lt 24){throw 'Keyboard language interaction did not paint'}
        $changed=Changed-ClientBody $first $second
    }
    if($changed -lt 20){throw 'No visible central UI language change from owned native interaction'}
    Write-Output "OWN_LANGUAGE_BODY_CHANGED pixels=$changed"
    $settings=Join-Path $out 'windows-voice-update-settings.png'
    [OwnWindow]::Click($hwnd,$proc.Id,[int]($r.R-130),27); Start-Sleep -Milliseconds 1200
    if((Capture-Png $hwnd $proc.Id $settings) -lt 24){throw 'Settings interaction did not paint'}
    $changed=Changed-ClientBody $second $settings
    if($changed -lt 100){throw 'No visible central settings modal change from owned native interaction'}
    Write-Output "OWN_SETTINGS_BODY_CHANGED pixels=$changed"
    if(![OwnWindow]::Owned($hwnd,$proc.Id)){throw 'Refused foreign close'}; [void][OwnWindow]::PostMessage($hwnd,0x10,[IntPtr]::Zero,[IntPtr]::Zero)
    if(!$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0){throw 'Native app failed ordinary close'}
    if((Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ine $ExpectedDesktopSha256){throw 'Native executable changed during test'}
    $renderer = $stderr.GetAwaiter().GetResult() -split "`n" | Where-Object {$_ -match '^RELAYHUSH_RENDERER_DX12 (DiscreteGpu|IntegratedGpu|VirtualGpu|Cpu|Other)\s*$'} | Select-Object -First 1
    if(!$renderer){throw 'DX12 backend and real adapter type not proven by ordinary Main'}
    Write-Output $renderer.Trim()
    $prefsFile=@(Get-Item -LiteralPath $fixturePreferences -ErrorAction SilentlyContinue)
    if($prefsFile.Count -ne 1){throw 'Expected one fresh fixture preference file after ordinary close'}
    $prefText=[IO.File]::ReadAllText($prefsFile[0].FullName)
    if($prefText -notmatch 'relayhush-preferences-v1' -or $prefText -notmatch 'language\s*:\s*English'){throw 'Ordinary close did not persist actual English preference'}
    Write-Output 'OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS'
    $proc=[Diagnostics.Process]::Start($psi);$stderr2=$proc.StandardError.ReadToEndAsync();$stdout2=$proc.StandardOutput.ReadToEndAsync()
    $deadline=[DateTime]::UtcNow.AddSeconds(35);$hwnd=[IntPtr]::Zero
    do {$proc.Refresh();if($proc.HasExited){break};if([OwnWindow]::Owned($proc.MainWindowHandle,$proc.Id) -and $proc.MainWindowTitle -eq 'Relayhush' -and [OwnWindow]::IsWindowVisible($proc.MainWindowHandle)){$hwnd=$proc.MainWindowHandle;break};Start-Sleep -Milliseconds 250}while([DateTime]::UtcNow -lt $deadline)
    if($hwnd -eq [IntPtr]::Zero){throw 'Normal restart did not reach owned GUI'}
    [OwnWindow]::Fit($hwnd,$proc.Id);Start-Sleep -Seconds 2
    $restart=Join-Path $out 'windows-voice-restart.png'
    if((Capture-Png $hwnd $proc.Id $restart) -lt 24){throw 'Restart GUI paint missing'}
    $againstEnglish=Changed-ClientBody $second $restart
    $againstRussian=Changed-ClientBody $first $restart
    if($againstRussian -lt 20 -or $againstEnglish -ge $againstRussian){throw 'Restart central UI did not retain English compared to original Russian'}
    if(![OwnWindow]::Owned($hwnd,$proc.Id)){throw 'Refused foreign restart close'};[void][OwnWindow]::PostMessage($hwnd,0x10,[IntPtr]::Zero,[IntPtr]::Zero)
    if(!$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0){throw 'Restart failed ordinary close'}
    Write-Output "OWN_ENGLISH_RESTART_BODY_PASS diff_english=$againstEnglish diff_russian=$againstRussian"
    Write-Output 'NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)'
} finally { if($proc -and !$proc.HasExited){$proc.Kill();$proc.WaitForExit(5000)|Out-Null}; Remove-Item -LiteralPath $dir -Recurse -Force }
