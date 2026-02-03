# -*- coding: utf-8 -*-
"""
Excel表格批处理模块
"""
import openpyxl
import os
from datetime import datetime
import traceback

class ExcelProcessor:
    """Excel表格处理器"""

    def __init__(self, upload_folder='uploads'):
        """初始化处理器"""
        self.upload_folder = upload_folder
        if not os.path.exists(upload_folder):
            os.makedirs(upload_folder)

    def read_excel(self, file_path):
        """
        读取Excel表格，返回数据列表

        返回格式:
        [
            {
                'channel': 'autohome',
                'channel_name': '汽车之家',
                'user_type': 'owner',
                'user_type_name': '车主',
                'content_id': '5702899',
                'content': '评论内容...',
                'car_model': '车型',
                'publish_time': '2025-10-02',
                'metadata': {...}
            },
            ...
        ]
        """
        try:
            wb = openpyxl.load_workbook(file_path, data_only=True)
            ws = wb.active

            # 读取表头
            headers = []
            for col in range(1, ws.max_column + 1):
                cell_value = ws.cell(row=1, column=col).value
                if cell_value:
                    headers.append(str(cell_value))

            # 查找关键列索引
            key_columns = self._find_key_columns(headers)

            if not key_columns['content']:
                raise ValueError("未找到'完整评价内容'列，请检查Excel表头")

            # 读取所有数据行
            data_rows = []
            for row in range(2, ws.max_row + 1):
                row_data = self._read_row(ws, row, key_columns, headers)
                if row_data and row_data.get('content'):
                    data_rows.append(row_data)

            wb.close()

            print(f"[INFO] Excel读取成功: 共{len(data_rows)}条数据")
            return {
                'success': True,
                'total': len(data_rows),
                'data': data_rows,
                'headers': headers
            }

        except Exception as e:
            print(f"[ERROR] Excel读取失败: {e}")
            traceback.print_exc()
            return {
                'success': False,
                'error': str(e)
            }

    def _find_key_columns(self, headers):
        """查找关键列的索引"""
        key_columns = {
            'channel': None,
            'user_type': None,
            'content_id': None,
            'content': None,
            'car_model': None,
            'publish_time': None,
            'likes': None,
            'comments': None,
            'views': None,
            'rating': None
        }

        for idx, header in enumerate(headers, 1):
            if '渠道ID' in header or '渠道' in header and 'ID' in header:
                key_columns['channel'] = idx
            elif '渠道' in header and 'ID' not in header:
                key_columns['channel_name'] = idx
            elif '用户类型' in header:
                key_columns['user_type'] = idx
            elif '内容ID' in header or '评论ID' in header:
                key_columns['content_id'] = idx
            elif '完整评价内容' in header or '评论内容' in header:
                key_columns['content'] = idx
            elif '车型' in header:
                key_columns['car_model'] = idx
            elif '发布时间' in header or '时间' in header:
                key_columns['publish_time'] = idx
            elif '点赞' in header:
                key_columns['likes'] = idx
            elif '评论数' in header:
                key_columns['comments'] = idx
            elif '浏览' in header:
                key_columns['views'] = idx
            elif '评分' in header:
                key_columns['rating'] = idx

        return key_columns

    def _read_row(self, ws, row_num, key_columns, headers):
        """读取单行数据"""
        try:
            # 读取内容（必需）
            content_col = key_columns['content']
            if not content_col:
                return None

            content = ws.cell(row=row_num, column=content_col).value
            if not content or not str(content).strip():
                return None

            content = str(content).strip()

            # 读取渠道
            channel_col = key_columns.get('channel')
            if channel_col:
                channel_value = ws.cell(row=row_num, column=channel_col).value
                channel = str(channel_value).strip().lower() if channel_value else 'autohome'
            else:
                channel = 'autohome'

            # 读取用户类型
            user_type_col = key_columns.get('user_type')
            if user_type_col:
                user_type_value = ws.cell(row=row_num, column=user_type_col).value
                user_type_str = str(user_type_value).strip() if user_type_value else '车主'
                # 映射用户类型
                user_type = 'owner' if '车主' in user_type_str else 'visitor'
            else:
                user_type = 'owner'

            # 读取内容ID
            content_id_col = key_columns.get('content_id')
            content_id = ''
            if content_id_col:
                content_id_value = ws.cell(row=row_num, column=content_id_col).value
                content_id = str(content_id_value).strip() if content_id_value else f'row_{row_num}'

            # 读取其他元数据
            metadata = {}
            for key, col_idx in key_columns.items():
                if col_idx and key not in ['channel', 'user_type', 'content', 'content_id']:
                    header_name = headers[col_idx - 1]
                    cell_value = ws.cell(row=row_num, column=col_idx).value
                    if cell_value is not None:
                        metadata[header_name] = cell_value

            return {
                'channel': channel,
                'user_type': user_type,
                'content_id': content_id,
                'content': content,
                'metadata': metadata,
                'row_num': row_num
            }

        except Exception as e:
            print(f"[ERROR] 读取第{row_num}行失败: {e}")
            return None

    def save_uploaded_file(self, file):
        """保存上传的文件"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"batch_{timestamp}_{file.filename}"
        file_path = os.path.join(self.upload_folder, filename)
        file.save(file_path)
        return file_path
