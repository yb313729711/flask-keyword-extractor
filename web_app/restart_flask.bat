@echo off
echo ========================================
echo Flask 应用重启脚本
echo ========================================
echo.

echo [1/3] 查找并停止旧的Flask进程...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5000.*LISTENING"') do (
    echo 发现Flask进程 PID: %%a
    taskkill /F /PID %%a >nul 2>&1
    if !errorlevel! equ 0 (
        echo ✓ 已停止进程 %%a
    ) else (
        echo - 进程 %%a 已停止或不存在
    )
)

echo.
echo [2/3] 等待2秒确保端口释放...
timeout /t 2 /nobreak >nul

echo.
echo [3/3] 启动新的Flask应用...
echo.
echo ========================================
echo Flask 应用启动中...
echo ========================================
echo.
echo 访问地址: http://localhost:5000
echo 按 Ctrl+C 可以停止应用
echo.

python app.py

pause
