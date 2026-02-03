# -*- coding: utf-8 -*-
"""
API调用管理器 - 统一管理并行处理、KEY分配和状态追踪
"""

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Callable, Any, Dict, Tuple
import traceback


class APIKeyAllocator:
    """线程安全的API KEY轮询分配器"""

    def __init__(self, api_keys_file: str):
        self.api_keys_file = api_keys_file
        self.api_keys = []
        self.current_index = 0
        self.lock = threading.Lock()
        self._load_keys()

    def _load_keys(self) -> int:
        """加载API KEY，返回KEY数量"""
        old_count = len(self.api_keys) if self.api_keys else 0
        self.api_keys = []

        try:
            with open(self.api_keys_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    # 跳过注释和空行
                    if line and not line.startswith('#'):
                        # 提取API KEY（格式：API_KEY_X=yyyyyyyy）
                        if '=' in line:
                            api_key = line.split('=', 1)[1].strip()
                            self.api_keys.append(api_key)
                        else:
                            self.api_keys.append(line)

            new_count = len(self.api_keys)
            print(f"[APIKeyAllocator] 已加载 {new_count} 个API KEY (从 {old_count} 个更新)")

            # 如果KEY数量变化，重置索引
            if old_count != new_count and old_count > 0:
                self.current_index = 0
                print(f"[APIKeyAllocator] KEY数量已变化，重置索引为0")

            return new_count

        except Exception as e:
            print(f"[APIKeyAllocator] 加载失败: {e}")
            self.api_keys = []
            return 0

    def get_next_key(self) -> Tuple[str, int]:
        """获取下一个API KEY（轮询，线程安全）
        返回: (api_key, key_index)
        """
        with self.lock:
            if not self.api_keys:
                return None, -1

            index = self.current_index
            key = self.api_keys[index]
            self.current_index = (self.current_index + 1) % len(self.api_keys)

            return key, index

    def reset_index(self):
        """重置索引为0（用于批处理开始时）"""
        with self.lock:
            old_index = self.current_index
            self.current_index = 0
            print(f"[APIKeyAllocator] 索引已重置: {old_index} -> 0")

    def get_key_count(self) -> int:
        """获取API KEY总数"""
        return len(self.api_keys)

    def reload_keys(self) -> int:
        """重新加载API KEY，返回新的KEY数量"""
        return self._load_keys()


class APIUsageTracker:
    """API KEY使用情况追踪器（线程安全）"""

    def __init__(self):
        self.num_keys = 0
        self.lock = threading.Lock()

        # 统计数据
        self.call_count = []
        self.success_count = []
        self.fail_count = []
        self.last_used = []
        self.is_using = []

        # 全局统计
        self.total_calls = 0
        self.total_success = 0
        self.total_fails = 0
        self.start_time = None

    def initialize(self, num_keys: int):
        """初始化追踪器"""
        with self.lock:
            self.num_keys = num_keys
            self.call_count = [0] * num_keys
            self.success_count = [0] * num_keys
            self.fail_count = [0] * num_keys
            self.last_used = [None] * num_keys
            self.is_using = [False] * num_keys

            self.total_calls = 0
            self.total_success = 0
            self.total_fails = 0

            from datetime import datetime
            self.start_time = datetime.now()

    def update_key_count(self, new_num_keys: int):
        """更新API KEY数量"""
        with self.lock:
            if new_num_keys == self.num_keys:
                return  # 数量未变化，无需更新

            old_num_keys = self.num_keys

            # 扩展数组
            if new_num_keys > old_num_keys:
                # 新增的KEY初始化为0
                self.call_count.extend([0] * (new_num_keys - old_num_keys))
                self.success_count.extend([0] * (new_num_keys - old_num_keys))
                self.fail_count.extend([0] * (new_num_keys - old_num_keys))
                self.last_used.extend([None] * (new_num_keys - old_num_keys))
                self.is_using.extend([False] * (new_num_keys - old_num_keys))

            # 缩减数组（保留前N个）
            elif new_num_keys < old_num_keys:
                self.call_count = self.call_count[:new_num_keys]
                self.success_count = self.success_count[:new_num_keys]
                self.fail_count = self.fail_count[:new_num_keys]
                self.last_used = self.last_used[:new_num_keys]
                self.is_using = self.is_using[:new_num_keys]

            self.num_keys = new_num_keys
            print(f"[APIUsageTracker] KEY数量已更新: {old_num_keys} -> {new_num_keys}")

    def record_call_start(self, key_index: int):
        """记录API调用开始"""
        with self.lock:
            if 0 <= key_index < self.num_keys:
                self.call_count[key_index] += 1
                self.total_calls += 1
                self.is_using[key_index] = True

                from datetime import datetime
                self.last_used[key_index] = datetime.now().isoformat()

    def record_call_success(self, key_index: int):
        """记录API调用成功"""
        with self.lock:
            if 0 <= key_index < self.num_keys:
                self.success_count[key_index] += 1
                self.total_success += 1
                self.is_using[key_index] = False

    def record_call_fail(self, key_index: int):
        """记录API调用失败"""
        with self.lock:
            if 0 <= key_index < self.num_keys:
                self.fail_count[key_index] += 1
                self.total_fails += 1
                self.is_using[key_index] = False

    def get_statistics(self) -> Dict[str, Any]:
        """获取统计数据"""
        with self.lock:
            from datetime import datetime

            # 计算平均调用速度（次/秒）
            elapsed = (datetime.now() - self.start_time).total_seconds() if self.start_time else 0
            speed = self.total_calls / elapsed if elapsed > 0 else 0

            # 计算活跃KEY数量
            active_count = sum(1 for i in range(self.num_keys) if self.is_using[i])

            return {
                'num_keys': self.num_keys,
                'total_calls': self.total_calls,
                'total_success': self.total_success,
                'total_fails': self.total_fails,
                'success_rate': (self.total_success / self.total_calls * 100)
                               if self.total_calls > 0 else 0,
                'speed': round(speed, 2),  # 调用/秒
                'elapsed_seconds': int(elapsed),
                'active_keys': active_count,
                'key_stats': [
                    {
                        'index': i,
                        'calls': self.call_count[i],
                        'status': 'active' if self.is_using[i] else 'idle',
                        'success_count': self.success_count[i],
                        'fail_count': self.fail_count[i],
                        'success_rate': (self.success_count[i] / self.call_count[i] * 100)
                                      if self.call_count[i] > 0 else 0
                    }
                    for i in range(self.num_keys)
                ]
            }

    def reset(self):
        """重置统计数据"""
        with self.lock:
            self.call_count = [0] * self.num_keys
            self.success_count = [0] * self.num_keys
            self.fail_count = [0] * self.num_keys
            self.last_used = [None] * self.num_keys
            self.is_using = [False] * self.num_keys

            self.total_calls = 0
            self.total_success = 0
            self.total_fails = 0

            from datetime import datetime
            self.start_time = datetime.now()


class APICallManager:
    """API调用管理器 - 统一管理并行处理、KEY分配和状态追踪"""

    def __init__(self, api_keys_file: str, tracker=None):
        self.allocator = APIKeyAllocator(api_keys_file)
        self.tracker = tracker

        # 初始化追踪器（兼容旧版APIUsageTracker）
        if self.tracker:
            key_count = self.allocator.get_key_count()
            # 检查是否有initialize方法
            if hasattr(self.tracker, 'initialize'):
                self.tracker.initialize(key_count)
            else:
                # 旧版tracker，使用update_key_count方法
                self.tracker.update_key_count(key_count)

    def prepare_for_batch(self):
        """批处理开始前的准备工作"""
        # 重新加载API KEY
        key_count = self.allocator.reload_keys()
        print(f"[APICallManager] 已加载 {key_count} 个API KEY")

        # 重置索引为0
        self.allocator.reset_index()

        # 更新追踪器的KEY数量
        if self.tracker:
            self.tracker.update_key_count(key_count)
            print(f"[APICallManager] 追踪器KEY数量已更新为 {key_count}")

    def execute_parallel(
        self,
        func: Callable,
        items: List[Any],
        max_workers: int = 25,
        timeout: int = 30,
        **kwargs
    ) -> List[Any]:
        """
        并行执行函数

        Args:
            func: 要执行的函数（函数签名应该接受 (item, api_key, key_index, **kwargs)）
            items: 要处理的项目列表
            max_workers: 最大并发数
            timeout: 单个任务超时时间（秒）
            **kwargs: 传递给func的额外参数

        Returns:
            处理结果列表（与items顺序一致）
        """
        results = [None] * len(items)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 为每个item分配API KEY并提交任务
            future_to_index = {}

            for idx, item in enumerate(items):
                api_key, key_index = self.allocator.get_next_key()

                # 记录调用开始
                if self.tracker:
                    self.tracker.record_call_start(key_index)

                # 提交任务
                future = executor.submit(
                    self._execute_with_tracking,
                    func,
                    item,
                    api_key,
                    key_index,
                    timeout,
                    **kwargs
                )
                future_to_index[future] = idx

            # 收集结果
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    result = future.result()
                    results[index] = result
                except Exception as e:
                    print(f"[APICallManager] 任务 {index} 执行失败: {e}")
                    traceback.print_exc()
                    results[index] = None

        return results

    def _execute_with_tracking(
        self,
        func: Callable,
        item: Any,
        api_key: str,
        key_index: int,
        timeout: int = None,
        **kwargs
    ) -> Any:
        """
        执行函数并追踪API调用状态

        Args:
            func: 要执行的函数
            item: 要处理的项目
            api_key: API KEY
            key_index: KEY索引
            timeout: 超时时间
            **kwargs: 额外参数

        Returns:
            函数执行结果
        """
        import signal

        # 定义超时处理
        def timeout_handler(signum, frame):
            raise TimeoutError(f"函数执行超时 ({timeout}秒)")

        # 设置超时（仅在timeout不为None时）
        old_handler = None
        if timeout:
            try:
                old_handler = signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(timeout)
            except (AttributeError, ValueError):
                # Windows不支持SIGALRM，忽略
                timeout = None

        try:
            # 执行函数
            result = func(item, api_key, key_index, **kwargs)

            # 记录成功
            if self.tracker:
                self.tracker.record_call_success(key_index)

            return result

        except Exception as e:
            # 记录失败
            if self.tracker:
                self.tracker.record_call_fail(key_index)

            print(f"[APICallManager] 函数执行失败 (KEY索引={key_index}): {e}")
            raise

        finally:
            # 取消超时
            if timeout and old_handler:
                try:
                    signal.alarm(0)
                    signal.signal(signal.SIGALRM, old_handler)
                except:
                    pass

    def get_key_count(self) -> int:
        """获取API KEY总数"""
        return self.allocator.get_key_count()

    def get_statistics(self) -> Dict[str, Any]:
        """获取API使用统计"""
        if self.tracker:
            return self.tracker.get_statistics()
        return {}

    def reset_tracker(self):
        """重置追踪器"""
        if self.tracker:
            self.tracker.reset()
