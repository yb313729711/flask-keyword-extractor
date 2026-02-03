# -*- coding: utf-8 -*-
"""
Excel数据适配器
从ETL导出的Excel文件读取数据，转换为关键词提取格式

支持的数据源：
1. segments - 段落表（Sheet: "段落"）
2. reviews - 车主口碑表（Sheet: "车主口碑"）
3. comments - 游客评论表（Sheet: "游客评论"）
"""

import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional


class ExcelDataAdapter:
    """Excel数据适配器"""

    def __init__(self, excel_dir: str = None):
        """
        初始化适配器

        Args:
            excel_dir: Excel文件目录（默认为桌面ETL结果目录）
        """
        if excel_dir is None:
            excel_dir = r"C:\Users\yangb\Desktop\0202-数据清洗逻辑更新\原始JSON示例文件\ETL结果"

        self.excel_dir = Path(excel_dir)
        self.channel_map = {
            'autohome': '汽车之家',
            'dongchedi': '懂车帝',
            'douyin': '抖音'
        }

        print(f"[Excel Adapter] Excel目录: {self.excel_dir}")

    def _find_excel_files(self, channels: Optional[List[str]] = None) -> List[Path]:
        """
        查找Excel文件

        Args:
            channels: 渠道列表（None表示所有渠道）

        Returns:
            Excel文件路径列表
        """
        excel_files = []

        # 列出目录下所有xlsx文件
        for file_path in self.excel_dir.glob('*.xlsx'):
            # 从文件名提取渠道
            channel = None
            for ch_key, ch_name in self.channel_map.items():
                if ch_name in file_path.name:
                    channel = ch_key
                    break

            # 渠道过滤
            if channel:
                if channels is None or channel in channels:
                    excel_files.append((file_path, channel))

        print(f"[Excel Adapter] 找到 {len(excel_files)} 个Excel文件")
        return excel_files

    def get_segments_from_excel(self,
                                channels: Optional[List[str]] = None,
                                limit: Optional[int] = None,
                                min_length: int = 20) -> List[Dict[str, Any]]:
        """
        从Excel文件读取段落数据

        Args:
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制
            min_length: 最小内容长度

        Returns:
            [
                {
                    'id': 'autohome_5759433_seg_1',
                    'text': '段落内容...',
                    'channel': 'autohome',
                    'channel_name': '汽车之家',
                    'koubei_id': 5759433,
                    'segment_type': '最满意',
                    'metadata': {...}
                },
                ...
            ]
        """
        excel_files = self._find_excel_files(channels)
        results = []

        for file_path, channel in excel_files:
            print(f"\n[Excel Adapter] 读取文件: {file_path.name}")
            print(f"  渠道: {channel}")

            try:
                # 读取"段落"Sheet
                df_segments = pd.read_excel(file_path, sheet_name='段落')

                # 检查是否有数据
                if df_segments.empty:
                    print(f"  跳过: 段落表为空")
                    continue

                print(f"  段落数量: {len(df_segments)}")

                # 处理每一行
                for idx, row in df_segments.iterrows():
                    # 检查长度限制
                    if limit and len(results) >= limit:
                        break

                    # 优先使用带上下文的内容
                    content_with_context = row.get('content_with_context')
                    if pd.notna(content_with_context) and str(content_with_context).strip():
                        content = str(content_with_context)
                    else:
                        content = str(row.get('content', ''))

                    # 过滤过短内容
                    if len(content) < min_length:
                        continue

                    # 获取koubei_id（可能是字符串或数字）
                    koubei_id = row.get('koubei_id')
                    if pd.isna(koubei_id):
                        continue

                    # 转换为字符串ID
                    try:
                        koubei_id = int(koubei_id)
                    except (ValueError, TypeError):
                        koubei_id = str(koubei_id)

                    segment_id = row.get('segment_id', idx)
                    segment_type = row.get('segment_type', '未分类')
                    if pd.isna(segment_type):
                        segment_type = '未分类'
                    segment_type = str(segment_type)

                    result = {
                        'id': f"{channel}_{koubei_id}_seg_{segment_id}",
                        'text': content,
                        'channel': channel,
                        'channel_name': self.channel_map.get(channel, channel),
                        'koubei_id': koubei_id,
                        'segment_type': segment_type,
                        'segment_id': segment_id,
                        'metadata': {
                            'score': row.get('score'),
                            'title': row.get('title'),
                            'order_index': row.get('order_index'),
                            'source_file': file_path.name,
                            'source': 'excel_segment'
                        }
                    }
                    results.append(result)

                print(f"  已加载: {len([r for r in results if r['channel'] == channel])} 条")

            except Exception as e:
                print(f"  错误: {e}")
                continue

        print(f"\n[Excel Adapter] 总共获取 {len(results)} 条段落数据")
        return results

    def get_reviews_from_excel(self,
                               channels: Optional[List[str]] = None,
                               limit: Optional[int] = None,
                               min_length: int = 50) -> List[Dict[str, Any]]:
        """
        从Excel文件读取车主口碑数据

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
        excel_files = self._find_excel_files(channels)
        results = []

        for file_path, channel in excel_files:
            print(f"\n[Excel Adapter] 读取文件: {file_path.name}")
            print(f"  渠道: {channel}")

            try:
                # 读取"车主口碑"Sheet
                df_reviews = pd.read_excel(file_path, sheet_name='车主口碑')

                # 检查是否有数据
                if df_reviews.empty:
                    print(f"  跳过: 车主口碑表为空")
                    continue

                print(f"  口碑数量: {len(df_reviews)}")

                # 处理每一行
                for idx, row in df_reviews.iterrows():
                    # 检查长度限制
                    if limit and len(results) >= limit:
                        break

                    content = str(row.get('contents', ''))

                    # 过滤过短内容
                    if len(content) < min_length:
                        continue

                    # 获取koubei_id
                    koubei_id = row.get('koubei_id')
                    if pd.isna(koubei_id):
                        continue

                    # 转换为字符串ID
                    try:
                        koubei_id = int(koubei_id)
                    except (ValueError, TypeError):
                        koubei_id = str(koubei_id)

                    result = {
                        'id': f"{channel}_{koubei_id}",
                        'text': content,
                        'channel': channel,
                        'channel_name': self.channel_map.get(channel, channel),
                        'koubei_id': koubei_id,
                        'metadata': {
                            'title': row.get('title'),
                            'author': row.get('author'),
                            'publish_time': row.get('publish_time'),
                            'average_score': row.get('average_score'),
                            'car_name': row.get('car_name'),
                            'spec_name': row.get('spec_name'),
                            'source_file': file_path.name,
                            'source': 'excel_review'
                        }
                    }
                    results.append(result)

                print(f"  已加载: {len([r for r in results if r['channel'] == channel])} 条")

            except Exception as e:
                print(f"  错误: {e}")
                continue

        print(f"\n[Excel Adapter] 总共获取 {len(results)} 条口碑数据")
        return results

    def get_comments_from_excel(self,
                                channels: Optional[List[str]] = None,
                                limit: Optional[int] = None,
                                min_length: int = 10,
                                max_length: int = 500) -> List[Dict[str, Any]]:
        """
        从Excel文件读取游客评论数据

        Args:
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制
            min_length: 最小内容长度
            max_length: 最大内容长度

        Returns:
            [
                {
                    'id': 'autohome_5759433_comment_xxx',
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
        excel_files = self._find_excel_files(channels)
        results = []

        for file_path, channel in excel_files:
            print(f"\n[Excel Adapter] 读取文件: {file_path.name}")
            print(f"  渠道: {channel}")

            try:
                # 读取"游客评论"Sheet
                df_comments = pd.read_excel(file_path, sheet_name='游客评论')

                # 检查是否有数据
                if df_comments.empty:
                    print(f"  跳过: 游客评论表为空")
                    continue

                print(f"  评论数量: {len(df_comments)}")

                # 按点赞数排序
                df_comments = df_comments.sort_values(by='zan_count', ascending=False)

                # 处理每一行
                for idx, row in df_comments.iterrows():
                    # 检查长度限制
                    if limit and len(results) >= limit:
                        break

                    # 优先使用带上下文的内容
                    content_with_context = row.get('content_with_context')
                    if pd.notna(content_with_context) and str(content_with_context).strip():
                        content = str(content_with_context)
                    else:
                        content = str(row.get('content', ''))

                    # 过滤过短或过长的内容
                    if len(content) < min_length or len(content) > max_length:
                        continue

                    # 获取koubei_id和comment_id
                    koubei_id = row.get('koubei_id')
                    comment_id = row.get('comment_id')

                    if pd.isna(koubei_id) or pd.isna(comment_id):
                        continue

                    # 转换ID
                    try:
                        koubei_id = int(koubei_id)
                    except (ValueError, TypeError):
                        koubei_id = str(koubei_id)

                    comment_id = str(comment_id)

                    result = {
                        'id': f"{channel}_{koubei_id}_comment_{comment_id[:20]}",
                        'text': content,
                        'channel': channel,
                        'channel_name': self.channel_map.get(channel, channel),
                        'koubei_id': koubei_id,
                        'comment_id': comment_id,
                        'metadata': {
                            'user_name': row.get('user_name'),
                            'zan_count': row.get('zan_count', 0),
                            'publish_time': row.get('publish_time'),
                            'depth': row.get('depth'),
                            'parent_comment_id': row.get('parent_comment_id'),
                            'source_file': file_path.name,
                            'source': 'excel_comment'
                        }
                    }
                    results.append(result)

                print(f"  已加载: {len([r for r in results if r['channel'] == channel])} 条")

            except Exception as e:
                print(f"  错误: {e}")
                continue

        print(f"\n[Excel Adapter] 总共获取 {len(results)} 条评论数据")
        return results

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取Excel文件统计信息

        Returns:
            {
                'total_files': 文件总数,
                'by_channel': {
                    'autohome': {'segments': N, 'reviews': M, 'comments': K},
                    ...
                }
            }
        """
        excel_files = self._find_excel_files()
        stats = {
            'total_files': len(excel_files),
            'by_channel': {}
        }

        for file_path, channel in excel_files:
            if channel not in stats['by_channel']:
                stats['by_channel'][channel] = {
                    'segments': 0,
                    'reviews': 0,
                    'comments': 0
                }

            try:
                # 读取各Sheet的数量
                df_segments = pd.read_excel(file_path, sheet_name='段落')
                stats['by_channel'][channel]['segments'] += len(df_segments)

                df_reviews = pd.read_excel(file_path, sheet_name='车主口碑')
                stats['by_channel'][channel]['reviews'] += len(df_reviews)

                df_comments = pd.read_excel(file_path, sheet_name='游客评论')
                stats['by_channel'][channel]['comments'] += len(df_comments)

            except Exception as e:
                print(f"[Excel Adapter] 统计错误 {file_path.name}: {e}")
                continue

        return stats


# 测试代码
if __name__ == '__main__':
    print("=== Excel数据适配器测试 ===\n")

    adapter = ExcelDataAdapter()

    # 1. 测试统计
    print("1. Excel文件统计:")
    stats = adapter.get_statistics()
    print(f"   文件总数: {stats['total_files']}")
    print(f"\n   按渠道统计:")
    for channel, data in stats['by_channel'].items():
        channel_name = adapter.channel_map.get(channel, channel)
        print(f"   {channel_name}: 段落{data['segments']} 口碑{data['reviews']} 评论{data['comments']}")

    # 2. 测试段落获取（所有渠道，限制10条）
    print("\n2. 获取段落（所有渠道，限制10条）:")
    segments = adapter.get_segments_from_excel(limit=10)
    print(f"   总数: {len(segments)}")
    if segments:
        print(f"\n   按渠道分布:")
        from collections import Counter
        channel_counts = Counter([s['channel_name'] for s in segments])
        for ch_name, count in channel_counts.items():
            print(f"     {ch_name}: {count} 条")

        print(f"\n   示例:")
        seg = segments[0]
        print(f"     ID: {seg['id']}")
        print(f"   类型: {seg['segment_type']}")
        print(f"   渠道: {seg['channel_name']}")
        print(f"   文本: {seg['text'][:50]}...")

    # 3. 测试评论获取（抖音，限制5条）
    print("\n3. 获取抖音评论（限制5条）:")
    comments = adapter.get_comments_from_excel(channels=['douyin'], limit=5)
    print(f"   总数: {len(comments)}")
    if comments:
        print(f"\n   示例:")
        comment = comments[0]
        print(f"     ID: {comment['id']}")
        print(f"   文本: {comment['text'][:50]}...")
        print(f"   点赞: {comment['metadata']['zan_count']}")

    print("\n=== 测试完成 ===")
