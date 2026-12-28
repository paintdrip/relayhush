param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{32}$')][string]$Nonce)
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -ne 'true'){throw 'Only for the isolated Windows Actions desktop'}
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$form=[System.Windows.Forms.Form]::new()
$form.Text="Relayhush WGC fixture $Nonce"
$form.StartPosition='Manual'
$form.Location=[System.Drawing.Point]::new(8,8)
$form.ClientSize=[System.Drawing.Size]::new(360,180)
$form.BackColor=[System.Drawing.Color]::FromArgb(216,49,157)
$right=[System.Windows.Forms.Panel]::new()
$right.Dock=[System.Windows.Forms.DockStyle]::Right
$right.Width=180
$right.BackColor=[System.Drawing.Color]::FromArgb(43,167,90)
$form.Controls.Add($right)
[System.Windows.Forms.Application]::Run($form)
