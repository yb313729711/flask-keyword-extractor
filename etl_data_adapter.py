# -*- coding: utf-8 -*-
"""
ETL数据适配器
从ETL数据库读取数据，转换为关键词提取格式

支持的数据源：
1. owner_review_segments - 段落表（推荐，结构化）
2. owner_reviews - 车主口碑表（完整内容）
3. tourist_comments - 游客评论表（用户互动）

支持渠道：
- autohome: 汽车之家（段落丰富，分类清晰）
- dongchedi: 懂车帝（段落较少）
- douyin: 抖音（无段落，内容为标题）
"""

from typing import List, Dict, Any, Optional
from pathlib import Path
from etl_db_manager import ETLDatabaseManager


class ETLDataAdapter:
    """ETL数据适配器"""

    def __init__(self, db_path: Optional[str] = None):
        """
        初始化适配器

        Args:
            db_path: 数据库路径（默认使用ETLDatabaseManager的默认路径）
        """
        self.db = ETLDatabaseManager(db_path)
        self.channel_map = {
            'autohome': '汽车之家',
            'dongchedi': '懂车帝',
            'douyin': '抖音'
        }

    def get_segments_for_extraction(self,
                                    channels: Optional[List[str]] = None,
                                    limit: Optional[int] = None,
                                    min_length: int = 20) -> List[Dict[str, Any]]:
        """
        获取段落数据（推荐数据源）

        Args:
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制（None表示不限制）
            min_length: 最小内容长度（过滤过短的段落）

        Returns:
            [
                {
                    'id': 'autohome_5759433_seg_1',
                    'text': '段落内容...',
                    'channel': 'autohome',
                    'channel_name': '汽车之家',
                    'koubei_id': 5759433,
                    'segment_type': '最满意',
                    'segment_id': 33,
                    'metadata': {...}
                },
                ...
            ]
        """
        conn = self.db.get_connection()
        cursor = conn.cursor()

        # 构建查询（通过JOIN获取channel和title）
        query = """
            SELECT
                s.segment_id,
                s.koubei_id,
                s.segment_type,
                s.content,
                s.score,
                s.order_index,
                r.channel,
                r.title
            FROM owner_review_segments s
            LEFT JOIN owner_reviews r ON s.koubei_id = r.koubei_id
            WHERE 1=1
        """
        params = []

        # 渠道过滤
        if channels:
            placeholders = ','.join(['?' for _ in channels])
            query += f" AND r.channel IN ({placeholders})"
            params.extend(channels)

        # 长度过滤（在SQL中无法直接过滤，需要在Python中处理）
        query += " ORDER BY r.channel, s.koubei_id, s.order_index"

        if limit:
            query += f" LIMIT {limit}"

        print(f"[ETL Adapter] 执行段落查询: {query}")
        print(f"[ETL Adapter] 参数: {params}")

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        # 转换为关键词提取格式
        results = []
        for row in rows:
            content = row['content'] or ''

            # 过滤过短内容
            if len(content) < min_length:
                continue

            channel = row['channel']
            segment_id = row['segment_id']

            result = {
                'id': f"{channel}_{row['koubei_id']}_seg_{segment_id}",
                'text': content,
                'channel': channel,
                'channel_name': self.channel_map.get(channel, channel),
                'koubei_id': row['koubei_id'],
                'segment_type': row['segment_type'] or '未分类',
                'segment_id': segment_id,
                'order_index': row['order_index'],
                'metadata': {
                    'score': row['score'],
                    'title': row['title'],
                    'source': 'segment',
                    'segment_type': row['segment_type'] or '未分类'
                }
            }
            results.append(result)

        print(f"[ETL Adapter] 获取到 {len(results)} 条段落数据")
        return results

    def get_reviews_for_extraction(self,
                                   channels: Optional[List[str]] = None,
                                   limit: Optional[int] = None,
                                   min_length: int = 50) -> List[Dict[str, Any]]:
        """
        获取车主口碑数据（完整内容）

        Args:
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制
            min_length: 最小内容长度

        Returns:
            [
                {
                    'id': 'autohome_5759433',
                    'text': '完整口碑内容...',
                    'channel': 'autohome',
                    'channel_name': '汽车之家',
                    'koubei_id': 5759433,
                    'metadata': {...}
                },
                ...
            ]
        """
        conn = self.db.get_connection()
        cursor = conn.cursor()

        # 构建查询
        query = """
            SELECT
                koubei_id,
                channel,
                title,
                author,
                contents,
                publish_time,
                average_score,
                car_name,
                spec_name
            FROM owner_reviews
            WHERE 1=1
        """
        params = []

        # 渠道过滤
        if channels:
            placeholders = ','.join(['?' for _ in channels])
            query += f" AND channel IN ({placeholders})"
            params.extend(channels)

        query += " ORDER BY channel, koubei_id"

        if limit:
            query += f" LIMIT {limit}"

        print(f"[ETL Adapter] 执行口碑查询: {query}")
        print(f"[ETL Adapter] 参数: {params}")

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        # 转换为关键词提取格式
        results = []
        for row in rows:
            content = row['contents'] or ''

            # 过滤过短内容
            if len(content) < min_length:
                continue

            channel = row['channel']

            result = {
                'id': f"{channel}_{row['koubei_id']}",
                'text': content,
                'channel': channel,
                'channel_name': self.channel_map.get(channel, channel),
                'koubei_id': row['koubei_id'],
                'metadata': {
                    'title': row['title'],
                    'author': row['author'],
                    'publish_time': row['publish_time'],
                    'average_score': row['average_score'],
                    'car_name': row['car_name'],
                    'spec_name': row['spec_name'],
                    'source': 'review'
                }
            }
            results.append(result)

        print(f"[ETL Adapter] 获取到 {len(results)} 条口碑数据")
        return results

    def get_comments_for_extraction(self,
                                    channels: Optional[List[str]] = None,
                                    limit: Optional[int] = None,
                                    min_length: int = 10,
                                    max_length: int = 500) -> List[Dict[str, Any]]:
        """
        获取游客评论数据（用户互动）

        Args:
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制
            min_length: 最小内容长度
            max_length: 最大内容长度（过滤过长的评论）

        Returns:
            [
                {
                    'id': 'autohome_5759433_comment_1',
                    'text': '评论内容...',
                    'channel': 'autohome',
                    'channel_name': '汽车之家',
                    'koubei_id': 5759433,
                    'comment_id': 'xxx',
                    'metadata': {...}
                },
                ...
            ]
        """
        conn = self.db.get_connection()
        cursor = conn.cursor()

        # 构建查询（通过JOIN获取channel）
        query = """
            SELECT
                c.comment_id,
                c.koubei_id,
                r.channel,
                c.user_name,
                c.content,
                c.content_with_context,
                c.zan_count,
                c.publish_time,
                c.depth,
                c.parent_comment_id
            FROM tourist_comments c
            LEFT JOIN owner_reviews r ON c.koubei_id = r.koubei_id
            WHERE 1=1
        """
        params = []

        # 渠道过滤
        if channels:
            placeholders = ','.join(['?' for _ in channels])
            query += f" AND r.channel IN ({placeholders})"
            params.extend(channels)

        # 优先取点赞数多的评论
        query += " ORDER BY c.zan_count DESC, c.comment_id"

        if limit:
            query += f" LIMIT {limit}"

        print(f"[ETL Adapter] 执行评论查询: {query}")
        print(f"[ETL Adapter] 参数: {params}")

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        # 转换为关键词提取格式
        results = []
        for row in rows:
            # 优先使用带上下文的内容
            content = row['content_with_context'] or row['content'] or ''

            # 过滤过短或过长的内容
            if len(content) < min_length or len(content) > max_length:
                continue

            channel = row['channel']

            result = {
                'id': f"{channel}_{row['koubei_id']}_comment_{row['comment_id'][:20]}",
                'text': content,
                'channel': channel,
                'channel_name': self.channel_map.get(channel, channel),
                'koubei_id': row['koubei_id'],
                'comment_id': row['comment_id'],
                'metadata': {
                    'user_name': row['user_name'],
                    'zan_count': row['zan_count'],
                    'publish_time': row['publish_time'],
                    'depth': row['depth'],
                    'parent_comment_id': row['parent_comment_id'],
                    'source': 'comment'
                }
            }
            results.append(result)

        print(f"[ETL Adapter] 获取到 {len(results)} 条评论数据")
        return results

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取数据库统计信息

        Returns:
            {
                'owner_reviews': 总数,
                'segments': 总数,
                'tourist_comments': 总数,
                'by_channel': {
                    'autohome': {...},
                    'dongchedi': {...},
                    'douyin': {...}
                }
            }
        """
        conn = self.db.get_connection()
        cursor = conn.cursor()

        # 总数统计
        stats = {}

        cursor.execute("SELECT COUNT(*) as count FROM owner_reviews")
        stats['owner_reviews'] = cursor.fetchone()['count']

        cursor.execute("SELECT COUNT(*) as count FROM owner_review_segments")
        stats['segments'] = cursor.fetchone()['count']

        cursor.execute("SELECT COUNT(*) as count FROM tourist_comments")
        stats['tourist_comments'] = cursor.fetchone()['count']

        # 按渠道统计
        stats['by_channel'] = {}

        for channel in ['autohome', 'dongchedi', 'douyin']:
            cursor.execute("SELECT COUNT(*) as count FROM owner_reviews WHERE channel = ?", (channel,))
            reviews = cursor.fetchone()['count']

            # 段落通过JOIN统计
            cursor.execute("""
                SELECT COUNT(*) as count
                FROM owner_review_segments s
                LEFT JOIN owner_reviews r ON s.koubei_id = r.koubei_id
                WHERE r.channel = ?
            """, (channel,))
            segments = cursor.fetchone()['count']

            # 评论通过JOIN统计
            cursor.execute("""
                SELECT COUNT(*) as count
                FROM tourist_comments c
                LEFT JOIN owner_reviews r ON c.koubei_id = r.koubei_id
                WHERE r.channel = ?
            """, (channel,))
            comments = cursor.fetchone()['count']

            stats['by_channel'][channel] = {
                'owner_reviews': reviews,
                'segments': segments,
                'tourist_comments': comments
            }

        conn.close()

        return stats


# 测试代码
if __name__ == '__main__':
    print("=== ETL数据适配器测试 ===\n")

    adapter = ETLDataAdapter()

    # 1. 测试统计
    print("1. 数据库统计:")
    stats = adapter.get_statistics()
    print(f"   车主口碑: {stats['owner_reviews']} 条")
    print(f"   段落: {stats['segments']} 条")
    print(f"   游客评论: {stats['tourist_comments']} 条")
    print(f"\n   按渠道统计:")
    for channel, data in stats['by_channel'].items():
        print(f"   {channel}: 口碑{data['owner_reviews']} 段落{data['segments']} 评论{data['tourist_comments']}")

    # 2. 测试段落获取（汽车之家，限制5条）
    print("\n2. 获取汽车之家段落（限制5条）:")
    segments = adapter.get_segments_for_extraction(channels=['autohome'], limit=5)
    print(f"   总数: {len(segments)}")
    if segments:
        print(f"   示例:")
        seg = segments[0]
        print(f"     ID: {seg['id']}")
        print(f"   类型: {seg['segment_type']}")
        print(f"   文本: {seg['text'][:50]}...")
        print(f"   渠道: {seg['channel_name']}")

    # 3. 测试口碑获取（懂车帝，限制3条）
    print("\n3. 获取懂车帝口碑（限制3条）:")
    reviews = adapter.get_reviews_for_extraction(channels=['dongchedi'], limit=3)
    print(f"   总数: {len(reviews)}")
    if reviews:
        print(f"   示例:")
        review = reviews[0]
        print(f"     ID: {review['id']}")
        print(f"   文本: {review['text'][:50]}...")
        print(f"   渠道: {review['channel_name']}")

    # 4. 测试评论获取（抖音，限制5条）
    print("\n4. 获取抖音评论（限制5条）:")
    comments = adapter.get_comments_for_extraction(channels=['douyin'], limit=5)
    print(f"   总数: {len(comments)}")
    if comments:
        print(f"   示例:")
        comment = comments[0]
        print(f"     ID: {comment['id']}")
        print(f"   文本: {comment['text'][:50]}...")
        print(f"   点赞: {comment['metadata']['zan_count']}")

    print("\n=== 测试完成 ===")
