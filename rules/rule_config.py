# -*- coding: utf-8 -*-
"""
规则配置
定义所有规则的阈值和参数
"""


class RuleConfig:
    """规则配置类"""

    # ==================== 段落拆分规则配置 ====================
    # 长段落拆分阈值（字符数）
    SEGMENT_SPLIT_THRESHOLD = 200

    # 拆分后最小句子长度（避免拆得过细）
    MIN_SENTENCE_LENGTH = 20

    # 拆分后最大句子长度（超过此长度会进一步拆分）
    MAX_SENTENCE_LENGTH = 150

    # 短句合并阈值（短于此长度的句子会合并）
    SENTENCE_MERGE_THRESHOLD = 80

    # ==================== 内容筛查规则配置 ====================
    # 最小内容长度
    MIN_CONTENT_LENGTH = 10

    # 最大内容长度（超过可能需要拆分）
    MAX_CONTENT_LENGTH = 500

    # 高相关性关键词匹配数阈值
    HIGH_RELEVANCE_MIN_MATCHES = 2

    # 中相关性关键词匹配数阈值
    MEDIUM_RELEVANCE_MIN_MATCHES = 1

    # 前言式内容长度阈值
    INTRO_CONTENT_MAX_LENGTH = 80

    # ==================== 关键词提取规则配置 ====================
    # 单次提取的最大段落数
    MAX_BATCH_SIZE = 10

    # API超时时间（秒）
    API_TIMEOUT = 30

    # 并发请求数
    MAX_CONCURRENT_REQUESTS = 5

    # ==================== 数据质量规则配置 ====================
    # 口碑ID的最小长度
    MIN_KOUBEI_ID_LENGTH = 5

    # 评分的有效范围
    VALID_SCORE_RANGE = (1, 5)

    @classmethod
    def get_segment_split_threshold(cls):
        """获取段落拆分阈值"""
        return cls.SEGMENT_SPLIT_THRESHOLD

    @classmethod
    def set_segment_split_threshold(cls, threshold: int):
        """
        设置段落拆分阈值

        Args:
            threshold: 新的阈值（字符数）
        """
        if threshold < 50:
            raise ValueError("拆分阈值不能小于50字符")
        cls.SEGMENT_SPLIT_THRESHOLD = threshold
