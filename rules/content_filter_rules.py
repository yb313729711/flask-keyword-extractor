# -*- coding: utf-8 -*-
"""
内容筛查规则
负责过滤和评分段落内容的相关性
"""

import re
from typing import Dict, List, Any
from .rule_config import RuleConfig


class ContentFilterRules:
    """内容筛查规则类"""

    def __init__(self):
        """初始化筛查规则"""
        self.car_keywords = self._build_keyword_library()
        self.rule_filters = self._build_rule_filters()

    def _build_keyword_library(self) -> Dict[str, List[str]]:
        """
        构建汽车关键词库

        Returns:
            按类别组织的关键词字典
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
                "发动机", "电机", "变速箱", "变速器", "离合器", "刹车", "制动",
                "方向盘", "油门", "刹车片", "刹车盘", "离合器片", "机油", "机滤", "空滤",
                # 车身部件
                "车门", "车窗", "天窗", "后备箱", "引擎盖", "车灯",
                "大灯", "雾灯", "转向灯", "刹车灯", "尾灯", "氛围灯", "日行灯",
                "轮毂", "轮胎", "备胎", "雨刮器", "后视镜", "倒车镜",
                # 内饰配件
                "座椅", "座椅加热", "座椅通风", "座椅按摩", "方向盘加热",
                "仪表盘", "中控台", "中控屏", "大屏", "导航", "音响", "喇叭", "空调",
                "出风口", "扶手", "把手", "安全带", "安全气囊", "头枕", "遮阳帘"
            ],

            "性能": [
                # 动力性能
                "马力", "扭矩", "功率", "加速", "百公里加速", "0-100",
                # 经济性能
                "油耗", "百公里油耗", "工信部油耗", "实测油耗",
                "续航", "续航里程", "纯电续航", "综合续航", "亏电油耗",
                "充电", "充电桩", "快充", "慢充", "充电时间",
                # 舒适性能
                "噪音", "异响", "顿挫", "抖动", "共振", "风噪", "胎噪", "发动机噪音",
                "静音", "隔音", "NVH", "滤震", "悬挂", "悬架", "底盘",
                # 操控性能
                "转向", "转弯", "掉头", "操控", "方向盘", "刹车距离", "制动"
            ],

            "空间": [
                "空间", "乘坐空间", "储物空间", "后备箱容积", "车内空间",
                "腿部空间", "头部空间", "横向空间", "纵向空间",
                "乘坐", "座椅", "后排", "前排", "副驾", "第二排", "第三排"
            ],

            "外观": [
                "外观", "造型", "颜值", "设计", "前脸", "尾部", "侧面",
                "颜色", "车漆", "钣金", "接缝", "车灯", "轮毂", "轮胎"
            ],

            "内饰": [
                "内饰", "用料", "做工", "质感", "设计", "配色",
                "中控台", "仪表盘", "方向盘", "座椅", "氛围灯", "屏幕"
            ],

            "配置": [
                "配置", "功能", "智能", "辅助驾驶", "自动驾驶", "定速巡航",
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
                "顿挫", "抖动", "异响", "共振", "漏风", "漏水", "异味",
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

    def _build_rule_filters(self) -> List[Dict[str, Any]]:
        """
        构建规则过滤器列表

        Returns:
            规则过滤器列表
        """
        return [
            {
                "name": "min_length",
                "check": self._check_min_length,
                "reject_reason": "内容过短"
            },
            {
                "name": "symbols_only",
                "check": self._check_symbols_only,
                "reject_reason": "仅包含数字或符号"
            },
            {
                "name": "meaningless_phrases",
                "check": self._check_meaningless_phrases,
                "reject_reason": "无意义短语"
            },
            {
                "name": "intro_content",
                "check": self._check_intro_content,
                "reject_reason": "前言式内容"
            },
            {
                "name": "has_chinese",
                "check": self._check_has_chinese,
                "reject_reason": "无汽车相关内容"
            }
        ]

    # ==================== 规则检查方法 ====================

    def _check_min_length(self, content: str) -> bool:
        """检查最小长度"""
        return len(content.strip()) >= RuleConfig.MIN_CONTENT_LENGTH

    def _check_symbols_only(self, content: str) -> bool:
        """检查是否为纯符号"""
        return not re.match(r'^[\d\s\.\,\，\。\!\！\?\？]+$', content)

    def _check_meaningless_phrases(self, content: str) -> bool:
        """检查无意义短语"""
        meaningless_phrases = [
            "好的", "可以", "还行", "一般", "不错", "嗯",
            "哈哈哈哈", "哈哈", "呵呵", "嗯嗯", "哦哦",
            "点赞", "支持", "顶", "赞"
        ]

        content_lower = content.strip().lower()
        for phrase in meaningless_phrases:
            if content_lower == phrase.lower():
                return False
        return True

    def _check_intro_content(self, content: str) -> bool:
        """检查前言式内容"""
        intro_patterns = [
            r'打算.*车', r'准备.*车', r'计划.*车', r'考虑.*车',
            r'想买.*车', r'想换.*车', r'准备换', r'打算换',
            r'听说.*车', r'听.*说', r'朋友说', r'听说.*推出',
            r'据了解', r'据说', r'看到.*车',
            r'充满.*好奇', r'很期待', r'期待', r'期待.*上市',
            r'关注.*车型', r'关注.*车',
            r'被称作', r'被誉为', r'被称为', r'是.*代表作',
            r'是.*首款', r'是.*最新'
        ]

        content_stripped = content.strip()
        for pattern in intro_patterns:
            if re.search(pattern, content_stripped):
                # 检查是否有评价词
                evaluation_patterns = [
                    r'很好[呀啊！。.]?', r'挺好[呀啊！。.]?', r'还好[呀啊！。.]?',
                    r'不错[呀啊！。.]?', r'非常好', r'特别好',
                    r'很舒服', r'挺舒服', r'不舒服',
                    r'满意[呀啊！。.]?', r'不满意[呀啊！。.]?', r'非常满意',
                    r'喜欢[呀啊！。.]?', r'不喜欢[呀啊！。.]?',
                    r'优秀', r'很棒', r'挺棒', r'出色',
                    r'失望[呀啊！。.]?', r'很失望',
                    r'值得[呀啊！。.]?', r'推荐[呀啊！。.]?', r'很值得',
                    r'后悔[呀啊！。.]?', r'不推荐[呀啊！。.]?'
                ]

                has_evaluation = any(re.search(eval_pat, content_stripped) for eval_pat in evaluation_patterns)

                # 如果没有明确的评价词，且整段文字较短，认为是前言
                if not has_evaluation and len(content_stripped) < RuleConfig.INTRO_CONTENT_MAX_LENGTH:
                    return False

        return True

    def _check_has_chinese(self, content: str) -> bool:
        """检查是否包含中文或汽车相关英文"""
        if re.search(r'[\u4e00-\u9fff]', content):
            return True

        # 检查汽车相关英文
        car_english = ["car", "auto", "vehicle", "SUV", "MPV", "EV", "HEV", "PHEV"]
        has_car_english = any(keyword.lower() in content.lower() for keyword in car_english)

        return has_car_english

    # ==================== 主要筛查方法 ====================

    def apply_rule_filters(self, content: str) -> Dict[str, Any]:
        """
        应用所有规则过滤器

        Args:
            content: 段落内容

        Returns:
            {
                "pass": True/False,
                "reason": "原因"
            }
        """
        for rule_filter in self.rule_filters:
            if not rule_filter["check"](content):
                return {
                    "pass": False,
                    "reason": rule_filter["reject_reason"]
                }

        return {
            "pass": True,
            "reason": "通过所有规则检查"
        }

    def match_keywords(self, content: str) -> Dict[str, Any]:
        """
        匹配汽车相关关键词

        Args:
            content: 段落内容

        Returns:
            {
                "matched_keywords": ["空间", "舒适"],
                "match_count": 2
            }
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

        # 去重
        unique_keywords = {}
        for kw in matched_keywords:
            key = (kw["keyword"], kw["category"])
            unique_keywords[key] = kw

        matched_keywords = list(unique_keywords.values())

        return {
            "matched_keywords": [kw["keyword"] for kw in matched_keywords],
            "match_count": len(matched_keywords)
        }

    def calculate_relevance_level(self, match_count: int) -> str:
        """
        计算相关性等级

        Args:
            match_count: 匹配关键词数量

        Returns:
            相关性等级：'高'/'中'/'低'
        """
        if match_count >= RuleConfig.HIGH_RELEVANCE_MIN_MATCHES:
            return "高"
        elif match_count >= RuleConfig.MEDIUM_RELEVANCE_MIN_MATCHES:
            return "中"
        else:
            return "低"
