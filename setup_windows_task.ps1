<#
.SYNOPSIS
    在 Windows 工作排程器註冊每日 09:00 自動執行 AI 工具與薅羊毛情報聚合器。
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\setup_windows_task.ps1
#>

param(
    [string]$TaskName = "AI-Deals-Radar-Daily",
    [string]$RunTime = "09:00"
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonExe) {
    $PythonExe = (Get-Command py -ErrorAction SilentlyContinue).Source
}
if (-not $PythonExe) {
    Write-Error "找不到 Python，請先安裝 Python 3.9+ 並加入 PATH。"
    exit 1
}

$Arguments = "-m radar --since-hours 36"
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument $Arguments -WorkingDirectory $ProjectDir
$Trigger = New-ScheduledTaskTrigger -Daily -At $RunTime
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "每日自動抓取 AI 工具、薅羊毛與具身智慧情報日報" -Force | Out-Null

Write-Host "✅ 已註冊排程任務：$TaskName（每日 $RunTime 自動執行）" -ForegroundColor Green
Write-Host "📁 工作目錄：$ProjectDir"
Write-Host "📄 每日報表會自動輸出到：$ProjectDir\output\"
Write-Host "💡 如需取消排程，執行：Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:$false"
