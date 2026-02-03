# -*- coding: utf-8 -*-
"""
ETL批量提取路由
处理从ETL Excel文件批量提取关键词的API请求（全量自动提取版本）
支持SSE实时进度推送 + 多API并行处理
"""

from flask import Blueprint, request, jsonify, send_file, Response
from werkzeug.utils import secure_filename
import os
from pathlib import Path
from datetime import datetime
import traceback
import pandas as pd
import json
import time
import threading
import uuid

# 导入并行批处理器和关键词提取器
from parallel_batch_processor import ParallelBatchProcessor
from keyword_extractor import KeywordExtractor

# 创建Blueprint
etl_batch_blueprint = Blueprint('etl_batch', __name__)

# 上传目录
UPLOAD_FOLDER = Path(__file__).parent / 'uploads' / 'etl_batch'
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

# 输出目录
OUTPUT_DIR = Path(__file__).parent.parent / 'data' / 'etl_batch_results'
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# 全局任务进度存储
etl_batch_progress = {}

# 全局任务控制标志（用于暂停/恢复/取消）
etl_batch_control = {}


def merge_interim_files(batch_id, interim_files_list, final_results, timestamp):
    """
    合并所有中间文件为一个最终文件（过程保险策略）

    Args:
        batch_id: 批次ID
        interim_files_list: 中间文件列表
        final_results: 最终结果（用于验证）
        timestamp: 时间戳

    Returns:
        合并结果
    """
    try:
        merge_start_time = time.time()

        # 获取品牌和车型信息（从第一个中间文件）
        if interim_files_list:
            first_interim_info = interim_files_list[0]
            # 从文件名中提取品牌和车型
            # 格式: interim_{brand}_{model}_{batch_id}_{count}_{timestamp}.json
            json_file = first_interim_info.get('json_file', '')
            parts = json_file.replace('interim_', '').replace('.json', '').split('_')
            if len(parts) >= 2:
                safe_brand = parts[0]
                safe_model = parts[1]
            else:
                safe_brand = 'all'
                safe_model = 'data'
        else:
            safe_brand = 'all'
            safe_model = 'data'

        # 合并后的文件名
        merged_json_filename = f"merged_{safe_brand}_{safe_model}_{batch_id}_{timestamp}.json"
        merged_excel_filename = f"merged_{safe_brand}_{safe_model}_{batch_id}_{timestamp}.xlsx"

        merged_json_file = OUTPUT_DIR / merged_json_filename
        merged_excel_file = OUTPUT_DIR / merged_excel_filename

        # 方案1: 使用内存中的final_results直接保存（最可靠）
        print(f"[Merge] 使用内存中的最终结果合并，共{len(final_results)}条记录")

        # 保存合并后的JSON
        output_data = {
            'metadata': {
                'source_types': ['segments', 'comments'],
                'timestamp': timestamp,
                'total_count': len(final_results),
                'success_count': sum(1 for r in final_results if r.get('keywords')),
                'failed_count': sum(1 for r in final_results if not r.get('keywords')),
                'merge_time': datetime.now().isoformat(),
                'is_merged': True,
                'interim_files_count': len(interim_files_list)
            },
            'interim_files': interim_files_list,
            'results': final_results
        }

        with open(merged_json_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        print(f"[Merge] 合并JSON已保存: {merged_json_filename}")

        # 保存合并后的Excel
        try:
            excel_rows = []
            for r in final_results:
                channel = r['channel']
                source_type = r['source_type']
                brand_name = r.get('brand_name', 'unknown')
                model_name = r.get('model_name', 'unknown')
                koubei_id = r.get('koubei_id', '')
                segment_id = r.get('segment_id', '')
                comment_id = r.get('comment_id', '')

                base_fields = {
                    'keyword_id': '',
                    'brand_name': brand_name,
                    'model_name': model_name,
                    'koubei_id': koubei_id,
                    'segment_id': segment_id,
                    'comment_id': comment_id,
                    'source_type': source_type,
                    'channel': channel,
                    'source_file': r.get('source_file', '') or r.get('metadata', {}).get('source_file', ''),
                    'extraction_time': r.get('extraction_time', ''),
                    'extraction_status': 'success' if 'keywords' in r else 'failed',
                    'error_message': r.get('error', '')
                }

                keywords = r.get('keywords', [])

                if keywords:
                    for kw in keywords:
                        unique_id = str(uuid.uuid4())[:8]
                        if segment_id:
                            keyword_id = f"kw_{koubei_id}_s{segment_id}_{unique_id}"
                        elif comment_id:
                            keyword_id = f"kw_{koubei_id}_c{comment_id}_{unique_id}"
                        else:
                            keyword_id = f"kw_{koubei_id}_{unique_id}"

                        row = base_fields.copy()
                        row.update({
                            'keyword_id': keyword_id,
                            'domain': kw.get('domain', ''),
                            'component': kw.get('component', ''),
                            'attribute': kw.get('attribute', ''),
                            'description': kw.get('description', ''),
                            'value': kw.get('value', ''),
                            'attitude': kw.get('attitude', ''),
                            'original_text': r['text']
                        })
                        excel_rows.append(row)
                else:
                    # 失败的记录也要保留
                    row = base_fields.copy()
                    row.update({
                        'keyword_id': '',
                        'domain': '',
                        'component': '',
                        'attribute': '',
                        'description': '',
                        'value': '',
                        'attitude': '',
                        'original_text': r['text']
                    })
                    excel_rows.append(row)

            if excel_rows:
                df_excel = pd.DataFrame(excel_rows)
                column_order = [
                    'keyword_id', 'brand_name', 'model_name', 'koubei_id', 'segment_id', 'comment_id',
                    'source_type', 'channel', 'extraction_status', 'error_message',
                    'domain', 'component', 'attribute', 'description', 'value', 'attitude',
                    'original_text', 'source_file', 'extraction_time'
                ]
                df_excel = df_excel[[col for col in column_order if col in df_excel.columns]]
                df_excel.to_excel(merged_excel_file, index=False, engine='openpyxl')
                print(f"[Merge] 合并Excel已保存: {merged_excel_filename} ({len(excel_rows)}条)")
            else:
                print(f"[Merge] 没有记录，跳过合并Excel保存")
                merged_excel_filename = None

        except Exception as e:
            print(f"[Merge] 合并Excel保存失败: {e}")
            traceback.print_exc()
            merged_excel_filename = None

        merge_time = round(time.time() - merge_start_time, 2)

        return {
            'success': True,
            'merged_json_file': merged_json_filename,
            'merged_excel_file': merged_excel_filename,
            'merged_filename': merged_json_filename,  # 兼容字段
            'merge_time': merge_time,
            'total_records': len(final_results)
        }

    except Exception as e:
        print(f"[Merge] 合并失败: {e}")
        traceback.print_exc()
        return {
            'success': False,
            'error': str(e)
        }


def save_interim_results(batch_id, processed_count, interim_results, success_count, failed_count):
    """
    保存中间结果到文件（批量增量保存）

    Args:
        batch_id: 批次ID
        processed_count: 已处理数量
        interim_results: 中间结果列表
        success_count: 成功数量
        failed_count: 失败数量
    """
    try:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

        # 获取品牌和车型信息
        if interim_results:
            brand_name = interim_results[0].get('brand_name', 'unknown')
            model_name = interim_results[0].get('model_name', 'unknown')
            safe_brand = ''.join(c for c in brand_name if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_model = ''.join(c for c in model_name if c.isalnum() or c in (' ', '-', '_')).strip()
        else:
            safe_brand = 'all'
            safe_model = 'data'

        # 保存JSON中间文件
        json_filename = f"interim_{safe_brand}_{safe_model}_{batch_id}_{processed_count}_{timestamp}.json"
        json_file = OUTPUT_DIR / json_filename

        output_data = {
            'metadata': {
                'batch_id': batch_id,
                'processed_count': processed_count,
                'success_count': success_count,
                'failed_count': failed_count,
                'timestamp': timestamp,
                'is_interim': True  # 标记为中间文件
            },
            'results': interim_results
        }

        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        # 保存Excel中间文件
        excel_filename = f"interim_{safe_brand}_{safe_model}_{batch_id}_{processed_count}_{timestamp}.xlsx"
        excel_file = OUTPUT_DIR / excel_filename

        excel_rows = []
        for r in interim_results:
            keywords = r.get('keywords', [])
            if keywords:
                for kw in keywords:
                    excel_rows.append({
                        'ID': r['id'],
                        '文本': r['text'][:100],  # 限制长度
                        '渠道': r['channel'],
                        '来源类型': r['source_type'],
                        '品牌': r.get('brand_name', ''),
                        '车型': r.get('model_name', ''),
                        '领域': kw.get('domain', ''),
                        '部件': kw.get('component', ''),
                        '属性': kw.get('attribute', ''),
                        '描述': kw.get('description', ''),
                        '观点': kw.get('value', ''),
                        '态度': kw.get('attitude', ''),
                        '口碑ID': r['koubei_id'],
                        '来源文件': r.get('source_file', '')
                    })

        df_interim = pd.DataFrame(excel_rows)
        df_interim.to_excel(excel_file, index=False, engine='openpyxl')

        # 更新进度信息，添加中间文件路径
        etl_batch_progress[batch_id]['interim_files'] = etl_batch_progress.get(batch_id, {}).get('interim_files', [])
        etl_batch_progress[batch_id]['interim_files'].append({
            'processed': processed_count,
            'json_file': json_filename,
            'excel_file': excel_filename,
            'timestamp': timestamp
        })

        print(f"[ETL Batch {batch_id}] 中间结果已保存: {json_filename} + {excel_filename}")

    except Exception as e:
        print(f"[ETL Batch {batch_id}] 保存中间结果失败: {e}")
        import traceback
        traceback.print_exc()


def extract_model_name(df, filename):
    """
    从DataFrame或文件名中提取车型信息

    优先级：
    1. 从Excel表格的car_name字段读取
    2. 从文件名中提取

    Args:
        df: DataFrame对象
        filename: 文件名

    Returns:
        str: 车型名称
    """
    # 优先从表格中读取car_name字段
    if hasattr(df, 'columns') and 'car_name' in df.columns and not df.empty:
        car_name = df.iloc[0]['car_name']
        if pd.notna(car_name) and str(car_name).strip():
            return str(car_name).strip()

    # 从文件名提取（备选方案）
    # 匹配常见格式：etl_results_车型名_渠道_时间戳.xlsx
    import re
    basename = Path(filename).stem  # 去除扩展名
    # 匹配 etl_results_ 和 _汽车之家/懂车帝/抖音 之间的内容
    pattern = r'etl_results_(.+?)_(?:汽车之家|懂车帝|抖音)'
    match = re.search(pattern, basename)
    if match:
        model_name = match.group(1)
        return model_name

    return 'unknown'


def extract_task_wrapper(task_data, api_key, key_index, **kwargs):
    """
    任务包装函数 - 供ParallelBatchProcessor调用

    Args:
        task_data: 任务数据 {id, text, channel, source_type, data_type}
        api_key: API密钥
        key_index: 密钥索引
        **kwargs: 额外参数

    Returns:
        处理结果 {id, text, channel, source_type, keywords, ...}
    """
    from zhipuai import ZhipuAI

    item_id = task_data['id']
    text = task_data['text']
    channel = task_data['channel']
    source_type = task_data['source_type']
    data_type = task_data['data_type']
    koubei_id = task_data.get('koubei_id', '')
    segment_id = task_data.get('segment_id', '')
    comment_id = task_data.get('comment_id', '')
    source_file = task_data.get('source_file', '')
    brand_name = task_data.get('brand_name', 'unknown')  # 新增品牌字段
    model_name = task_data.get('model_name', 'unknown')  # 新增车型字段

    # 构建提示词（v3.1 六维结构）
    rule_text_v31 = """
**提取规则：**

1. **领域维度**（一级分类，必须从以下选择）：
   - 外观造型：车身外部视觉相关
   - 内饰设计：车内装饰、用料、做工
   - 乘坐空间：前后排空间、头部腿部空间、储物空间
   - 驾驶体验：操控感受、转向、制动、底盘
   - 动力性能：加速、动力响应、发动机/电机表现
   - 舒适配置：座椅、空调、静音、减震
   - 智能科技：车机系统、辅助驾驶、语音控制、OTA
   - 能耗表现：油耗、电耗、续航里程
   - 安全性能：主被动安全、碰撞表现
   - 品质可靠：做工质量、故障率、耐久性
   - 性价比：价格、配置丰富度、保值率
   - 售后服务：4S店服务、维修保养

2. **部件**（具体评价对象）：
   - 外观类：前脸、车头、中网、大灯、日行灯、尾灯、车身、腰线、轮毂、车漆、天窗、后视镜
   - 内饰类：中控台、仪表盘、方向盘、档把、座椅、门板、顶棚、氛围灯、储物格、杯架
   - 空间类：前排、后排、后备箱、腿部空间、头部空间、横向空间
   - 动力类：发动机、电机、变速箱、油门、动力系统
   - 底盘类：悬挂、减震、底盘、刹车、转向系统
   - 科技类：中控屏、车机、语音助手、导航、倒车影像、辅助驾驶、HUD

3. **属性**（部件的评价角度）：
   - 视觉类：造型、设计、颜色、质感、档次感
   - 触感类：材质、手感、软硬度、包裹性
   - 空间类：大小、宽敞度、灵活性
   - 性能类：动力、响应、平顺性、力度、灵敏度
   - 品质类：做工、用料、品质感、精致度
   - 功能类：实用性、便捷性、丰富度
   - 舒适类：舒适度、静音性、滤震性

4. **描述**（形容词，必须与属性匹配）：
   - 正向词：大气、精致、豪华、宽敞、充裕、强劲、灵敏、平顺、舒适、安静、高级
   - 负向词：廉价、粗糙、拥挤、局促、肉、迟钝、顿挫、颠簸、吵闹、简陋

5. **value 打分规则**（0-100分）：
   - 95-100：极致好评（"太棒了"、"完美"、"无可挑剔"）
   - 85-94：强烈好评（"非常好"、"很满意"、"超出预期"）
   - 75-84：明确好评（"不错"、"挺好"、"满意"）
   - 60-74：轻度好评（"还行"、"可以"、"过得去"）
   - 50-59：中性评价（"一般"、"中规中矩"、"没啥感觉"）
   - 35-49：轻度差评（"有点不足"、"稍显不够"）
   - 20-34：明确差评（"不太行"、"不满意"）
   - 0-19：强烈差评（"很差"、"太糟糕"、"无法接受"）

6. **态度判断**：
   - 正面：表达满意、赞扬、推荐
   - 中立：客观陈述、无明显倾向、对比说明
   - 负面：表达不满、批评、抱怨
"""

    if data_type == 'owner':
        example_input = "前脸设计很大气，LED大灯造型犀利，点亮效果很有辨识度"
        example_output = """[
  {"领域": "外观造型", "部件": "前脸", "属性": "设计", "描述": "大气", "value": 85, "态度": "正面"},
  {"领域": "外观造型", "部件": "大灯", "属性": "造型", "描述": "犀利", "value": 82, "态度": "正面"}
]"""
        additional_rules = ""
    else:  # visitor
        example_input = "后排腿部空间很充裕，翘个二郎腿没问题，就是头部有点顶"
        example_output = """[
  {"领域": "乘坐空间", "部件": "后排", "属性": "腿部空间", "描述": "充裕", "value": 88, "态度": "正面"},
  {"领域": "乘坐空间", "部件": "后排", "属性": "头部空间", "描述": "局促", "value": 40, "态度": "负面"}
]"""
        additional_rules = """
7. 忽略与汽车无关的评论(如:"博主买了吗"、"不送吗"等)
8. 注意反讽和问句的正确理解"""

    prompt = f"""
请从以下汽车评论文本中提取关键词，按照指定格式输出。

**提取规则：**
{rule_text_v31}
{additional_rules}

**示例：**
输入：{example_input}
输出：
{example_output}

**评论文本：**
{text}

**输出要求：**
- 只输出 JSON 数组，不要其他说明文字
- 如果文本中没有可提取的汽车相关评价，输出空数组 []
- 每个维度不超过6个字
"""

    # 调用API
    client = ZhipuAI(api_key=api_key)
    response = client.chat.completions.create(
        model="glm-4-flash",
        messages=[
            {"role": "user", "content": prompt}
        ],
        temperature=0.3,
        max_tokens=2000
    )

    result = response.choices[0].message.content.strip()

    # 解析JSON
    try:
        if result.startswith('```json'):
            result = result.replace('```json', '').replace('```', '').strip()
        elif result.startswith('```'):
            result = result.replace('```', '').strip()

        keywords = json.loads(result)

        if isinstance(keywords, list):
            validated_keywords = []
            for kw in keywords:
                # v3.1 六维结构验证
                if isinstance(kw, dict) and all(k in kw for k in ['领域', '部件', '属性', '描述', 'value', '态度']):
                    validated_kw = {
                        'domain': kw['领域'][:6],           # 领域
                        'component': kw['部件'][:6],         # 部件
                        'attribute': kw['属性'][:6],         # 属性
                        'description': kw['描述'][:6],       # 描述
                        'value': int(kw.get('value', 50)),   # 0-100分
                        'attitude': kw['态度'][:6]           # 态度
                    }
                    validated_keywords.append(validated_kw)

            return {
                'id': item_id,
                'text': text,
                'channel': channel,
                'source_type': source_type,
                'source_file': source_file,
                'brand_name': brand_name,
                'model_name': model_name,
                'keywords': validated_keywords,
                'koubei_id': koubei_id,
                'segment_id': segment_id,
                'comment_id': comment_id,
                'success': True
            }
        else:
            return {
                'id': item_id,
                'text': text,
                'channel': channel,
                'source_type': source_type,
                'source_file': source_file,
                'brand_name': brand_name,  # 新增品牌字段
                'model_name': model_name,  # 新增车型字段
                'koubei_id': koubei_id,
                'segment_id': segment_id,
                'comment_id': comment_id,
                'error': 'Invalid format: not a list',
                'success': False
            }

    except Exception as e:
        return {
            'id': item_id,
            'text': text,
            'channel': channel,
            'source_type': source_type,
            'source_file': source_file,
            'brand_name': brand_name,  # 新增品牌字段
            'model_name': model_name,  # 新增车型字段
            'koubei_id': koubei_id,
            'segment_id': segment_id,
            'comment_id': comment_id,
            'error': str(e),
            'success': False
        }


def extract_etl_batch_background(batch_id, uploaded_paths):
    """
    后台执行ETL批量提取任务

    Args:
        batch_id: 批次ID
        uploaded_paths: 上传的Excel文件路径列表
    """
    try:
        start_time = time.time()

        # 初始化控制标志
        etl_batch_control[batch_id] = {
            'paused': False,
            'cancelled': False
        }

        # 初始化进度
        etl_batch_progress[batch_id] = {
            'status': 'processing',
            'stage': '读取文件',
            'total': 0,
            'processed': 0,
            'success': 0,
            'failed': 0,
            'current_item': '',
            'start_time': start_time,
            'elapsed': 0,
            'workers': [],
            'control_message': ''
        }

        print(f"\n[ETL Batch {batch_id}] 后台任务开始")
        print(f"  文件数: {len(uploaded_paths)}")

        # 读取所有Excel文件的所有Sheet数据
        all_items = []
        sheet_types = [
            {'type': 'segments', 'name': '段落', 'min_length': 20},
            {'type': 'comments', 'name': '游客评论', 'min_length': 10, 'max_length': 500}
        ]

        for file_info in uploaded_paths:
            file_path = file_info['path']
            source_filename = file_info['original_filename']
            brand = file_info.get('brand', '')  # 全局品牌
            model = file_info.get('model', '')  # 全局车型

            print(f"\n[ETL Batch {batch_id}] 读取文件: {source_filename}")
            print(f"[DEBUG] 安全文件名: {file_path.name}")
            print(f"[DEBUG] 原始文件名: {source_filename}")
            print(f"[DEBUG] 全局品牌车型: {brand} {model}")

            # 提取渠道信息（从原始文件名，作为fallback）
            channel_from_filename = 'unknown'
            for ch_key, ch_name in [('autohome', '汽车之家'), ('dongchedi', '懂车帝'), ('douyin', '抖音')]:
                if ch_name in source_filename:
                    channel_from_filename = ch_key
                    break

            for sheet_info in sheet_types:
                sheet_type = sheet_info['type']
                sheet_name = sheet_info['name']
                min_length = sheet_info['min_length']
                max_length = sheet_info.get('max_length', 10000)

                try:
                    df = pd.read_excel(file_path, sheet_name=sheet_name)

                    if df.empty:
                        continue

                    # === 使用全局品牌和车型配置 ===
                    file_brand_name = brand.strip() if brand and brand.strip() else 'unknown'
                    print(f"  [{sheet_name}] 品牌: {file_brand_name}")

                    file_model_name = model.strip() if model and model.strip() else 'unknown'
                    print(f"  [{sheet_name}] 车型: {file_model_name}")

                    print(f"  [{sheet_name}] 完整信息: {file_brand_name} {file_model_name}")

                    print(f"  [{sheet_name}] 数据行数: {len(df)}")

                    for idx, row in df.iterrows():
                        # 从表格数据读取channel（优先级高于文件名推断）
                        channel = row.get('channel', channel_from_filename)
                        if pd.isna(channel) or channel == '':
                            channel = channel_from_filename

                        if sheet_type == 'segments':
                            content_with_context = row.get('content_with_context')
                            if pd.notna(content_with_context) and str(content_with_context).strip():
                                content = str(content_with_context)
                            else:
                                content = str(row.get('content', ''))

                            koubei_id = row.get('koubei_id')
                            segment_id = row.get('segment_id', idx)

                            if len(content) < min_length:
                                continue

                            item_id = f"{channel}_{koubei_id}_seg_{segment_id}"
                            data_type_for_extraction = 'owner'

                            # 保存原始ID用于关联
                            original_koubei_id = koubei_id
                            original_segment_id = segment_id
                            original_comment_id = None

                        elif sheet_type == 'reviews':
                            content = str(row.get('contents', ''))
                            koubei_id = row.get('koubei_id')

                            if len(content) < min_length:
                                continue

                            item_id = f"{channel}_{koubei_id}"
                            data_type_for_extraction = 'owner'

                            # 保存原始ID用于关联
                            original_koubei_id = koubei_id
                            original_segment_id = None
                            original_comment_id = None

                        elif sheet_type == 'comments':
                            content_with_context = row.get('content_with_context')
                            if pd.notna(content_with_context) and str(content_with_context).strip():
                                content = str(content_with_context)
                            else:
                                content = str(row.get('content', ''))

                            koubei_id = row.get('koubei_id')
                            comment_id = row.get('comment_id')

                            if len(content) < min_length or len(content) > max_length:
                                continue

                            item_id = f"{channel}_{koubei_id}_comment_{str(comment_id)[:20]}"
                            data_type_for_extraction = 'visitor'

                            # 保存原始ID用于关联
                            original_koubei_id = koubei_id
                            original_segment_id = None
                            original_comment_id = comment_id

                        all_items.append({
                            'id': item_id,
                            'text': content,
                            'channel': channel,
                            'source_type': sheet_type,
                            'source_file': source_filename,  # 使用原始文件名（保留中文）
                            'brand_name': file_brand_name,  # 新增品牌字段
                            'model_name': file_model_name,  # 新增车型字段
                            'data_type': data_type_for_extraction,
                            'koubei_id': original_koubei_id,
                            'segment_id': original_segment_id,
                            'comment_id': original_comment_id
                        })

                    print(f"  [{sheet_name}] 已加载: {len([i for i in all_items if i['source_file'] == source_filename and i['source_type'] == sheet_type])} 条")

                except Exception as e:
                    print(f"  [{sheet_name}] 错误: {e}")
                    continue

        if not all_items:
            etl_batch_progress[batch_id]['status'] = 'failed'
            etl_batch_progress[batch_id]['error'] = '没有找到符合条件的数据'
            return

        total_count = len(all_items)
        print(f"\n[ETL Batch {batch_id}] 总共获取 {total_count} 条数据")

        # 更新进度
        etl_batch_progress[batch_id]['stage'] = 'AI提取关键词'
        etl_batch_progress[batch_id]['total'] = total_count

        # 读取API密钥
        api_keys_file = Path(__file__).parent.parent / 'glm_api_keys.txt'
        with open(api_keys_file, 'r', encoding='utf-8') as f:
            api_keys = [line.strip() for line in f if line.strip() and not line.startswith('#')]
            # 支持 key=value 格式
            api_keys = [key.split('=', 1)[1].strip() if '=' in key else key for key in api_keys]

        # 初始化并行批处理器
        processor = ParallelBatchProcessor(api_keys)

        # 保存processor到全局字典，供SSE使用
        etl_batch_progress[batch_id]['processor'] = processor

        # 提取关键词（并行处理）
        results = []
        success_count = 0
        failed_count = 0

        # 更新Worker状态（初始）
        etl_batch_progress[batch_id]['workers'] = processor.get_worker_status()

        # 定义进度回调函数（用于保存中间结果和更新进度）
        def progress_callback(completed_count, completed_results):
            """进度回调：每100条更新进度，每1000条保存中间文件"""
            # 更新进度（确保前端能实时看到）
            etl_batch_progress[batch_id]['processed'] = completed_count
            etl_batch_progress[batch_id]['elapsed'] = time.time() - start_time

            # 如果completed_results为空，这是轻量级进度更新（每100条）
            if not completed_results:
                print(f"[Progress Callback] 进度更新: {completed_count}条")
                return

            # 如果有结果数据，这是完整回调（每1000条），需要保存中间文件
            print(f"[Progress Callback] 已完成{completed_count}条，准备保存中间文件")

            # 提取成功的结果
            success_results = [r for r in completed_results if r and r.get('success', False)]

            if not success_results:
                print(f"[Progress Callback] 没有成功结果，跳过保存")
                return

            try:
                # 调用保存中间结果函数
                save_interim_results(
                    batch_id=batch_id,
                    processed_count=completed_count,
                    interim_results=success_results,
                    success_count=len(success_results),
                    failed_count=completed_count - len(success_results)
                )
            except Exception as e:
                print(f"[Progress Callback] 保存中间结果失败: {e}")
                import traceback
                traceback.print_exc()

        # 执行批处理（使用execute_tasks方法）
        batch_results = processor.execute_tasks(
            task_func=extract_task_wrapper,
            task_items=all_items,
            max_workers=50,  # 使用所有50个API KEY
            timeout=30,
            progress_callback=progress_callback  # 添加进度回调
        )

        # 更新最终Worker状态
        etl_batch_progress[batch_id]['workers'] = processor.get_worker_status()

        # 统计结果
        processed_count = 0  # 实时处理计数
        interim_results = []  # 中间结果缓存

        for result in batch_results:
            # 检查是否被取消
            if etl_batch_control[batch_id]['cancelled']:
                print(f"[ETL Batch {batch_id}] 任务已取消，停止处理")
                etl_batch_progress[batch_id]['status'] = 'cancelled'
                etl_batch_progress[batch_id]['end_time'] = datetime.now().isoformat()
                return

            # 检查是否被暂停（等待恢复）
            while etl_batch_control[batch_id]['paused']:
                time.sleep(0.5)  # 每0.5秒检查一次
                # 持续更新elapsed时间
                etl_batch_progress[batch_id]['elapsed'] = time.time() - start_time

            # 调试输出
            print(f"[DEBUG] result keys: {result.keys()}")
            print(f"[DEBUG] result.get('source_file'): {result.get('source_file', 'NOT_FOUND')}")

            processed_count += 1

            # 实时更新进度（每1条更新一次，更流畅）
            etl_batch_progress[batch_id]['processed'] = processed_count
            etl_batch_progress[batch_id]['elapsed'] = time.time() - start_time

            # 批量增量保存（每1000条保存一次中间结果）
            if processed_count % 1000 == 0:
                print(f"[ETL Batch {batch_id}] 保存中间结果: {processed_count}/{total_count}")
                save_interim_results(batch_id, processed_count, interim_results, success_count, failed_count)
                interim_results = []  # 清空缓存

            if result.get('success'):
                success_count += 1
                source_file_value = result.get('source_file', 'unknown')
                print(f"[DEBUG] 成功 - source_file: {source_file_value}")

                result_item = {
                    'id': result['id'],
                    'text': result['text'],
                    'channel': result['channel'],
                    'source_type': result['source_type'],
                    'brand_name': result.get('brand_name', 'unknown'),
                    'model_name': result.get('model_name', 'unknown'),
                    'keywords': result.get('keywords', []),
                    'koubei_id': result['koubei_id'],
                    'segment_id': result['segment_id'],
                    'comment_id': result['comment_id'],
                    'source_file': source_file_value,
                    'metadata': {
                        'source_file': source_file_value
                    },
                    'extraction_time': datetime.now().isoformat()
                }
                results.append(result_item)
                interim_results.append(result_item)
            else:
                failed_count += 1
                source_file_value = result.get('source_file', 'unknown')
                print(f"[DEBUG] 失败 - source_file: {source_file_value}")

                result_item = {
                    'id': result['id'],
                    'text': result['text'],
                    'channel': result['channel'],
                    'source_type': result['source_type'],
                    'brand_name': result.get('brand_name', 'unknown'),
                    'model_name': result.get('model_name', 'unknown'),
                    'koubei_id': result['koubei_id'],
                    'segment_id': result['segment_id'],
                    'comment_id': result['comment_id'],
                    'source_file': source_file_value,
                    'metadata': {
                        'source_file': source_file_value
                    },
                    'error': result.get('error', 'Unknown error')
                }
                results.append(result_item)
                interim_results.append(result_item)

        # 保存结果
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        json_filename = f"etl_keywords_all_{timestamp}.json"
        # 从结果中获取品牌和车型（用于文件名）
        if results:
            brand_name = results[0].get('brand_name', 'unknown')
            model_name = results[0].get('model_name', 'unknown')
            # 清理文件名中的特殊字符
            safe_brand = ''.join(c for c in brand_name if c.isalnum() or c in (' ', '-', '_')).strip()
            safe_model = ''.join(c for c in model_name if c.isalnum() or c in (' ', '-', '_')).strip()
            excel_filename = f"etl_keywords_{safe_brand}_{safe_model}_{timestamp}.xlsx"
        else:
            excel_filename = f"etl_keywords_all_{timestamp}.xlsx"

        json_file = OUTPUT_DIR / json_filename
        excel_file = OUTPUT_DIR / excel_filename

        # 保存JSON
        output_data = {
            'metadata': {
                'source_types': ['segments', 'comments'],
                'timestamp': timestamp,
                'total_count': total_count,
                'success_count': success_count,
                'failed_count': failed_count,
                'export_time': datetime.now().isoformat()
            },
            'results': results
        }

        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        # 导出Excel
        try:
            excel_rows = []
            for r in results:
                channel = r['channel']
                source_type = r['source_type']
                brand_name = r.get('brand_name', 'unknown')  # 新增品牌字段
                model_name = r.get('model_name', 'unknown')  # 新增车型字段

                # 使用原始ID（关联字段）
                koubei_id = r.get('koubei_id', '')
                segment_id = r.get('segment_id', '')
                comment_id = r.get('comment_id', '')

                base_fields = {
                    'keyword_id': '',
                    'brand_name': brand_name,  # 新增品牌字段
                    'model_name': model_name,  # 新增车型字段
                    'koubei_id': koubei_id,  # 原始koubei_id（关联字段）
                    'segment_id': segment_id,  # 原始segment_id（关联字段）
                    'comment_id': comment_id,  # 原始comment_id（关联字段）
                    'source_type': source_type,
                    'channel': channel,
                    'source_file': r.get('source_file', '') or r.get('metadata', {}).get('source_file', ''),  # 支持顶层和metadata两种格式
                    'extraction_time': r.get('extraction_time', ''),
                    'extraction_status': 'success' if 'keywords' in r else 'failed',
                    'error_message': r.get('error', '')
                }

                keywords = r.get('keywords', [])

                if keywords:
                    for kw_idx, kw in enumerate(keywords, start=1):
                        # 生成关键词唯一ID（全局唯一，支持分批处理）
                        # 格式: kw_{koubei_id}_{segment/comment}_{uuid_short}
                        # 使用UUID短码（前8位）确保全局唯一性
                        unique_id = str(uuid.uuid4())[:8]
                        if segment_id:
                            keyword_id = f"kw_{koubei_id}_s{segment_id}_{unique_id}"
                        elif comment_id:
                            keyword_id = f"kw_{koubei_id}_c{comment_id}_{unique_id}"
                        else:
                            keyword_id = f"kw_{koubei_id}_{unique_id}"

                        row = base_fields.copy()
                        row.update({
                            'keyword_id': keyword_id,  # 全局唯一ID
                            # v3.1 六维结构
                            'domain': kw.get('domain', ''),           # 领域
                            'component': kw.get('component', ''),     # 部件
                            'attribute': kw.get('attribute', ''),     # 属性
                            'description': kw.get('description', ''),   # 描述
                            'value': kw.get('value', ''),             # 0-100分
                            'attitude': kw.get('attitude', ''),       # 态度
                            'original_text': r['text']
                        })
                        excel_rows.append(row)
                else:
                    row = base_fields.copy()
                    row.update({
                        'domain': '',
                        'component': '',
                        'attribute': '',
                        'description': '',
                        'value': '',
                        'attitude': '',
                        'original_text': r['text']
                    })
                    excel_rows.append(row)

            df_excel = pd.DataFrame(excel_rows)
            column_order = [
                'keyword_id',  # 关键词唯一ID
                'brand_name',  # 品牌
                'model_name',  # 车型
                'koubei_id',  # 关联字段：原表koubei_id
                'segment_id',  # 关联字段：原表segment_id
                'comment_id',  # 关联字段：原表comment_id
                'source_type',  # 数据源类型
                'channel',  # 渠道
                'extraction_status',  # 提取状态
                'error_message',  # 错误信息
                # v3.1 六维结构
                'domain',  # 领域
                'component',  # 部件
                'attribute',  # 属性
                'description',  # 描述
                'value',  # 0-100分
                'attitude',  # 态度
                'original_text',  # 原始文本
                'source_file',  # 来源文件
                'extraction_time'  # 提取时间
            ]
            df_excel = df_excel[[col for col in column_order if col in df_excel.columns]]
            df_excel.to_excel(excel_file, index=False, engine='openpyxl')
            print(f"[ETL Batch {batch_id}] Excel导出成功: {excel_filename}")

        except Exception as e:
            print(f"[ETL Batch {batch_id}] Excel导出失败: {e}")
            traceback.print_exc()
            excel_filename = None

        # 合并所有中间文件为一个最终文件（过程保险策略）
        try:
            interim_files_list = etl_batch_progress.get(batch_id, {}).get('interim_files', [])
            if interim_files_list:
                print(f"[ETL Batch {batch_id}] 开始合并{len(interim_files_list)}个中间文件...")

                merge_result = merge_interim_files(
                    batch_id=batch_id,
                    interim_files_list=interim_files_list,
                    final_results=results,
                    timestamp=timestamp
                )

                if merge_result['success']:
                    print(f"[ETL Batch {batch_id}] 中间文件合并成功: {merge_result['merged_filename']}")
                    # 更新进度，添加合并文件信息
                    etl_batch_progress[batch_id]['merged_file'] = merge_result['merged_filename']
                    etl_batch_progress[batch_id]['merge_time'] = merge_result['merge_time']
                else:
                    print(f"[ETL Batch {batch_id}] 中间文件合并失败: {merge_result.get('error')}")
            else:
                print(f"[ETL Batch {batch_id}] 没有中间文件需要合并")

        except Exception as e:
            print(f"[ETL Batch {batch_id}] 合并中间文件异常: {e}")
            traceback.print_exc()

        processing_time = time.time() - start_time

        # 更新最终进度
        etl_batch_progress[batch_id]['status'] = 'completed'
        etl_batch_progress[batch_id]['stage'] = '完成'
        etl_batch_progress[batch_id]['processed'] = total_count
        etl_batch_progress[batch_id]['success'] = success_count
        etl_batch_progress[batch_id]['failed'] = failed_count
        etl_batch_progress[batch_id]['elapsed'] = round(processing_time, 2)
        etl_batch_progress[batch_id]['output_file'] = json_filename
        etl_batch_progress[batch_id]['output_excel'] = excel_filename

        print(f"\n[ETL Batch {batch_id}] 提取完成:")
        print(f"  总数: {total_count}")
        print(f"  成功: {success_count}")
        print(f"  失败: {failed_count}")
        print(f"  耗时: {processing_time:.2f}秒")

    except Exception as e:
        print(f"[ETL Batch {batch_id}] 后台任务失败: {e}")
        traceback.print_exc()

        etl_batch_progress[batch_id]['status'] = 'failed'
        etl_batch_progress[batch_id]['error'] = str(e)


@etl_batch_blueprint.route('/api/etl_batch_extract', methods=['POST'])
def extract_etl_batch():
    """
    批量提取上传的ETL Excel文件的关键词（全量自动提取）

    Request:
        - excel_files: 上传的Excel文件（多个）
        - brand: 品牌（全局配置，应用于所有文件）
        - model: 车型（全局配置，应用于所有文件）

    Returns:
        {
            "success": true,
            "batch_id": "xxx",
            "message": "任务已启动"
        }
    """
    try:
        # 获取上传的文件
        files = request.files.getlist('excel_files')
        if not files or files[0].filename == '':
            return jsonify({'success': False, 'error': '请选择文件'}), 400

        # 获取全局品牌和车型配置（应用于所有文件）
        brand = request.form.get('brand', '').strip()
        model = request.form.get('model', '').strip()

        if not brand or not model:
            return jsonify({'success': False, 'error': '请配置品牌和车型'}), 400

        print(f"[ETL Batch] 全局配置 - 品牌: {brand}, 车型: {model}")

        # 保存上传的文件
        uploaded_paths = []
        for file in files:
            if file and file.filename.endswith(('.xlsx', '.xls')):
                # 保存原始文件名（用于source_file字段）
                original_filename = file.filename
                # 使用安全文件名保存文件
                secure_name = secure_filename(file.filename)
                file_path = UPLOAD_FOLDER / secure_name
                file.save(str(file_path))

                # 使用字典存储路径、原始文件名和全局品牌车型
                uploaded_paths.append({
                    'path': file_path,
                    'original_filename': original_filename,
                    'brand': brand,  # 全局品牌
                    'model': model   # 全局车型
                })

        if not uploaded_paths:
            return jsonify({'success': False, 'error': '没有有效的Excel文件'}), 400

        # 生成批次ID
        batch_id = f"etl_batch_{int(time.time() * 1000)}"

        # 启动后台任务
        thread = threading.Thread(
            target=extract_etl_batch_background,
            args=(batch_id, uploaded_paths)
        )
        thread.daemon = True
        thread.start()

        print(f"[ETL Batch] 启动后台任务: {batch_id}")

        return jsonify({
            'success': True,
            'batch_id': batch_id,
            'message': '任务已启动，正在处理中...'
        })

    except Exception as e:
        print(f"[ETL Batch] 启动任务失败: {e}")
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@etl_batch_blueprint.route('/api/etl_batch_progress/<batch_id>')
def etl_batch_progress_sse(batch_id):
    """
    SSE实时推送ETL批量提取进度

    Args:
        batch_id: 批次ID

    Returns:
        SSE流
    """
    def generate():
        yield 'data: {"connected": true}\n\n'

        last_progress = {}
        while True:
            progress = etl_batch_progress.get(batch_id)

            if not progress:
                yield 'data: {"error": "任务不存在"}\n\n'
                break

            # 实时获取Worker状态
            processor = progress.get('processor')
            if processor:
                try:
                    progress['workers'] = processor.get_worker_status()
                except Exception as e:
                    print(f"[SSE] 获取Worker状态失败: {e}")

            # 创建可序列化的副本（移除processor对象）
            serializable_progress = {k: v for k, v in progress.items() if k != 'processor'}

            if serializable_progress != last_progress:
                data = json.dumps(serializable_progress, ensure_ascii=False)
                yield f'data: {data}\n\n'
                last_progress = serializable_progress.copy()

            # 检查是否完成
            if progress.get('status') in ['completed', 'failed']:
                break

            time.sleep(0.5)

    return Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no'
        }
    )


@etl_batch_blueprint.route('/api/etl_batch_download/<filename>', methods=['GET'])
def download_etl_result(filename):
    """
    下载ETL批量提取结果文件

    Args:
        filename: 文件名（支持.json和.xlsx）

    Returns:
        文件下载响应
    """
    try:
        # 安全检查
        if '..' in filename or '/' in filename or '\\' in filename:
            return jsonify({'success': False, 'error': '非法文件名'}), 400

        file_path = OUTPUT_DIR / filename

        if not file_path.exists():
            return jsonify({'success': False, 'error': f'文件不存在: {filename}'}), 404

        # 根据文件扩展名确定MIME类型
        if filename.endswith('.xlsx'):
            mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        else:
            mimetype = 'application/json'

        return send_file(
            str(file_path),
            as_attachment=True,
            download_name=filename,
            mimetype=mimetype
        )

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@etl_batch_blueprint.route('/api/etl_batch_control/<batch_id>', methods=['POST'])
def etl_batch_control_handler(batch_id):
    """
    控制ETL批量提取任务（暂停/恢复/取消）

    Request:
        {
            "action": "pause" | "resume" | "cancel"
        }

    Returns:
        {
            "success": true,
            "message": "操作成功"
        }
    """
    try:
        data = request.json
        action = data.get('action')

        if not action:
            return jsonify({'success': False, 'error': '缺少action参数'}), 400

        # 检查任务是否存在
        if batch_id not in etl_batch_control:
            return jsonify({'success': False, 'error': '任务不存在'}), 404

        progress = etl_batch_progress.get(batch_id)
        if not progress:
            return jsonify({'success': False, 'error': '任务进度不存在'}), 404

        if action == 'pause':
            # 检查当前状态
            current_status = progress.get('status')
            if current_status in ['completed', 'failed', 'cancelled']:
                return jsonify({'success': False, 'error': f'任务已{current_status}，无法暂停'}), 400
            if current_status == 'paused':
                return jsonify({'success': False, 'error': '任务已暂停'}), 400

            etl_batch_control[batch_id]['paused'] = True
            progress['status'] = 'paused'
            progress['control_message'] = '任务已暂停'

            print(f"[ETL Batch {batch_id}] 任务已暂停")
            return jsonify({'success': True, 'message': '任务已暂停'})

        elif action == 'resume':
            # 检查当前状态
            if progress.get('status') != 'paused':
                return jsonify({'success': False, 'error': '任务未暂停，无法恢复'}), 400

            etl_batch_control[batch_id]['paused'] = False
            progress['status'] = 'processing'
            progress['control_message'] = '任务已恢复'

            print(f"[ETL Batch {batch_id}] 任务已恢复")
            return jsonify({'success': True, 'message': '任务已恢复'})

        elif action == 'cancel':
            # 检查当前状态
            current_status = progress.get('status')
            if current_status in ['completed', 'failed', 'cancelled']:
                return jsonify({'success': False, 'error': f'任务已{current_status}，无法取消'}), 400

            etl_batch_control[batch_id]['cancelled'] = True
            progress['status'] = 'cancelled'
            progress['control_message'] = '任务已取消'
            progress['end_time'] = datetime.now().isoformat()

            print(f"[ETL Batch {batch_id}] 任务已取消")
            return jsonify({'success': True, 'message': '任务已取消'})

        else:
            return jsonify({'success': False, 'error': f'未知操作: {action}'}), 400

    except Exception as e:
        print(f"[ETL Batch Control] 控制操作失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
