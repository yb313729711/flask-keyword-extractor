# -*- coding: utf-8 -*-
"""
测试段落提取功能
"""

import json
import sys
from pathlib import Path

# 添加web_app目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from etl_extractor import ETLExtractor
from etl_segment_extractor import SegmentExtractor
from etl_db_manager import ETLDatabaseManager

print("=" * 70)
print("测试段落提取功能")
print("=" * 70)

# 1. 读取测试JSON文件
test_file = r"C:\Users\yangb\Desktop\0202-数据清洗逻辑更新\原始JSON示例文件\汽车之家（autohome）\koubei_5702899.json"

print(f"\n读取测试文件: {test_file}")
with open(test_file, 'r', encoding='utf-8') as f:
    json_data = json.load(f)

# 2. 提取主参数
print("\n1. 提取主参数...")
extractor = ETLExtractor()
main_params = extractor.extract_owner_review(json_data, "autohome")

print(f"   koubei_id: {main_params['koubei_id']}")
print(f"   title: {main_params['title']}")
print(f"   contents长度: {len(main_params['contents'])} 字符")

# 3. 提取段落
print("\n2. 提取段落...")
segment_extractor = SegmentExtractor()
segments = segment_extractor.extract_segments(main_params['contents'], main_params['koubei_id'])

print(f"   提取到 {len(segments)} 个段落:")
for i, seg in enumerate(segments[:5], 1):  # 只显示前5个
    score_str = f"（{seg['score']}分）" if seg['score'] else ""
    category = segment_extractor.classify_segment_type(seg['segment_type'])
    print(f"   {i}. 【{seg['segment_type']}】{score_str}")
    print(f"      分类: {category}")
    print(f"      内容: {seg['content'][:60]}...")
    print()

# 4. 保存到数据库
print("\n3. 保存到数据库...")
db = ETLDatabaseManager()

# 先保存主参数
try:
    db.save_owner_review(main_params)
    print("   [OK] 主参数已保存")
except Exception as e:
    if "已存在" in str(e):
        print("   [SKIP] 主参数已存在，跳过")
    else:
        print(f"   [FAIL] 保存主参数失败: {e}")

# 保存段落
saved_count = db.save_segments(main_params['koubei_id'], segments)
print(f"   [OK] 已保存 {saved_count} 个段落")

# 5. 查询验证
print("\n4. 查询验证...")
saved_segments = db.get_segments_by_koubei_id(main_params['koubei_id'])
print(f"   数据库中查询到 {len(saved_segments)} 个段落")

# 6. 统计信息
print("\n5. 段落统计...")
stats = db.get_segment_statistics()
print(f"   总段落数: {stats['total']}")
print(f"   按分类统计:")
for category, count in stats['by_category'].items():
    print(f"     - {category}: {count}段")
print(f"   按类型统计 (Top 5):")
for seg_type, count in list(stats['by_type'].items())[:5]:
    print(f"     - {seg_type}: {count}段")

print("\n" + "=" * 70)
print("测试完成！")
print("=" * 70)

print("\n现在可以:")
print("1. 刷新Web页面")
print("2. 上传JSON文件")
print("3. 查看处理日志中的段落提取信息")
print("4. 下载Excel查看'段落'Sheet")
