# -*- coding: utf-8 -*-
"""
路径配置验证脚本
"""
from pathlib import Path

print("=" * 50)
print("路径配置验证")
print("=" * 50)

# 检查SafeBatchProcessor
try:
    from batch_processor_safe import SafeBatchProcessor
    test_processor = SafeBatchProcessor('verify_test')
    print(f"\n[OK] SafeBatchProcessor 初始化成功")
    print(f"  批处理数据目录: {test_processor.batch_dir.parent}")
    print(f"  完整批次路径: {test_processor.batch_dir}")
except Exception as e:
    print(f"\n[ERROR] SafeBatchProcessor 初始化失败: {e}")

# 检查ExcelExportManager
try:
    from export_manager import ExcelExportManager
    export_mgr = ExcelExportManager()
    print(f"\n[OK] ExcelExportManager 初始化成功")
    print(f"  Excel导出目录: {export_mgr.output_dir}")
except Exception as e:
    print(f"\n[ERROR] ExcelExportManager 初始化失败: {e}")

# 验证路径一致性
print("\n" + "=" * 50)
print("路径一致性检查")
print("=" * 50)

try:
    current_file = Path(__file__).resolve()
    web_app_dir = current_file.parent

    batch_cache_dir = web_app_dir / 'data' / 'batch_cache'
    exports_dir = web_app_dir / 'exports'

    print(f"\nweb_app目录: {web_app_dir}")
    print(f"\n预期批处理目录: {batch_cache_dir}")
    exists_str = '[OK]' if batch_cache_dir.exists() else '[NO]'
    print(f"是否存在: {exists_str}")

    print(f"\n预期导出目录: {exports_dir}")
    exists_str = '[OK]' if exports_dir.exists() else '[NO]'
    print(f"是否存在: {exists_str}")

    if batch_cache_dir.exists() and exports_dir.exists():
        print("\n[OK] 所有目录配置正确！")
    else:
        print("\n[WARN] 部分目录不存在，将自动创建")
        batch_cache_dir.mkdir(parents=True, exist_ok=True)
        exports_dir.mkdir(parents=True, exist_ok=True)
        print("[OK] 目录已创建")

except Exception as e:
    print(f"\n[ERROR] 路径检查失败: {e}")

print("\n" + "=" * 50)
