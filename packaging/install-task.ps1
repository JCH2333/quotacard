# QuotaCard 计划任务安装脚本（Windows）
# 用法：powershell -ExecutionPolicy Bypass -File install-task.ps1
$ErrorActionPreference = 'Continue'

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$run  = Join-Path $root 'collector\run.py'

if (-not (Test-Path $run)) { Write-Error "找不到 $run"; exit 1 }

# 找 pythonw.exe（无窗口）
$pyw = $null
$cands = @('pythonw.exe',
           "$env:LOCALAPPDATA\Programs\Python\Python312\pythonw.exe",
           'C:\Python312\pythonw.exe',
           'C:\Python311\pythonw.exe',
           'E:\python\3.12\pythonw.exe')
foreach ($c in $cands) {
    $p = Get-Command $c -ErrorAction SilentlyContinue
    if ($p) { $pyw = $p.Source; break }
}
if (-not $pyw) {
    Write-Error "找不到 pythonw.exe。装 Python 时勾选「Add to PATH」即可。"
    exit 1
}

$task = 'QuotaCard'
& schtasks /Delete /TN $task /F 2>&1 | Out-Null
& schtasks /Create /TN $task /TR ('"' + $pyw + '" "' + $run + '"') /SC MINUTE /MO 5 /RL LIMITED /F
if ($LASTEXITCODE -ne 0) { Write-Error "创建任务失败"; exit 1 }

Write-Host ""
Write-Host "已安装。每 5 分钟跑一次，无窗口。" -ForegroundColor Green
Write-Host "  pythonw : $pyw"
Write-Host "  脚本    : $run"
Write-Host "  日志    : $root\collector\run.log"
Write-Host ""
Write-Host "立即跑一次： schtasks /Run /TN $task"
Write-Host "卸载      ： schtasks /Delete /TN $task /F"