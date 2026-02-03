# -*- coding: utf-8 -*-
"""
安全的批处理器 - 支持断点续传和分批保存
核心特性：
1. 分批保存（每10条）
2. 断点续传
3. 进度持久化
4. 自动合并
5. 失败重试
"""

import os
import json
import time
from datetime import datetime
from pathlib import Path
import traceback


class SafeBatchProcessor:
    """安全的批处理器"""

    def __init__(self, batch_id, output_dir=None):
        """
        初始化批处理器

        Args:
            batch_id: 批次唯一标识（UUID或时间戳）
            output_dir: 输出目录（默认为web_app目录下的data/batch_cache）
        """
        self.batch_id = batch_id

        # 如果未指定，使用项目根目录（web_app的父目录）
        if output_dir is None:
            # 从web_app目录获取项目根目录
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent
            output_dir = project_root / 'data' / 'batch_cache'

        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 创建批次目录
        self.batch_dir = self.output_dir / batch_id
        self.batch_dir.mkdir(exist_ok=True)

        # 配置
        self.BATCH_SAVE_SIZE = 10  # 每10条保存一次
        self.SAVE_BY_MODEL = False  # 是否按车型保存（新增）
        self.PROGRESS_FILE = self.batch_dir / 'progress.json'
        self.RESULTS_PATTERN = 'batch_*.json'
        self.FINAL_FILE = self.batch_dir / 'final_results.json'

        # 状态跟踪
        self.progress = self._load_progress()

    def _load_progress(self):
        """加载进度文件"""
        if self.PROGRESS_FILE.exists():
            try:
                with open(self.PROGRESS_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"[SafeBatchProcessor] 加载进度文件失败: {e}")
                return self._init_progress()
        else:
            return self._init_progress()

    def _init_progress(self):
        """初始化进度"""
        return {
            'batch_id': self.batch_id,
            'total_count': 0,
            'processed_count': 0,
            'success_count': 0,
            'failed_count': 0,
            'start_time': None,
            'last_update_time': None,
            'status': 'initialized',  # initialized, processing, completed, failed
            'batches': [],  # 已保存的批次列表
            'failed_items': []  # 失败的项目ID列表
        }

    def _save_progress(self):
        """保存进度"""
        self.progress['last_update_time'] = datetime.now().isoformat()
        with open(self.PROGRESS_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.progress, f, ensure_ascii=False, indent=2)

    def start_batch(self, total_count):
        """开始批处理"""
        self.progress['total_count'] = total_count
        self.progress['start_time'] = datetime.now().isoformat()
        self.progress['status'] = 'processing'
        self._save_progress()
        print(f"[SafeBatchProcessor] 开始批处理: 总数 {total_count}")

    def add_results(self, results, start_index, end_index):
        """
        添加一批结果并保存批次文件

        Args:
            results: 结果列表
            start_index: 起始索引
            end_index: 结束索引

        注意：如果已通过update_progress_item()更新过进度，这里不会重复计数
        """
        # 保存批次文件
        batch_num = len(self.progress['batches']) + 1
        batch_file = self.batch_dir / f'batch_{batch_num}_{start_index+1}-{end_index}.json'

        batch_data = {
            'batch_num': batch_num,
            'start_index': start_index,
            'end_index': end_index,
            'count': len(results),
            'timestamp': datetime.now().isoformat(),
            'results': results
        }

        with open(batch_file, 'w', encoding='utf-8') as f:
            json.dump(batch_data, f, ensure_ascii=False, indent=2)

        # 更新进度（只添加批次信息，不重复计数）
        self.progress['batches'].append({
            'batch_num': batch_num,
            'file': str(batch_file.name),
            'start_index': start_index,
            'end_index': end_index,
            'count': len(results)
        })

        # 只保存进度文件，不重复计数（因为update_progress_item已经计数了）
        self._save_progress()

        print(f"[SafeBatchProcessor] 保存批次 {batch_num}: "
              f"第{start_index+1}-{end_index}条")

    def update_progress_item(self, success=True):
        """
        处理完单个item后立即更新进度（用于实时显示）

        Args:
            success: 是否成功
        """
        self.progress['processed_count'] += 1
        if success:
            self.progress['success_count'] += 1
        else:
            self.progress['failed_count'] += 1
        self._save_progress()

    def add_failed_items(self, failed_items):
        """添加失败的项目"""
        self.progress['failed_items'].extend(failed_items)
        self._save_progress()

    def complete_batch(self):
        """完成批处理"""
        self.progress['status'] = 'completed'
        self.progress['end_time'] = datetime.now().isoformat()
        self._save_progress()
        print(f"[SafeBatchProcessor] 批处理完成: "
              f"成功 {self.progress['success_count']}/{self.progress['total_count']}")

        # 自动导出Excel
        try:
            from export_manager import ExcelExportManager

            # 初始化导出管理器（使用默认路径，即web_app/exports）
            export_manager = ExcelExportManager()

            # 导出Excel
            result = export_manager.export_batch_results(self.batch_id)

            if result['success']:
                print(f"[SafeBatchProcessor] 自动导出Excel成功: {result['file_name']}")
                # 保存导出文件信息到进度
                self.progress['export_file'] = result['file_name']
                self.progress['export_path'] = result['file_path']
                self._save_progress()
            else:
                print(f"[SafeBatchProcessor] 自动导出Excel失败: {result.get('error', 'Unknown error')}")
        except Exception as e:
            print(f"[SafeBatchProcessor] 自动导出Excel异常: {e}")
            import traceback
            traceback.print_exc()

    def fail_batch(self, error_msg):
        """标记批处理失败"""
        self.progress['status'] = 'failed'
        self.progress['error'] = error_msg
        self.progress['end_time'] = datetime.now().isoformat()
        self._save_progress()
        print(f"[SafeBatchProcessor] 批处理失败: {error_msg}")

    def get_progress(self):
        """获取当前进度"""
        return {
            'total_count': self.progress['total_count'],
            'processed_count': self.progress['processed_count'],
            'success_count': self.progress['success_count'],
            'failed_count': self.progress['failed_count'],
            'progress_percent': (self.progress['processed_count'] / self.progress['total_count'] * 100)
                                if self.progress['total_count'] > 0 else 0,
            'status': self.progress['status'],
            'start_time': self.progress['start_time'],
            'last_update_time': self.progress['last_update_time'],
            'saved_batches': len(self.progress['batches'])
        }

    def merge_results(self):
        """
        合并所有批次结果

        Returns:
            合并后的结果列表
        """
        all_results = []

        # 按批次号顺序加载
        for batch_info in sorted(self.progress['batches'], key=lambda x: x['batch_num']):
            batch_file = self.batch_dir / batch_info['file']
            if batch_file.exists():
                try:
                    with open(batch_file, 'r', encoding='utf-8') as f:
                        batch_data = json.load(f)
                        all_results.extend(batch_data['results'])
                except Exception as e:
                    print(f"[SafeBatchProcessor] 加载批次文件失败 {batch_file}: {e}")

        # 保存最终结果
        with open(self.FINAL_FILE, 'w', encoding='utf-8') as f:
            json.dump({
                'batch_id': self.batch_id,
                'total_count': len(all_results),
                'merge_time': datetime.now().isoformat(),
                'results': all_results
            }, f, ensure_ascii=False, indent=2)

        print(f"[SafeBatchProcessor] 合并完成: 共 {len(all_results)} 条结果")
        return all_results

    def can_resume(self):
        """检查是否可以断点续传"""
        return self.progress['status'] == 'processing'

    def get_processed_indices(self):
        """获取已处理的索引范围"""
        processed = set()
        for batch_info in self.progress['batches']:
            processed.update(range(batch_info['start_index'], batch_info['end_index']))
        return processed

    def cleanup(self, keep_batches=False):
        """
        清理临时文件

        Args:
            keep_batches: 是否保留批次文件（否则只保留最终结果）
        """
        if not keep_batches:
            # 删除批次文件
            for batch_info in self.progress['batches']:
                batch_file = self.batch_dir / batch_info['file']
                if batch_file.exists():
                    batch_file.unlink()
            print(f"[SafeBatchProcessor] 已清理 {len(self.progress['batches'])} 个批次文件")


def demo_usage():
    """使用示例"""

    # 1. 创建批处理器
    processor = SafeBatchProcessor(batch_id=f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

    # 2. 开始批处理（假设有100条数据）
    total_count = 100
    processor.start_batch(total_count)

    # 3. 模拟分批处理
    all_items = list(range(total_count))
    batch_results = []

    for i in range(0, len(all_items), processor.BATCH_SAVE_SIZE):
        batch = all_items[i:i + processor.BATCH_SAVE_SIZE]

        # 处理这一批（模拟）
        results = []
        for item in batch:
            # 模拟处理结果
            results.append({
                'item_id': item,
                'success': item % 10 != 0,  # 模拟10%失败率
                'data': f"result_for_item_{item}"
            })

        # 保存批次结果
        processor.add_results(results, i, i + len(batch))

        # 模拟失败项目
        failed = [r['item_id'] for r in results if not r['success']]
        if failed:
            processor.add_failed_items(failed)

    # 4. 完成批处理
    processor.complete_batch()

    # 5. 合并结果
    final_results = processor.merge_results()

    # 6. 清理临时文件（可选）
    processor.cleanup(keep_batches=False)

    print(f"处理完成: {len(final_results)} 条结果")


if __name__ == '__main__':
    demo_usage()
