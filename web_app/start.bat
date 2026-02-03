@echo off
chcp 65001 >nul
echo ============================================================
echo 关键词提取验证 Web应用 - 启动脚本
echo ============================================================
echo.

REM 切换到脚本所在目录
cd /d "%~dp0"

REM 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo 错误: 未找到Python,请先安装Python 3.7+
    pause
    exit /b 1
)

REM 检查虚拟环境
if not exist "venv" (
    echo 创建虚拟环境...
    python -m venv venv
    if errorlevel 1 (
        echo 错误: 创建虚拟环境失败
        pause
        exit /b 1
    )
)

REM 激活虚拟环境
call venv\Scripts\activate.bat

REM 安装依赖
echo.
echo 检查并安装依赖...
pip install flask zhipuai -q

REM 启动应用
echo.
echo ============================================================
echo 启动Web应用...
echo ============================================================
echo.
echo 访问地址: http://localhost:5000
echo 按 Ctrl+C 停止服务器
echo.

python app.py

pause
