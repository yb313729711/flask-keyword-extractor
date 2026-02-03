# -*- coding: utf-8 -*-
"""
ETL批处理器 - 从ETL数据库批量提取关键词

支持的数据源：
1. segments - 段落表（推荐，结构化）
2. reviews - 车主口碑表（完整内容）
3. comments - 游客评论表（用户互动）

使用流程：
1. 初始化：processor = ETLBatchProcessor()
2. 查看统计：stats = processor.get_statistics()
3. 批量提取：results = processor.process_batch(source_type='segments', channels=['autohome'], limit=10)
"""

import os
import json
import time
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

from etl_data_adapter import ETLDataAdapter
from keyword_extractor import KeywordExtractor


class ETLBatchProcessor:
    """ETL批处理器"""

    def __init__(self, api_keys_file: str = None, output_dir: str = None):
        """
        初始化批处理器

        Args:
            api_keys_file: API密钥文件路径（默认为glm_api_keys.txt）
            output_dir: 输出目录（默认为data/etl_batch_results）
        """
        # 初始化适配器
        self.adapter = ETLDataAdapter()

        # 初始化关键词提取器
        if api_keys_file is None:
            # 默认API密钥文件
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent
            api_keys_file = project_root / 'glm_api_keys.txt'

        self.extractor = KeywordExtractor(str(api_keys_file))

        # 输出目录
        if output_dir is None:
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent
            output_dir = project_root / 'data' / 'etl_batch_results'

        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        print(f"[ETL Batch Processor] 输出目录: {self.output_dir}")

    def get_statistics(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        return self.adapter.get_statistics()

    def process_batch(self,
                     source_type: str = 'segments',
                     channels: Optional[List[str]] = None,
                     limit: Optional[int] = None,
                     min_length: Optional[int] = None) -> Dict[str, Any]:
        """
        批量处理关键词提取

        Args:
            source_type: 数据源类型 ('segments' | 'reviews' | 'comments')
            channels: 渠道列表（None表示所有渠道）
            limit: 最大数量限制
            min_length: 最小内容长度（None使用默认值）

        Returns:
            {
                'success': True/False,
                'total_count': 总数,
                'success_count': 成功数,
                'failed_count': 失败数,
                'results': [关键词结果列表],
                'output_file': 输出文件路径,
                'processing_time': 处理耗时（秒）
            }
        """
        start_time = time.time()

        print(f"\n{'='*60}")
        print(f"[ETL Batch Processor] 开始批处理")
        print(f"  数据源: {source_type}")
        print(f"  渠道: {channels or '全部'}")
        print(f"  限制: {limit or '不限制'}")
        print(f"{'='*60}\n")

        # 1. 根据数据源类型获取数据
        data_items = []

        if source_type == 'segments':
            data_items = self.adapter.get_segments_for_extraction(
                channels=channels,
                limit=limit,
                min_length=min_length or 20
            )
        elif source_type == 'reviews':
            data_items = self.adapter.get_reviews_for_extraction(
                channels=channels,
                limit=limit,
                min_length=min_length or 50
            )
        elif source_type == 'comments':
            data_items = self.adapter.get_comments_for_extraction(
                channels=channels,
                limit=limit,
                min_length=min_length or 10,
                max_length=500
            )
        else:
            return {
                'success': False,
                'error': f'不支持的数据源类型: {source_type}，请使用 segments/reviews/comments'
            }

        if not data_items:
            return {
                'success': False,
                'error': '没有找到符合条件的数据',
                'total_count': 0
            }

        total_count = len(data_items)
        print(f"[ETL Batch Processor] 获取到 {total_count} 条数据\n")

        # 2. 批量提取关键词
        results = []
        success_count = 0
        failed_count = 0

        for i, item in enumerate(data_items, 1):
            item_id = item['id']
            text = item['text']
            channel = item['channel']
            channel_name = item['channel_name']

            print(f"[{i}/{total_count}] 处理: {item_id}")
            print(f"  渠道: {channel_name}")
            print(f"  长度: {len(text)} 字符")
            print(f"  预览: {text[:50]}...")

            try:
                # 提取关键词
                keywords = self.extractor.extract_keywords(
                    text=text,
                    data_type='owner' if source_type != 'comments' else 'visitor',
                    channel=channel
                )

                # 合并元数据
                result = {
                    'id': item_id,
                    'text': text,
                    'channel': channel,
                    'channel_name': channel_name,
                    'keywords': keywords,
                    'metadata': item.get('metadata', {}),
                    'extraction_time': datetime.now().isoformat()
                }

                results.append(result)
                success_count += 1

                print(f"  ✓ 提取成功: {len(keywords)} 个关键词\n")

            except Exception as e:
                failed_count += 1
                print(f"  ✗ 提取失败: {e}\n")

                # 记录失败项
                results.append({
                    'id': item_id,
                    'text': text,
                    'channel': channel,
                    'channel_name': channel_name,
                    'error': str(e),
                    'metadata': item.get('metadata', {})
                })

        # 3. 保存结果
        output_file = self._save_results(
            results=results,
            source_type=source_type,
            channels=channels
        )

        # 4. 统计
        processing_time = time.time() - start_time

        summary = {
            'success': True,
            'total_count': total_count,
            'success_count': success_count,
            'failed_count': failed_count,
            'results': results,
            'output_file': str(output_file),
            'processing_time': round(processing_time, 2),
            'avg_time_per_item': round(processing_time / total_count, 2) if total_count > 0 else 0
        }

        print(f"\n{'='*60}")
        print(f"[ETL Batch Processor] 批处理完成")
        print(f"  总数: {total_count}")
        print(f"  成功: {success_count}")
        print(f"  失败: {failed_count}")
        print(f"  耗时: {processing_time:.2f} 秒")
        print(f"  平均: {summary['avg_time_per_item']:.2f} 秒/条")
        print(f"  输出: {output_file.name}")
        print(f"{'='*60}\n")

        return summary

    def _save_results(self,
                     results: List[Dict[str, Any]],
                     source_type: str,
                     channels: Optional[List[str]]) -> Path:
        """
        保存结果到JSON文件

        Args:
            results: 结果列表
            source_type: 数据源类型
            channels: 渠道列表

        Returns:
            输出文件路径
        """
        # 生成文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        channel_suffix = '_'.join(channels) if channels else 'all'
        filename = f"etl_keywords_{source_type}_{channel_suffix}_{timestamp}.json"

        output_file = self.output_dir / filename

        # 保存结果
        output_data = {
            'metadata': {
                'source_type': source_type,
                'channels': channels or ['all'],
                'timestamp': timestamp,
                'total_count': len(results),
                'export_time': datetime.now().isoformat()
            },
            'results': results
        }

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        return output_file


# 测试代码
if __name__ == '__main__':
    print("=== ETL批处理器测试 ===\n")

    processor = ETLBatchProcessor()

    # 1. 查看统计
    print("1. 数据库统计:")
    stats = processor.get_statistics()
    print(f"   段落: {stats['segments']} 条")
    print(f"   口碑: {stats['owner_reviews']} 条")
    print(f"   评论: {stats['tourist_comments']} 条\n")

    # 2. 测试段落提取（汽车之家，限制2条）
    print("2. 测试段落提取（汽车之家，限制2条）:")
    result = processor.process_batch(
        source_type='segments',
        channels=['autohome'],
        limit=2
    )

    if result['success']:
        print(f"\n   成功: {result['success_count']}/{result['total_count']}")
        print(f"   耗时: {result['processing_time']} 秒")
        print(f"   输出: {result['output_file']}")

        # 显示第一条结果
        if result['results']:
            first = result['results'][0]
            print(f"\n   示例结果:")
            print(f"     ID: {first['id']}")
            print(f"     渠道: {first['channel_name']}")
            if 'keywords' in first:
                print(f"     关键词数: {len(first['keywords'])}")
                if first['keywords']:
                    kw = first['keywords'][0]
                    print(f"     示例关键词: {kw.get('object')} - {kw.get('attribute')} - {kw.get('evaluation')}")
            else:
                print(f"     错误: {first.get('error', 'Unknown')}")

    print("\n=== 测试完成 ===")
