@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==================================================
echo   AI 工具與薅羊毛情報自動聚合器 (ai-deals-radar)
echo ==================================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        echo [錯誤] 找不到 Python 3，請先到 https://www.python.org/downloads/ 安裝 Python 3.9+。
        pause
        exit /b 1
    )
)

%PY_CMD% -m radar --open %*
if %errorlevel% neq 0 (
    echo.
    echo [警告] 執行過程中發生錯誤，請檢查網路或 config.json 代理設定。
    pause
    exit /b %errorlevel%
)

echo.
echo [完成] 已產生今日日報並開啟瀏覽器儀表板！
timeout /t 4 >nul
