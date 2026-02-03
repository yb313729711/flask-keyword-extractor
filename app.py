"""
关键词提取验证 Web应用
基于Flask框架,用于验证AI提取关键词的效果
"""

from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from werkzeug.utils import secure_filename
import os
import sys
import json
import random
import traceback
import threading
from zhipuai import ZhipuAI
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import time

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# 确保上传目录存在
if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

# 导入Excel处理器
from excel_processor import ExcelProcessor

# 导入安全批处理器
from batch_processor_safe import SafeBatchProcessor

# 导入API统计追踪器
from api_usage_tracker import get_api_tracker

# 导入新的API调用管理器
from api_call_manager import APICallManager

# 导入新的并行批处理处理器（Worker池架构）
from parallel_batch_processor import ParallelBatchProcessor

# 导入ETL Blueprint
from etl_routes import etl_blueprint
app.register_blueprint(etl_blueprint)

# 导入ETL批量提取Blueprint
from etl_batch_routes import etl_batch_blueprint
app.register_blueprint(etl_batch_blueprint)

# 配置文件路径
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
API_KEYS_FILE = os.path.join(CURRENT_DIR, '..', 'glm_api_keys.txt')
# 使用项目根目录（web_app的父目录）的data文件夹
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')

# 导入数据库管理模块
try:
    from config_db import MYSQL_CONFIG, SQLITE_DB_PATH
    # 优先使用SQLite（更简单）
    USE_SQLITE = True
    try:
        from db_manager_sqlite import SQLiteDatabaseManager
        DB_MANAGER_CLASS = SQLiteDatabaseManager
        DB_CONFIG = SQLITE_DB_PATH
        print("[OK] 使用SQLite数据库")
    except ImportError:
        # 如果SQLite模块不可用，回退到MySQL
        from db_manager import DatabaseManager
        DB_MANAGER_CLASS = DatabaseManager
        DB_CONFIG = MYSQL_CONFIG
        USE_SQLITE = False
        print("[WARN] SQLite不可用，使用MySQL数据库")

    DB_AVAILABLE = True
except ImportError as e:
    DB_AVAILABLE = False
    print(f"Warning: Database module not loaded: {e}")
except Exception as e:
    DB_AVAILABLE = False
    print(f"Warning: {e}")

# 创建全局API调用管理器（整合KEY分配、使用追踪、并行调用）
api_tracker = get_api_tracker()
api_call_manager = APICallManager(API_KEYS_FILE, tracker=api_tracker)
print(f"[APICallManager] 初始化完成，当前有 {api_call_manager.get_key_count()} 个API KEY")

# 创建全局并行批处理器（Worker池架构 - 每个KEY一个Worker）
# 读取所有API KEY
with open(API_KEYS_FILE, 'r', encoding='utf-8') as f:
    api_keys_list = []
    for line in f:
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            api_key = line.split('=', 1)[1].strip()
            api_keys_list.append(api_key)

global_batch_processor = None  # 延迟初始化，在批处理开始时创建
print(f"[ParallelBatchProcessor] 已准备 {len(api_keys_list)} 个API KEY用于创建Worker池")

# 导入关键词提取Skill
SKILLS_DIR = r'D:\YB 2026\Claude Code\汽车数据分析\202601-汽车口碑分析\00-Skills'
if SKILLS_DIR not in sys.path:
    sys.path.insert(0, SKILLS_DIR)

# 直接定义分段函数（避免导入问题）
def split_content_into_segments(content: str):
    """
    将评论内容按句号和分号进行智能分段

    规则:
    1. 优先查找句号（。）
    2. 其次查找分号（；）
    3. 最后查找英文分号（;）
    """
    segments = []
    remaining_text = content.strip()

    while remaining_text:
        # 查找第一个句号
        first_period = remaining_text.find('。')
        # 查找第一个中文分号
        first_semicolon = remaining_text.find('；')
        # 查找第一个英文分号
        first_en_semicolon = remaining_text.find(';')

        # 如果找不到句号和分号,将剩余内容作为最后一段
        if first_period == -1 and first_semicolon == -1 and first_en_semicolon == -1:
            if remaining_text:
                segments.append(remaining_text.strip())
            break

        # 确定第一个分割点（取最小且非-1的位置）
        positions = []
        if first_period != -1:
            positions.append(first_period)
        if first_semicolon != -1:
            positions.append(first_semicolon)
        if first_en_semicolon != -1:
            positions.append(first_en_semicolon)

        split_pos = min(positions)

        # 提取这一段(包含标点)
        segment = remaining_text[:split_pos + 1]
        segment = segment.strip()

        if segment:
            segments.append(segment)

        # 更新剩余文本
        remaining_text = remaining_text[split_pos + 1:].strip()

    # 如果没有分段,返回原文
    if not segments:
        segments = [content]

    return segments


def split_content_dongchedi(content: str):
    """
    懂车帝评论内容分段规则

    规则: 按"\n\n【"符号分段（换行+【），保留【符号，每段末尾加句号
    """
    segments = []
    remaining_text = content.strip()

    # 尝试多种分割标记（按优先级）
    # 1. 换行+【 (最常见)
    # 2. 空格+【 (备选)
    split_markers = ["\n\n【", "\n【", " 【"]

    # 处理第一段：【之前的内容
    first_bracket_pos = remaining_text.find('【')
    if first_bracket_pos > 0:
        # 第一个【之前有内容，作为第一段
        first_segment = remaining_text[:first_bracket_pos].strip()
        if first_segment:
            # 给第一段加句号（如果没有的话）
            if not first_segment.endswith(('。', '！', '？', '.', '!', '?')):
                first_segment += '。'
            segments.append(first_segment)
        # 剩余文本从第一个【开始
        remaining_text = remaining_text[first_bracket_pos:].strip()
    elif first_bracket_pos == 0:
        # 文本以【开头，继续处理
        pass
    else:
        # 没有【符号，返回原文
        return [content]

    # 继续处理后续段落
    while remaining_text:
        # 尝试找到下一个分割点
        split_pos = -1
        used_marker = None

        for marker in split_markers:
            pos = remaining_text.find(marker, 1)  # 从位置1开始查找
            if pos != -1:
                split_pos = pos
                used_marker = marker
                break

        if split_pos == -1:
            # 没有找到更多分割点，将剩余内容作为最后一段
            if remaining_text:
                last_segment = remaining_text.strip()
                # 给最后一段加句号
                if not last_segment.endswith(('。', '！', '？', '.', '!', '?')):
                    last_segment += '。'
                segments.append(last_segment)
            break

        # 提取这一段（包含【）
        segment = remaining_text[:split_pos].strip()

        if segment:
            # 给段落加句号
            if not segment.endswith(('。', '！', '？', '.', '!', '?')):
                segment += '。'
            segments.append(segment)

        # 更新剩余文本（从【开始，跳过分隔符的长度）
        remaining_text = remaining_text[split_pos + len(used_marker):].strip()

    # 如果没有分段，返回原文
    if not segments:
        segments = [content]

    return segments


def split_content_yiche(content: str):
    """
    易车评论内容分段规则

    规则: 待定 - 请根据易车实际数据格式调整
    目前暂时使用与汽车之家相同的规则
    """
    # TODO: 根据易车数据格式调整分段规则
    segments = split_content_into_segments(content)
    return segments


def filter_car_related_segments(segments: list) -> list:
    """
    过滤掉与汽车领域无关的段落

    保留规则:
    1. 包含汽车相关关键词
    2. 包含评价性词汇（好、坏、不错等）

    过滤规则:
    1. 纯粹的无关问句（如"博主买了吗"、"不送吗"）
    2. 纯粹的无关互动（如"关注你了"、"已点赞"）
    """
    # 汽车相关关键词（对象类）
    car_objects = [
        '车', '汽车', '外观', '内饰', '空间', '动力', '操控', '配置',
        '座椅', '后备箱', '发动机', '变速箱', '油耗', '续航', '电池',
        '底盘', '车灯', '轮毂', '轮胎', '车漆', '玻璃', '车窗', '车门',
        '方向盘', '仪表盘', '中控', '屏幕', '导航', '音响', '空调',
        '悬挂', '刹车', '加速', '减速', '倒车', '停车', '驾驶'
    ]

    # 评价性词汇
    evaluation_words = [
        '好', '坏', '不错', '可以', '一般', '差', '优秀', '出色',
        '漂亮', '帅', '丑', '美观', '大气', '时尚', '稳重', '运动',
        '舒适', '难受', '宽敞', '狭窄', '大', '小', '高', '低',
        '快', '慢', '强', '弱', '省油', '费油', '安静', '吵',
        '顺畅', '顿挫', '灵敏', '迟钝', '稳定', '摇晃'
    ]

    # 无关内容的关键词（需要过滤）
    irrelevant_keywords = [
        '博主', '买了吗', '买没买', '不送吗', '送什么', '抽奖',
        '关注你了', '已关注', '已点赞', '已收藏', '已转发',
        '求回复', '求关注', '回关', '互关', '加群', '进群',
        '链接', '地址', '在哪里', '多少钱', '价格', '优惠',
        '广告', '推广', '托', '水军'
    ]

    filtered_segments = []

    for segment in segments:
        # 检查是否包含无关关键词
        has_irrelevant = any(kw in segment for kw in irrelevant_keywords)

        # 检查是否包含汽车相关对象
        has_car_object = any(obj in segment for obj in car_objects)

        # 检查是否包含评价词汇
        has_evaluation = any(ev in segment for ev in evaluation_words)

        # 判断：包含汽车对象 且 包含评价 → 保留
        #       不包含无关关键词 → 保留
        #       纯粹无关内容 → 过滤
        if has_car_object or has_evaluation:
            if not has_irrelevant:
                filtered_segments.append(segment)
        elif not has_irrelevant and len(segment) > 10:
            # 如果句子较长且没有明显的无关词，也保留（避免误过滤）
            filtered_segments.append(segment)

    return filtered_segments

# 创建数据存储目录结构
def setup_data_directory():
    """创建数据存储目录结构"""
    directories = [
        DATA_DIR,
        os.path.join(DATA_DIR, 'validation_results'),  # 验证结果
        os.path.join(DATA_DIR, 'export'),              # 导出文件
        os.path.join(DATA_DIR, 'archive')              # 归档文件
    ]

    for directory in directories:
        os.makedirs(directory, exist_ok=True)

# 初始化数据目录
setup_data_directory()

def get_validation_results_file(date=None):
    """获取指定日期的验证结果文件路径"""
    if date is None:
        date = datetime.now().strftime('%Y-%m-%d')
    filename = f'validation_results_{date}.json'
    return os.path.join(DATA_DIR, 'validation_results', filename)

def get_export_filename(prefix='export', extension='json'):
    """生成导出文件名"""
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'{prefix}_{timestamp}.{extension}'
    return os.path.join(DATA_DIR, 'export', filename)


def load_api_keys():
    """加载API KEY"""
    keys = []
    try:
        with open(API_KEYS_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # 跳过注释和空行
                if line and not line.startswith('#'):
                    # 提取API KEY（格式：API_KEY_X=yyyyyyyy）
                    if '=' in line:
                        api_key = line.split('=', 1)[1].strip()
                        keys.append(api_key)
                    else:
                        keys.append(line)
    except Exception as e:
        print(f"加载API KEY失败: {e}")
    return keys


def get_extraction_prompt(content, data_type='owner'):
    """构建提取关键词的提示词"""
    if data_type == 'owner':
        rule_text = """
1. 按照"对象-属性-评价-正负面情绪"的四段式结构提炼关键词
2. 每个维度的描述不超过6个字
3. 一段评价内容可以拆分成多个关键词组
4. 对象包括:外观、内饰、空间、动力、操控、智能配置、舒适性、价格等
5. 正负面情绪包括:正面、负面、中性
6. "对象"维度禁止出现车型名称
"""
        example_input = "外观设计的挺漂亮的,而且车身的线条看起来还是挺帅的,轮毂造型也不错。"
        example_output = """
- 外观-整体设计-漂亮-正面
- 车身-线条-帅气-正面
- 轮毂-造型-好-正面
"""
    else:  # visitor
        rule_text = """
1. 按照"对象-属性-评价-正负面情绪"的四段式结构提炼关键词
2. 每个维度的描述不超过6个字
3. 一段评价内容可以拆分成多个关键词组
4. 对象包括:外观、内饰、空间、动力、操控、智能配置、舒适性、价格等
5. 正负面情绪包括:正面、负面、中性
6. "对象"维度禁止出现车型名称
7. 忽略与汽车无关的评论(如:"博主买了吗"、"不送吗"等)
8. 注意反讽和问句的正确理解
"""
        example_input = "这后排还嫌小,那就只能GL8。"
        example_output = """
- 后排-大小-充足-正面
"""

    prompt = f"""
请按照以下规则,从给定的{"车主评价" if data_type == "owner" else "游客评论"}内容中提取关键词:

**规则:**
{rule_text}

**示例:**
输入: {example_input}
输出: {example_output}

**评论内容:**
{content}

**输出格式要求:**
请以JSON数组格式输出,每个元素包含:
{{
  "对象": "...",
  "属性": "...",
  "评价": "...",
  "正负面情绪": "..."
}}

只输出JSON数组,不要其他说明文字。
"""
    return prompt


def extract_keywords_with_ai(content, data_type='owner', api_keys=None):
    """使用AI提取关键词"""
    # 使用API调用管理器获取下一个KEY（轮询，线程安全）
    api_key, key_index = api_call_manager.allocator.get_next_key()

    if not api_key:
        return {'success': False, 'error': '未找到可用的API KEY'}

    # 记录调用开始
    if api_call_manager.tracker:
        api_call_manager.tracker.record_call_start(key_index)

    client = ZhipuAI(api_key=api_key)

    prompt = get_extraction_prompt(content, data_type)

    try:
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
            # 移除可能的markdown代码块标记
            if result.startswith('```json'):
                result = result.replace('```json', '').replace('```', '').strip()
            elif result.startswith('```'):
                result = result.replace('```', '').strip()

            keywords = json.loads(result)

            # 验证和清理数据
            if isinstance(keywords, list):
                validated_keywords = []
                for kw in keywords:
                    if isinstance(kw, dict) and all(k in kw for k in ['对象', '属性', '评价', '正负面情绪']):
                        validated_kw = {
                            '对象': kw['对象'][:6],
                            '属性': kw['属性'][:6],
                            '评价': kw['评价'][:6],
                            '正负面情绪': kw['正负面情绪'][:6]
                        }
                        validated_keywords.append(validated_kw)

                # 记录调用成功
                tracker.record_call_success(key_index)

                return {
                    'success': True,
                    'keywords': validated_keywords,
                    'raw_response': result
                }
        except json.JSONDecodeError as e:
            # 记录调用失败
            tracker.record_call_fail(key_index)

            return {
                'success': False,
                'error': f'JSON解析失败: {str(e)}',
                'raw_response': result
            }

    except Exception as e:
        # 记录调用失败
        tracker.record_call_fail(key_index)

        return {
            'success': False,
            'error': f'API调用失败: {str(e)}'
        }

    return {'success': False, 'error': '未知错误'}


def save_validation_result(data):
    """保存验证结果"""
    try:
        # 获取今天的验证结果文件
        results_file = get_validation_results_file()

        results = []
        if os.path.exists(results_file):
            with open(results_file, 'r', encoding='utf-8') as f:
                results = json.load(f)

        # 添加时间戳
        data['timestamp'] = datetime.now().isoformat()
        results.append(data)

        # 保存到文件
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

        return True
    except Exception as e:
        print(f"保存验证结果失败: {e}")
        return False


def get_validation_results(days=7):
    """获取最近几天的验证结果"""
    try:
        all_results = []
        validation_dir = os.path.join(DATA_DIR, 'validation_results')

        # 获取最近N天的日期
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
            results_file = os.path.join(validation_dir, f'validation_results_{date}.json')

            if os.path.exists(results_file):
                with open(results_file, 'r', encoding='utf-8') as f:
                    results = json.load(f)
                    all_results.extend(results)

        return all_results
    except Exception as e:
        print(f"读取验证结果失败: {e}")
    return []


@app.route('/')
def index():
    """首页"""
    return render_template('index.html')


@app.route('/test')
def test_progress():
    """进度可视化测试页面"""
    return render_template('test_progress.html')


@app.route('/batch_viewer')
def batch_results_viewer():
    """批处理结果浏览器 - 三层级联动"""
    return render_template('batch_results_viewer.html')


@app.route('/debug_sse')
def debug_sse():
    """SSE组件诊断工具"""
    return render_template('debug_sse.html')


@app.route('/api/extract', methods=['POST'])
def extract():
    """提取关键词API - 返回分段后的结果（支持并发处理和内容过滤）"""
    data = request.json
    content = data.get('content', '').strip()
    data_type = data.get('data_type', 'owner')
    data_channel = data.get('data_channel', 'autohome')  # 新增：数据渠道参数
    use_parallel = data.get('use_parallel', True)  # 默认使用并发
    use_filter = data.get('use_filter', True)  # 默认使用内容过滤

    if not content:
        return jsonify({'success': False, 'error': '请输入评论内容'})

    # 根据渠道选择分段规则
    print(f"Processing data from channel: {data_channel}")
    if data_channel == 'autohome':
        # 汽车之家：使用原有分段规则（按。；；分割）
        all_segments = split_content_into_segments(content)
    elif data_channel == 'dongchedi':
        # 懂车帝：使用懂车帝分段规则
        all_segments = split_content_dongchedi(content)
    elif data_channel == 'yiche':
        # 易车：使用易车分段规则
        all_segments = split_content_yiche(content)
    else:
        # 默认使用汽车之家规则
        all_segments = split_content_into_segments(content)

    # 应用内容过滤
    if use_filter:
        original_count = len(all_segments)
        segments = filter_car_related_segments(all_segments)
        filtered_count = original_count - len(segments)
        print(f"Content filtering: {original_count} segments -> {len(segments)} segments ({filtered_count} filtered)")
    else:
        segments = all_segments

    if not segments:
        return jsonify({'success': False, 'error': '过滤后没有有效内容，请检查输入'})

    # 对每个段落提取关键词
    api_keys = load_api_keys()

    # 重新初始化API调用管理器（确保使用最新的KEY列表）
    api_call_manager.prepare_for_batch()

    if use_parallel:
        # 使用并发处理（确保使用所有50个API KEY）
        segment_results = extract_segments_with_worker_pool(segments, content, data_type, api_keys)
    else:
        # 串行处理（少量段落时）
        segment_results = extract_segments_serial(segments, content, data_type, api_keys)

    # 保存到数据库（如果数据库可用）
    db_save_result = None
    if DB_AVAILABLE:
        try:
            extraction_data = {
                'content': content,
                'data_type': data_type,
                'segments': segment_results,
                'car_model_id': data.get('car_model_id', 1),
                'data_source_id': data.get('data_source_id', 1)
            }
            success, comment_id = save_to_database(extraction_data, MYSQL_CONFIG)
            if success:
                db_save_result = {'saved': True, 'comment_id': comment_id}
                print(f"Data saved to database, comment_id: {comment_id}")
        except Exception as e:
            print(f"Warning: Database save failed: {e}")
            db_save_result = {'saved': False, 'error': str(e)}

    return jsonify({
        'success': True,
        'segments': segment_results,
        'original_content': content,
        'db_save_result': db_save_result,
        'processing_method': 'parallel' if use_parallel and len(segments) > 3 else 'serial',
        'filter_stats': {
            'original_count': len(all_segments),
            'filtered_count': filtered_count if use_filter else 0,
            'final_count': len(segments)
        } if use_filter else None
    })


def extract_segment_with_retry(segment_text, data_type, api_keys, max_retries=2):
    """单个段落提取（带重试机制）"""
    for attempt in range(max_retries + 1):
        try:
            result = extract_keywords_with_ai(segment_text, data_type, api_keys)
            if result.get('success'):
                return {
                    'success': True,
                    'text': segment_text,
                    'keywords': result.get('keywords', []),
                    'extraction_success': True,
                    'extraction_error': None
                }
            else:
                # AI返回失败，重试
                if attempt < max_retries:
                    time.sleep(0.5)  # 短暂等待后重试
                    continue
                else:
                    return {
                        'success': False,
                        'text': segment_text,
                        'keywords': [],
                        'extraction_success': False,
                        'extraction_error': result.get('error', 'Unknown error')
                    }
        except Exception as e:
            if attempt < max_retries:
                time.sleep(0.5)
                continue
            else:
                return {
                    'success': False,
                    'text': segment_text,
                    'keywords': [],
                    'extraction_success': False,
                    'extraction_error': str(e)
                }


def extract_segments_serial(segments, content, data_type, api_keys):
    """串行处理段落"""
    segment_results = []
    current_index = 0

    for segment in segments:
        # 找到该段落在原内容中的位置
        start_index = content.find(segment, current_index)
        if start_index == -1:
            start_index = current_index
        end_index = start_index + len(segment)

        # 提取关键词（带重试）
        result = extract_segment_with_retry(segment, data_type, api_keys)

        segment_results.append({
            'text': result['text'],
            'start_index': start_index,
            'end_index': end_index,
            'keywords': result['keywords'],
            'extraction_success': result['extraction_success'],
            'extraction_error': result['extraction_error']
        })

        current_index = end_index

    return segment_results


def process_segment_with_worker(task_data, api_key, key_index, **kwargs):
    """
    Worker处理单个段落的函数（供ParallelBatchProcessor使用）

    Args:
        task_data: 任务数据，包含 {'segment': str, 'content': str, 'data_type': str, 'index': int}
        api_key: 分配的API KEY
        key_index: KEY索引
        **kwargs: 额外参数

    Returns:
        处理结果字典
    """
    segment = task_data['segment']
    content = task_data['content']
    data_type = task_data['data_type']
    index = task_data['index']

    try:
        # 创建临时的AI客户端（使用分配的API KEY）
        client = ZhipuAI(api_key=api_key)

        # 使用现有的提示词构建函数
        prompt = get_extraction_prompt(segment, data_type)

        # 调用API
        response = client.chat.completions.create(
            model="glm-4-flash",
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=2000
        )

        # 解析结果
        result = response.choices[0].message.content.strip()

        # 移除可能的markdown代码块标记
        if result.startswith('```json'):
            result = result.replace('```json', '').replace('```', '').strip()
        elif result.startswith('```'):
            result = result.replace('```', '').strip()

        # 解析JSON
        keywords = json.loads(result)

        # 验证和清理数据
        validated_keywords = []
        if isinstance(keywords, list):
            for kw in keywords:
                if isinstance(kw, dict) and all(k in kw for k in ['对象', '属性', '评价', '正负面情绪']):
                    validated_kw = {
                        '对象': kw['对象'][:6],
                        '属性': kw['属性'][:6],
                        '评价': kw['评价'][:6],
                        '正负面情绪': kw['正负面情绪'][:6]
                    }
                    validated_keywords.append(validated_kw)

        # 计算位置
        current_index = 0
        for i in range(index):
            current_index += len(task_data.get('all_segments', [])[i]) if 'all_segments' in task_data else 0

        start_index = content.find(segment, current_index)
        if start_index == -1:
            start_index = current_index
        end_index = start_index + len(segment)

        return {
            'text': segment,
            'start_index': start_index,
            'end_index': end_index,
            'keywords': validated_keywords,
            'extraction_success': True,
            'extraction_error': None
        }

    except Exception as e:
        # 失败时返回错误信息
        print(f"[Worker-{key_index}] 处理段落{index}失败: {e}")

        # 计算位置
        current_index = 0
        for i in range(index):
            current_index += len(task_data.get('all_segments', [])[i]) if 'all_segments' in task_data else 0

        start_index = content.find(segment, current_index)
        if start_index == -1:
            start_index = current_index
        end_index = start_index + len(segment)

        return {
            'text': segment,
            'start_index': start_index,
            'end_index': end_index,
            'keywords': [],
            'extraction_success': False,
            'extraction_error': str(e)
        }


def extract_segments_with_worker_pool(segments, content, data_type, api_keys):
    """
    使用Worker池架构并行处理段落 - 确保所有50个API KEY都被使用

    核心优势：
    1. 每个API KEY一个Worker
    2. 自动负载均衡
    3. 任务数少时自动拆分任务
    4. 确保所有KEY都有机会工作

    Args:
        segments: 段落列表
        content: 原始内容
        data_type: 数据类型
        api_keys: API KEY列表（未使用，保留用于兼容）

    Returns:
        段落处理结果列表
    """
    global global_batch_processor

    # 准备任务数据
    task_items = []
    for idx, segment in enumerate(segments):
        task_items.append({
            'segment': segment,
            'content': content,
            'data_type': data_type,
            'index': idx,
            'all_segments': segments
        })

    # 重新加载API KEY并创建Worker池
    api_call_manager.prepare_for_batch()
    current_keys = api_call_manager.allocator.api_keys

    # 创建新的批处理器
    global_batch_processor = ParallelBatchProcessor(
        api_keys=current_keys,
        tracker=api_tracker
    )

    # 执行任务
    results = global_batch_processor.execute_tasks(
        task_func=process_segment_with_worker,
        task_items=task_items,
        timeout=30,
        max_workers=None  # 使用所有Worker
    )

    # 过滤掉None结果（如果有）
    valid_results = [r for r in results if r is not None]

    print(f"[Worker池] 完成: {len(valid_results)}/{len(segments)} 个段落处理成功")
    return valid_results



@app.route('/api/validate', methods=['POST'])
def validate():
    """保存验证结果API"""
    data = request.json
    required_fields = ['content', 'data_type', 'extracted_keywords', 'is_correct']

    if not all(field in data for field in required_fields):
        return jsonify({'success': False, 'error': '缺少必要字段'})

    # 保存验证结果到文件
    file_success = save_validation_result(data)

    # 如果数据库可用，也保存到数据库
    db_success = False
    if DB_AVAILABLE and 'comment_id' in data:
        try:
            # 获取segment_index和keyword_index（如果有）
            segment_index = data.get('segment_index')
            keyword_index = data.get('keyword_index')

            if segment_index is not None and keyword_index is not None:
                # 关键词级别验证
                db_success = update_validation(
                    data['comment_id'],
                    segment_index,
                    keyword_index,
                    data['is_correct'],
                    MYSQL_CONFIG
                )
                print(f"Database validation result updated")
        except Exception as e:
            print(f"Warning: Failed to update database validation result: {e}")

    return jsonify({'success': file_success or db_success})


@app.route('/api/validate_keyword', methods=['POST'])
def validate_keyword():
    """关键词级别验证API"""
    data = request.json

    required_fields = ['comment_id', 'segment_index', 'keyword_index', 'is_correct']
    if not all(field in data for field in required_fields):
        return jsonify({'success': False, 'error': '缺少必要字段'})

    # 保存到文件
    file_success = save_validation_result(data)

    # 更新数据库
    db_success = False
    if DB_AVAILABLE:
        try:
            db_success = update_validation(
                data['comment_id'],
                data['segment_index'],
                data['keyword_index'],
                data['is_correct'],
                MYSQL_CONFIG
            )
            print(f"Keyword validation result updated in database")
        except Exception as e:
            print(f"Warning: Failed to update database: {e}")

    return jsonify({
        'success': file_success or db_success,
        'message': '验证结果已保存'
    })


@app.route('/api/compare', methods=['POST'])
def compare():
    """对比不同参数的提取效果"""
    data = request.json
    content = data.get('content', '').strip()
    data_type = data.get('data_type', 'owner')

    if not content:
        return jsonify({'success': False, 'error': '请输入评论内容'})

    api_keys = load_api_keys()

    # 提取3次,用于对比
    results = []
    for i in range(3):
        result = extract_keywords_with_ai(content, data_type, api_keys)
        results.append({
            'attempt': i + 1,
            'result': result
        })

    return jsonify({
        'success': True,
        'comparisons': results
    })


@app.route('/api/statistics')
def statistics():
    """获取统计信息"""
    results = get_validation_results()

    if not results:
        return jsonify({
            'success': True,
            'statistics': {
                'total': 0,
                'correct': 0,
                'incorrect': 0,
                'accuracy': 0,
                'by_type': {},
                'recent_results': []
            }
        })

    # 统计数据
    total = len(results)
    correct = sum(1 for r in results if r.get('is_correct'))
    incorrect = total - correct
    accuracy = round(correct / total * 100, 2) if total > 0 else 0

    # 按类型统计
    by_type = {}
    for r in results:
        dtype = r.get('data_type', 'unknown')
        if dtype not in by_type:
            by_type[dtype] = {'total': 0, 'correct': 0}
        by_type[dtype]['total'] += 1
        if r.get('is_correct'):
            by_type[dtype]['correct'] += 1

    # 计算准确率
    for dtype in by_type:
        by_type[dtype]['accuracy'] = round(
            by_type[dtype]['correct'] / by_type[dtype]['total'] * 100, 2
        )

    # 最近20条结果
    recent_results = results[-20:] if len(results) > 20 else results

    return jsonify({
        'success': True,
        'statistics': {
            'total': total,
            'correct': correct,
            'incorrect': incorrect,
            'accuracy': accuracy,
            'by_type': by_type,
            'recent_results': recent_results
        }
    })


@app.route('/api/export')
def export():
    """导出验证结果"""
    results = get_validation_results()

    # 生成导出文件
    export_file = get_export_filename('validation_results', 'json')

    # 同时保存到服务器
    try:
        with open(export_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"保存导出文件失败: {e}")

    # 返回数据供客户端下载
    return jsonify({
        'success': True,
        'data': results,
        'filename': os.path.basename(export_file)
    })


@app.route('/api/traceback', methods=['POST'])
def traceback():
    """关键词回溯API - 通过keyword_id追溯来源"""
    if not DB_AVAILABLE:
        return jsonify({
            'success': False,
            'error': '数据库模块未加载，无法使用回溯功能'
        })

    data = request.json
    keyword_id = data.get('keyword_id')

    if not keyword_id:
        return jsonify({'success': False, 'error': '请提供keyword_id'})

    try:
        with DB_MANAGER_CLASS(DB_CONFIG) as db:
            # 调用追溯方法
            origin = db.trace_keyword_origin(keyword_id)

            if not origin:
                return jsonify({
                    'success': False,
                    'error': f'未找到keyword_id={keyword_id}的关键词'
                })

            # 构建返回数据（兼容SQLite和MySQL的不同字段名）
            result_data = {
                'keyword': {
                    'keyword_id': origin['keyword']['id'],
                    'keyword_object': origin['keyword']['object'],
                    'keyword_attribute': origin['keyword']['attribute'],
                    'keyword_evaluation': origin['keyword']['evaluation'],
                    'keyword_sentiment': origin['keyword']['sentiment'],
                    'is_validated': origin['keyword']['is_validated'],
                    'validation_result': origin['keyword']['validation_result']
                },
                'segment': {
                    'segment_id': origin['segment']['id'],
                    'segment_text': origin['segment']['text'],
                    'segment_index': origin['segment']['index'],
                    'start_position': origin['segment'].get('text_clean') if origin['segment'].get('text_clean') else origin['segment']['text'],
                    'end_position': origin['segment'].get('text_clean') if origin['segment'].get('text_clean') else origin['segment']['text']
                },
                'comment': {
                    'comment_id': origin['comment']['id'],
                    'original_content': origin['comment']['content'],
                    'data_type': origin['comment'].get('data_type', ''),
                    'extraction_time': origin['comment'].get('extraction_time'),
                    'segment_count': 0,  # SQLite版本可能不包含这些字段
                    'keyword_count': 0
                }
            }

            return jsonify({
                'success': True,
                'data': result_data
            })

    except Exception as e:
        print(f"Traceback error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'error': f'回溯失败: {str(e)}'
        })


# ========== 批处理功能 ==========

@app.route('/api/upload_excel', methods=['POST'])
def upload_excel():
    """上传Excel文件并读取数据"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': '未上传文件'})

        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': '未选择文件'})

        if not file.filename.endswith(('.xlsx', '.xls')):
            return jsonify({'success': False, 'error': '只支持Excel文件(.xlsx, .xls)'})

        # 保存文件
        processor = ExcelProcessor(app.config['UPLOAD_FOLDER'])
        file_path = processor.save_uploaded_file(file)

        # 读取Excel
        result = processor.read_excel(file_path)

        if result['success']:
            return jsonify({
                'success': True,
                'total': result['total'],
                'data': result['data'],
                'headers': result.get('headers', []),
                'file_path': file_path
            })
        else:
            return jsonify(result)

    except Exception as e:
        print(f"[ERROR] Excel上传失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/batch_extract', methods=['POST'])
def batch_extract():
    """批量提取关键词"""
    try:
        data = request.json
        items = data.get('items', [])
        use_parallel = data.get('use_parallel', True)
        use_filter = data.get('use_filter', True)

        if not items:
            return jsonify({'success': False, 'error': '没有数据需要处理'})

        print(f"[INFO] 开始批量处理: 共{len(items)}条数据")

        # 加载API密钥
        api_keys = load_api_keys()

        # 重新初始化API调用管理器（确保使用最新的KEY列表）
        api_call_manager.prepare_for_batch()

        # 批量处理
        results = []
        success_count = 0
        fail_count = 0

        start_time = time.time()

        for idx, item in enumerate(items, 1):
            try:
                content = item.get('content', '').strip()
                channel = item.get('channel', 'autohome')
                user_type = item.get('user_type', 'owner')
                content_id = item.get('content_id', f'item_{idx}')

                if not content:
                    results.append({
                        'content_id': content_id,
                        'success': False,
                        'error': '内容为空'
                    })
                    fail_count += 1
                    continue

                # 分段处理
                if channel == 'autohome':
                    all_segments = split_content_into_segments(content)
                elif channel == 'dongchedi':
                    all_segments = split_content_dongchedi(content)
                elif channel == 'yiche':
                    all_segments = split_content_yiche(content)
                else:
                    all_segments = split_content_into_segments(content)

                # 内容过滤
                if use_filter:
                    segments = filter_car_related_segments(all_segments)
                else:
                    segments = all_segments

                if not segments:
                    results.append({
                        'content_id': content_id,
                        'success': False,
                        'error': '过滤后无有效内容'
                    })
                    fail_count += 1
                    continue

                # 提取关键词
                if use_parallel:
                    segment_results = extract_segments_with_worker_pool(segments, content, user_type, api_keys)
                else:
                    segment_results = extract_segments_serial(segments, content, user_type, api_keys)

                # 统计
                extraction_success = sum(1 for s in segment_results if s.get('extraction_success'))
                total_keywords = sum(len(s.get('keywords', [])) for s in segment_results)

                results.append({
                    'content_id': content_id,
                    'success': True,
                    'channel': channel,
                    'user_type': user_type,
                    'segments': segment_results,
                    'total_segments': len(segments),
                    'extraction_success': extraction_success,
                    'total_keywords': total_keywords,
                    'original_content': content
                })
                success_count += 1

                print(f"[INFO] 进度: {idx}/{len(items)} - {content_id} - 成功")

            except Exception as e:
                print(f"[ERROR] 处理失败 {content_id}: {e}")
                results.append({
                    'content_id': content_id,
                    'success': False,
                    'error': str(e)
                })
                fail_count += 1

        elapsed_time = time.time() - start_time

        print(f"[INFO] 批量处理完成: 成功{success_count}条, 失败{fail_count}条, 耗时{elapsed_time:.2f}秒")

        return jsonify({
            'success': True,
            'total': len(items),
            'success_count': success_count,
            'fail_count': fail_count,
            'elapsed_time': round(elapsed_time, 2),
            'results': results
        })

    except Exception as e:
        print(f"[ERROR] 批量提取失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/export_results', methods=['POST'])
def export_results():
    """导出批处理结果为Excel（支持batch_id导出）"""
    try:
        from export_manager import ExcelExportManager

        # 获取参数
        batch_id = request.json.get('batch_id')
        results = request.json.get('results', [])

        export_manager = ExcelExportManager()

        # 方式1：通过batch_id导出（推荐）
        if batch_id:
            # 从batch cache加载结果
            result = export_manager.export_batch_results(batch_id)

            if result['success']:
                # 返回下载URL
                download_url = f'/download/{result["file_name"]}'
                return jsonify({
                    'success': True,
                    'download_url': download_url,
                    'file_name': result['file_name'],
                    'total_rows': result['total_rows']
                })
            else:
                return jsonify({'success': False, 'error': result['error']})

        # 方式2：直接从前端结果导出（兼容旧版）
        elif results:
            # 创建临时导出
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            batch_id = f'temp_{timestamp}'
            result = export_manager.export_batch_results(batch_id, results)

            if result['success']:
                download_url = f'/download/{result["file_name"]}'
                return jsonify({
                    'success': True,
                    'download_url': download_url,
                    'file_name': result['file_name']
                })
            else:
                return jsonify({'success': False, 'error': result['error']})

        else:
            return jsonify({'success': False, 'error': '缺少batch_id或results参数'})

    except Exception as e:
        print(f"[ERROR] 导出失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/download_batch_result/<batch_id>', methods=['GET'])
def download_batch_result(batch_id):
    """下载单个批处理结果（直接下载，不返回JSON）"""
    try:
        from export_manager import ExcelExportManager
        from flask import send_file

        export_manager = ExcelExportManager()
        result = export_manager.export_batch_results(batch_id)

        if result['success']:
            return send_file(
                result['file_path'],
                as_attachment=True,
                download_name=result['file_name'],
                mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
        else:
            return jsonify({'success': False, 'error': result['error']}), 404
    except Exception as e:
        print(f"[ERROR] 下载批处理结果失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/download_batch_results', methods=['POST'])
def download_batch_results():
    """打包下载多个批处理结果"""
    try:
        import zipfile
        from export_manager import ExcelExportManager

        batch_ids = request.json.get('batch_ids', [])
        if not batch_ids:
            return jsonify({'success': False, 'error': '缺少batch_ids参数'})

        export_manager = ExcelExportManager()

        # 创建临时ZIP文件
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        zip_filename = f'batch_results_{timestamp}.zip'
        zip_filepath = os.path.join(app.config['UPLOAD_FOLDER'], zip_filename)

        with zipfile.ZipFile(zip_filepath, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for batch_id in batch_ids:
                # 导出每个批处理结果
                result = export_manager.export_batch_results(batch_id)
                if result['success']:
                    # 添加到ZIP文件
                    arcname = result['file_name']
                    zipf.write(result['file_path'], arcname)

        # 移动到exports目录
        exports_dir = os.path.join(PROJECT_ROOT, 'exports')
        final_zip_path = os.path.join(exports_dir, zip_filename)
        os.rename(zip_filepath, final_zip_path)

        # 返回下载URL
        download_url = f'/download/{zip_filename}'
        return jsonify({
            'success': True,
            'download_url': download_url,
            'file_count': len(batch_ids)
        })
    except Exception as e:
        print(f"[ERROR] 打包下载失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/download/<filename>')
def download_file(filename):
    """下载导出的文件"""
    try:
        from flask import send_from_directory
        # 使用项目根目录（web_app的父目录）的exports文件夹
        exports_dir = os.path.join(PROJECT_ROOT, 'exports')
        return send_from_directory(exports_dir, filename, as_attachment=True)
    except Exception as e:
        return f"下载失败: {str(e)}", 404


@app.route('/api/batch_progress/<batch_id>', methods=['GET'])
def get_batch_progress(batch_id):
    """获取批处理进度"""
    try:
        processor = SafeBatchProcessor(batch_id=batch_id)
        progress = processor.get_progress()

        # 计算处理速度和预计剩余时间
        if progress['start_time']:
            start_time = datetime.fromisoformat(progress['start_time'])
            elapsed = datetime.now() - start_time
            elapsed_seconds = elapsed.total_seconds()
            progress['elapsed_time'] = int(elapsed_seconds)
        else:
            elapsed_seconds = 0
            progress['elapsed_time'] = 0

        if progress['status'] == 'processing' and progress['processed_count'] > 0:
            # 处理速度（条/秒）
            progress['speed'] = round(progress['processed_count'] / elapsed_seconds, 2)

            # 预计剩余时间
            avg_time_per_item = elapsed_seconds / progress['processed_count']
            remaining_items = progress['total_count'] - progress['processed_count']
            progress['eta_seconds'] = int(avg_time_per_item * remaining_items)
        else:
            progress['speed'] = 0
            progress['eta_seconds'] = 0

        return jsonify({
            'success': True,
            'progress': progress
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== API统计监控API（新增）====================

@app.route('/api/api_statistics', methods=['GET'])
def get_api_statistics():
    """获取API调用统计信息"""
    try:
        statistics = api_call_manager.get_statistics()

        # 转换为旧格式以保持兼容性
        if 'key_stats' in statistics:
            # 新格式：key_stats包含索引、调用次数、状态等
            # 转换为旧格式：keys_status
            statistics['keys_status'] = statistics['key_stats']
            # 添加旧格式所需的字段
            statistics['total_calls'] = statistics.get('num_keys', 0)
            statistics['success_rate'] = statistics.get('success_rate', 0)

        return jsonify({
            'success': True,
            'statistics': statistics
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/api_statistics/reset', methods=['POST'])
def reset_api_statistics():
    """重置API统计信息"""
    try:
        api_call_manager.reset_tracker()

        return jsonify({
            'success': True,
            'message': 'API统计已重置'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== 安全批处理API（新增）====================

# 全局线程池用于异步批处理
batch_executor = ThreadPoolExecutor(max_workers=5, thread_name_prefix="batch_worker")

@app.route('/api/batch_extract_safe', methods=['POST'])
def batch_extract_safe():
    """安全的批量提取关键词（支持断点续传）- 异步版本"""
    try:
        data = request.json
        items = data.get('items', [])
        use_parallel = data.get('use_parallel', True)
        use_filter = data.get('use_filter', True)
        batch_save_size = data.get('batch_save_size', 10)
        save_by_model = data.get('save_by_model', False)  # 新增：按车型保存
        resume_batch_id = data.get('resume_batch_id', None)

        if not items:
            return jsonify({'success': False, 'error': '没有数据需要处理'})

        # 创建或恢复批处理器
        if resume_batch_id:
            # 从断点恢复
            processor = SafeBatchProcessor(batch_id=resume_batch_id)
            if not processor.can_resume():
                return jsonify({'success': False, 'error': '无法从该批次恢复，可能已完成或不存在'})
            batch_id = resume_batch_id
            print(f"[INFO] 从断点恢复批次: {resume_batch_id}")
        else:
            # 创建新批次
            batch_id = data.get('batch_id', f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}")
            processor = SafeBatchProcessor(batch_id=batch_id)
            processor.BATCH_SAVE_SIZE = batch_save_size
            processor.SAVE_BY_MODEL = save_by_model  # 设置按车型保存标志

        # 立即返回batch_id，然后在后台异步处理
        def process_batch_async():
            try:
                # 在后台线程中执行批处理
                _process_batch_internal(processor, items, use_parallel, use_filter)
            except Exception as e:
                print(f"[ERROR] 批处理异步执行失败: {e}")
                traceback.print_exc()

        # 提交到线程池异步执行
        batch_executor.submit(process_batch_async)

        # 立即返回batch_id
        return jsonify({
            'success': True,
            'batch_id': batch_id,
            'total_count': len(items),
            'message': f'批处理已启动，共{len(items)}条数据'
        })

    except Exception as e:
        print(f"[ERROR] 启动批处理失败: {e}")
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500


def _save_batch_to_db_with_keyword_ids(final_results):
    """
    将批处理结果保存到数据库并添加keyword_id到JSON结果中

    Args:
        final_results: 批处理的最终结果列表
    """
    try:
        # 为批处理创建带时间戳的数据库文件
        if USE_SQLITE:
            from pathlib import Path
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            db_dir = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) / 'data' / 'database'
            db_dir.mkdir(parents=True, exist_ok=True)
            timestamped_db_path = db_dir / f'car_analysis_{timestamp}.db'
            print(f"[INFO] 使用带时间戳的数据库: {timestamped_db_path}")
            db_config = str(timestamped_db_path)
        else:
            db_config = DB_CONFIG

        with DB_MANAGER_CLASS(db_config) as db:
            # 如果是SQLite且表不存在，先创建表
            if USE_SQLITE:
                db.create_tables()

            for result in final_results:
                if not result.get('success'):
                    continue

                try:
                    # 准备数据用于保存到数据库
                    extraction_data = {
                        'content': result.get('original_content', ''),
                        'data_type': result.get('user_type', 'owner'),
                        'segments': result.get('segments', [])
                    }

                    # 保存到数据库
                    success, comment_id = db.save_extraction_result(extraction_data)

                    if success and comment_id:
                        # 从数据库获取该评论的所有关键词及其ID
                        if USE_SQLITE:
                            # SQLite版本
                            db.cursor.execute("""
                                SELECT
                                    s.segment_index,
                                    k.keyword_id,
                                    k.keyword_object,
                                    k.keyword_attribute,
                                    k.keyword_evaluation,
                                    k.keyword_sentiment
                                FROM dim_extracted_keywords k
                                JOIN dim_comment_segments s ON k.segment_id = s.segment_id
                                WHERE s.comment_id = ?
                                ORDER BY s.segment_index, k.keyword_id
                            """, (comment_id,))
                        else:
                            # MySQL版本
                            db.connection.reconnect()  # 确保连接有效
                            cursor = db.connection.cursor()

                            cursor.execute("""
                                SELECT
                                    s.segment_index,
                                    k.keyword_id,
                                    k.keyword_object,
                                    k.keyword_attribute,
                                    k.keyword_evaluation,
                                    k.keyword_sentiment
                                FROM dim_extracted_keywords k
                                JOIN dim_comment_segments s ON k.segment_id = s.segment_id
                                WHERE s.comment_id = %s
                                ORDER BY s.segment_index, k.keyword_id
                            """, (comment_id,))

                        db_keywords = db.cursor.fetchall()
                        if not USE_SQLITE:
                            cursor.close()

                        # 构建keyword_id映射：(segment_index, keyword_signature) -> keyword_id
                        keyword_id_map = {}
                        for seg_idx, kw_id, kw_obj, kw_attr, kw_eval, kw_sent in db_keywords:
                            # 创建关键词签名（用于匹配）
                            signature = f"{kw_obj}|{kw_attr}|{kw_eval}|{kw_sent}"
                            keyword_id_map[(seg_idx, signature)] = kw_id

                        # 将keyword_id添加到JSON结果中
                        for seg_idx, segment in enumerate(result.get('segments', []), start=1):
                            if 'keywords' in segment:
                                for keyword in segment['keywords']:
                                    # 创建签名进行匹配
                                    signature = f"{keyword.get('对象', '')}|{keyword.get('属性', '')}|{keyword.get('评价', '')}|{keyword.get('正负面情绪', '')}"
                                    keyword_id = keyword_id_map.get((seg_idx, signature))

                                    if keyword_id:
                                        keyword['keyword_id'] = keyword_id

                        print(f"[INFO] 已为comment_id={comment_id}添加keyword_id，共{len(db_keywords)}个关键词")

                except Exception as e:
                    print(f"[ERROR] 保存单条结果到数据库失败: {e}")
                    continue

        print(f"[INFO] 数据库保存完成，已为所有关键词添加keyword_id")

    except Exception as e:
        print(f"[ERROR] 批量保存到数据库失败: {e}")
        import traceback
        traceback.print_exc()


def _process_batch_internal(processor, items, use_parallel, use_filter):
    """内部批处理逻辑（在后台线程中执行）"""
    try:
        # 开始批处理
        processor.start_batch(len(items))

        print(f"[INFO] 开始安全批处理: 共{len(items)}条数据，每{processor.BATCH_SAVE_SIZE}条保存一次")

        # 加载API密钥并重新初始化全局分配器（重要！）
        api_keys = load_api_keys()
        print(f"[INFO] 已加载 {len(api_keys)} 个API KEY")

        # 重新初始化API调用管理器，确保使用最新的KEY列表
        api_call_manager.prepare_for_batch()

        # 批量处理
        batch_results = []
        failed_items = []

        for idx in range(0, len(items), processor.BATCH_SAVE_SIZE):
            batch = items[idx:idx + processor.BATCH_SAVE_SIZE]

            # 处理这一批
            for item in batch:
                # 检查是否暂停 - 如果暂停则等待
                while processor.progress.get('status') == 'paused':
                    import time
                    print(f"[INFO] 批次 {processor.batch_id} 已暂停，等待继续...")
                    time.sleep(1)  # 每秒检查一次状态
                    # 重新加载进度以获取最新状态
                    processor._load_progress()

                try:
                    content = item.get('content', '').strip()
                    channel = item.get('channel', 'autohome')
                    user_type = item.get('user_type', 'owner')
                    content_id = item.get('content_id', f'item_{idx + batch.index(item) + 1}')

                    if not content:
                        batch_results.append({
                            'content_id': content_id,
                            'success': False,
                            'error': '内容为空'
                        })
                        failed_items.append(content_id)
                        # 立即更新进度
                        processor.update_progress_item(success=False)
                        # SSE推送进度
                        _notify_sse_progress(processor)
                        continue

                    # 分段处理
                    if channel == 'autohome':
                        all_segments = split_content_into_segments(content)
                    elif channel == 'dongchedi':
                        all_segments = split_content_dongchedi(content)
                    elif channel == 'yiche':
                        all_segments = split_content_yiche(content)
                    else:
                        all_segments = split_content_into_segments(content)

                    # 内容过滤
                    if use_filter:
                        segments = filter_car_related_segments(all_segments)
                    else:
                        segments = all_segments

                    if not segments:
                        batch_results.append({
                            'content_id': content_id,
                            'success': False,
                            'error': '过滤后无有效内容'
                        })
                        failed_items.append(content_id)
                        # 立即更新进度
                        processor.update_progress_item(success=False)
                        # SSE推送进度
                        _notify_sse_progress(processor)
                        continue

                    # 提取关键词
                    if use_parallel:
                        segment_results = extract_segments_with_worker_pool(segments, content, user_type, api_keys)
                    else:
                        segment_results = extract_segments_serial(segments, content, user_type, api_keys)

                    # 统计
                    extraction_success = sum(1 for s in segment_results if s.get('extraction_success'))
                    total_keywords = sum(len(s.get('keywords', [])) for s in segment_results)

                    batch_results.append({
                        'content_id': content_id,
                        'success': True,
                        'channel': channel,
                        'user_type': user_type,
                        'segments': segment_results,
                        'total_segments': len(segments),
                        'extraction_success': extraction_success,
                        'total_keywords': total_keywords,
                        'original_content': content
                    })

                    # 立即更新进度（关键！）
                    processor.update_progress_item(success=True)

                    # SSE推送进度
                    _notify_sse_progress(processor)

                except Exception as e:
                    print(f"[ERROR] 处理失败 {content_id}: {e}")
                    batch_results.append({
                        'content_id': content_id,
                        'success': False,
                        'error': str(e)
                    })
                    failed_items.append(content_id)
                    # 立即更新进度
                    processor.update_progress_item(success=False)
                    # SSE推送进度
                    _notify_sse_progress(processor)

            # 保存批次结果
            processor.add_results(batch_results, idx, idx + len(batch))
            batch_results = []  # 清空以便下一批

            # 记录失败项
            if failed_items:
                processor.add_failed_items(failed_items)
                failed_items = []

        # 完成批处理
        processor.complete_batch()

        # SSE推送完成状态
        _notify_sse_complete(processor)

        # 合并结果
        final_results = processor.merge_results()

        # 保存到数据库并添加keyword_id（如果数据库可用）
        if DB_AVAILABLE:
            print(f"[INFO] 开始保存到数据库并添加keyword_id...")
            _save_batch_to_db_with_keyword_ids(final_results)

            # 重新保存包含keyword_id的最终结果到JSON
            import json
            from pathlib import Path
            final_file = processor.batch_dir / 'final_results.json'
            with open(final_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'batch_id': processor.batch_id,
                    'total_count': len(final_results),
                    'merge_time': datetime.now().isoformat(),
                    'results': final_results
                }, f, ensure_ascii=False, indent=2)
            print(f"[INFO] 已更新final_results.json，包含keyword_id")

        print(f"[INFO] 安全批处理完成: 成功 {processor.progress['success_count']}/{len(items)}")

    except Exception as e:
        print(f"[ERROR] 批处理内部逻辑失败: {e}")
        traceback.print_exc()


@app.route('/api/pending_batches', methods=['GET'])
def get_pending_batches():
    """获取所有未完成的批次"""
    try:
        from pathlib import Path

        batch_cache_dir = Path('data/batch_cache')
        if not batch_cache_dir.exists():
            return jsonify({'success': True, 'pending_batches': []})

        pending_batches = []

        for batch_dir in batch_cache_dir.iterdir():
            if batch_dir.is_dir():
                progress_file = batch_dir / 'progress.json'
                if progress_file.exists():
                    with open(progress_file, 'r', encoding='utf-8') as f:
                        progress_data = json.load(f)

                    # 只返回正在处理或暂停的批次
                    if progress_data['status'] in ['processing', 'paused']:
                        pending_batches.append({
                            'batch_id': batch_dir.name,
                            'total_count': progress_data['total_count'],
                            'processed_count': progress_data['processed_count'],
                            'success_count': progress_data['success_count'],
                            'failed_count': progress_data['failed_count'],
                            'progress_percent': (progress_data['processed_count'] / progress_data['total_count'] * 100)
                                              if progress_data['total_count'] > 0 else 0,
                            'start_time': progress_data['start_time'],
                            'last_update_time': progress_data['last_update_time'],
                            'status': progress_data['status']
                        })

        return jsonify({
            'success': True,
            'pending_batches': sorted(pending_batches,
                                     key=lambda x: x['start_time'],
                                     reverse=True)
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/batch_pause/<batch_id>', methods=['POST'])
def pause_batch(batch_id):
    """暂停批处理"""
    try:
        processor = SafeBatchProcessor(batch_id=batch_id)
        # 更新进度为暂停状态
        processor.progress['status'] = 'paused'
        processor._save_progress()

        return jsonify({
            'success': True,
            'message': f'批次 {batch_id} 已暂停',
            'processed_count': processor.progress['processed_count']
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/batch_resume/<batch_id>', methods=['POST'])
def resume_batch(batch_id):
    """继续批处理"""
    try:
        processor = SafeBatchProcessor(batch_id=batch_id)

        # 检查当前状态
        current_status = processor.progress.get('status')
        if current_status != 'paused':
            return jsonify({
                'success': False,
                'error': f'无法继续：当前状态为 {current_status}，只有暂停状态可以继续'
            })

        # 更新状态为处理中
        processor.progress['status'] = 'processing'
        processor._save_progress()

        print(f"[INFO] 批次 {batch_id} 已从暂停恢复处理")

        return jsonify({
            'success': True,
            'message': f'批次 {batch_id} 已继续处理',
            'processed_count': processor.progress['processed_count'],
            'total_count': processor.progress['total_count']
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ==================== 安全批处理API结束 ====================


# ==================== SSE进度推送API ====================
import queue
import threading

# 存储SSE客户端连接的队列
sse_clients = {}


@app.route('/api/batch_progress_sse/<batch_id>')
def batch_progress_sse(batch_id):
    """SSE实时推送批处理进度 - 避免前端轮询"""

    def generate():
        # 为每个客户端创建一个队列
        client_queue = queue.Queue()

        # 注册客户端
        if batch_id not in sse_clients:
            sse_clients[batch_id] = []
        sse_clients[batch_id].append(client_queue)

        print(f"[SSE] 客户端连接到批处理 {batch_id}")

        try:
            # 发送连接成功消息
            yield f"data: {json.dumps({'type': 'connected', 'batch_id': batch_id})}\n\n"

            # 立即发送一次当前进度
            try:
                processor = SafeBatchProcessor(batch_id=batch_id)
                progress = processor.get_progress()

                # 计算处理速度和预计剩余时间
                if progress['start_time']:
                    start_time = datetime.fromisoformat(progress['start_time'])
                    elapsed = datetime.now() - start_time
                    elapsed_seconds = elapsed.total_seconds()
                    progress['elapsed_time'] = int(elapsed_seconds)
                else:
                    elapsed_seconds = 0
                    progress['elapsed_time'] = 0

                if progress['status'] == 'processing' and progress['processed_count'] > 0:
                    progress['speed'] = round(progress['processed_count'] / elapsed_seconds, 2)
                    avg_time_per_item = elapsed_seconds / progress['processed_count']
                    remaining_items = progress['total_count'] - progress['processed_count']
                    progress['eta_seconds'] = int(avg_time_per_item * remaining_items)
                else:
                    progress['speed'] = 0
                    progress['eta_seconds'] = 0

                # 获取API统计
                tracker = get_api_tracker()
                api_stats = tracker.get_statistics()

                yield f"data: {json.dumps({'type': 'progress', 'progress': progress, 'api_stats': api_stats})}\n\n"

                # 如果已完成，发送完成事件并结束
                if progress['status'] == 'completed':
                    yield f"data: {json.dumps({'type': 'complete', 'progress': progress})}\n\n"
                    return

            except Exception as e:
                print(f"[SSE] 获取初始进度失败: {e}")

            # 持续监听队列中的更新
            while True:
                try:
                    # 设置超时以保持连接活跃
                    data = client_queue.get(timeout=30)

                    # 发送心跳以保持连接
                    if data == 'heartbeat':
                        yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"
                        continue

                    # 发送实际数据
                    yield f"data: {json.dumps(data)}\n\n"

                    # 如果接收到完成事件，结束连接
                    if isinstance(data, dict) and data.get('type') == 'complete':
                        break

                except queue.Empty:
                    # 发送心跳保持连接
                    yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

        except GeneratorExit:
            print(f"[SSE] 客户端断开连接: {batch_id}")

        finally:
            # 清理客户端队列
            if batch_id in sse_clients:
                if client_queue in sse_clients[batch_id]:
                    sse_clients[batch_id].remove(client_queue)
                if not sse_clients[batch_id]:
                    del sse_clients[batch_id]
            print(f"[SSE] 客户端已清理: {batch_id}")

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no'
        }
    )


def notify_sse_clients(batch_id, data):
    """向所有监听指定batch_id的客户端发送数据"""
    if batch_id in sse_clients:
        for client_queue in sse_clients[batch_id]:
            try:
                client_queue.put_nowait(data)
            except:
                pass  # 队列已满，跳过


def _notify_sse_progress(processor):
    """辅助函数：通过SSE推送批处理进度"""
    try:
        progress = processor.get_progress()

        # 计算处理速度和预计剩余时间
        if progress['start_time']:
            start_time = datetime.fromisoformat(progress['start_time'])
            elapsed = datetime.now() - start_time
            elapsed_seconds = elapsed.total_seconds()
            progress['elapsed_time'] = int(elapsed_seconds)

            if progress['status'] == 'processing' and progress['processed_count'] > 0:
                progress['speed'] = round(progress['processed_count'] / elapsed_seconds, 2)
                avg_time_per_item = elapsed_seconds / progress['processed_count']
                remaining_items = progress['total_count'] - progress['processed_count']
                progress['eta_seconds'] = int(avg_time_per_item * remaining_items)
            else:
                progress['speed'] = 0
                progress['eta_seconds'] = 0
        else:
            progress['elapsed_time'] = 0
            progress['speed'] = 0
            progress['eta_seconds'] = 0

        # 获取API统计
        tracker = get_api_tracker()
        api_statistics = tracker.get_statistics()

        notify_sse_clients(processor.batch_id, {
            'type': 'progress',
            'progress': progress,
            'api_stats': api_statistics
        })

    except Exception as e:
        print(f"[SSE] 推送进度失败: {e}")


def _notify_sse_complete(processor):
    """辅助函数：通过SSE推送批处理完成"""
    try:
        progress = processor.get_progress()

        notify_sse_clients(processor.batch_id, {
            'type': 'complete',
            'progress': progress
        })

        print(f"[SSE] 已推送完成事件: {processor.batch_id}")

    except Exception as e:
        print(f"[SSE] 推送完成事件失败: {e}")


if __name__ == '__main__':
    print("=" * 70)
    print("关键词提取验证 Web应用")
    print("=" * 70)
    print(f"启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"API KEY文件: {API_KEYS_FILE}")
    print(f"数据目录: {DATA_DIR}")
    print("=" * 70)

    api_keys = load_api_keys()
    if api_keys:
        print(f"已加载 {len(api_keys)} 个API KEY")
    else:
        print("警告: 未找到API KEY,请检查配置文件")

    print("\n访问地址: http://localhost:5203")
    print("按 Ctrl+C 停止服务器\n")

    app.run(debug=True, host='0.0.0.0', port=5203)
