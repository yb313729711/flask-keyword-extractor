@echo off
echo ========================================
echo 路径配置验证工具
echo ========================================
echo.

echo [检查点1] 批处理数据目录...
if exist "web_app\data\batch_cache" (
    echo ✓ web_app\data\batch_cache 存在
) else (
    echo ✗ web_app\data\batch_cache 不存在
    mkdir "web_app\data\batch_cache"
    echo   已创建目录
)

echo.
echo [检查点2] Excel导出目录...
if exist "web_app\exports" (
    echo ✓ web_app\exports 存在
) else (
    echo ✗ web_app\exports 不存在
    mkdir "web_app\exports"
    echo   已创建目录
)

echo.
echo [检查点3] 验证Python路径配置...
python verify_config.py

echo.
echo ========================================
echo 验证完成！
echo ========================================
pause
