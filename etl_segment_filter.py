# -*- coding: utf-8 -*-
"""
段落内容快速筛查器
在关键词提取前，快速过滤无关内容，减少AI工作量
"""

import re
from typing import Dict, List, Tuple


class SegmentFilter:
    """段落内容筛查器"""

    def __init__(self):
        """初始化筛查器"""
        # 汽车相关关键词库
        self.car_keywords = self._build_keyword_library()

    def _build_keyword_library(self) -> Dict[str, List[str]]:
        """
        构建汽车关键词库
        按类别组织，方便扩展和维护
        """
        return {
            "品牌": [
                # 热门品牌
                "比亚迪", "特斯拉", "奔驰", "宝马", "奥迪", "大众", "丰田", "本田",
                "日产", "福特", "雪佛兰", "别克", "现代", "起亚", "吉利", "长城",
                "长安", "奇瑞", "江淮", "蔚来", "小鹏", "理想", "问界", "极氪",
                # 常见车型系列
                "卡罗拉", "凯美瑞", "雅阁", "思域", "天籁", "轩逸", "朗逸", "帕萨特",
                "迈腾", "宝来", "速腾", "捷达", "桑塔纳", "POLO", "高尔夫",
                "Model 3", "Model Y", "汉", "唐", "宋", "元", "海豹",
                "ES6", "ET7", "理想ONE", "理想L7", "理想L8", "理想L9", "M7", "M5",
                # 经典车型
                "捷达", "桑塔纳", "富康", "红旗"
            ],

            "配件": [
                # 核心配件
                "发动机", "电机", "变速箱", "变速箱", "变速器", "离合器", "刹车", "制动",
                "方向盘", "油门", "刹车片", "刹车盘", "离合器片", "机油", "机滤", "空滤",
                # 车身部件
                "车门", "车窗", "天窗", "后备箱", "后备箱", "引擎盖", "后备箱盖", "车灯",
                "大灯", "雾灯", "转向灯", "刹车灯", "尾灯", "氛围灯", "日行灯",
                "轮毂", "轮胎", "备胎", "雨刮器", "后视镜", "倒车镜",
                # 内饰配件
                "座椅", "座椅", "座椅加热", "座椅通风", "座椅按摩", "方向盘加热",
                "仪表盘", "中控台", "中控屏", "大屏", "导航", "音响", "喇叭", "空调",
                "出风口", "扶手", "把手", "安全带", "安全气囊", "头枕", "遮阳帘"
            ],

            "性能": [
                # 动力性能
                "马力", "马力", "扭矩", "功率", "加速", "百公里加速", "0-100",
                # 经济性能
                "油耗", "油耗", "百公里油耗", "工信部油耗", "实测油耗", "油耗",
                "续航", "续航里程", "纯电续航", "综合续航", "亏电油耗",
                "充电", "充电桩", "快充", "慢充", "充电时间",
                # 舒适性能
                "噪音", "异响", "顿挫", "抖动", "共振", "风噪", "胎噪", "发动机噪音",
                "静音", "隔音", "NVH", "滤震", "悬挂", "悬架", "底盘",
                # 操控性能
                "转向", "转弯", "掉头", "操控", "方向盘", "刹车距离", "制动"
            ],

            "空间": [
                "空间", "空间", "乘坐空间", "储物空间", "后备箱容积", "车内空间",
                "腿部空间", "头部空间", "横向空间", "纵向空间",
                "乘坐", "座椅", "后排", "前排", "副驾", "第二排", "第三排"
            ],

            "外观": [
                "外观", "外观", "造型", "颜值", "设计", "前脸", "尾部", "侧面",
                "颜色", "车漆", "钣金", "接缝", "车灯", "轮毂", "轮胎"
            ],

            "内饰": [
                "内饰", "内饰", "用料", "做工", "质感", "设计", "配色",
                "中控台", "仪表盘", "方向盘", "座椅", "氛围灯", "屏幕"
            ],

            "配置": [
                "配置", "配置", "功能", "智能", "辅助驾驶", "自动驾驶", "定速巡航",
                "ACC", "L2", "L3", "激光雷达", "摄像头", "雷达", "探头",
                "车机", "系统", "导航", "语音", "互联", "OTA", "升级"
            ],

            "体验": [
                # 正面体验
                "舒适", "舒服", "好用", "顺手", "流畅", "安静", "稳当", "扎实",
                "高级", "豪华", "精致", "细腻", "科技感", "运动感", "商务感",
                "宽敞", "明亮", "通透", "视野好", "盲区小",
                # 负面体验
                "不舒适", "难受", "难用", "卡顿", "迟滞", "慢", "吵", "吵闹",
                "顿挫", "抖动", "异响", "共振", "漏风", "漏水", "异味", "异响",
                "小", "挤", "窄", "矮", "压抑", "暗", "视野差", "盲区大"
            ],

            "用车场景": [
                # 日常通勤
                "通勤", "上下班", "代步", "日常使用", "市区",
                # 家庭使用
                "接送孩子", "送孩子上学", "家庭用车", "家用", "买菜",
                "全家出行", "带娃", "婴儿车", "儿童座椅",
                # 长途出行
                "自驾游", "长途", "高速", "跑高速", "高速行驶",
                "出游", "旅行", "自驾", "跨城", "往返",
                # 特殊场景
                "越野", "山路", "爬坡", "涉水", "非铺装路面",
                "停车", "倒车", "侧方停车", "车库", "车位狭窄",
                # 商务场景
                "商务", "接待", "商务接待", "公务", "出差"
            ],

            "汽车服务": [
                # 购买相关
                "购买", "购车", "买车", "提车", "订车",
                "价格", "优惠", "降价", "性价比", "保值率",
                "贷款", "按揭", "金融", "置换", "置换补贴",
                # 保养维修
                "保养", "维修", "修理", "检修", "大保养", "小保养",
                "4S店", "服务站", "维修点", "售后", "售后服务",
                # 质保相关
                "质保", "保修", "三包", "终身质保", "整车质保",
                "电池质保", "电机质保", "免费保养",
                # 保险年检
                "保险", "车险", "交强险", "商业险", "保费",
                "年检", "年审", "上牌", "落户", "车牌",
                # 配件相关
                "配件", "零配件", "原厂件", "副厂件", "改装",
                "轮胎更换", "换轮胎", "刹车片", "雨刮", "机油更换"
            ]
        }

    def filter_segment(self, content: str) -> Dict[str, any]:
        """
        对段落内容进行筛查

        Args:
            content: 段落内容

        Returns:
            {
                "is_relevant": True/False,  # 是否相关
                "relevance_level": "高/中/低",  # 相关性等级
                "matched_keywords": ["空间", "舒适"],  # 匹配到的关键词
                "match_count": 2,  # 匹配数量
                "reason": "包含2个汽车相关关键词"  # 原因
            }
        """
        result = {
            "is_relevant": True,
            "relevance_level": "中",
            "matched_keywords": [],
            "match_count": 0,
            "reason": ""
        }

        # 第一层：规则过滤
        rule_result = self._rule_filter(content)
        if not rule_result["pass"]:
            result["is_relevant"] = False
            result["relevance_level"] = "低"
            result["reason"] = rule_result["reason"]
            return result

        # 第二层：关键词匹配
        keyword_result = self._keyword_match(content)

        result["matched_keywords"] = keyword_result["matched_keywords"]
        result["match_count"] = keyword_result["match_count"]

        # 第三层：相关性评级
        if keyword_result["match_count"] >= 2:
            result["relevance_level"] = "高"
            result["reason"] = f"包含{keyword_result['match_count']}个汽车相关关键词"
        elif keyword_result["match_count"] == 1:
            result["relevance_level"] = "中"
            result["reason"] = f"包含1个汽车相关关键词"
        else:
            result["relevance_level"] = "低"
            result["is_relevant"] = False
            result["reason"] = "未包含明显的汽车相关关键词"

        return result

    def _rule_filter(self, content: str) -> Dict[str, any]:
        """
        第一层：规则过滤
        过滤明显无关的内容
        """
        result = {
            "pass": True,
            "reason": ""
        }

        # 规则1：内容长度
        if len(content.strip()) < 10:
            result["pass"] = False
            result["reason"] = "内容过短"
            return result

        # 规则2：纯数字/符号
        if re.match(r'^[\d\s\.\,\，\。\!\！\?\？]+$', content):
            result["pass"] = False
            result["reason"] = "仅包含数字或符号"
            return result

        # 规则3：无意义短语（这些可能需要用户根据实际情况调整）
        meaningless_phrases = [
            "好的", "可以", "还行", "一般", "不错", "可以", "嗯",
            "哈哈哈哈", "哈哈", "呵呵", "嗯嗯", "哦哦",
            "点赞", "支持", "顶", "赞", "👍", "👎"
        ]

        content_lower = content.strip().lower()
        for phrase in meaningless_phrases:
            if content_lower == phrase.lower():
                result["pass"] = False
                result["reason"] = f"无意义短语: {phrase}"
                return result

        # 规则4：前言式/非评价内容（开场白、计划、期待等）
        intro_patterns = [
            # 意向/计划类
            r'打算.*车', r'准备.*车', r'计划.*车', r'考虑.*车',
            r'想买.*车', r'想换.*车', r'准备换', r'打算换',
            # 听说/了解类
            r'听说.*车', r'听.*说', r'朋友说', r'听说.*推出',
            r'据了解', r'据说', r'看到.*车',
            # 好奇/期待类（无实际评价）
            r'充满.*好奇', r'很期待', r'期待', r'期待.*上市',
            r'关注.*车型', r'关注.*车',
            # 纯介绍类
            r'被称作', r'被誉为', r'被称为', r'是.*代表作',
            r'是.*首款', r'是.*最新'
        ]

        content_stripped = content.strip()
        for pattern in intro_patterns:
            if re.search(pattern, content_stripped):
                # 额外检查：如果只是这些模式，没有实际评价内容，则过滤
                # 检查是否包含明确的评价词（使用完整的词组，避免部分匹配）
                # 例如：避免"代表作"中的"一般"、"好奇"中的"好"被误判
                evaluation_patterns = [
                    # 完整的评价词组
                    r'很好[呀啊！。.]?', r'挺好[呀啊！。.]?', r'还好[呀啊！。.]?',
                    r'不错[呀啊！。.]?', r'非常好', r'特别好',
                    r'很舒服', r'挺舒服', r'不舒服',
                    r'满意[呀啊！。.]?', r'不满意[呀啊！。.]?', r'非常满意',
                    r'喜欢[呀啊！。.]?', r'不喜欢[呀啊！。.]?',
                    r'优秀', r'很棒', r'挺棒', r'出色',
                    r'失望[呀啊！。.]?', r'很失望',
                    # 明确的正面评价
                    r'值得[呀啊！。.]?', r'推荐[呀啊！。.]?', r'很值得',
                    # 明确的负面评价
                    r'后悔[呀啊！。.]?', r'不推荐[呀啊！。.]?'
                ]

                has_evaluation = any(re.search(eval_pat, content_stripped) for eval_pat in evaluation_patterns)

                # 如果没有明确的评价词，且整段文字较短（<80字），认为是前言
                if not has_evaluation and len(content_stripped) < 80:
                    result["pass"] = False
                    result["reason"] = f"前言式内容（{pattern[:10]}...）"
                    return result

        # 规则5：检查是否包含任何汉字（纯英文/纯数字可能无关）
        if not re.search(r'[\u4e00-\u9fff]', content):
            # 如果没有汉字，检查是否有汽车相关的英文词
            car_english = ["car", "auto", "vehicle", "SUV", "MPV", "EV", "HEV", "PHEV"]
            has_car_english = any(keyword.lower() in content.lower() for keyword in car_english)
            if not has_car_english:
                result["pass"] = False
                result["reason"] = "无汽车相关内容"
                return result

        return result

    def _keyword_match(self, content: str) -> Dict[str, any]:
        """
        第二层：关键词匹配
        统计段落中汽车相关关键词的数量
        """
        matched_keywords = []
        content_lower = content.lower()

        # 遍历所有关键词类别
        for category, keywords in self.car_keywords.items():
            for keyword in keywords:
                if keyword.lower() in content_lower:
                    matched_keywords.append({
                        "keyword": keyword,
                        "category": category
                    })

        # 去重（只保留唯一关键词）
        unique_keywords = {}
        for kw in matched_keywords:
            key = (kw["keyword"], kw["category"])
            unique_keywords[key] = kw

        matched_keywords = list(unique_keywords.values())

        return {
            "matched_keywords": [kw["keyword"] for kw in matched_keywords],
            "match_count": len(matched_keywords)
        }

    def batch_filter_segments(self, segments: List[Dict]) -> List[Dict]:
        """
        批量筛查段落

        Args:
            segments: 段落列表

        Returns:
            添加了筛查结果的段落列表
        """
        filtered_segments = []

        for segment in segments:
            filter_result = self.filter_segment(segment["content"])

            # 将筛查结果添加到段落数据中
            segment_with_filter = {
                **segment,
                "relevance_level": filter_result["relevance_level"],
                "is_relevant": filter_result["is_relevant"],
                "matched_keywords": filter_result["matched_keywords"],
                "match_count": filter_result["match_count"],
                "filter_reason": filter_result["reason"]
            }

            filtered_segments.append(segment_with_filter)

        return filtered_segments

    def get_statistics(self, filtered_segments: List[Dict]) -> Dict[str, any]:
        """
        统计筛查结果

        Args:
            filtered_segments: 已筛查的段落列表

        Returns:
            统计信息
        """
        stats = {
            "total": len(filtered_segments),
            "high_relevance": 0,
            "medium_relevance": 0,
            "low_relevance": 0,
            "relevant_count": 0,
            "irrelevant_count": 0,
            "filter_rate": 0.0
        }

        for seg in filtered_segments:
            if seg["relevance_level"] == "高":
                stats["high_relevance"] += 1
            elif seg["relevance_level"] == "中":
                stats["medium_relevance"] += 1
            else:
                stats["low_relevance"] += 1

            if seg["is_relevant"]:
                stats["relevant_count"] += 1
            else:
                stats["irrelevant_count"] += 1

        if stats["total"] > 0:
            stats["filter_rate"] = round(stats["irrelevant_count"] / stats["total"] * 100, 2)

        return stats


# 使用示例和测试
if __name__ == "__main__":
    print("=" * 70)
    print("测试段落筛查器")
    print("=" * 70)

    filter = SegmentFilter()

    # 测试案例
    test_cases = [
        {
            "name": "高相关性段落（空间+舒适）",
            "content": "体验了一下前排空间，销售小哥身高180cm调整好坐姿，头部约一拳、腿部也能自然伸展。座椅包裹性很好，坐起来很舒服。"
        },
        {
            "name": "中相关性段落（只有1个关键词）",
            "content": "这款车的颜值很出众，朋友看到了都说好看。"
        },
        {
            "name": "低相关性段落（无关键词）",
            "content": "今天天气不错，心情很好。"
        },
        {
            "name": "过短内容",
            "content": "好的。"
        },
        {
            "name": "纯符号",
            "content": "。。。！！！"
        }
    ]

    for i, test in enumerate(test_cases, 1):
        print(f"\n测试案例{i}: {test['name']}")
        print(f"内容: {test['content'][:50]}...")
        print("-" * 70)

        result = filter.filter_segment(test['content'])
        print(f"是否相关: {result['is_relevant']}")
        print(f"相关性等级: {result['relevance_level']}")
        print(f"匹配关键词: {result['matched_keywords']}")
        print(f"匹配数量: {result['match_count']}")
        print(f"原因: {result['reason']}")
