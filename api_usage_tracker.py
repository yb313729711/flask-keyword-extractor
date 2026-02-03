# -*- coding: utf-8 -*-
"""
API调用统计追踪器
实时跟踪30个API KEY的调用状态
"""

import threading
import time
from collections import defaultdict
from datetime import datetime


class APIUsageTracker:
    """API KEY使用情况追踪器（线程安全）"""

    def __init__(self, num_keys=32):
        """
        初始化追踪器

        Args:
            num_keys: API KEY总数
        """
        self.num_keys = num_keys
        self.lock = threading.Lock()

        # 统计数据
        self.call_count = [0] * num_keys        # 每个KEY的调用次数
        self.success_count = [0] * num_keys     # 每个KEY的成功次数
        self.fail_count = [0] * num_keys        # 每个KEY的失败次数
        self.last_used = [None] * num_keys      # 每个KEY的最后使用时间
        self.is_using = [False] * num_keys      # 每个KEY是否正在使用

        # 全局统计
        self.total_calls = 0
        self.total_success = 0
        self.total_fails = 0
        self.start_time = datetime.now()

    def record_call_start(self, key_index):
        """记录API调用开始"""
        with self.lock:
            self.call_count[key_index] += 1
            self.total_calls += 1
            self.is_using[key_index] = True
            self.last_used[key_index] = datetime.now().isoformat()

    def record_call_success(self, key_index):
        """记录API调用成功"""
        with self.lock:
            self.success_count[key_index] += 1
            self.total_success += 1
            self.is_using[key_index] = False

    def record_call_fail(self, key_index):
        """记录API调用失败"""
        with self.lock:
            self.fail_count[key_index] += 1
            self.total_fails += 1
            self.is_using[key_index] = False

    def get_statistics(self):
        """获取统计数据"""
        with self.lock:
            # 计算平均调用速度（次/秒）
            elapsed = (datetime.now() - self.start_time).total_seconds()
            speed = self.total_calls / elapsed if elapsed > 0 else 0

            return {
                'num_keys': self.num_keys,
                'total_calls': self.total_calls,
                'total_success': self.total_success,
                'total_fails': self.total_fails,
                'success_rate': (self.total_success / self.total_calls * 100)
                               if self.total_calls > 0 else 0,
                'speed': round(speed, 2),  # 调用/秒
                'elapsed_seconds': int(elapsed),
                'keys_status': [
                    {
                        'index': i,
                        'call_count': self.call_count[i],
                        'success_count': self.success_count[i],
                        'fail_count': self.fail_count[i],
                        'is_using': self.is_using[i],
                        'last_used': self.last_used[i],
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
            self.start_time = datetime.now()

    def update_key_count(self, new_num_keys):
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


# 全局单例
api_tracker = None


def get_api_tracker(num_keys=32):
    """获取全局API追踪器单例"""
    global api_tracker
    if api_tracker is None:
        api_tracker = APIUsageTracker(num_keys)
    return api_tracker
