# -*- coding: utf-8 -*-
"""
Excel导出管理器
功能：
1. 从batch_id导出批处理结果
2. 合并原始数据和提取结果
3. 支持过程文件导出
4. 生成完整的Excel报告
"""

import os
import json
from datetime import datetime
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter


class ExcelExportManager:
    """Excel导出管理器"""

    def __init__(self, output_dir=None):
        """初始化导出管理器"""
        # 如果未指定，使用项目根目录（web_app的父目录）下的exports
        if output_dir is None:
            # 从web_app目录获取项目根目录
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent
            output_dir = project_root / 'exports'

        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_batch_results(self, batch_id, original_data=None):
        """
        导出批处理结果为Excel

        Args:
            batch_id: 批次ID
            original_data: 原始数据列表（可选）

        Returns:
            dict: {
                'success': True/False,
                'file_path': '导出文件路径',
                'file_name': '文件名',
                'error': '错误信息'
            }
        """
        try:
            # 1. 加载批处理结果
            batch_results = self._load_batch_results(batch_id)
            if not batch_results:
                return {'success': False, 'error': '未找到批处理结果'}

            # 2. 创建Excel文件
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            file_name = f'关键词提取结果_{batch_id}_{timestamp}.xlsx'
            file_path = self.output_dir / file_name

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "提取结果"

            # 3. 写入表头和数据
            self._write_results_sheet(ws, batch_results, original_data)

            # 4. 添加统计摘要Sheet
            self._write_summary_sheet(wb, batch_results)

            # 5. 添加失败明细Sheet
            self._write_failed_sheet(wb, batch_results)

            # 6. 保存文件
            wb.save(file_path)
            wb.close()

            print(f"[ExportManager] 导出成功: {file_name}")
            return {
                'success': True,
                'file_path': str(file_path),
                'file_name': file_name,
                'total_rows': len(batch_results)
            }

        except Exception as e:
            print(f"[ExportManager] 导出失败: {e}")
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e)}

    def _load_batch_results(self, batch_id):
        """加载批处理结果"""
        # 使用项目根目录（web_app的父目录）
        current_file = Path(__file__).resolve()
        project_root = current_file.parent.parent
        batch_cache_dir = project_root / 'data' / 'batch_cache' / batch_id

        # 优先加载最终结果
        final_file = batch_cache_dir / 'final_results.json'
        if final_file.exists():
            with open(final_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('results', [])

        # 如果没有最终结果，合并批次文件
        results = []
        if batch_cache_dir.exists():
            batch_files = sorted(batch_cache_dir.glob('batch_*.json'))

            for batch_file in batch_files:
                with open(batch_file, 'r', encoding='utf-8') as f:
                    batch_data = json.load(f)
                    results.extend(batch_data.get('results', []))

        return results

    def _write_results_sheet(self, ws, results, original_data=None):
        """写入结果主表"""

        # 表头
        headers = [
            '序号',
            '内容ID',
            '渠道',
            '用户类型',
            '原始内容',
            '段落数',
            '关键词数',
            '提取状态',
            '提取结果',
            '处理时间'
        ]

        ws.append(headers)

        # 表头样式
        header_style = {
            'font': Font(bold=True, color='FFFFFF'),
            'fill': PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid'),
            'alignment': Alignment(horizontal='center', vertical='center'),
            'border': Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        }

        for col_num, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_num)
            cell.font = header_style['font']
            cell.fill = header_style['fill']
            cell.alignment = header_style['alignment']
            cell.border = header_style['border']

        # 数据行
        for idx, result in enumerate(results, 1):
            # 查找原始数据
            original_content = ''
            if original_data:
                for item in original_data:
                    if item.get('content_id') == result.get('content_id'):
                        original_content = item.get('content', '')
                        break

            # 提取结果JSON
            extraction_result = {}
            if result.get('success'):
                extraction_result = {
                    'segments': result.get('segments', []),
                    'total_keywords': result.get('total_keywords', 0)
                }

            row_data = [
                idx,
                result.get('content_id', ''),
                self._get_channel_name(result.get('channel')),
                self._get_user_type_name(result.get('user_type')),
                original_content[:100] + '...' if len(original_content) > 100 else original_content,
                result.get('total_segments', 0),
                result.get('total_keywords', 0) if result.get('success') else 0,
                '成功' if result.get('success') else '失败',
                json.dumps(extraction_result, ensure_ascii=False),
                result.get('timestamp', '')
            ]

            ws.append(row_data)

            # 状态列颜色标记
            status_cell = ws.cell(row=idx + 1, column=8)
            if result.get('success'):
                status_cell.fill = PatternFill(start_color='C6EFCE', end_color='C6EFCE', fill_type='solid')
            else:
                status_cell.fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')

        # 调整列宽
        column_widths = {
            'A': 8,   # 序号
            'B': 20,  # 内容ID
            'C': 12,  # 渠道
            'D': 12,  # 用户类型
            'E': 50,  # 原始内容
            'F': 10,  # 段落数
            'G': 10,  # 关键词数
            'H': 12,  # 提取状态
            'I': 40,  # 提取结果
            'J': 20   # 处理时间
        }

        for col, width in column_widths.items():
            ws.column_dimensions[col].width = width

        # 冻结首行
        ws.freeze_panes = 'A2'

    def _write_summary_sheet(self, wb, results):
        """写入统计摘要Sheet"""
        ws = wb.create_sheet('统计摘要')

        # 统计数据
        total_count = len(results)
        success_count = sum(1 for r in results if r.get('success'))
        failed_count = total_count - success_count
        success_rate = (success_count / total_count * 100) if total_count > 0 else 0

        total_segments = sum(r.get('total_segments', 0) for r in results if r.get('success'))
        total_keywords = sum(r.get('total_keywords', 0) for r in results if r.get('success'))
        avg_keywords_per_item = (total_keywords / success_count) if success_count > 0 else 0

        # 写入数据
        summary_data = [
            ['统计项', '数值', '说明'],
            ['总处理数', total_count, '所有提交的数据条数'],
            ['成功提取', success_count, '成功提取关键词的条数'],
            ['提取失败', failed_count, '提取失败的条数'],
            ['成功率', f'{success_rate:.2f}%', '成功提取占比'],
            ['', '', ''],
            ['总段落数', total_segments, '所有成功数据的段落总数'],
            ['总关键词数', total_keywords, '所有成功数据提取的关键词总数'],
            ['平均关键词数', f'{avg_keywords_per_item:.2f}', '每条数据的平均关键词数'],
        ]

        for row in summary_data:
            ws.append(row)

        # 样式
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        header_font = Font(bold=True, color='FFFFFF')

        for col_num in [1, 2, 3]:
            cell = ws.cell(row=1, column=col_num)
            cell.fill = header_fill
            cell.font = header_font

        # 调整列宽
        ws.column_dimensions['A'].width = 20
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 30

    def _write_failed_sheet(self, wb, results):
        """写入失败明细Sheet"""
        failed_results = [r for r in results if not r.get('success')]

        if not failed_results:
            return

        ws = wb.create_sheet('失败明细')

        headers = ['序号', '内容ID', '错误信息', '时间']
        ws.append(headers)

        # 表头样式
        for col_num in [1, 2, 3, 4]:
            cell = ws.cell(row=1, column=col_num)
            cell.fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')
            cell.font = Font(bold=True)

        for idx, result in enumerate(failed_results, 1):
            ws.append([
                idx,
                result.get('content_id', ''),
                result.get('error', '未知错误'),
                result.get('timestamp', '')
            ])

        # 调整列宽
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 20
        ws.column_dimensions['C'].width = 50
        ws.column_dimensions['D'].width = 20

    def _get_channel_name(self, channel_code):
        """获取渠道名称"""
        channel_map = {
            'autohome': '汽车之家',
            'dongchedi': '懂车帝',
            'yiche': '易车'
        }
        return channel_map.get(channel_code, channel_code)

    def _get_user_type_name(self, user_type):
        """获取用户类型名称"""
        type_map = {
            'owner': '车主',
            'visitor': '游客'
        }
        return type_map.get(user_type, user_type)


def demo_usage():
    """使用示例"""
    manager = ExcelExportManager()

    # 导出批处理结果
    result = manager.export_batch_results(
        batch_id='batch_20260129_213610',
        original_data=None
    )

    if result['success']:
        print(f"导出成功: {result['file_name']}")
    else:
        print(f"导出失败: {result['error']}")
