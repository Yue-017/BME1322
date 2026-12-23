[CmdletBinding()]
param(
    [switch]$Configure,
    [ValidateRange(1024,65535)][int]$Port = 8501,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$credentialDirectory = Join-Path $env:LOCALAPPDATA 'MSCompass'
$baseUrl = "http://127.0.0.1:$Port"

function Get-CompassKey([string]$Name, [string]$Fallback) {
    $path = Join-Path $credentialDirectory "$Name.xml"
    if (Test-Path -LiteralPath $path -PathType Leaf) {
        try {
            $saved = Import-Clixml -LiteralPath $path
            if ($saved -is [System.Security.SecureString] -and $saved.Length) {
                return [System.Net.NetworkCredential]::new('', $saved).Password
            }
        } catch {
            Write-Warning "无法读取 $Name 的本机配置。可双击 Configure-MSCompass-Key.cmd 重新保存。"
        }
    }
    return $Fallback
}

function Save-CompassKey([string]$Name, [System.Security.SecureString]$Secret) {
    if (!$Secret -or !$Secret.Length) { return }
    New-Item -ItemType Directory -Path $credentialDirectory -Force | Out-Null
    $path = Join-Path $credentialDirectory "$Name.xml"
    $draft = Join-Path $credentialDirectory ([guid]::NewGuid().ToString('N') + '.tmp')
    try {
        $Secret | Export-Clixml -LiteralPath $draft
        Move-Item -LiteralPath $draft -Destination $path -Force
    } finally {
        if (Test-Path -LiteralPath $draft) { Remove-Item -LiteralPath $draft }
    }
}

function Show-KeyForm {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $form = New-Object System.Windows.Forms.Form
    $form.Text = 'MS Compass · API 密钥'
    $form.StartPosition = 'CenterScreen'
    $form.ClientSize = New-Object System.Drawing.Size(470, 216)
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.ShowInTaskbar = $true

    $hint = New-Object System.Windows.Forms.Label
    $hint.Text = "密钥只需配置一次，留空会保留原来的设置。"
    $hint.SetBounds(16, 13, 435, 25)
    $form.Controls.Add($hint)

    $inputs = @{}
    $top = 48
    foreach ($name in 'DeepSeek', 'Tavily') {
        $label = New-Object System.Windows.Forms.Label
        $label.Text = if ($name -eq 'Tavily') { 'Tavily API Key（可选）' } else { 'DeepSeek API Key' }
        $label.SetBounds(16, $top, 435, 20)
        $box = New-Object System.Windows.Forms.TextBox
        $box.UseSystemPasswordChar = $true
        $box.SetBounds(16, ($top + 21), 435, 25)
        $inputs[$name] = $box
        $form.Controls.Add($label)
        $form.Controls.Add($box)
        $top += 56
    }
    $save = New-Object System.Windows.Forms.Button
    $save.Text = '保存'
    $save.DialogResult = [System.Windows.Forms.DialogResult]::OK
    $save.SetBounds(272, 170, 80, 30)
    $skip = New-Object System.Windows.Forms.Button
    $skip.Text = '稍后配置'
    $skip.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
    $skip.SetBounds(370, 170, 80, 30)
    $form.Controls.Add($save)
    $form.Controls.Add($skip)
    $form.AcceptButton = $save
    $form.CancelButton = $skip
    $form.ActiveControl = $inputs['DeepSeek']
    try {
        if ($form.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) {
            foreach ($name in 'DeepSeek', 'Tavily') {
                $value = $inputs[$name].Text.Trim()
                if ($value) {
                    $secret = New-Object System.Security.SecureString
                    try {
                        foreach ($character in $value.ToCharArray()) { $secret.AppendChar($character) }
                        $secret.MakeReadOnly()
                        Save-CompassKey $name $secret
                    } finally {
                        $secret.Dispose()
                        $value = $null
                    }
                }
            }
        }
    } finally {
        foreach ($box in $inputs.Values) { $box.Clear() }
        $form.Dispose()
    }
}

function Get-CompassServer {
    try { return Invoke-RestMethod "$baseUrl/health" -TimeoutSec 2 }
    catch { return $null }
}

function Open-Compass {
    if (!$NoBrowser) { Start-Process "$baseUrl/" }
    Write-Output "MS Compass 已就绪：$baseUrl/"
}

if ($Configure) {
    Show-KeyForm
    return
}

$running = Get-CompassServer
if ($running) {
    if (!$running.launcher_ready -or $running.evidence_revision -ne 3) {
        throw "端口 $Port 正在运行旧版。请先关闭原服务，或双击 Start-8502.cmd 使用独立端口。"
    }
    Open-Compass
    return
}

$oldDeepSeek = $env:DEEPSEEK_API_KEY
$oldTavily = $env:TAVILY_API_KEY
$oldPort = $env:COMPASS_PORT
$deepseek = Get-CompassKey 'DeepSeek' $oldDeepSeek
if (!$deepseek) {
    Show-KeyForm
    $deepseek = Get-CompassKey 'DeepSeek' $oldDeepSeek
}
$tavily = Get-CompassKey 'Tavily' $oldTavily

$python = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$arguments = @('-3', '-B', 'src/part_c/app.py')
if (!$python) {
    $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $arguments = @('-B', 'src/part_c/app.py')
}
if (!$python) { throw '找不到 Python 3。请安装 Python 3 并添加到 PATH。' }

try {
    $env:DEEPSEEK_API_KEY = $deepseek
    $env:TAVILY_API_KEY = $tavily
    $env:COMPASS_PORT = [string]$Port
    $server = Start-Process -FilePath $python.Source -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
} finally {
    $env:DEEPSEEK_API_KEY = $oldDeepSeek
    $env:TAVILY_API_KEY = $oldTavily
    $env:COMPASS_PORT = $oldPort
}

for ($attempt = 0; $attempt -lt 12; $attempt++) {
    if ($server.HasExited) { throw "服务器启动失败。请检查端口 $Port 和 Python 版本。" }
    $running = Get-CompassServer
    if ($running -and $running.launcher_ready) {
        Open-Compass
        return
    }
    Start-Sleep -Milliseconds 350
}
throw "服务器未能在端口 $Port 就绪。"
