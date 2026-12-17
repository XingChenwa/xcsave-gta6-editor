param([string]$Modules = "$PSScriptRoot\..", [Parameter(Mandatory)][string]$HostDir, [string]$Archive)
$ErrorActionPreference = 'Stop'
$env:XC_TEST_MODULES = (Resolve-Path $Modules).Path
$env:XC_TEST_ARCHIVE = if ($Archive) { (Resolve-Path -LiteralPath $Archive).Path } else { '' }
$env:XC_TEST_SAMPLE = python -B -c "import pathlib,sys,tempfile;sys.path.insert(0,sys.argv[1]);import test_containers as t;p=pathlib.Path(tempfile.mkdtemp(dir=pathlib.Path(sys.argv[1]).parent/'.work'));raw=t.sample();(p/'SARC0000').write_bytes(raw);(p/'memory.dat').write_bytes(t.container(raw,b'SARC0015'));print(p.resolve())" $PSScriptRoot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$overlay = Join-Path (Resolve-Path "$PSScriptRoot\..\.work") 'overlay.json'
@{Replace=@{(Join-Path $HostDir 'xc_smoke_test.go')=(Resolve-Path "$PSScriptRoot\xc_smoke_test.go").Path}} | ConvertTo-Json | Set-Content -LiteralPath $overlay -Encoding utf8
go -C $HostDir test -overlay $overlay -run '^TestXCStoryEditor$' -count=1 -v .
exit $LASTEXITCODE
