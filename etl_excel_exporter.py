# -*- coding: utf-8 -*-
"""
ETL Excel导出管理器
负责将ETL处理结果导出为Excel（多Sheet）
阶段一：支持车主口碑导出
预留：段落、关键词、游客评论的导出接口
"""

import pandas as pd
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List
from etl_db_manager import ETLDatabaseManager
import re


def clean_illegal_characters(df):
    """
    清理DataFrame中的非法字符（防止Excel导出错误）

    Args:
        df: pandas DataFrame

    Returns:
        清理后的DataFrame
    """
    # openpyxl不允许的字符：\x00, \x01, \x02, ..., \x08, \x0b, \x0c, \x0d, \x0e, \x0f
    # 特别是 \f (换页符 \x0c) 会导致 IllegalCharacterError
    illegal_chars_pattern = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

    def clean_text(text):
        """清理单个文本值"""
        if text is None or pd.isna(text):
            return text
        if isinstance(text, str):
            # 移除非法字符
            return illegal_chars_pattern.sub('', text)
        return text

    # 创建副本以避免修改原数据
    df_clean = df.copy()

    # 清理所有字符串列
    for col in df_clean.columns:
        if df_clean[col].dtype == 'object':
            df_clean[col] = df_clean[col].apply(clean_text)

    return df_clean


class ETLExcelExporter:
    """ETL Excel导出器"""

    def __init__(self, export_dir: str = None):
        """
        初始化导出器

        Args:
            export_dir: 导出目录，默认为web_app/exports/etl/summary
        """
        if export_dir is None:
            current_file = Path(__file__).resolve()
            export_dir = current_file.parent / 'exports' / 'etl' / 'summary'

        self.export_dir = Path(export_dir)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def export_etl_results(self, etl_id: str, etl_manager: Any) -> Dict[str, Any]:
        """
        导出ETL处理结果（多Sheet Excel）

        Args:
            etl_id: ETL任务ID
            etl_manager: ETL管理器对象

        Returns:
            {
                "success": true,
                "file_name": "etl_results_20260202_1430.xlsx",
                "file_path": "完整路径",
                "sheet_count": 5
            }
        """
        # 生成包含渠道名称的文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # 渠道名称映射
        channel_map = {
            'autohome': '汽车之家',
            'dongchedi': '懂车帝',
            'douyin': '抖音'
        }
        channel_key = etl_manager.channel if hasattr(etl_manager, 'channel') else 'unknown'
        channel_display = channel_map.get(channel_key, channel_key)

        file_name = f"etl_results_{channel_display}_{timestamp}.xlsx"
        file_path = self.export_dir / file_name

        print(f"[Excel Export] 导出目录: {self.export_dir}")
        print(f"[Excel Export] 渠道: {channel_key} -> {channel_display}")
        print(f"[Excel Export] 文件名: {file_name}")
        print(f"[Excel Export] 完整路径: {file_path}")
        print(f"[Excel Export] 导出目录是否存在: {self.export_dir.exists()}")

        try:
            # 创建Excel writer
            with pd.ExcelWriter(str(file_path), engine='openpyxl') as writer:
                # Sheet1: 处理概览
                self._export_summary_sheet(writer, etl_manager)

                # Sheet2: 车主口碑（阶段一）
                self._export_owner_reviews_sheet(writer, etl_manager.channel)

                # Sheet3: 段落（阶段二）
                self._export_segments_sheet(writer)

                # Sheet4: 游客评论（阶段五）
                self._export_tourist_comments_sheet(writer)

            # 验证文件是否创建成功
            if file_path.exists():
                file_size = file_path.stat().st_size
                print(f"[Excel Export] 文件创建成功！大小: {file_size} 字节")
            else:
                print(f"[Excel Export] 警告：文件未创建！")

            return {
                "success": True,
                "file_name": file_name,
                "file_path": str(file_path),
                "sheet_count": 4,  # 概览+口碑+段落+游客评论
                "export_time": datetime.now().isoformat()
            }

        except Exception as e:
            import traceback
            print(f"[Excel Export] 导出失败: {e}")
            print(f"[Excel Export] 异常详情: {traceback.format_exc()}")
            return {
                "success": False,
                "error": str(e)
            }

    def _export_summary_sheet(self, writer, etl_manager: Any):
        """
        导出处理概览（Sheet1）

        Args:
            writer: ExcelWriter对象
            etl_manager: ETL管理器
        """
        progress = etl_manager.progress

        # 统计数据
        summary_data = {
            '指标': ['ETL任务ID', '渠道', '总文件数', '成功数量', '跳过数量',
                     '失败数量', '处理状态', '开始时间', '结束时间', '耗时(秒)'],
            '值': [
                progress.get('etl_id'),
                progress.get('channel'),
                progress.get('total_files', 0),
                progress.get('success_count', 0),
                progress.get('skip_count', 0),
                progress.get('fail_count', 0),
                progress.get('status'),
                progress.get('start_time', ''),
                progress.get('end_time', ''),
                self._calculate_duration(
                    progress.get('start_time'),
                    progress.get('end_time')
                )
            ]
        }

        df_summary = pd.DataFrame(summary_data)

        # 清理非法字符（防止Excel导出错误）
        df_summary = clean_illegal_characters(df_summary)

        # 写入Excel
        df_summary.to_excel(writer, sheet_name='处理概览', index=False)

        # 格式化
        worksheet = writer.sheets['处理概览']
        worksheet.column_dimensions['A'].width = 20
        worksheet.column_dimensions['B'].width = 15

    def _export_owner_reviews_sheet(self, writer, channel: str):
        """
        导出车主口碑数据（Sheet2）

        Args:
            writer: ExcelWriter对象
            channel: 渠道
        """
        db = ETLDatabaseManager()

        # 查询数据
        reviews = db.get_all_owner_reviews(channel=channel)

        if not reviews:
            # 如果没有数据，创建空表格（包含原文链接）
            df_empty = pd.DataFrame(columns=[
                'koubei_id', 'channel', 'title', 'author', 'contents',
                'publish_time', 'average_score', 'car_name', 'spec_name',
                'buy_price', 'buy_place', 'bought_date', 'location', 'source_url', 'created_at'
            ])
            df_empty.to_excel(writer, sheet_name='车主口碑', index=False)
            return

        # 转换为DataFrame
        df = pd.DataFrame(reviews)

        # 选择需要的列（添加contents和source_url字段）
        columns = [
            'koubei_id', 'channel', 'title', 'author', 'contents',
            'publish_time', 'average_score', 'car_name', 'spec_name',
            'buy_price', 'buy_place', 'bought_date', 'location', 'source_url', 'created_at'
        ]

        # 确保所有列都存在
        available_columns = [col for col in columns if col in df.columns]
        df_export = df[available_columns]

        # 清理非法字符（防止Excel导出错误）
        df_export = clean_illegal_characters(df_export)

        # 写入Excel
        df_export.to_excel(writer, sheet_name='车主口碑', index=False)

        # 格式化列宽
        worksheet = writer.sheets['车主口碑']
        worksheet.column_dimensions['A'].width = 20  # koubei_id
        worksheet.column_dimensions['C'].width = 30  # title
        worksheet.column_dimensions['D'].width = 15  # author
        worksheet.column_dimensions['E'].width = 60  # contents (评论内容)
        worksheet.column_dimensions['N'].width = 50  # source_url (原文链接)

    def _export_segments_sheet(self, writer):
        """
        导出段落数据（Sheet3）- 阶段二（含筛查结果+父子关系）

        Args:
            writer: ExcelWriter对象
        """
        db = ETLDatabaseManager()

        # 查询所有段落数据（包含筛查字段）
        segments = db.get_all_segments()

        if not segments:
            # 如果没有数据，创建空表格（包含筛查字段和父子关系字段）
            df_empty = pd.DataFrame(columns=[
                'segment_id', 'koubei_id', 'segment_type',
                'content', 'score', 'order_index', 'parent_segment_id', 'is_sub_segment',
                'channel', 'title',
                'is_relevant', 'relevance_level', 'matched_keywords',
                'match_count', 'filter_reason'
            ])
            df_empty.to_excel(writer, sheet_name='段落', index=False)
            return

        # 转换为DataFrame
        df = pd.DataFrame(segments)

        # 选择需要的列（添加父段落ID、子段落标记和筛查字段）
        columns = [
            'segment_id', 'koubei_id', 'segment_type',
            'content', 'score', 'order_index', 'parent_segment_id', 'is_sub_segment',
            'channel', 'title',
            'is_relevant', 'relevance_level', 'matched_keywords',
            'match_count', 'filter_reason'
        ]

        # 确保所有列都存在
        available_columns = [col for col in columns if col in df.columns]
        df_export = df[available_columns]

        # 清理非法字符（防止Excel导出错误）
        df_export = clean_illegal_characters(df_export)

        # 写入Excel
        df_export.to_excel(writer, sheet_name='段落', index=False)

        # 格式化列宽
        worksheet = writer.sheets['段落']
        worksheet.column_dimensions['A'].width = 10  # segment_id
        worksheet.column_dimensions['B'].width = 20  # koubei_id
        worksheet.column_dimensions['C'].width = 15  # segment_type
        worksheet.column_dimensions['D'].width = 60  # content
        worksheet.column_dimensions['E'].width = 8   # score
        worksheet.column_dimensions['F'].width = 10  # order_index
        worksheet.column_dimensions['G'].width = 15  # parent_segment_id（父段落ID）
        worksheet.column_dimensions['H'].width = 12  # is_sub_segment
        worksheet.column_dimensions['I'].width = 15  # channel
        worksheet.column_dimensions['J'].width = 30  # title
        worksheet.column_dimensions['K'].width = 12  # is_relevant
        worksheet.column_dimensions['L'].width = 12  # relevance_level
        worksheet.column_dimensions['M'].width = 30  # matched_keywords
        worksheet.column_dimensions['N'].width = 10  # match_count
        worksheet.column_dimensions['O'].width = 30  # filter_reason

    def _export_keywords_sheet(self, writer):
        """
        导出段落数据（Sheet3）- 预留接口

        Args:
            writer: ExcelWriter对象
        """
        # 阶段二实现
        pass

    def _export_keywords_sheet(self, writer):
        """
        导出关键词数据（Sheet4） - 预留接口

        Args:
            writer: ExcelWriter对象
        """
        # 阶段三实现
        pass

    def _export_tourist_comments_sheet(self, writer):
        """
        导出游客评论数据（Sheet4）- 阶段五（支持层级结构）

        Args:
            writer: ExcelWriter对象
        """
        db = ETLDatabaseManager()

        # 查询所有游客评论
        comments = db.get_tourist_comments()

        if not comments:
            # 如果没有数据，创建空表格（包含层级字段）
            df_empty = pd.DataFrame(columns=[
                'comment_id', 'koubei_id', 'channel',
                'parent_comment_id', 'depth',
                'user_name', 'content', 'content_with_context',
                'zan_count', 'publish_time', 'order_index'
            ])
            df_empty.to_excel(writer, sheet_name='游客评论', index=False)
            return

        # 转换为DataFrame
        df = pd.DataFrame(comments)

        # 选择需要的列（添加层级和上下文字段）
        columns = [
            'comment_id', 'koubei_id', 'channel',
            'parent_comment_id', 'depth',
            'user_name', 'content', 'content_with_context',
            'zan_count', 'publish_time', 'order_index'
        ]

        # 确保所有列都存在
        available_columns = [col for col in columns if col in df.columns]
        df_export = df[available_columns]

        # 清理非法字符（防止Excel导出错误）
        df_export = clean_illegal_characters(df_export)

        # 写入Excel
        df_export.to_excel(writer, sheet_name='游客评论', index=False)

        # 格式化列宽
        worksheet = writer.sheets['游客评论']
        worksheet.column_dimensions['A'].width = 20  # comment_id
        worksheet.column_dimensions['B'].width = 20  # koubei_id
        worksheet.column_dimensions['C'].width = 12  # channel
        worksheet.column_dimensions['D'].width = 20  # parent_comment_id
        worksheet.column_dimensions['E'].width = 8   # depth
        worksheet.column_dimensions['F'].width = 15  # user_name
        worksheet.column_dimensions['G'].width = 50  # content (原始内容)
        worksheet.column_dimensions['H'].width = 60  # content_with_context (组合上下文)
        worksheet.column_dimensions['I'].width = 10  # zan_count
        worksheet.column_dimensions['J'].width = 20  # publish_time
        worksheet.column_dimensions['K'].width = 10  # order_index

    def _calculate_duration(self, start_time: str, end_time: str) -> float:
        """
        计算处理耗时（秒）

        Args:
            start_time: 开始时间（ISO格式）
            end_time: 结束时间（ISO格式）

        Returns:
            耗时（秒）
        """
        try:
            if not start_time or not end_time:
                return 0

            start = datetime.fromisoformat(start_time)
            end = datetime.fromisoformat(end_time)
            duration = (end - start).total_seconds()

            return round(duration, 2)

        except Exception:
            return 0


# 使用示例
if __name__ == "__main__":
    import sys

    print("=" * 50)
    print("测试ETL Excel导出器")
    print("=" * 50)

    # 创建导出器
    exporter = ETLExcelExporter()

    print(f"\n导出目录: {exporter.export_dir}")

    # 创建模拟的ETL管理器用于测试
    class MockETLManager:
        def __init__(self):
            self.progress = {
                'etl_id': 'etl_test_001',
                'channel': 'autohome',
                'total_files': 4,
                'success_count': 3,
                'skip_count': 1,
                'fail_count': 0,
                'status': 'completed',
                'start_time': '2026-02-02 14:00:00',
                'end_time': '2026-02-02 14:05:30'
            }

    mock_manager = MockETLManager()

    # 测试导出
    print("\n测试导出...")
    result = exporter.export_etl_results('etl_test_001', mock_manager)

    if result['success']:
        print(f"导出成功！")
        print(f"文件名: {result['file_name']}")
        print(f"路径: {result['file_path']}")
        print(f"Sheet数量: {result['sheet_count']}")
        print(f"导出时间: {result['export_time']}")
    else:
        print(f"导出失败: {result.get('error')}")
        sys.exit(1)

    print("\n测试完成！")
