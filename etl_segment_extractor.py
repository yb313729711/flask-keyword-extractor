# -*- coding: utf-8 -*-
"""
ETL段落提取器
负责将车主口碑的contents字段拆分为结构化段落

阶段二：段落提取
- 按【标签】拆分段落
- 识别段落类型
- 提取段落内容
- 处理评分信息
"""

import re
from typing import Dict, Any, List, Optional
from datetime import datetime


class SegmentExtractor:
    """段落提取器"""

    def __init__(self, split_threshold: int = 200):
        """
        初始化段落提取器

        Args:
            split_threshold: 长段落拆分阈值（字符数），超过此长度将进行二级拆分
        """
        self.split_threshold = split_threshold

    def extract_segments(self, contents: str, koubei_id: str, channel: str = None, raw_content: str = None) -> List[Dict[str, Any]]:
        """
        从contents字段提取段落列表

        Args:
            contents: 口碑内容字符串（格式：【标签】内容）
            koubei_id: 口碑ID
            channel: 渠道（autohome/dongchedi/douyin）
            raw_content: 原始纯文本内容（懂车帝使用）

        Returns:
            段落列表，每个段落包含：
            - segment_type: 段落类型（如"新车好评"、"空间"等）
            - content: 段落内容
            - score: 评分（如果有的话）
            - order_index: 段落顺序（长段落拆分时使用小数，如 2.1, 2.2）
            - is_sub_segment: 是否为子段落（长段落拆分后的段落）
        """
        segments = []

        # 抖音：跳过段落提取（短视频+标题，无结构化内容）
        if channel == "douyin":
            return []

        # 懂车帝：处理纯文本内容
        if channel == "dongchedi" and raw_content:
            return self._extract_dongchedi_segments(raw_content, koubei_id)

        # 汽车之家：处理结构化内容
        if not contents or not isinstance(contents, str):
            return []

        # 使用正则表达式匹配所有段落
        # 格式：【标签】内容
        pattern = r'【(.+?)】(.+?)(?=【|$)'
        matches = re.findall(pattern, contents, re.DOTALL)

        for idx, (label_with_score, content) in enumerate(matches):
            # 解析标签和可能的评分
            segment_type, score = self._parse_label(label_with_score.strip())

            # 清理内容（去除首尾空白）
            content_clean = content.strip()

            if not content_clean:
                continue

            # 检查是否需要拆分长段落
            if len(content_clean) > self.split_threshold:
                # 二级拆分
                sub_segments = self._split_long_segment(
                    content_clean,
                    segment_type,
                    score,
                    idx + 1,
                    koubei_id
                )
                segments.extend(sub_segments)
            else:
                # 单个段落
                segment = {
                    "segment_type": segment_type,
                    "content": content_clean,
                    "score": score,
                    "order_index": idx + 1,
                    "koubei_id": koubei_id,
                    "created_at": datetime.now().isoformat(),
                    "is_sub_segment": False
                }

                segments.append(segment)

        return segments

    def _split_long_segment(self, content: str, segment_type: str, score: Optional[int],
                           base_order_index: int, koubei_id: str) -> List[Dict[str, Any]]:
        """
        将长段落拆分为多个子段落

        Args:
            content: 段落内容
            segment_type: 段落类型
            score: 评分
            base_order_index: 基础顺序号
            koubei_id: 口碑ID

        Returns:
            子段落列表
        """
        sub_segments = []

        # 策略1：按换行符拆分（如果内容有多段）
        lines = [line.strip() for line in content.split('\n') if line.strip()]

        # 如果按换行拆分后，每个部分都很短，则合并
        if len(lines) > 1:
            # 检查每个行的长度
            if all(len(line) < 50 for line in lines):
                # 如果都很短，按句子拆分
                sub_contents = self._split_by_sentences(content)
            else:
                # 按行拆分
                sub_contents = lines
        else:
            # 单行内容，按句子拆分
            sub_contents = self._split_by_sentences(content)

        # 创建子段落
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

    def _split_by_sentences(self, content: str) -> List[str]:
        """
        按句子拆分内容

        Args:
            content: 内容文本

        Returns:
            句子列表
        """
        # 按句号、问号、感叹号拆分
        # 但保留一些常见的缩写和特殊符号
        sentence_endings = r'(?<=[。！？\n])\s*'
        sentences = re.split(sentence_endings, content)

        # 过滤空句子
        sentences = [s.strip() for s in sentences if s.strip()]

        # 如果拆分后句子太少或太短，尝试按分号拆分
        if len(sentences) <= 2 or all(len(s) < 30 for s in sentences):
            # 尝试按分号或逗号（多个）拆分
            if '；' in content:
                sentences = re.split(r'；', content)
            elif '，' in content and len(content) > 150:
                # 只对很长的内容按逗号拆分
                sentences = re.split(r'，', content)

        sentences = [s.strip() for s in sentences if s.strip()]

        # 合并过短的句子（避免单个句子太短）
        merged_sentences = []
        current_buffer = ""

        for sentence in sentences:
            if len(current_buffer) + len(sentence) < 80:
                # 累积到缓冲区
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

        return merged_sentences if merged_sentences else [content]

    def _parse_label(self, label: str) -> tuple:
        """
        解析段落标签，分离类型和评分

        Args:
            label: 标签字符串（可能是"类型：X分"或"类型X"或"类型"）

        Returns:
            (段落类型, 评分) 的元组，评分可能为None

        示例：
        - "空间：4分" → ("空间", 4)
        - "空间4" → ("空间", 4)
        - "新车好评" → ("新车好评", None)
        """
        # 尝试匹配"类型：X分"格式
        match1 = re.match(r'^(.+)：(\d+)分$', label)
        if match1:
            segment_type = match1.group(1).strip()
            score = int(match1.group(2))
            return (segment_type, score)

        # 尝试匹配"类型X"格式（数字在末尾）
        match2 = re.match(r'^(.+?)(\d+)$', label)
        if match2:
            segment_type = match2.group(1).strip()
            score = int(match2.group(2))
            return (segment_type, score)

        # 没有评分，直接返回标签
        return (label, None)

    def classify_segment_type(self, segment_type: str) -> str:
        """
        对段落类型进行分类

        Args:
            segment_type: 原始段落类型

        Returns:
            标准化的分类标签

        分类：
        - 优点类：最满意、新车好评、满意之处等
        - 缺点类：不满意、新车槽点、槽点等
        - 维度类：空间、动力、操控、外观、内饰、舒适性、性价比等
        - 其他类：购车目的、保养等
        """
        # 优点类关键词
        positive_keywords = ["最满意", "新车好评", "满意", "优点", "推荐理由"]
        if any(keyword in segment_type for keyword in positive_keywords):
            return "优点"

        # 缺点类关键词
        negative_keywords = ["不满意", "新车槽点", "槽点", "缺点", "待改进"]
        if any(keyword in segment_type for keyword in negative_keywords):
            return "缺点"

        # 维度类（保持原样）
        dimension_types = ["空间", "动力", "操控", "外观", "内饰", "舒适性",
                          "性价比", "价格政策", "智能化", "续航", "油耗",
                          "驾驶感受", "配置"]
        if segment_type in dimension_types:
            return segment_type

        # 其他类
        return "其他"

    def _extract_dongchedi_segments(self, raw_content: str, koubei_id: str) -> List[Dict[str, Any]]:
        """
        提取懂车帝纯文本内容的段落

        懂车帝的内容是纯文本，没有【标签】格式。
        需要根据内容特征进行拆分和分类。

        Args:
            raw_content: 原始纯文本内容
            koubei_id: 口碑ID

        Returns:
            段落列表
        """
        if not raw_content or not isinstance(raw_content, str):
            return []

        segments = []

        # 拆分策略：按换行符、句号等拆分
        # 优先按换行符拆分（因为用户通常分段写）
        lines = raw_content.split('\n')
        paragraphs = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 如果一行太长（超过150字），按句号拆分
            if len(line) > 150:
                sentences = re.split(r'。|！|？', line)
                for sent in sentences:
                    sent = sent.strip()
                    if sent:
                        paragraphs.append(sent)
            else:
                paragraphs.append(line)

        # 如果拆分后段落太多，尝试合并短段落
        if len(paragraphs) > 8:
            merged = []
            buffer = ""

            for para in paragraphs:
                if buffer:
                    # 如果缓冲区+新段落不太长，就合并
                    if len(buffer) + len(para) < 150:
                        buffer += "。" + para
                    else:
                        merged.append(buffer)
                        buffer = para
                else:
                    buffer = para

            if buffer:
                merged.append(buffer)

            paragraphs = merged

        # 为每个段落分类
        for idx, para in enumerate(paragraphs):
            segment_type = self._classify_dongchedi_content(para)

            segment = {
                "segment_type": segment_type,
                "content": para,
                "score": None,
                "order_index": idx + 1,
                "koubei_id": koubei_id,
                "created_at": datetime.now().isoformat(),
                "is_sub_segment": False
            }

            segments.append(segment)

        return segments

    def _classify_dongchedi_content(self, content: str) -> str:
        """
        对懂车帝的纯文本内容进行分类

        Args:
            content: 段落内容

        Returns:
            段落类型
        """
        # 定义关键词映射
        type_keywords = {
            "空间": ["空间", "座椅", "前排", "后排", "腿部", "头部", "乘坐", "储物", "后备箱"],
            "动力": ["动力", "加速", "油门", "起步", "超车", "提速", "发动机"],
            "操控": ["操控", "方向盘", "转向", "底盘", "悬挂", "刹车", "制动"],
            "内饰": ["内饰", "材质", "做工", "屏幕", "仪表盘", "中控", "设计"],
            "配置": ["配置", "功能", "智能", "辅助", "系统", "座椅", "空调"],
            "舒适性": ["舒适", "噪音", "隔音", "避震", "滤震", "颠簸", "静音"],
            "外观": ["外观", "颜值", "造型", "颜色", "车身", "车灯", "大气"],
            "油耗": ["油耗", "耗油", "续航", "充电", "油耗", "耗电"],
            "性价比": ["价格", "性价比", "划算", "值得", "推荐", "建议"],
            "最满意": ["满意", "喜欢", "优点", "好", "棒", "赞"],
            "不满意": ["不满意", "缺点", "不足", "不好", "差", "槽点", "瑕疵", "建议"]
        }

        # 计算每个类型的匹配分数
        scores = {}
        content_lower = content.lower()

        for seg_type, keywords in type_keywords.items():
            score = sum(1 for kw in keywords if kw in content_lower)
            if score > 0:
                scores[seg_type] = score

        # 返回得分最高的类型
        if scores:
            return max(scores.items(), key=lambda x: x[1])[0]

        # 默认分类为"综合评价"
        return "综合评价"


# 使用示例和测试
if __name__ == "__main__":
    print("=" * 60)
    print("测试段落提取器")
    print("=" * 60)

    extractor = SegmentExtractor()

    # 测试案例1：带评分的段落
    test_content_1 = """【空间：4分】体验了一下前排空间，销售小哥身高180cm调整好坐姿。
【驾驶感受：5分】新车刚到店，还没有试驾车。
【新车好评】最近正打算换辆新能源车，听朋友说别克也推出了新能源车型。"""

    print("\n测试案例1：带评分的段落")
    print("-" * 60)
    segments_1 = extractor.extract_segments(test_content_1, "test_001")
    for seg in segments_1:
        score_str = f"（{seg['score']}分）" if seg['score'] else ""
        print(f"{seg['order_index']}. 【{seg['segment_type']}】{score_str}")
        print(f"   类型分类: {extractor.classify_segment_type(seg['segment_type'])}")
        print(f"   内容: {seg['content'][:50]}...")
        print()

    # 测试案例2：不带评分的段落
    test_content_2 = """【最满意】空间很大，坐着舒服。
【不满意】隔音效果一般。
【性价比】配置很丰富，价格合理。"""

    print("\n测试案例2：不带评分的段落")
    print("-" * 60)
    segments_2 = extractor.extract_segments(test_content_2, "test_002")
    for seg in segments_2:
        score_str = f"（{seg['score']}分）" if seg['score'] else ""
        print(f"{seg['order_index']}. 【{seg['segment_type']}】{score_str}")
        print(f"   类型分类: {extractor.classify_segment_type(seg['segment_type'])}")
        print(f"   内容: {seg['content'][:50]}...")
        print()

    # 测试案例3：混合格式
    test_content_3 = """【空间4】体验了一下前排空间，头部约一拳。
【内饰5】坐进车内，触手可及多为软质材料。
【新车槽点】后排空间不算宽敞。"""

    print("\n测试案例3：混合格式（数字在末尾）")
    print("-" * 60)
    segments_3 = extractor.extract_segments(test_content_3, "test_003")
    for seg in segments_3:
        score_str = f"（{seg['score']}分）" if seg['score'] else ""
        print(f"{seg['order_index']}. 【{seg['segment_type']}】{score_str}")
        print(f"   类型分类: {extractor.classify_segment_type(seg['segment_type'])}")
        print(f"   内容: {seg['content'][:50]}...")
        print()

    print("=" * 60)
    print("测试完成")
    print("=" * 60)
