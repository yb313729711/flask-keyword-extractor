# -*- coding: utf-8 -*-
"""
段落拆分规则
负责将长段落按语义单元拆分为多个子段落
"""

import re
from typing import List, Dict, Any
from .rule_config import RuleConfig


class SegmentSplitRules:
    """段落拆分规则类"""

    def __init__(self, threshold: int = None):
        """
        初始化拆分规则

        Args:
            threshold: 拆分阈值，默认使用配置文件中的值
        """
        self.threshold = threshold or RuleConfig.SEGMENT_SPLIT_THRESHOLD

    def should_split(self, content: str) -> bool:
        """
        判断是否需要拆分

        Args:
            content: 段落内容

        Returns:
            True if 需要拆分
        """
        return len(content) > self.threshold

    def split_by_newlines(self, content: str) -> List[str]:
        """
        按换行符拆分

        Args:
            content: 段落内容

        Returns:
            拆分后的句子列表
        """
        lines = [line.strip() for line in content.split('\n') if line.strip()]

        # 如果所有行都很短，可能不应该按行拆分
        if lines and all(len(line) < RuleConfig.MIN_SENTENCE_LENGTH for line in lines):
            return []

        return lines

    def split_by_sentences(self, content: str) -> List[str]:
        """
        按句子拆分（句号、问号、感叹号）

        Args:
            content: 段落内容

        Returns:
            拆分后的句子列表
        """
        # 按句子结束符拆分
        sentence_endings = r'(?<=[。！？\n])\s*'
        sentences = re.split(sentence_endings, content)

        # 过滤空句子
        sentences = [s.strip() for s in sentences if s.strip()]

        # 如果拆分后句子太少或太短，尝试按分号拆分
        if len(sentences) <= 2 or all(len(s) < 30 for s in sentences):
            if '；' in content:
                sentences = re.split(r'；', content)
            elif '，' in content and len(content) > RuleConfig.MAX_SENTENCE_LENGTH:
                # 只对很长的内容按逗号拆分
                sentences = re.split(r'，', content)

        sentences = [s.strip() for s in sentences if s.strip()]

        return self._merge_short_sentences(sentences)

    def _merge_short_sentences(self, sentences: List[str]) -> List[str]:
        """
        合并过短的句子

        Args:
            sentences: 句子列表

        Returns:
            合并后的句子列表
        """
        merged_sentences = []
        current_buffer = ""

        for sentence in sentences:
            # 如果累积缓冲区加上当前句子仍然较短，则继续累积
            if len(current_buffer) + len(sentence) < RuleConfig.SENTENCE_MERGE_THRESHOLD:
                if current_buffer:
                    current_buffer += "，" + sentence
                else:
                    current_buffer = sentence
            else:
                # 保存当前缓冲区，开始新的句子
                if current_buffer:
                    merged_sentences.append(current_buffer.strip())
                current_buffer = sentence

        if current_buffer:
            merged_sentences.append(current_buffer.strip())

        return merged_sentences if merged_sentences else sentences

    def split_content(self, content: str) -> List[str]:
        """
        综合拆分策略

        优先级：
        1. 按换行符拆分（如果内容有多段且每段足够长）
        2. 按句子拆分

        Args:
            content: 段落内容

        Returns:
            拆分后的子内容列表
        """
        # 策略1：按换行符拆分
        lines = self.split_by_newlines(content)

        if lines:
            return lines

        # 策略2：按句子拆分
        sentences = self.split_by_sentences(content)

        return sentences if sentences else [content]

    def create_sub_segments(self, content: str, segment_type: str, score: int,
                          base_order_index: int, koubei_id: str) -> List[Dict[str, Any]]:
        """
        创建子段落

        Args:
            content: 段落内容
            segment_type: 段落类型
            score: 评分
            base_order_index: 基础顺序号
            koubei_id: 口碑ID

        Returns:
            子段落列表
        """
        from datetime import datetime

        sub_contents = self.split_content(content)
        sub_segments = []

        for i, sub_content in enumerate(sub_contents):
            sub_segment = {
                "segment_type": segment_type,
                "content": sub_content,
                "score": score,
                "order_index": base_order_index + (i + 1) * 0.1,  # 2.1, 2.2, 2.3...
                "koubei_id": koubei_id,
                "created_at": datetime.now().isoformat(),
                "is_sub_segment": True
            }
            sub_segments.append(sub_segment)

        return sub_segments
