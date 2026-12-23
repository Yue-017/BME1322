param([ValidateSet('validation','test')][string]$ReviewSet,[switch]$Evaluate,[switch]$ResetKeys,[switch]$Background)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$folder = Join-Path $env:LOCALAPPDATA 'MSCompass'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
function Get-CompassSecret([string]$name,[string]$current,[bool]$optional) {
    $path = Join-Path $folder "$name.xml"
    if (!$ResetKeys -and (Test-Path $path)) { $secret = Import-Clixml -LiteralPath $path }
    else {
        if ($current -and !$ResetKeys) {
            $secret=ConvertTo-SecureString $current -AsPlainText -Force
        } else {
            $secret=Read-Host "$name (saved for this Windows account)" -AsSecureString
        }
        if (!$secret.Length) {
            if (!$optional) { throw 'Missing DeepSeek key' }
            return ''
        }
        $secret | Export-Clixml -LiteralPath $path
    }
    return [System.Net.NetworkCredential]::new('', $secret).Password.Trim()
}
$oldDS=$env:DEEPSEEK_API_KEY
$oldSearch=$env:TAVILY_API_KEY
try {
    $env:DEEPSEEK_API_KEY=Get-CompassSecret 'DeepSeek' $oldDS $false
    if (!$Evaluate -and !$ReviewSet) { $env:TAVILY_API_KEY=Get-CompassSecret 'Tavily' $oldSearch $true }
    $exe = "$HOME\AppData\Local\Python\pythoncore-3.14-64\python.exe"
    [string[]]$runArgs = @('src/part_c/app.py')
    if ($Evaluate) { $runArgs = @('src/evaluate.py', '--live') }
    if ($ReviewSet) { $runArgs = @('src/benchmark/run.py','--split',$ReviewSet,'--review') }
    if (!(Test-Path $exe)) { $exe='py'; $runArgs=@('-3')+$runArgs }
    if ($Background -and !$Evaluate -and !$ReviewSet) {
        $url='http://127.0.0.1:8501'
        function Test-CompassServer {
            try { return (Invoke-WebRequest "$url/" -UseBasicParsing -TimeoutSec 2).Content.Contains('id="targets"') }
            catch { return $false }
        }
        if (!(Test-CompassServer)) {
            $child=Start-Process -FilePath $exe -ArgumentList $runArgs -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
            for($i=0;$i -lt 12;$i++) {
                Start-Sleep -Milliseconds 500
                if($child.HasExited){throw 'Port 8501 may be busy. Stop the previous server first.'}
                if(Test-CompassServer){break}
            }
        }
        if(!(Test-CompassServer)){throw 'Server did not start.'}
        Start-Process $url
    } else { & $exe @runArgs }
} finally {
    $env:DEEPSEEK_API_KEY=$oldDS
    $env:TAVILY_API_KEY=$oldSearch
}
