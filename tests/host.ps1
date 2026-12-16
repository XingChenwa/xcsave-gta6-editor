param([string]$Modules = "$PSScriptRoot\..", [Parameter(Mandatory)][string]$HostDir)
$ErrorActionPreference = 'Stop'
$env:XC_TEST_MODULES = (Resolve-Path $Modules).Path
$env:XC_TEST_SAMPLE = (Resolve-Path "$PSScriptRoot\..\.work\sample\image-000\sdimg_SAVEDATASARC0000\SARC0000").Path
$overlay = Join-Path (Resolve-Path "$PSScriptRoot\..\.work") 'overlay.json'
@{Replace=@{(Join-Path $HostDir 'xc_smoke_test.go')=(Resolve-Path "$PSScriptRoot\xc_smoke_test.go").Path}} | ConvertTo-Json | Set-Content -LiteralPath $overlay -Encoding utf8
go -C $HostDir test -overlay $overlay -run '^TestXCStoryEditor$' -count=1 -v .
exit $LASTEXITCODE
