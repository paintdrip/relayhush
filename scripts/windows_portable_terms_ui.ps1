# Hosted isolated fixture only: invoke the exact owned Windows terms dialog.
function Invoke-PortableTerms([Diagnostics.Process]$Process,[ValidateSet('Yes','No')][string]$Choice) {
    Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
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
    $textcond=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Text)
    $body=(@($d.FindAll([System.Windows.Automation.TreeScope]::Descendants,$textcond)|Where-Object {$_.Current.ProcessId -eq $Process.Id}|ForEach-Object {$_.Current.Name}) -join ' ')
    if($body -notlike '*Windows binary terms 2026-12-30/1*' -or $body -notlike '*Relayhush source is MIT licensed*'){throw 'Actual rendered binary-only terms missing'}
    $cond=[System.Windows.Automation.AndCondition]::new(
        [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty,[System.Windows.Automation.ControlType]::Button),
        [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty,$Choice))
    $buttons=@($d.FindAll([System.Windows.Automation.TreeScope]::Descendants,$cond))
    if($buttons.Count -ne 1 -or $buttons[0].Current.ProcessId -ne $Process.Id){throw 'Exact owned binary terms choice missing'}
    $pattern=$null
    if(!$buttons[0].TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)){throw 'Actual terms choice cannot be invoked'}
    $pattern.Invoke()
}
