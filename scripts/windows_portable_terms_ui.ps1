# Hosted isolated fixture only: invoke the exact owned Windows terms dialog.
function Invoke-PortableTerms([Diagnostics.Process]$Process,[ValidateSet('Yes','No')][string]$Choice,[Parameter(Mandatory)][string]$ExpectedTerms) {
    Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
    if(-not ('RelayhushOwnedTerms' -as [type])){
        Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class RelayhushOwnedTerms {
    private delegate bool EnumChildProc(IntPtr h, IntPtr param);
    [DllImport("user32.dll")] private static extern bool EnumChildWindows(IntPtr parent, EnumChildProc callback, IntPtr param);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll")] private static extern IntPtr GetAncestor(IntPtr h,uint flags);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] private static extern IntPtr GetDlgItem(IntPtr dialog,int id);
    [DllImport("user32.dll")] private static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    private static extern int GetClassNameW(IntPtr h,StringBuilder name,int capacity);
    [DllImport("user32.dll",ExactSpelling=true,EntryPoint="SendMessageTimeoutW")]
    private static extern IntPtr SendButtonMessage(IntPtr h,uint msg,UIntPtr wParam,IntPtr lParam,uint flags,uint timeout,out UIntPtr result);

    [DllImport("user32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    private static extern IntPtr SendMessageTimeoutW(IntPtr h,uint msg,UIntPtr wParam,StringBuilder value,uint flags,uint timeout,out UIntPtr result);
    private static bool Owned(IntPtr h,int target) {
        uint p;return h!=IntPtr.Zero && GetWindowThreadProcessId(h,out p)!=0 && p==(uint)target;
    }
    public static string[] Texts(IntPtr dialog,int target) {
        if(!Owned(dialog,target) || !IsWindowVisible(dialog)) throw new InvalidOperationException("Foreign or hidden terms dialog");
        var text=new List<string>();int children=0;
        EnumChildWindows(dialog,delegate(IntPtr h,IntPtr ignored) {
            if(++children>100) return false;
            if(Owned(h,target) && GetAncestor(h,2)==dialog && IsWindowVisible(h)) {
                UIntPtr count;
                var buffer=new StringBuilder(4096);
                if(SendMessageTimeoutW(h,0x000D,(UIntPtr)4096,buffer,0x23,750,out count)!=IntPtr.Zero &&
                   count.ToUInt64()>0 && count.ToUInt64()<4095 && Owned(h,target) && GetAncestor(h,2)==dialog)
                    text.Add(buffer.ToString());
            }
            return true;
        },IntPtr.Zero);
        if(children>100)throw new InvalidOperationException("Too many terms child windows");
        return text.ToArray();
    }
    public static void Click(IntPtr dialog,int target,int id,string expectedCaption) {
        if(!Owned(dialog,target) || !IsWindowVisible(dialog) || (id!=6 && id!=7))
            throw new InvalidOperationException("Not a verified terms dialog");
        var button=GetDlgItem(dialog,id);
        if(!Owned(button,target) || GetAncestor(button,2)!=dialog || !IsWindowVisible(button) || !IsWindowEnabled(button))
            throw new InvalidOperationException("Exact owned native terms button absent");
        var name=new StringBuilder(80);
        if(GetClassNameW(button,name,name.Capacity)==0 || name.ToString()!="Button")
            throw new InvalidOperationException("Terms choice is not a native button");
        var caption=new StringBuilder(128);UIntPtr count;
        if(SendMessageTimeoutW(button,0x000D,(UIntPtr)128,caption,0x23,750,out count)==IntPtr.Zero ||
           count.ToUInt64()<1 || count.ToUInt64()>=127 || caption.ToString().Replace("&","").Trim()!=expectedCaption)
            throw new InvalidOperationException("Native terms button caption did not match");
        if(GetForegroundWindow()!=dialog) {
            SetForegroundWindow(dialog);
            for(int i=0;i<20 && GetForegroundWindow()!=dialog;i++)System.Threading.Thread.Sleep(25);
        }
        if(GetForegroundWindow()!=dialog || !Owned(dialog,target) || !Owned(button,target) || GetAncestor(button,2)!=dialog)
            throw new InvalidOperationException("Refusing inactive or foreign terms button");
        // Documented BM_CLICK generates the normal button mouse and BN_CLICKED
        // notifications. Do not send a direct app command or write a receipt.
        UIntPtr result;
        SendButtonMessage(button,0x00F5,UIntPtr.Zero,IntPtr.Zero,0x03,1000,out result);
        // Caller requires actual choice-dependent process exit or normal GUI
        // startup and local receipt; closing a dialog can destroy its HWND.
    }
}
'@
    }
    $until=(Get-Date).AddSeconds(20)
    $d=$null
    do {
        if($Process.HasExited){throw 'Portable process exited before agreement'}
        $pcond=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ProcessIdProperty,$Process.Id)
        $namecond=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,'Relayhush - Windows binary terms')
        $both=[System.Windows.Automation.AndCondition]::new($pcond,$namecond)
        $matches=@([System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,$both))
        if($matches.Count -gt 1){throw 'More than one owned terms dialog'}
        if($matches.Count -eq 1){$d=$matches[0];break}
        Start-Sleep -Milliseconds 120
    }while((Get-Date) -lt $until)
    if(!$d -or $d.Current.ProcessId -ne $Process.Id){throw 'Exact owned terms dialog unavailable'}
    $hw=[IntPtr]$d.Current.NativeWindowHandle
    $expected=$ExpectedTerms.Replace([string][char]13+[string][char]10,[string][char]10).Trim()
    if($expected.Length -lt 200 -or !$expected.StartsWith('Windows binary terms 2026-12-30/1')){throw 'Wrong canonical binary terms'}
    # Classic MessageBoxW's text control may not appear in UIA's Text view.
    # Read the actual visible PID-owned HWND text using the system-marshalled,
    # bounded WM_GETTEXT, not the input source or a file substituted for UI.
    $actual=@([RelayhushOwnedTerms]::Texts($hw,$Process.Id))
    $matches=@($actual | Where-Object {$_.Replace([string][char]13+[string][char]10,[string][char]10).Contains($expected)})
    if(!$matches.Count){throw ('Actual owned rendered binary terms mismatch; child text count='+$actual.Count+' max length='+(@($actual|ForEach-Object {$_.Length}|Measure-Object -Maximum)[0].Maximum))}
    [RelayhushOwnedTerms]::Click($hw,$Process.Id,$(if($Choice -ceq 'Yes'){6}else{7}),$Choice)
}
