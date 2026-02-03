# -*- coding: utf-8 -*-
"""
并行批处理处理器 - 采用Worker池架构确保所有API KEY都被使用
"""

import threading
import queue
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Callable, Any, Dict, Optional
import traceback
from datetime import datetime


class APIKeyWorker:
    """
    API KEY Worker - 每个Worker绑定一个API KEY
    """

    def __init__(self, worker_id: int, api_key: str, key_index: int, tracker=None):
        self.worker_id = worker_id
        self.api_key = api_key
        self.key_index = key_index
        self.tracker = tracker
        self.is_active = False
        self.tasks_completed = 0
        self.tasks_failed = 0
        self.last_used = None
        self.last_task_status = None  # 'success', 'error', or None

    def process_task(
        self,
        task_func: Callable,
        task_data: Any,
        task_id: int,
        timeout: int = 30,
        **kwargs
    ) -> Any:
        """
        处理单个任务

        Args:
            task_func: 任务处理函数（接收 (task_data, api_key, key_index, **kwargs)）
            task_data: 任务数据
            task_id: 任务ID
            timeout: 超时时间
            **kwargs: 额外参数

        Returns:
            处理结果
        """
        self.is_active = True
        self.last_used = datetime.now().isoformat()

        # 记录调用开始
        if self.tracker:
            self.tracker.record_call_start(self.key_index)

        try:
            # 执行任务
            result = task_func(task_data, self.api_key, self.key_index, **kwargs)

            # 记录成功
            if self.tracker:
                self.tracker.record_call_success(self.key_index)

            self.tasks_completed += 1
            self.last_task_status = 'success'
            self.is_active = False
            return result

        except Exception as e:
            # 记录失败
            if self.tracker:
                self.tracker.record_call_fail(self.key_index)

            self.tasks_failed += 1
            self.last_task_status = 'error'
            self.is_active = False
            print(f"[Worker-{self.worker_id}] 任务{task_id}失败(KEY索引={self.key_index}): {e}")
            raise

    def get_status(self) -> Dict[str, Any]:
        """获取Worker状态（前端API状态网格格式）"""
        # 确定当前状态
        if self.is_active:
            status = 'active'
        else:
            status = 'idle'

        return {
            'worker_id': self.worker_id,
            'key_index': self.key_index,
            'status': status,  # active, idle
            'is_active': self.is_active,  # 保留兼容性
            'total_calls': self.tasks_completed + self.tasks_failed,
            'tasks_completed': self.tasks_completed,
            'tasks_failed': self.tasks_failed,
            'last_status': self.last_task_status,  # 'success', 'error', or None
            'last_used': self.last_used
        }


class ParallelBatchProcessor:
    """
    并行批处理处理器 - Worker池架构

    核心设计理念：
    1. 每个API KEY对应一个Worker
    2. 所有Worker从共享任务队列中取任务
    3. 确保所有KEY都有机会处理任务
    4. 自动负载均衡
    """

    def __init__(self, api_keys: List[str], tracker=None):
        """
        初始化批处理处理器

        Args:
            api_keys: API KEY列表
            tracker: API使用追踪器
        """
        self.api_keys = api_keys
        self.tracker = tracker
        self.workers = []
        self.task_queue = queue.Queue()
        self.result_queue = queue.Queue()
        self.lock = threading.Lock()

        # 创建Worker池（每个KEY一个Worker）
        self._create_workers()

        print(f"[ParallelBatchProcessor] 已创建 {len(self.workers)} 个Worker（每个Worker对应一个API KEY）")

    def _create_workers(self):
        """创建Worker池"""
        self.workers = []
        for idx, api_key in enumerate(self.api_keys):
            worker = APIKeyWorker(
                worker_id=idx,
                api_key=api_key,
                key_index=idx,
                tracker=self.tracker
            )
            self.workers.append(worker)

    def execute_tasks(
        self,
        task_func: Callable,
        task_items: List[Any],
        timeout: int = 30,
        max_workers: Optional[int] = None,
        progress_callback: Optional[Callable[[int, List[Any]], None]] = None,
        **kwargs
    ) -> List[Any]:
        """
        并行执行所有任务 - 使用Worker池架构确保所有KEY都被使用

        Args:
            task_func: 任务处理函数，签名: func(task_data, api_key, key_index, **kwargs)
            task_items: 任务数据列表
            timeout: 单个任务超时时间（秒）
            max_workers: 最大并发Worker数（None表示使用所有Worker）
            progress_callback: 进度回调函数，签名: callback(completed_count, completed_results)
            **kwargs: 传递给task_func的额外参数

        Returns:
            处理结果列表（与task_items顺序一致）
        """
        num_tasks = len(task_items)
        num_workers = len(self.workers)

        # 如果没有指定max_workers，使用所有Worker
        if max_workers is None:
            max_workers = num_workers

        print(f"[ParallelBatchProcessor] 开始处理: {num_tasks}个任务, {max_workers}个并发Worker")

        # 结果数组（保持顺序）
        results = [None] * num_tasks

        # 策略1: 如果任务数 >= Worker数，使用传统的ThreadPoolExecutor
        # 但采用轮询分配KEY的方式
        if num_tasks >= num_workers:
            print(f"[ParallelBatchProcessor] 任务数({num_tasks}) >= Worker数({num_workers})，使用轮询分配策略")
            return self._execute_with_round_robin(task_func, task_items, timeout, max_workers, progress_callback, **kwargs)

        # 策略2: 如果任务数 < Worker数，需要确保所有KEY都被使用
        # 将每个任务拆分成多个子任务，确保子任务数 >= Worker数
        else:
            print(f"[ParallelBatchProcessor] 任务数({num_tasks}) < Worker数({num_workers})，使用任务拆分策略")
            return self._execute_with_task_splitting(task_func, task_items, timeout, progress_callback, **kwargs)

    def _execute_with_round_robin(
        self,
        task_func: Callable,
        task_items: List[Any],
        timeout: int,
        max_workers: int,
        progress_callback: Optional[Callable[[int, List[Any]], None]] = None,
        **kwargs
    ) -> List[Any]:
        """
        使用轮询分配策略执行任务
        适用于：任务数 >= Worker数
        """
        num_tasks = len(task_items)
        results = [None] * num_tasks
        key_index = 0  # 轮询索引

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务，使用轮询方式分配KEY
            future_to_index = {}

            for idx, task_item in enumerate(task_items):
                # 轮询选择Worker
                worker = self.workers[key_index]
                key_index = (key_index + 1) % len(self.workers)

                # 提交任务
                future = executor.submit(
                    worker.process_task,
                    task_func,
                    task_item,
                    idx,
                    timeout,
                    **kwargs
                )
                future_to_index[future] = idx

            # 收集结果
            completed_count = 0
            last_callback_count = 0  # 上次进度更新时的计数
            last_save_callback_count = 0  # 上次保存中间文件时的计数

            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    result = future.result(timeout=timeout + 5)  # 额外5秒容错
                    results[index] = result
                    completed_count += 1

                    if completed_count % 10 == 0:
                        print(f"[ParallelBatchProcessor] 已完成 {completed_count}/{num_tasks} 个任务")

                    # 每100条更新一次进度（轻量级，只更新进度不保存文件）
                    if progress_callback and (completed_count - last_callback_count) >= 100:
                        # 轻量级进度更新（只传递计数，不收集结果）
                        try:
                            progress_callback(completed_count, [])  # 空结果列表表示仅更新进度
                            last_callback_count = completed_count
                        except Exception as e:
                            print(f"[ParallelBatchProcessor] 进度更新失败: {e}")

                    # 每1000条调用一次完整回调（用于保存中间结果）
                    if progress_callback and (completed_count - last_save_callback_count) >= 1000:
                        # 收集已完成的结果（非None的）
                        completed_results = [r for r in results if r is not None]
                        try:
                            progress_callback(completed_count, completed_results)
                            last_save_callback_count = completed_count
                            print(f"[ParallelBatchProcessor] 已保存中间结果: {completed_count}条")
                        except Exception as e:
                            print(f"[ParallelBatchProcessor] 保存中间结果失败: {e}")

                except Exception as e:
                    print(f"[ParallelBatchProcessor] 任务 {index} 失败: {e}")
                    traceback.print_exc()
                    results[index] = None

        print(f"[ParallelBatchProcessor] 轮询分配策略完成: {completed_count}/{num_tasks} 成功")
        return results

    def _execute_with_task_splitting(
        self,
        task_func: Callable,
        task_items: List[Any],
        timeout: int,
        **kwargs
    ) -> List[Any]:
        """
        使用任务拆分策略执行任务
        适用于：任务数 < Worker数

        核心思想：将每个任务拆分成多个子任务，确保所有Worker都被使用
        """
        num_tasks = len(task_items)
        num_workers = len(self.workers)

        # 计算需要将每个任务拆分成多少份
        splits_per_task = max(1, (num_workers + num_tasks - 1) // num_tasks)  # 向上取整
        total_subtasks = num_tasks * splits_per_task

        print(f"[ParallelBatchProcessor] 将每个任务拆分成 {splits_per_task} 份，总计 {total_subtasks} 个子任务")

        # 创建子任务 - 直接传递原始任务数据，不包装
        # 因为Worker函数期望直接访问task_data['segment']等字段
        subtasks = []
        for task_idx, task_item in enumerate(task_items):
            for split_idx in range(splits_per_task):
                # 直接添加原始任务数据，不包装
                # 但添加split_info元数据供后续合并使用
                task_with_meta = dict(task_item)  # 复制原始数据
                task_with_meta['_split_index'] = split_idx
                task_with_meta['_original_task_index'] = task_idx
                subtasks.append(task_with_meta)

        # 使用轮询方式分配子任务给Worker
        results = [None] * num_tasks
        subtask_results = [None] * total_subtasks
        key_index = 0

        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            future_to_index = {}

            for subtask_idx, subtask in enumerate(subtasks):
                # 轮询选择Worker
                worker = self.workers[key_index]
                key_index = (key_index + 1) % len(self.workers)

                # 提交子任务
                future = executor.submit(
                    worker.process_task,
                    task_func,
                    subtask,
                    subtask_idx,
                    timeout,
                    **kwargs
                )
                future_to_index[future] = subtask_idx

            # 收集子任务结果
            completed_count = 0
            for future in as_completed(future_to_index):
                subtask_index = future_to_index[future]
                try:
                    result = future.result(timeout=timeout + 5)
                    subtask_results[subtask_index] = result
                    completed_count += 1

                    if completed_count % 10 == 0:
                        print(f"[ParallelBatchProcessor] 已完成 {completed_count}/{total_subtasks} 个子任务")

                except Exception as e:
                    print(f"[ParallelBatchProcessor] 子任务 {subtask_index} 失败: {e}")
                    traceback.print_exc()
                    subtask_results[subtask_index] = None

        # 合并子任务结果
        for task_idx in range(num_tasks):
            # 找到这个任务的所有子任务结果
            # 子任务索引：task_idx*3, task_idx*3+1, task_idx*3+2 (假设splits_per_task=3)
            start_idx = task_idx * splits_per_task
            end_idx = start_idx + splits_per_task
            task_subresults = subtask_results[start_idx:end_idx]

            # 合并结果（这里简单处理：取第一个非None结果，或者合并所有结果）
            # 实际的合并逻辑取决于具体的应用场景
            results[task_idx] = self._merge_subtask_results(task_subresults, task_idx)

        print(f"[ParallelBatchProcessor] 任务拆分策略完成: {num_tasks} 个任务处理完毕")
        return results

    def _merge_subtask_results(self, subresults: List[Any], task_index: int) -> Any:
        """
        合并子任务结果

        默认实现：取第一个非None结果
        子类可以重写此方法实现自定义的合并逻辑
        """
        # 过滤掉None结果
        valid_results = [r for r in subresults if r is not None]

        if not valid_results:
            return None

        # 如果只有一个有效结果，直接返回
        if len(valid_results) == 1:
            return valid_results[0]

        # 如果有多个有效结果，尝试合并
        # 这里需要根据实际的数据结构来实现
        # 默认返回第一个结果
        return valid_results[0]

    def get_worker_status(self) -> List[Dict[str, Any]]:
        """获取所有Worker的状态"""
        return [worker.get_status() for worker in self.workers]

    def get_statistics(self) -> Dict[str, Any]:
        """获取处理统计"""
        total_completed = sum(w.tasks_completed for w in self.workers)
        total_failed = sum(w.tasks_failed for w in self.workers)
        active_workers = sum(1 for w in self.workers if w.is_active)

        return {
            'total_workers': len(self.workers),
            'active_workers': active_workers,
            'total_tasks_completed': total_completed,
            'total_tasks_failed': total_failed,
            'worker_status': self.get_worker_status()
        }
