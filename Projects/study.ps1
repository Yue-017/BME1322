param([string]$Stage="check")
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$folder=Join-Path $env:LOCALAPPDATA MSCompass
foreach($item in @("DeepSeek","Tavily")){
    $s=Import-Clixml (Join-Path $folder "$item.xml")
    $v=[System.Net.NetworkCredential]::new("",$s).Password.Trim()
    if($item -eq 'DeepSeek'){$env:DEEPSEEK_API_KEY=$v}else{$env:TAVILY_API_KEY=$v}
}
$env:DEEPSEEK_MODEL="deepseek-flash"
$exe="$HOME\AppData\Local\Python\pythoncore-3.14-64\python.exe"
$opts=@('-X','utf8')
if(!(Test-Path $exe)){ $exe='py'; $opts=@('-3')+$opts }
if($Stage -eq "discovery"){& $exe @opts src/benchmark/catalog_checks.py --live; exit $LASTEXITCODE}
if($Stage -eq "catalog"){& $exe @opts src/benchmark/audit_catalog.py; exit $LASTEXITCODE}
& $exe @opts src/benchmark/study.py $Stage
exit $LASTEXITCODE


