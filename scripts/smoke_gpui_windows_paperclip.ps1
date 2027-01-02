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
    public sealed class FilenameProbe {
        public string Status = "REFUSED_SCOPE_OR_PATH", Route = "NONE";
        public int HostCount, EditHosts, ComboHosts, ComboExHosts, OtherHosts, DistinctEdits;
    }
    sealed class Resolution {
        public readonly FilenameProbe Probe = new FilenameProbe();
        public readonly List<IntPtr> Hosts = new List<IntPtr>();
        public IntPtr Edit = IntPtr.Zero;
    }
    const int MaxHosts=32, MaxChildren=1024, MaxEdits=16;
    // Each verified exact-ID host must independently resolve to exactly one
    // nonzero edit, and every host must agree on the very same HWND. Nested
    // duplicate ID1148 hosts are legitimate; unrelated edits are not.
    public static IntPtr ConvergedUniqueEdit(IntPtr[][] candidates){
        if(candidates==null||candidates.Length==0)return IntPtr.Zero;
        IntPtr agreed=IntPtr.Zero;
        foreach(var list in candidates){
            if(list==null||list.Length!=1||list[0]==IntPtr.Zero)return IntPtr.Zero;
            if(agreed!=IntPtr.Zero&&agreed!=list[0])return IntPtr.Zero;
            agreed=list[0];
        }
        return agreed;
    }
    // Pure .NET preflight; never invokes Win32. The real hosted dialog still
    // proves that the same rule recognizes its exact native controls.
    public static bool ConvergenceSelfTest(){
        var a=new IntPtr(21);var b=new IntPtr(22);var z=IntPtr.Zero;
        return ConvergedUniqueEdit(new[]{new[]{a}})==a&&
            ConvergedUniqueEdit(new[]{new[]{a},new[]{a},new[]{a}})==a&&
            ConvergedUniqueEdit(new[]{new[]{a},new[]{b}})==z&&
            ConvergedUniqueEdit(new[]{new[]{a,b},new[]{a}})==z&&
            ConvergedUniqueEdit(new[]{new[]{a},new IntPtr[0]})==z&&
            ConvergedUniqueEdit(new[]{new[]{z},new[]{a}})==z&&
            ConvergedUniqueEdit(new IntPtr[0][])==z&&ConvergedUniqueEdit(null)==z;
    }
    static bool ExactFilenameChild(IntPtr edit,IntPtr host,IntPtr dlg,IntPtr app,int pid,string title){
        return Exact(dlg,app,pid,title)&&Child(host,dlg,pid)&&GetDlgCtrlID(host)==1148&&IsWindowVisible(host)&&IsWindowEnabled(host)&&
            Child(edit,dlg,pid)&&Class(edit)=="Edit"&&IsWindowVisible(edit)&&IsWindowEnabled(edit)&&
            (edit==host||((Class(host)=="ComboBox"||Class(host)=="ComboBoxEx32")&&IsChild(host,edit)));
    }
    static Resolution ResolveFilename(IntPtr dlg,IntPtr app,int pid,string title){
        var r=new Resolution();
        if(!Exact(dlg,app,pid,title))return r;
        int scanned=0;bool limit=false;
        EnumChildWindows(dlg,(child,data)=>{
            if(++scanned>MaxChildren){limit=true;return false;}
            if(Child(child,dlg,pid)&&GetDlgCtrlID(child)==1148){
                if(r.Hosts.Count>=MaxHosts){limit=true;return false;}
                r.Hosts.Add(child);
            }
            return true;
        },IntPtr.Zero);
        r.Probe.HostCount=r.Hosts.Count;
        if(limit){r.Probe.Status="HOST_COUNT_LIMIT";return r;}
        if(r.Hosts.Count==0){r.Probe.Status="ID1148_MISSING";return r;}
        var candidates=new List<IntPtr[]>();var distinct=new HashSet<IntPtr>();
        bool invalidHost=false,missing=false,ambiguous=false,editLimit=false;
        foreach(IntPtr host in r.Hosts){
            if(!Exact(dlg,app,pid,title)||!Child(host,dlg,pid)||GetDlgCtrlID(host)!=1148||!IsWindowVisible(host)||!IsWindowEnabled(host)){
                invalidHost=true;continue;
            }
            string cls=Class(host);var edits=new List<IntPtr>();
            if(cls=="Edit"){r.Probe.EditHosts++;edits.Add(host);}
            else if(cls=="ComboBox"||cls=="ComboBoxEx32"){
                if(cls=="ComboBox")r.Probe.ComboHosts++;else r.Probe.ComboExHosts++;
                scanned=0;bool childLimit=false;
                EnumChildWindows(host,(child,data)=>{
                    if(++scanned>MaxChildren){childLimit=true;return false;}
                    if(Child(child,dlg,pid)&&IsChild(host,child)&&Class(child)=="Edit"&&IsWindowVisible(child)&&IsWindowEnabled(child)){
                        if(edits.Count>=MaxEdits){childLimit=true;return false;}
                        edits.Add(child);
                    }
                    return true;
                },IntPtr.Zero);
                if(childLimit)editLimit=true;
            }else{r.Probe.OtherHosts++;continue;}
            if(edits.Count==0)missing=true;
            if(edits.Count>1)ambiguous=true;
            foreach(IntPtr e in edits){
                distinct.Add(e);
                if(!ExactFilenameChild(e,host,dlg,app,pid,title))invalidHost=true;
            }
            candidates.Add(edits.ToArray());
        }
        r.Probe.DistinctEdits=distinct.Count;
        if(!Exact(dlg,app,pid,title)||invalidHost){r.Probe.Status="EDIT_SCOPE_CHANGED";return r;}
        if(editLimit){r.Probe.Status="EDIT_COUNT_LIMIT";return r;}
        if(r.Probe.OtherHosts!=0){r.Probe.Status="ID1148_CLASS_UNSUPPORTED";return r;}
        if(missing){r.Probe.Status="EDIT_MISSING";return r;}
        if(ambiguous){r.Probe.Status="EDIT_AMBIGUOUS";return r;}
        if(candidates.Count!=r.Hosts.Count||(r.Edit=ConvergedUniqueEdit(candidates.ToArray()))==IntPtr.Zero){r.Probe.Status="ID1148_AMBIGUOUS";return r;}
        r.Probe.Route=r.Hosts.Count==1?"SINGLE":"CONVERGED";
        r.Probe.Status="READY";
        return r;
    }
    static bool RevalidateFilename(Resolution prior,IntPtr dlg,IntPtr app,int pid,string title){
        // Re-enumerate the entire bounded dialog before every input/readback
        // phase. No stale HWND, newly divergent candidate or different host
        // set can inherit the earlier proof.
        var current=ResolveFilename(dlg,app,pid,title);
        return current.Probe.Status=="READY"&&prior.Edit!=IntPtr.Zero&&current.Edit==prior.Edit&&
            new HashSet<IntPtr>(prior.Hosts).SetEquals(current.Hosts)&&Exact(dlg,app,pid,title);
    }
    public static FilenameProbe WriteKnownFilename(IntPtr dlg,IntPtr app,int pid,string title,string value){
        // Bounded synthetic path only, never emit path contents. No WM_USER
        // messages, no broad SendKeys, no cross-scope or name-based edit guess.
        if(String.IsNullOrEmpty(value)||value.Length>512||!System.IO.Path.IsPathRooted(value)||System.IO.Path.GetFileName(value)!="paperclip-selection.png"||!Exact(dlg,app,pid,title))return new FilenameProbe();
        var resolved=ResolveFilename(dlg,app,pid,title);var probe=resolved.Probe;
        if(probe.Status!="READY")return probe;
        IntPtr edit=resolved.Edit;
        if(!RevalidateFilename(resolved,dlg,app,pid,title)){probe.Status="EDIT_SCOPE_CHANGED";return probe;}
        const uint flags=3; // SMTO_BLOCK | SMTO_ABORTIFHUNG
        UIntPtr result;
        // Standard system messages below WM_USER are marshalled by User32.
        if(SetText(edit,0x000C,UIntPtr.Zero,value,flags,1500,out result)==IntPtr.Zero||result==UIntPtr.Zero){probe.Status="SETTEXT_REFUSED";return probe;}
        if(!RevalidateFilename(resolved,dlg,app,pid,title)){probe.Status="AFTER_WRITE_SCOPE_CHANGED";return probe;}
        if(QueryTextLength(edit,0x000E,UIntPtr.Zero,IntPtr.Zero,flags,1500,out result)==IntPtr.Zero||result.ToUInt64()!=(ulong)value.Length){probe.Status="READBACK_LENGTH_MISMATCH";return probe;}
        var readback=new StringBuilder(value.Length+1);
        if(!RevalidateFilename(resolved,dlg,app,pid,title)){probe.Status="BEFORE_READ_SCOPE_CHANGED";return probe;}
        if(GetText(edit,0x000D,new UIntPtr((uint)readback.Capacity),readback,flags,1500,out result)==IntPtr.Zero||result.ToUInt64()!=(ulong)value.Length||!String.Equals(readback.ToString(),value,StringComparison.OrdinalIgnoreCase)){probe.Status="READBACK_MISMATCH";return probe;}
        probe.Status=RevalidateFilename(resolved,dlg,app,pid,title)?"OK":"AFTER_READ_SCOPE_CHANGED";
        return probe;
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
    # Nested native ID1148 hosts may represent one filename field. Every
    # verified candidate must independently resolve to the same single Edit.
    if(![RelayPaperclipDialog]::Exact($dlg,$h,$p.Id,$dialogTitle)){throw 'Refused native filename fallback outside exact dialog'}
    $native=[RelayPaperclipDialog]::WriteKnownFilename($dlg,$h,$p.Id,$dialogTitle,$knownPath)
    $allowed=@('REFUSED_SCOPE_OR_PATH','ID1148_MISSING','ID1148_AMBIGUOUS','ID1148_CLASS_UNSUPPORTED','HOST_COUNT_LIMIT','EDIT_COUNT_LIMIT','EDIT_MISSING','EDIT_AMBIGUOUS','EDIT_SCOPE_CHANGED','SETTEXT_REFUSED','AFTER_WRITE_SCOPE_CHANGED','READBACK_LENGTH_MISMATCH','BEFORE_READ_SCOPE_CHANGED','READBACK_MISMATCH','AFTER_READ_SCOPE_CHANGED','OK')
    if($native.Status -cnotin $allowed -or $native.Route -cnotin @('NONE','SINGLE','CONVERGED')){throw 'Invalid native filename disposition'}
    foreach($count in @($native.HostCount,$native.EditHosts,$native.ComboHosts,$native.ComboExHosts,$native.OtherHosts)){
      if($count -lt 0 -or $count -gt 32){throw 'Invalid native host count'}
    }
    if($native.DistinctEdits -lt 0 -or $native.DistinctEdits -gt 512){throw 'Invalid native distinct edit count'}
    # Only bounded integers, fixed enum classes and route; never raw class names,
    # private HWNDs, captions, paths, input values or UIA subtree contents.
    Write-Host ('WINDOWS_GPUI_PAPERCLIP_FILENAME_NATIVE_COUNTS_HOSTS_'+$native.HostCount+'_EDIT_'+$native.EditHosts+'_COMBO_'+$native.ComboHosts+'_COMBOEX_'+$native.ComboExHosts+'_OTHER_'+$native.OtherHosts+'_DISTINCT_'+$native.DistinctEdits+'_ROUTE_'+$native.Route)
    Write-Host ('WINDOWS_GPUI_PAPERCLIP_FILENAME_NATIVE_'+$native.Status)
    if($native.Status -cne 'OK'){throw 'Verified exact native filename fallback failed closed'}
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
