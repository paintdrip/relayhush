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
using System.Collections.Generic;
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
    delegate bool ChildVisitor(IntPtr h,IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent,ChildVisitor visit,IntPtr data);
    [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr child);
    [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent,IntPtr child);
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW",CharSet=CharSet.Unicode)] static extern IntPtr SetText(IntPtr h,uint msg,UIntPtr w,[MarshalAs(UnmanagedType.LPWStr)] string text,uint flags,uint timeout,out UIntPtr result);
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW",CharSet=CharSet.Unicode)] static extern IntPtr GetText(IntPtr h,uint msg,UIntPtr w,StringBuilder text,uint flags,uint timeout,out UIntPtr result);
    [DllImport("user32.dll",EntryPoint="SendMessageTimeoutW")] static extern IntPtr QueryTextLength(IntPtr h,uint msg,UIntPtr w,IntPtr l,uint flags,uint timeout,out UIntPtr result);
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
    // Microsoft documents filename AutomationId 1148; it is also the
    // standard cmb13 native filename combo. Never pick an arbitrary Edit.
    // Old CDM_SETCONTROLTEXT is not guaranteed for modern IFileDialog.
    static List<IntPtr> FilenameHosts(IntPtr dlg,int pid){
        var result=new List<IntPtr>();
        EnumChildWindows(dlg,(child,data)=>{
            if(Child(child,dlg,pid)&&GetDlgCtrlID(child)==1148){
                string cls=Class(child);
                if(cls=="Edit"||cls=="ComboBox"||cls=="ComboBoxEx32")result.Add(child);
            }
            return true;
        },IntPtr.Zero);
        return result;
    }
    static bool ExactFilenameChild(IntPtr edit,IntPtr host,IntPtr dlg,IntPtr app,int pid,string title){
        return Exact(dlg,app,pid,title)&&Child(host,dlg,pid)&&GetDlgCtrlID(host)==1148&&
            Child(edit,dlg,pid)&&Class(edit)=="Edit"&&IsWindowVisible(edit)&&IsWindowEnabled(edit)&&
            (edit==host||((Class(host)=="ComboBox"||Class(host)=="ComboBoxEx32")&&IsChild(host,edit)));
    }
    public static string WriteKnownFilename(IntPtr dlg,IntPtr app,int pid,string title,string value){
        // Bounded synthetic path only, never emit path contents. No WM_USER
        // messages, no broad SendKeys, no cross-scope or name-based edit guess.
        if(String.IsNullOrEmpty(value)||value.Length>512||!System.IO.Path.IsPathRooted(value)||System.IO.Path.GetFileName(value)!="paperclip-selection.png"||!Exact(dlg,app,pid,title))return "REFUSED_SCOPE_OR_PATH";
        var hosts=FilenameHosts(dlg,pid);
        if(hosts.Count==0)return "ID1148_MISSING";
        if(hosts.Count!=1)return "ID1148_AMBIGUOUS";
        IntPtr host=hosts[0];var edits=new List<IntPtr>();
        if(Class(host)=="Edit")edits.Add(host);
        else EnumChildWindows(host,(child,data)=>{
            if(Child(child,dlg,pid)&&IsChild(host,child)&&Class(child)=="Edit"&&IsWindowVisible(child)&&IsWindowEnabled(child))edits.Add(child);
            return true;
        },IntPtr.Zero);
        if(edits.Count==0)return "EDIT_MISSING";
        if(edits.Count!=1)return "EDIT_AMBIGUOUS";
        IntPtr edit=edits[0];
        if(!ExactFilenameChild(edit,host,dlg,app,pid,title))return "EDIT_SCOPE_CHANGED";
        const uint flags=3; // SMTO_BLOCK | SMTO_ABORTIFHUNG
        UIntPtr result;
        // Standard system messages below WM_USER are marshalled by User32.
        if(SetText(edit,0x000C,UIntPtr.Zero,value,flags,1500,out result)==IntPtr.Zero||result==UIntPtr.Zero)return "SETTEXT_REFUSED";
        if(!ExactFilenameChild(edit,host,dlg,app,pid,title))return "AFTER_WRITE_SCOPE_CHANGED";
        if(QueryTextLength(edit,0x000E,UIntPtr.Zero,IntPtr.Zero,flags,1500,out result)==IntPtr.Zero||result.ToUInt64()!=(ulong)value.Length)return "READBACK_LENGTH_MISMATCH";
        var readback=new StringBuilder(value.Length+1);
        if(!ExactFilenameChild(edit,host,dlg,app,pid,title))return "BEFORE_READ_SCOPE_CHANGED";
        if(GetText(edit,0x000D,new UIntPtr((uint)readback.Capacity),readback,flags,1500,out result)==IntPtr.Zero||result.ToUInt64()!=(ulong)value.Length||!String.Equals(readback.ToString(),value,StringComparison.OrdinalIgnoreCase))return "READBACK_MISMATCH";
        return ExactFilenameChild(edit,host,dlg,app,pid,title)?"OK":"AFTER_READ_SCOPE_CHANGED";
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
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_DIALOG_OWNED_EXACT'
    $dlg
  }
  function Set-OwnedPaperclipFileName([IntPtr]$dlg,[string]$knownPath) {
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused filename input outside exact owned dialog'}
    $expectedPath=[IO.Path]::GetFullPath((Join-Path $fixture 'paperclip-selection.png'))
    if($knownPath -ine $expectedPath -or !(Test-Path -LiteralPath $knownPath -PathType Leaf) -or ([IO.File]::GetAttributes($knownPath) -band [IO.FileAttributes]::ReparsePoint)){throw 'Refused foreign or redirected synthetic filename'}
    # The official UI Automation File Open example identifies filename by
    # AutomationId 1148, rather than localization/unnamed nested Edit caption.
    # https://learn.microsoft.com/windows/apps/dev-tools/winapp-cli/ui-automation
    # https://learn.microsoft.com/dotnet/api/system.windows.automation.valuepattern.setvalue
    $root=[System.Windows.Automation.AutomationElement]::FromHandle($dlg)
    if($root.Current.ProcessId -ne $p.Id -or $root.Current.Name -cne $dialogTitle -or [IntPtr]::new($root.Current.NativeWindowHandle) -ne $dlg){throw 'UIA and exact dialog identity disagree'}
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_ROOT_CONFIRMED'
    $scope=[System.Windows.Automation.TreeScope]::Descendants
    $idCondition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::AutomationIdProperty,'1148')
    $editType=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Edit)
    $until=(Get-Date).AddSeconds(6);$candidate=$null;$route='NONE'
    do {
      if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Lost ownership of exact dialog during filename lookup'}
      try {
        $ids=@($root.FindAll($scope,$idCondition)|Where-Object {$_.Current.ProcessId -eq $p.Id})
        $edits=@($ids|Where-Object {$_.Current.ControlType.ProgrammaticName -ceq 'ControlType.Edit'})
        $combos=@($ids|Where-Object {$_.Current.ControlType.ProgrammaticName -ceq 'ControlType.ComboBox'})
        if($edits.Count -gt 1 -or $combos.Count -gt 1){Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_ID1148_AMBIGUOUS';throw 'Ambiguous exact filename AutomationId'}
        if($edits.Count -eq 1){$candidate=$edits[0];$route='EDIT'}
        elseif($combos.Count -eq 1){
          $childEdits=@($combos[0].FindAll($scope,$editType)|Where-Object {$_.Current.ProcessId -eq $p.Id})
          if($childEdits.Count -gt 1){Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_COMBO_EDIT_AMBIGUOUS';throw 'Exact filename combo child is ambiguous'}
          if($childEdits.Count -eq 1){$candidate=$childEdits[0];$route='COMBO_EDIT'}
          else{$candidate=$combos[0];$route='COMBO'}
        }
      }catch [System.Windows.Automation.ElementNotAvailableException]{$candidate=$null;$route='NONE'}
      if($null -eq $candidate){Start-Sleep -Milliseconds 100}
    }while($null -eq $candidate -and (Get-Date) -lt $until)
    if($null -eq $candidate){Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_ID1148_MISSING'}
    else{
      Write-Host ('WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_ID1148_'+$route)
      $eh=[IntPtr]::new($candidate.Current.NativeWindowHandle);$value=$null
      if($candidate.Current.ProcessId -ne $p.Id -or ($eh -ne [IntPtr]::Zero -and ![RelayPaperclipDialog]::Child($eh,$dlg,$p.Id))){throw 'Refused filename control outside exact dialog'}
      if($candidate.Current.IsOffscreen -or !$candidate.Current.IsEnabled -or !$candidate.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$value) -or $null -eq $value -or $value.Current.IsReadOnly){
        Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_VALUE_UNAVAILABLE'
      }else{
        if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused lost-dialog filename input'}
        $set=$false
        try{$value.SetValue($knownPath);$set=$true}catch{Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_VALUE_REFUSED'}
        if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Lost ownership after exact UIA filename input'}
        if($set){
          try{
            if($value.Current.Value -ieq $knownPath){Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_EXACT_READBACK';return}
          }catch [System.Windows.Automation.ElementNotAvailableException]{}
          Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_READBACK_MISMATCH'
        }
      }
    }
    # Only the exact native 1148 host + one Edit child can be targeted when
    # the exact UIA route is unavailable. The verified same synthetic path is
    # the sole value written, using bounded standard Win32 text messages.
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused native filename fallback outside exact dialog'}
    $native=[RelayPaperclipDialog]::WriteKnownFilename($dlg,$h,$p.Id,$dialogTitle,$knownPath)
    $allowed=@('REFUSED_SCOPE_OR_PATH','ID1148_MISSING','ID1148_AMBIGUOUS','EDIT_MISSING','EDIT_AMBIGUOUS','EDIT_SCOPE_CHANGED','SETTEXT_REFUSED','AFTER_WRITE_SCOPE_CHANGED','READBACK_LENGTH_MISMATCH','BEFORE_READ_SCOPE_CHANGED','READBACK_MISMATCH','AFTER_READ_SCOPE_CHANGED','OK')
    if($native -cnotin $allowed){throw 'Invalid native filename disposition'}
    Write-Host ('WINDOWS_GPUI_PAPERCLIP_FILENAME_NATIVE_'+$native)
    if($native -cne 'OK'){throw 'Verified exact native filename fallback failed closed'}
  }
  function Complete-OwnedPaperclipDialog([IntPtr]$dlg,[bool]$accept) {
    if(![RelayPaperclipDialog]::ClickButton($dlg,$h,$p.Id,$dialogTitle,$accept)){throw 'Verified real Open or Cancel native button could not be activated'}
    if($accept){Write-Host 'WINDOWS_GPUI_PAPERCLIP_DIALOG_OPEN_ACTIVATED'}else{Write-Host 'WINDOWS_GPUI_PAPERCLIP_DIALOG_CANCEL_ACTIVATED'}
    $until=(Get-Date).AddSeconds(14);$closed=$false
    do {
      if($p.HasExited){throw 'Owned client exited during dialog completion'}
      $closed=[RelayPaperclipDialog]::Closed($dlg,$h,$p.Id)
      if(!$closed){Start-Sleep -Milliseconds 125}
    }while(!$closed -and (Get-Date) -lt $until)
    if(!$closed){throw 'Native dialog did not close back to exact member foreground'}
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_DIALOG_RETURNED_TO_OWNER'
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
    $stage='file-preview-dialog-open'
    $dlg=Open-OwnedPaperclipDialog
    $stage='file-preview-select'
    Set-OwnedPaperclipFileName $dlg $knownPath
    $stage='file-preview-open-button'
    Complete-OwnedPaperclipDialog $dlg $true
    $stage='file-preview-paint'
    Confirm-SyntheticImagePreview -FromPicker;Assert-RoomUnchanged $baseline
    $stage='file-preview-cancel'
    ClickOwn 'Отмена' 'ControlType.Button';Wait-PaperclipReady;Assert-RoomUnchanged $baseline
    Write-Host 'WINDOWS_GPUI_PAPERCLIP_FILE_SELECTION_PREVIEW_CANCEL_NO_SEND'
    # Reopen the real picker, select the same PNG, then send exactly once.
    $stage='file-send-dialog-open'
    $dlg=Open-OwnedPaperclipDialog
    $stage='file-send-select'
    Set-OwnedPaperclipFileName $dlg $knownPath
    $stage='file-send-open-button'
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
