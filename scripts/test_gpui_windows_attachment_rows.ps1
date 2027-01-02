# Execute the actual ordinary Windows smoke's private array contract without
# opening a window, using a clipboard, contacting a service, or reading user data.
$ErrorActionPreference='Stop'
$tokens=$null;$errors=$null
$ast=[System.Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot 'smoke_gpui_windows.ps1'),[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'Ordinary GPUI smoke did not parse'}
foreach($name in @('Get-PrivateAttachmentRows','Get-RoomSnapshot')){
  $fn=$ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -ceq $name},$true)
  if($null -eq $fn){throw 'Private attachment row helper missing from actual smoke'}
  . ([scriptblock]::Create($fn.Extent.Text))
}
$ctrl=[pscustomobject]@{HasExited=$false};$p=[pscustomobject]@{HasExited=$false}
$path='/api/spaces/fixture';$owner='synthetic'
function RequestFixture($path,$token,$body){
  # Invoke-RestMethod emits a top-level JSON array as one pipeline object.
  # ConvertFrom-Json -NoEnumerate reproduces that exact PowerShell shape.
  ConvertFrom-Json -InputObject $script:response -NoEnumerate
}
foreach($case in @(@{json='[]';expected=@()},@{json='[{"id":9}]';expected=@(9)},@{json='[{"id":9},{"id":2},{"id":7}]';expected=@(2,7,9)})){
  $script:response=$case.json
  $snapshot=@(Get-RoomSnapshot)
  if($snapshot.Count -ne $case.expected.Count -or (($snapshot -join ',') -cne ($case.expected -join ','))){throw 'Private JSON array did not enumerate scalar message IDs exactly'}
}
foreach($invalid in @('{"id":1}','null','[{"id":[1,2]}]','[{"id":"1"}]','[{"id":0}]','[{"id":1},{"id":1}]','[{}]')){
  $script:response=$invalid;$rejected=$false
  try{$null=@(Get-PrivateAttachmentRows)}catch{$rejected=$true}
  if(!$rejected){throw 'Malformed or duplicate private message identity accepted'}
}
Write-Host 'WINDOWS_GPUI_PRIVATE_ATTACHMENT_REST_ARRAY_CONTRACT_PASS'
