# -*- coding: utf-8 -*-
"""
ETL路由模块
提供JSON数据导入的API接口
"""

from flask import Blueprint, request, jsonify, Response, stream_with_context
from werkzeug.utils import secure_filename
import os
import json
import uuid
import threading
from datetime import datetime
from pathlib import Path
import time

# 导入ETL组件
from etl_extractor import ETLExtractor
from etl_db_manager import ETLDatabaseManager
from etl_segment_extractor import SegmentExtractor
from etl_segment_filter import SegmentFilter
from etl_tourist_extractor import TouristCommentExtractor

# 创建Blueprint
etl_blueprint = Blueprint('etl', __name__)

# 配置
UPLOAD_FOLDER = Path(__file__).parent.parent / 'uploads' / 'etl'
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

# 全局ETL任务存储
etl_tasks = {}
etl_managers = {}


class ETLManager:
    """ETL任务管理器"""

    def __init__(self, etl_id: str):
        self.etl_id = etl_id
        self.upload_id = None
        self.channel = None
        self.options = {}

        # 进度跟踪
        self.progress = {
            'etl_id': etl_id,
            'status': 'initialized',
            'total_files': 0,
            'processed_files': 0,
            'current_file': '',
            'success_count': 0,
            'fail_count': 0,
            'skip_count': 0,
            'logs': [],
            'start_time': None,
            'end_time': None,
            # 段落筛查统计
            'segment_filter_stats': {
                'total_segments': 0,
                'high_relevance': 0,
                'medium_relevance': 0,
                'low_relevance': 0,
                'relevant_count': 0,
                'irrelevant_count': 0,
                'filter_rate': 0.0
            },
            # 游客评论统计
            'tourist_comment_stats': {
                'total_comments': 0,
                'total_koubei_with_comments': 0
            }
        }

    def log(self, message: str, level: str = 'info'):
        """记录日志"""
        log_entry = {
            'time': datetime.now().strftime('%H:%M:%S'),
            'level': level,
            'message': message
        }
        self.progress['logs'].append(log_entry)

    def update_progress(self):
        """更新进度到全局存储"""
        etl_managers[self.etl_id] = self.progress


@etl_blueprint.route('/api/etl/upload', methods=['POST'])
def etl_upload():
    """
    上传JSON文件

    Request:
        Files: json_files[]
        channel: autohome/dongchedi

    Returns:
        {
            "success": true,
            "upload_id": "upload_20260202_123456",
            "file_count": 10,
            "files": [...]
        }
    """
    try:
        channel = request.form.get('channel')
        files = request.files.getlist('json_files')

        if not channel:
            return jsonify({'success': False, 'error': '缺少channel参数'}), 400

        if not files or files[0].filename == '':
            return jsonify({'success': False, 'error': '请选择文件'}), 400

        # 生成upload_id
        upload_id = f"upload_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # 创建上传目录
        upload_dir = UPLOAD_FOLDER / upload_id
        upload_dir.mkdir(parents=True, exist_ok=True)

        # 保存文件
        file_list = []
        for file in files:
            if file and file.filename.endswith('.json'):
                filename = secure_filename(file.filename)
                file_path = upload_dir / filename
                file.save(str(file_path))

                file_list.append({
                    'name': filename,
                    'path': str(file_path),
                    'size': os.path.getsize(file_path)
                })

        return jsonify({
            'success': True,
            'upload_id': upload_id,
            'channel': channel,
            'file_count': len(file_list),
            'files': file_list
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@etl_blueprint.route('/api/etl/process', methods=['POST'])
def etl_process():
    """
    触发ETL处理

    Request:
        {
            "upload_id": "upload_20260202_123456",
            "channel": "autohome",
            "options": {
                "skip_existing": true,
                "extract_keywords": false
            }
        }

    Returns:
        {
            "success": true,
            "etl_id": "etl_20260202_123456"
        }
    """
    try:
        data = request.json
        upload_id = data.get('upload_id')
        channel = data.get('channel')
        options = data.get('options', {})

        if not upload_id or not channel:
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        # 生成etl_id
        etl_id = f"etl_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # 创建ETL管理器
        etl_manager = ETLManager(etl_id)
        etl_manager.upload_id = upload_id
        etl_manager.channel = channel
        etl_manager.options = options
        etl_manager.update_progress()

        # 在后台线程中处理
        def run_etl():
            try:
                process_etl(etl_manager)
            except Exception as e:
                etl_manager.log(f"处理失败: {e}", 'error')
                etl_manager.progress['status'] = 'failed'
                etl_manager.update_progress()

        thread = threading.Thread(target=run_etl, daemon=True)
        thread.start()

        etl_tasks[etl_id] = etl_manager

        return jsonify({
            'success': True,
            'etl_id': etl_id,
            'message': 'ETL任务已启动'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@etl_blueprint.route('/api/etl_progress/<etl_id>')
def etl_progress(etl_id):
    """
    查询ETL进度

    Args:
        etl_id: ETL任务ID

    Returns:
        进度信息
    """
    etl_manager = etl_managers.get(etl_id)
    if etl_manager:
        # etl_managers存储的是progress字典
        return jsonify(etl_manager)
    else:
        return jsonify({'success': False, 'error': 'ETL任务不存在'}), 404


@etl_blueprint.route('/api/etl_progress_sse/<etl_id>')
def etl_progress_sse(etl_id):
    """
    SSE实时推送ETL进度

    Args:
        etl_id: ETL任务ID

    Returns:
        SSE流
    """
    def generate():
        yield 'data: {"connected": true}\n\n'

        last_progress = {}
        while True:
            etl_manager = etl_managers.get(etl_id)
            if not etl_manager:
                yield 'data: {"error": "ETL任务不存在"}\n\n'
                break

            # etl_managers存储的就是progress字典
            progress = etl_manager.copy()

            if progress != last_progress:
                data = json.dumps(progress, ensure_ascii=False)
                yield f'data: {data}\n\n'
                last_progress = progress.copy()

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


@etl_blueprint.route('/download/<filename>')
def download_file(filename):
    """
    下载导出的Excel文件

    Args:
        filename: 文件名

    Returns:
        文件下载响应
    """
    from flask import send_file
    import os

    # 导出目录
    export_dir = Path(__file__).parent / 'exports' / 'etl' / 'summary'
    file_path = export_dir / filename

    print(f"[Download] 请求下载文件: {filename}")
    print(f"[Download] 导出目录: {export_dir}")
    print(f"[Download] 完整路径: {file_path}")
    print(f"[Download] 文件是否存在: {file_path.exists()}")

    # 列出目录中的所有文件
    if export_dir.exists():
        files = list(export_dir.glob('*.xlsx'))
        print(f"[Download] 目录中的Excel文件: {[f.name for f in files]}")
    else:
        print(f"[Download] 导出目录不存在!")

    # 安全检查：确保文件名不包含路径遍历字符
    if '..' in filename or '/' in filename or '\\' in filename:
        return jsonify({'success': False, 'error': '非法文件名'}), 400

    if not file_path.exists():
        return jsonify({'success': False, 'error': f'文件不存在: {filename}'}), 404

    try:
        return send_file(
            str(file_path),
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
    except Exception as e:
        return jsonify({'success': False, 'error': f'下载失败: {str(e)}'}), 500


@etl_blueprint.route('/api/etl/check_db')
def check_database():
    """
    检查ETL数据库状态

    Returns:
        数据库统计信息
    """
    try:
        from etl_db_manager import ETLDatabaseManager

        db = ETLDatabaseManager()
        stats = db.get_statistics()

        # 获取最近的记录
        recent = db.get_all_owner_reviews(limit=5)

        # 获取段落统计
        segment_stats = db.get_segment_statistics()

        # 获取游客评论统计
        tourist_comment_stats = db.get_tourist_comment_statistics()

        return jsonify({
            'success': True,
            'db_path': str(db.db_path),
            'total': stats['total'],
            'by_channel': stats['by_channel'],
            'by_date': stats['by_date'],
            'recent_records': recent,
            'segment_stats': segment_stats,
            'tourist_comment_stats': tourist_comment_stats
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@etl_blueprint.route('/api/etl/clear_all', methods=['POST'])
def clear_all_records():
    """
    清除所有ETL记录

    Returns:
        清除结果
    """
    try:
        from etl_db_manager import ETLDatabaseManager

        db = ETLDatabaseManager()
        conn = db.get_connection()
        cursor = conn.cursor()

        # 获取清除前的数量
        cursor.execute("SELECT COUNT(*) FROM owner_reviews")
        before_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM owner_review_segments")
        segment_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM tourist_comments")
        comment_count = cursor.fetchone()[0]

        # 清除所有记录（由于外键约束，需要按顺序删除）
        cursor.execute("DELETE FROM tourist_comments")
        cursor.execute("DELETE FROM sqlite_sequence WHERE name='tourist_comments'")

        cursor.execute("DELETE FROM owner_review_segments")
        cursor.execute("DELETE FROM sqlite_sequence WHERE name='owner_review_segments'")

        cursor.execute("DELETE FROM owner_reviews")
        cursor.execute("DELETE FROM sqlite_sequence WHERE name='owner_reviews'")

        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'message': f'已清除 {before_count} 条口碑记录, {segment_count} 条段落, {comment_count} 条游客评论',
            'deleted_counts': {
                'owner_reviews': before_count,
                'segments': segment_count,
                'tourist_comments': comment_count
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


def process_etl(etl_manager: ETLManager):
    """
    执行ETL处理流程（阶段一：主参数提取）

    Args:
        etl_manager: ETL管理器
    """
    etl_manager.log("开始ETL处理")
    etl_manager.progress['status'] = 'processing'
    etl_manager.progress['start_time'] = datetime.now().isoformat()
    etl_manager.update_progress()

    # 初始化组件
    extractor = ETLExtractor()
    segment_extractor = SegmentExtractor()
    segment_filter = SegmentFilter()
    tourist_extractor = TouristCommentExtractor()
    db = ETLDatabaseManager()

    # 获取上传目录
    upload_dir = UPLOAD_FOLDER / etl_manager.upload_id
    json_files = list(upload_dir.glob('*.json'))

    etl_manager.progress['total_files'] = len(json_files)
    etl_manager.log(f"共{len(json_files)}个JSON文件待处理")
    etl_manager.update_progress()

    # 处理每个文件
    for i, json_path in enumerate(json_files):
        etl_manager.log(f"处理文件 {i+1}/{len(json_files)}: {json_path.name}")
        etl_manager.progress['current_file'] = json_path.name
        etl_manager.update_progress()

        try:
            # 读取JSON
            with open(json_path, 'r', encoding='utf-8') as f:
                json_data = json.load(f)

            # 提取主参数
            main_params = extractor.extract_owner_review(json_data, etl_manager.channel)
            koubei_id = main_params['koubei_id']

            # 检查是否跳过
            if etl_manager.options.get('skip_existing'):
                if db.exists_owner_review(koubei_id):
                    etl_manager.log(f"跳过已存在的记录: {koubei_id}")
                    etl_manager.progress['skip_count'] += 1
                    etl_manager.update_progress()
                    continue

            # 保存到数据库
            db.save_owner_review(main_params)
            etl_manager.log(f"保存成功: {koubei_id}")
            etl_manager.progress['success_count'] += 1

            # 阶段二：提取段落并进行相关性筛查
            try:
                # 2.1 提取段落（传递channel和raw_content参数）
                segments = segment_extractor.extract_segments(
                    main_params.get('contents', ''),
                    koubei_id,
                    channel=etl_manager.channel,
                    raw_content=main_params.get('raw_content')
                )

                if segments:
                    # 2.2 内容相关性筛查
                    filtered_segments = segment_filter.batch_filter_segments(segments)

                    # 2.3 统计筛查结果
                    filter_stats = segment_filter.get_statistics(filtered_segments)

                    # 2.4 保存段落到数据库（包含筛查结果）
                    saved_segments = db.save_segments(koubei_id, filtered_segments)

                    # 2.5 记录日志
                    etl_manager.log(f"  提取段落: {saved_segments}段 (高相关{filter_stats['high_relevance']} "
                                  f"中相关{filter_stats['medium_relevance']} 低相关{filter_stats['low_relevance']})")

                    # 2.6 更新全局筛查统计
                    etl_manager.progress['segment_filter_stats']['total_segments'] += filter_stats['total']
                    etl_manager.progress['segment_filter_stats']['high_relevance'] += filter_stats['high_relevance']
                    etl_manager.progress['segment_filter_stats']['medium_relevance'] += filter_stats['medium_relevance']
                    etl_manager.progress['segment_filter_stats']['low_relevance'] += filter_stats['low_relevance']
                    etl_manager.progress['segment_filter_stats']['relevant_count'] += filter_stats['relevant_count']
                    etl_manager.progress['segment_filter_stats']['irrelevant_count'] += filter_stats['irrelevant_count']

                    # 更新过滤率
                    total = etl_manager.progress['segment_filter_stats']['total_segments']
                    if total > 0:
                        etl_manager.progress['segment_filter_stats']['filter_rate'] = \
                            round(etl_manager.progress['segment_filter_stats']['irrelevant_count'] / total * 100, 2)

                else:
                    etl_manager.log(f"  未提取到段落")

            except Exception as seg_error:
                etl_manager.log(f"  段落处理失败: {seg_error}", 'warn')

            # 阶段五：提取并保存游客评论
            try:
                comments = tourist_extractor.extract_tourist_comments(json_data, koubei_id, etl_manager.channel)
                etl_manager.log(f"  游客评论提取: 提取到{len(comments)}条评论")

                if comments:
                    saved_comments = db.batch_save_tourist_comments(comments)
                    etl_manager.log(f"  游客评论保存: 成功{saved_comments['success']}条, 失败{saved_comments['failed']}条")

                    # 更新游客评论统计
                    etl_manager.progress['tourist_comment_stats']['total_comments'] += saved_comments['success']
                    etl_manager.progress['tourist_comment_stats']['total_koubei_with_comments'] += 1
                    etl_manager.log(f"  游客评论统计更新: 总计{etl_manager.progress['tourist_comment_stats']['total_comments']}条")
                else:
                    etl_manager.log(f"  无游客评论")
            except Exception as comm_error:
                import traceback
                etl_manager.log(f"  游客评论处理失败: {comm_error}", 'warn')
                etl_manager.log(f"  异常详情: {traceback.format_exc()}", 'error')

        except ValueError as e:
            if "已存在" in str(e):
                etl_manager.log(f"记录已存在: {json_path.name}", 'warn')
                etl_manager.progress['skip_count'] += 1
            else:
                etl_manager.log(f"处理失败: {e}", 'error')
                etl_manager.progress['fail_count'] += 1

        except Exception as e:
            etl_manager.log(f"处理失败: {e}", 'error')
            etl_manager.progress['fail_count'] += 1

        etl_manager.progress['processed_files'] = i + 1
        etl_manager.update_progress()

    # 自动导出Excel（在设置completed状态之前）
    try:
        from etl_excel_exporter import ETLExcelExporter
        exporter = ETLExcelExporter()
        etl_manager.log("开始导出验收Excel文件...")

        export_result = exporter.export_etl_results(etl_manager.etl_id, etl_manager)

        etl_manager.log(f"Excel导出结果: success={export_result.get('success')}", 'info')

        if export_result['success']:
            etl_manager.log(f"Excel导出成功: {export_result['file_name']}")
            etl_manager.progress['export_file'] = export_result['file_name']
            etl_manager.progress['export_path'] = export_result['file_path']
            etl_manager.progress['download_url'] = f"/download/{export_result['file_name']}"
            etl_manager.progress['sheet_count'] = export_result.get('sheet_count', 4)
            etl_manager.log(f"导出信息已更新: export_file={export_result['file_name']}, download_url=/download/{export_result['file_name']}", 'info')
        else:
            etl_manager.log(f"Excel导出失败: {export_result.get('error')}", 'error')

        etl_manager.update_progress()
        etl_manager.log(f"进度已更新，包含导出信息", 'info')

    except Exception as e:
        import traceback
        etl_manager.log(f"Excel导出异常: {e}", 'error')
        etl_manager.log(f"异常详情: {traceback.format_exc()}", 'error')

    # 完成（在Excel导出之后设置completed状态）
    etl_manager.progress['status'] = 'completed'
    etl_manager.progress['end_time'] = datetime.now().isoformat()
    etl_manager.log(f"ETL处理完成: 成功{etl_manager.progress['success_count']}, "
                 f"跳过{etl_manager.progress['skip_count']}, "
                 f"失败{etl_manager.progress['fail_count']}")
    etl_manager.update_progress()


@etl_blueprint.route('/api/etl/reset', methods=['POST'])
def reset_etl():
    """重置ETL状态和缓存"""
    try:
        # 清空全局ETL任务存储
        etl_tasks.clear()
        etl_managers.clear()

        # 清空上传文件夹
        import shutil
        upload_folder = UPLOAD_FOLDER / 'uploads'
        if upload_folder.exists():
            try:
                shutil.rmtree(upload_folder)
                upload_folder.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                print(f"清空上传文件夹失败: {e}")

        # 清空导出文件夹
        export_folder = UPLOAD_FOLDER / 'exports'
        if export_folder.exists():
            try:
                # 删除超过1小时的导出文件
                import time
                current_time = time.time()
                for file_path in export_folder.glob('*.xlsx'):
                    if file_path.stat().st_mtime < current_time - 3600:
                        file_path.unlink()
            except Exception as e:
                print(f"清空导出文件夹失败: {e}")

        return jsonify({
            'success': True,
            'message': '重置成功'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
