# Actual isolated same hosted MSI engine, wholly inert separately named source
# fixture. No native SDK, public artifact, app installation or external consent.
$ErrorActionPreference='Stop'
function Need($condition,$message){if(!$condition){throw $message}}
Need ($env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_ENVIRONMENT -eq 'github-hosted' -and $env:GITHUB_REPOSITORY -eq 'paintdrip/relayhush' -and $env:GITHUB_RUN_ATTEMPT -eq '1' -and $env:GITHUB_EVENT_NAME -in @('pull_request','workflow_dispatch')) 'ordinary hosted fixture scope required'
$root=Join-Path $env:RUNNER_TEMP ('rh-inert-msi-terms-'+[guid]::NewGuid().ToString('N'))
$install=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Relayhush Installer Lifecycle Fixture'
Need (!(Test-Path -LiteralPath $root) -and !(Test-Path -LiteralPath $install)) 'inert fixture requires fresh directories'
$payload=Join-Path $root 'payload';$null=New-Item $payload -ItemType Directory -Force
$source=Join-Path $root 'fixture.rs';$wxs=Join-Path $root 'terms-fixture.wxs';$msi=Join-Path $root 'terms-fixture.msi'
$exe=Join-Path $payload 'relayhush-lifecycle.exe'
$installed=$false
function Run-Msi($action,[switch]$Agree) {
    $parts=@($action,('"'+$msi+'"'),'/qn','/norestart')
    # Synthetic fixture choice only; no real user agreement is represented.
    if($Agree){$parts+='MEMBER_BINARY_TERMS=1'}
    $p=Start-Process "$env:SystemRoot\System32\msiexec.exe" -ArgumentList $parts -Wait -PassThru
    return $p.ExitCode
}
try {
    [IO.File]::WriteAllText($source,'fn main() {}',[Text.Encoding]::ASCII)
    rustc --edition 2024 $source -o $exe
    Need ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath $exe -PathType Leaf)) 'inert local fixture compile failed'
    $env:RH_TERMS_FIXTURE_ROOT=$root
    @'
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'tools/windows-installer'))
import package
root=Path(os.environ['RH_TERMS_FIXTURE_ROOT'])
xml=package.render_wix(root/'payload',['relayhush-lifecycle.exe'],'0.2.77','fixture',terms_fixture=True)
(root/'terms-fixture.wxs').write_text(xml,encoding='utf-8')
'@ | python -B -
    Need ($LASTEXITCODE -eq 0) 'inert terms fixture authoring failed'
    & ./tools/windows-installer/build-msi.ps1 -Source $wxs -Output $msi
    @'
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'scripts'))
import inspect_member_msi as inspector
root=Path(os.environ['RH_TERMS_FIXTURE_ROOT'])
data=inspector.inspect(root/'terms-fixture.msi')
inspector.require(data['properties']['ProductName']=='Relayhush Installer Lifecycle Fixture' and data['binary_streams']=={},'not own inert fixture')
inspector.verify_terms(data)
'@ | python -B -
    Need ($LASTEXITCODE -eq 0) 'actual generated MSI terms tables refused'
    Need ((Run-Msi '/i') -eq 1603 -and !(Test-Path -LiteralPath $install)) 'silent inert fixture without agreement was not refused'
    Need ((Run-Msi '/i' -Agree) -eq 0) 'explicit synthetic assent install failed';$installed=$true
    $actual=Join-Path $install 'relayhush-lifecycle.exe'
    Need ((Get-FileHash -LiteralPath $actual).Hash -ceq (Get-FileHash -LiteralPath $exe).Hash) 'actual installed inert fixture bytes differ'
    Need ((Run-Msi '/x') -eq 0 -and !(Test-Path -LiteralPath $actual)) 'uninstall should not require new assent';$installed=$false
    Write-Output 'MSI_ACTUAL_TERMS_TABLES_AND_REFUSAL_ACCEPT_UNINSTALL_PASS inert_fixture_only'
} finally {
    if($installed){Run-Msi '/x'|Out-Null}
    Remove-Item Env:RH_TERMS_FIXTURE_ROOT -ErrorAction SilentlyContinue
    if(Test-Path -LiteralPath $root){Remove-Item -LiteralPath $root -Recurse -Force}
}
