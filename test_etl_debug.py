# -*- coding: utf-8 -*-
"""
ETL调试脚本 - 诊断游客评论和下载按钮问题
"""

import json
import sys
from pathlib import Path

# 添加web_app到路径
web_app_path = Path(__file__).parent
sys.path.insert(0, str(web_app_path))

from etl_extractor import ETLExtractor
from etl_tourist_extractor import TouristCommentExtractor
from etl_db_manager import ETLDatabaseManager

def test_json_structure(json_path: str):
    """检查JSON文件结构"""
    print(f"\n{'='*60}")
    print(f"检查JSON文件: {json_path}")
    print(f"{'='*60}")

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 检查关键字段
        print(f"\n[OK] JSON加载成功")
        print(f"  - koubei_id: {data.get('koubei_id', 'N/A')}")
        print(f"  - show_id: {data.get('show_id', 'N/A')}")

        # 检查comments字段
        if 'comments' in data:
            comments = data.get('comments', [])
            print(f"\n[OK] 包含comments字段")
            print(f"  - 类型: {type(comments)}")
            print(f"  - 数量: {len(comments) if isinstance(comments, list) else 'N/A'}")

            if isinstance(comments, list) and len(comments) > 0:
                print(f"\n  第一条评论示例:")
                first_comment = comments[0]
                for key in ['reply_id', 'user_name', 'content', 'time', 'zan_count']:
                    print(f"    - {key}: {first_comment.get(key, 'N/A')}")

                # 检查是否有replies字段（嵌套回复）
                if 'replies' in first_comment:
                    print(f"  - 包含嵌套replies: 是")
                    print(f"    - replies数量: {len(first_comment.get('replies', []))}")
                else:
                    print(f"  - 包含嵌套replies: 否")
        else:
            print(f"\n[FAIL] 不包含comments字段")

        return data

    except Exception as e:
        print(f"\n[FAIL] JSON加载失败: {e}")
        return None

def test_extractor(data, channel: str):
    """测试提取器"""
    print(f"\n{'='*60}")
    print(f"测试提取器 - channel: {channel}")
    print(f"{'='*60}")

    # 测试主参数提取
    extractor = ETLExtractor()
    main_params = extractor.extract_owner_review(data, channel)

    print(f"\n[OK] 主参数提取成功")
    print(f"  - koubei_id: {main_params.get('koubei_id')}")
    print(f"  - source_url: {main_params.get('source_url')}")

    # 测试游客评论提取
    tourist_extractor = TouristCommentExtractor()
    comments = tourist_extractor.extract_tourist_comments(data, main_params['koubei_id'], channel)

    print(f"\n[OK] 游客评论提取完成")
    print(f"  - 提取数量: {len(comments)}")

    if comments:
        print(f"\n  第一条评论:")
        first = comments[0]
        print(f"    - comment_id: {first.get('comment_id')}")
        print(f"    - user_name: {first.get('user_name')}")
        print(f"    - content: {first.get('content', '')[:50]}...")
        print(f"    - depth: {first.get('depth')}")
        print(f"    - parent_comment_id: {first.get('parent_comment_id')}")
        print(f"    - content_with_context: {bool(first.get('content_with_context'))}")

    return main_params, comments

def test_database():
    """检查数据库状态"""
    print(f"\n{'='*60}")
    print(f"检查数据库状态")
    print(f"{'='*60}")

    db = ETLDatabaseManager()

    # 检查owner_reviews表结构
    conn = db.get_connection()
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(owner_reviews)")
    columns = {row[1]: row[2] for row in cursor.fetchall()}

    print(f"\n[OK] owner_reviews表结构:")
    if 'source_url' in columns:
        print(f"  - source_url: 存在 [OK]")
    else:
        print(f"  - source_url: 不存在 [FAIL]")

    # 检查游客评论数量
    cursor.execute("SELECT COUNT(*) FROM tourist_comments")
    comment_count = cursor.fetchone()[0]
    print(f"\n[OK] tourist_comments表:")
    print(f"  - 总评论数: {comment_count}")

    if comment_count > 0:
        cursor.execute("SELECT COUNT(*) FROM tourist_comments WHERE depth > 0")
        reply_count = cursor.fetchone()[0]
        print(f"  - 回复数(depth>0): {reply_count}")

        cursor.execute("SELECT COUNT(*) FROM tourist_comments WHERE content_with_context IS NOT NULL")
        context_count = cursor.fetchone()[0]
        print(f"  - 带上下文的评论: {context_count}")

    conn.close()

if __name__ == "__main__":
    # 测试汽车之家JSON
    autohome_json = r"C:\Users\yangb\Desktop\0202-数据清洗逻辑更新\原始JSON示例文件\汽车之家（autohome）\koubei_5716869.json"

    if Path(autohome_json).exists():
        data = test_json_structure(autohome_json)
        if data:
            main_params, comments = test_extractor(data, "autohome")

            if comments:
                print(f"\n{'='*60}")
                print(f"保存测试数据到数据库")
                print(f"{'='*60}")

                db = ETLDatabaseManager()
                try:
                    # 保存主参数
                    db.save_owner_review(main_params)
                    print(f"[OK] 主参数保存成功")

                    # 保存游客评论
                    result = db.batch_save_tourist_comments(comments)
                    print(f"[OK] 游客评论保存成功: {result['success']}条")
                except Exception as e:
                    print(f"[FAIL] 保存失败: {e}")

    # 检查数据库状态
    test_database()

    print(f"\n{'='*60}")
    print(f"诊断完成")
    print(f"{'='*60}\n")
