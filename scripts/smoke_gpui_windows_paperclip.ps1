# Loaded only by the explicit independent, disposable ordinary GPUI smoke.
# No production hook, no clipboard image input, file/camera library or artifact.
function Test-OwnedAttachmentPaperclip {
  if(!$VerifyChatPaperclip -or !$ServerExecutable -or $env:GITHUB_ACTIONS -cne 'true' -or [Threading.Thread]::CurrentThread.GetApartmentState().ToString() -cne 'STA'){throw 'Refused non-disposable paperclip probe'}
  # The Common Item Dialog is in-process; restrict all actions to the exact
  # app HWND/PID, foreground dialog class/title and direct owner relationship.
  # Official IModalWindow::Show, GetWindow(GW_OWNER), GetAncestor(GA_ROOTOWNER):
  # https://learn.microsoft.com/windows/win32/api/shobjidl_core/nf-shobjidl_core-imodalwindow-show
  # https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getwindow
  # https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getancestor
  Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class RelayPaperclipDialog {
    [StructLayout(LayoutKind.Sequential)] struct Pos {public int x,y;}
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
    [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h,uint command);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder b,int n);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder b,int n);
    [DllImport("user32.dll")] static extern IntPtr GetDlgItem(IntPtr h,int id);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h,uint message,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Pos p);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x,int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags,uint x,uint y,uint data,UIntPtr info);
    static bool Pid(IntPtr h,int expected){uint pid;return h!=IntPtr.Zero && GetWindowThreadProcessId(h,out pid)!=0 && pid==(uint)expected;}
    static string Title(IntPtr h){var b=new StringBuilder(160);GetWindowText(h,b,b.Capacity);return b.ToString();}
    static string Class(IntPtr h){var b=new StringBuilder(64);GetClassName(h,b,b.Capacity);return b.ToString();}
    static bool ExactApp(IntPtr app,int pid){return Pid(app,pid)&&IsWindowVisible(app)&&Title(app)=="Relayhush";}
    public static bool AppForeground(IntPtr app,int pid){return ExactApp(app,pid)&&GetForegroundWindow()==app;}
    public static bool ClickApp(IntPtr app,int pid,int x,int y){
        if(!AppForeground(app,pid))return false;
        IntPtr at=WindowFromPoint(new Pos{x=x,y=y});
        if(!Pid(at,pid)||GetAncestor(at,2)!=app||!SetCursorPos(x,y)||!AppForeground(app,pid)||WindowFromPoint(new Pos{x=x,y=y})!=at)return false;
        mouse_event(2,0,0,0,UIntPtr.Zero);mouse_event(4,0,0,0,UIntPtr.Zero);return true;
    }
    public static bool Exact(IntPtr dlg,IntPtr app,int pid,string title){
        // Never inspect names of other processes or arbitrary same-PID HWNDs.
        return ExactApp(app,pid)&&dlg!=app&&Pid(dlg,pid)&&IsWindowVisible(dlg)&&GetForegroundWindow()==dlg&&GetWindow(dlg,4)==app&&GetAncestor(dlg,3)==app&&Class(dlg)=="#32770"&&Title(dlg)==title;
    }
    public static IntPtr Find(IntPtr app,int pid,string title){IntPtr dlg=GetForegroundWindow();return Exact(dlg,app,pid,title)?dlg:IntPtr.Zero;}
    public static bool Child(IntPtr child,IntPtr dlg,int pid){return Pid(child,pid)&&child!=dlg&&GetAncestor(child,2)==dlg;}
    public static bool ClickButton(IntPtr dlg,IntPtr app,int pid,string title,bool accept){
        if(!Exact(dlg,app,pid,title))return false;
        // Same native Open ID and verified label as native_picker_lab. Cancel
        // is the standard IDCANCEL; no global SendKeys or arbitrary HWND.
        IntPtr button=GetDlgItem(dlg,accept?1:2);
        if(!Child(button,dlg,pid)||!IsWindowVisible(button)||!IsWindowEnabled(button)||Class(button)!="Button")return false;
        if(!String.Equals(Title(button).Replace("&",""),accept?"Open":"Cancel",StringComparison.OrdinalIgnoreCase)||!Exact(dlg,app,pid,title))return false;
        return PostMessage(button,0x00F5,IntPtr.Zero,IntPtr.Zero); // BM_CLICK
    }
    public static bool Closed(IntPtr dlg,IntPtr app,int pid){return (!IsWindow(dlg)||!IsWindowVisible(dlg))&&AppForeground(app,pid);}
}
'@
  $dialogTitle='Выберите PNG-изображение'
  function Open-OwnedPaperclipDialog {
    Assert-NoLegacyChatActions
    $controls=@(Get-OwnedExactControls 'Прикрепить изображение' 'ControlType.Button')
    if($controls.Count -ne 1){throw 'Paperclip is not unique in actual owned composer'}
    $rect=$controls[0].Current.BoundingRectangle
    if($rect.IsEmpty -or $controls[0].Current.IsOffscreen -or !$controls[0].Current.IsEnabled -or !$controls[0].Current.IsKeyboardFocusable){throw 'Actual paperclip is not presently actionable'}
    if(![RelayPaperclipDialog]::ClickApp($h,$p.Id,[int]($rect.Left+$rect.Width/2),[int]($rect.Top+$rect.Height/2))){throw 'Refused paperclip click outside exact foreground app'}
    $until=(Get-Date).AddSeconds(14);$dlg=[IntPtr]::Zero
    do {
      if($p.HasExited){throw 'Owned client exited before native file dialog'}
      $dlg=[RelayPaperclipDialog]::Find($h,$p.Id,$dialogTitle)
      if($dlg -eq [IntPtr]::Zero){Start-Sleep -Milliseconds 125}
    }while($dlg -eq [IntPtr]::Zero -and (Get-Date) -lt $until)
    if($dlg -eq [IntPtr]::Zero){throw 'Exact owned foreground native file dialog did not appear'}
    $dlg
  }
  function Set-OwnedPaperclipFileName([IntPtr]$dlg,[string]$knownPath) {
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused filename input outside exact owned dialog'}
    # Real system UIA ValuePattern of File name, no runtime hooks and no global
    # clipboard/typing. A standard Common Item Dialog may expose the edit
    # directly, or inside its one named File name combo box.
    # https://learn.microsoft.com/dotnet/api/system.windows.automation.valuepattern.setvalue
    $root=[System.Windows.Automation.AutomationElement]::FromHandle($dlg)
    if($root.Current.ProcessId -ne $p.Id -or $root.Current.Name -cne $dialogTitle -or [IntPtr]::new($root.Current.NativeWindowHandle) -ne $dlg){throw 'UIA and exact dialog identity disagree'}
    $editType=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
    $comboType=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::ComboBox)
    $scope=[System.Windows.Automation.TreeScope]::Descendants
    $names=@('File name:','File name') # standard en-US windows-2022 system UI, not app language
    $until=(Get-Date).AddSeconds(8);$edits=@()
    do {
      if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Lost ownership of exact dialog before filename selection'}
      try {
        $edits=@($root.FindAll($scope,$editType)|Where-Object {$_.Current.ProcessId -eq $p.Id -and $_.Current.Name -cin $names})
        if($edits.Count -eq 0){
          $combos=@($root.FindAll($scope,$comboType)|Where-Object {$_.Current.ProcessId -eq $p.Id -and $_.Current.Name -cin $names})
          if($combos.Count -eq 1){$edits=@($combos[0].FindAll($scope,$editType)|Where-Object {$_.Current.ProcessId -eq $p.Id})}
          elseif($combos.Count -gt 1){throw 'Native filename combo is ambiguous'}
        }
      }catch [System.Windows.Automation.ElementNotAvailableException]{$edits=@()}
      if($edits.Count -gt 1){throw 'Native filename control is ambiguous'}
      if($edits.Count -eq 0){Start-Sleep -Milliseconds 100}
    }while($edits.Count -eq 0 -and (Get-Date) -lt $until)
    if($edits.Count -ne 1){throw 'Exact native File name edit not found'}
    $edit=$edits[0];$eh=[IntPtr]::new($edit.Current.NativeWindowHandle);$value=$null
    if($edit.Current.ProcessId -ne $p.Id -or $edit.Current.IsOffscreen -or !$edit.Current.IsEnabled -or ($eh -ne [IntPtr]::Zero -and ![RelayPaperclipDialog]::Child($eh,$dlg,$p.Id)) -or !$edit.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$value) -or $null -eq $value -or $value.Current.IsReadOnly){throw 'Exact native File name edit is not safely writable'}
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused lost-dialog filename input'}
    try{$value.SetValue($knownPath)}catch{throw 'Native file name value could not be set in the verified dialog'}
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle) -or $value.Current.Value -ine $knownPath){throw 'The exact private synthetic filename was not accepted by its own dialog'}
  }
  function Complete-OwnedPaperclipDialog([IntPtr]$dlg,[bool]$accept) {
    if(![RelayPaperclipDialog]::ClickButton($dlg,$h,$p.Id,$dialogTitle,$accept)){throw 'Verified real Open or Cancel native button could not be activated'}
    $until=(Get-Date).AddSeconds(14);$closed=$false
    do {
      if($p.HasExited){throw 'Owned client exited during dialog completion'}
      $closed=[RelayPaperclipDialog]::Closed($dlg,$h,$p.Id)
      if(!$closed){Start-Sleep -Milliseconds 125}
    }while(!$closed -and (Get-Date) -lt $until)
    if(!$closed){throw 'Native dialog did not close back to exact member foreground'}
  }
  function Wait-PaperclipReady {
    Wait-NoAttachmentPreview
    $until=(Get-Date).AddSeconds(10);$ready=$false
    do {
      if($p.HasExited -or ![RelayPaperclipDialog]::AppForeground($h,$p.Id)){throw 'Lost exact app after paperclip action'}
      $controls=@(Get-OwnedExactControls 'Прикрепить изображение' 'ControlType.Button')
      $ready=$controls.Count -eq 1 -and $controls[0].Current.IsEnabled -and $controls[0].Current.IsKeyboardFocusable -and @(Get-OwnedExactControls 'Готовим предпросмотр…' '').Count -eq 0
      if(!$ready){Start-Sleep -Milliseconds 100}
    }while(!$ready -and (Get-Date) -lt $until)
    if(!$ready){throw 'Paperclip fixture did not return to idle state'}
    foreach($notice in @('PNG слишком большой (8 МБ, до 4096 px и 12 Мп)','Выберите корректное статическое PNG-изображение','Не удалось прочитать PNG или буфер обмена')){
      if(@(Get-OwnedExactControls $notice '').Count){throw 'File dialog/preview cancellation or valid send produced an image error'}
    }
  }
  function Assert-UploadedPaperclipPixels([long[]]$baseline,[System.Drawing.Bitmap]$expected) {
    $rows=@(Get-PrivateAttachmentRows);$added=@($rows|Where-Object {$_.id -notin $baseline})
    if($rows.Count -ne $baseline.Count+1 -or $added.Count -ne 1){throw 'Expected exactly one new synthetic attachment row before readback'}
    $row=$added[0];$id=[long]$row.id
    if($id -le 0 -or $row.name -cne 'Rook' -or $row.text -cne '' -or $null -eq $row.image -or $row.image.width -ne 16 -or $row.image.height -ne 12){throw 'Unexpected synthetic file attachment metadata'}
    # Only the previously verified loopback server and authenticated fixture
    # member, exact known numeric ID, no redirects. Response bytes remain in
    # memory; compare all decoded pixels, never print the bytes, a path or a token.
    try{
      $response=Invoke-WebRequest -Uri ($addr+$path+'/messages/'+$id+'/image') -NoProxy -MaximumRedirection 0 -TimeoutSec 4 -Headers @{Authorization='Bearer '+$owner}
      if($response.StatusCode -ne 200 -or ($response.Headers['Content-Type'] -join '') -cne 'image/png' -or ($response.Headers['Cache-Control'] -join '') -notmatch '(^|[, ]+)no-store($|[, ]+)' -or $response.Content -isnot [byte[]]){throw 'Unexpected private PNG response contract'}
      [byte[]]$bytes=$response.Content
      if($bytes.Length -le 8 -or $bytes.Length -gt 8388608 -or $bytes.Length -ne [long]$row.image.bytes){throw 'Private PNG byte count disagrees with metadata'}
      $stream=[IO.MemoryStream]::new($bytes,$false)
      try{
        $decoded=[System.Drawing.Image]::FromStream($stream,$false,$true)
        try{
          $actual=[System.Drawing.Bitmap]::new($decoded)
          try{
            if($actual.Width -ne $expected.Width -or $actual.Height -ne $expected.Height){throw 'Unexpected canonical PNG dimensions'}
            for($y=0;$y -lt $expected.Height;$y++){for($x=0;$x -lt $expected.Width;$x++){
              if($actual.GetPixel($x,$y).ToArgb() -ne $expected.GetPixel($x,$y).ToArgb()){throw 'Canonical attachment pixel mismatch'}
            }}
          }finally{$actual.Dispose()}
        }finally{$decoded.Dispose()}
      }finally{$stream.Dispose()}
    }catch{throw 'Authenticated synthetic paperclip PNG readback failed exact byte/metadata/pixel checks'}
    $after=@($rows|ForEach-Object {[long]$_.id}|Sort-Object)
    Assert-RoomUnchanged $after
  }
  Assert-NoLegacyChatActions
  $bitmap=[System.Drawing.Bitmap]::new(16,12,[System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
  $png=Join-Path $fixture 'paperclip-selection.png'
  if(Test-Path -LiteralPath $png){$bitmap.Dispose();throw 'Refused pre-existing private picker file'}
  $stage='synthetic-raster'
  try{
    for($y=0;$y -lt 12;$y++){for($x=0;$x -lt 16;$x++){
      $color=if($x -lt 8){[System.Drawing.Color]::FromArgb(216,49,157)}else{[System.Drawing.Color]::FromArgb(43,167,90)}
      $bitmap.SetPixel($x,$y,$color)
    }}
    $bitmap.Save($png,[System.Drawing.Imaging.ImageFormat]::Png)
    $knownPath=[IO.Path]::GetFullPath($png);$fileHash=(Get-FileHash -LiteralPath $knownPath -Algorithm SHA256).Hash
    $baseline=@(Get-RoomSnapshot)
    # First exercise the real native file dialog cancellation (no selection).
    $stage='dialog-cancel-open'
    $dlg=Open-OwnedPaperclipDialog
    Assert-RoomUnchanged $baseline
    $stage='dialog-cancel-completion'
    Complete-OwnedPaperclipDialog $dlg $false
    Wait-PaperclipReady;Assert-RoomUnchanged $baseline
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_NATIVE_DIALOG_CANCEL_NO_SEND'
    # Then select the private PNG through the real native File name control;
    # observing the actual painted local preview must not create a server row.
    $stage='file-preview-select'
    $dlg=Open-OwnedPaperclipDialog
    Set-OwnedPaperclipFileName $dlg $knownPath
    Complete-OwnedPaperclipDialog $dlg $true
    $stage='file-preview-paint'
    Confirm-SyntheticImagePreview -FromPicker;Assert-RoomUnchanged $baseline
    $stage='file-preview-cancel'
    ClickOwn 'Отмена' 'ControlType.Button';Wait-PaperclipReady;Assert-RoomUnchanged $baseline
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILE_SELECTION_PREVIEW_CANCEL_NO_SEND'
    # Reopen the real picker, select the same PNG, then send exactly once.
    $stage='file-send-select'
    $dlg=Open-OwnedPaperclipDialog
    Set-OwnedPaperclipFileName $dlg $knownPath
    Complete-OwnedPaperclipDialog $dlg $true
    $stage='file-send-paint'
    Confirm-SyntheticImagePreview -FromPicker;Assert-RoomUnchanged $baseline
    $stage='file-send-one-row'
    ClickOwn 'Отправить изображение' 'ControlType.Button'
    Assert-ExactlyOneNewMessage $baseline 'image';Wait-PaperclipReady
    $stage='canonical-pixel-readback'
    Assert-UploadedPaperclipPixels $baseline $bitmap
    if((Get-FileHash -LiteralPath $knownPath -Algorithm SHA256).Hash -cne $fileHash){throw 'Original private synthetic PNG changed'}
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_EXPLICIT_SEND_EXACTLY_ONE_AND_CANONICAL_PIXELS'
  }catch{
    # Library/UIA exceptions may contain a private path; use fixed stages only.
    throw ('WINDOWS_GPUI_PAPERCLIP_STAGE_FAILED '+$stage)
  }finally{
    $bitmap.Dispose()
    if(Test-Path -LiteralPath $png -PathType Leaf){Remove-Item -LiteralPath $png -Force}
  }
}
