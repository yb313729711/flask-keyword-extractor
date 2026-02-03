# -*- coding: utf-8 -*-
"""
ETL主参数提取器
负责从JSON中提取车主口碑的主参数
支持汽车之家和懂车帝两个渠道
"""

from datetime import datetime
from typing import Dict, Any


class ETLExtractor:
    """ETL主参数提取器"""

    def __init__(self):
        pass

    def extract_owner_review(self, json_data: Dict[str, Any], channel: str) -> Dict[str, Any]:
        """
        提取车主口碑主参数

        Args:
            json_data: JSON数据
            channel: 渠道（autohome/dongchedi/douyin）

        Returns:
            主参数字典
        """
        if channel == "autohome":
            return self._extract_autohome(json_data)
        elif channel == "dongchedi":
            return self._extract_dongchedi(json_data)
        elif channel == "douyin":
            return self._extract_douyin(json_data)
        else:
            raise ValueError(f"不支持的渠道: {channel}")

    def _extract_autohome(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        提取汽车之家主参数

        字段映射：
        - koubei_id: 口碑ID
        - title: 标题
        - author: 作者
        - publish_time: 发布时间
        - average_score: 综合评分
        - car_name: 车型（可能为空）
        - spec_name: 型号
        - buy_price: 购买价格
        - buy_place: 购买地点
        - bought_date: 购买时间
        - location: 定位
        - contents: 口碑内容（JSON数组转字符串）
        - crawl_time: 抓取时间
        - show_id: 用于拼接原文链接
        """
        koubei_id = data.get("koubei_id")

        # 拼接原文链接：https://k.autohome.com.cn/detail/view_{show_id}
        show_id = data.get("show_id", koubei_id)  # 优先使用show_id，否则用koubei_id
        source_url = f"https://k.autohome.com.cn/detail/view_{show_id}" if show_id else None

        return {
            "koubei_id": koubei_id,
            "channel": "autohome",
            "title": data.get("title"),
            "author": data.get("author"),
            "contents": self._serialize_contents(data.get("contents", [])),
            "publish_time": data.get("publish_time"),
            "average_score": self._parse_score(data.get("average_score")),
            "car_name": data.get("car_name") or "待填充",
            "spec_name": data.get("spec_name"),
            "buy_price": data.get("buy_price"),
            "buy_place": data.get("buy_place"),
            "bought_date": data.get("bought_date"),
            "location": data.get("location"),
            "distance": data.get("distance"),
            "car_ownership_period": data.get("car_ownership_period"),
            "dealer_name": data.get("dealer_name"),
            "crawl_time": data.get("crawl_time"),
            "source_url": source_url  # 原文链接
        }

    def _extract_dongchedi(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        提取懂车帝主参数

        字段映射：
        - review_id → koubei_id
        - user_name → author
        - content → contents
        - create_time_str → publish_time
        - total_score → average_score
        - series_name → spec_name（车系名称）
        - car_name → spec_name（车型名称）
        - price → buy_price
        - bought_time → bought_date
        - location → location
        """
        # 组合车型名称
        spec_name = data.get("series_name", "")
        car_name = data.get("car_name", "")
        if spec_name and car_name:
            full_spec_name = f"{spec_name} {car_name}"
        else:
            full_spec_name = spec_name or car_name

        review_id = data.get("review_id")

        # 拼接原文链接：https://www.dongchedi.com/koubei/{review_id}
        source_url = f"https://www.dongchedi.com/koubei/{review_id}" if review_id else None

        return {
            "koubei_id": review_id,
            "channel": "dongchedi",
            "title": "",  # 懂车帝没有title字段
            "author": data.get("user_name"),
            "contents": data.get("content", ""),  # 纯文本内容，需要后续处理
            "publish_time": data.get("create_time_str"),
            "average_score": self._parse_score(data.get("total_score")),
            "car_name": car_name or data.get("series_name"),
            "spec_name": full_spec_name,
            "buy_price": data.get("price"),
            "buy_place": data.get("location"),
            "bought_date": data.get("bought_time"),
            "location": data.get("location"),
            "distance": None,
            "car_ownership_period": None,
            "dealer_name": None,
            "crawl_time": data.get("crawl_time"),
            "source_url": source_url,  # 原文链接
            "raw_content": data.get("content", ""),  # 保留原始内容用于段落提取
            "comments_data": data.get("comments", [])  # 保存原始评论数据
        }

    def _extract_douyin(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        提取抖音主参数

        字段映射：
        - videoId → koubei_id
        - title → contents（唯一文本内容）
        - videoUrl → source_url
        - author.nickname → author
        - createTime → publish_time（Unix时间戳，需转换）
        - fetchTime → crawl_time

        Args:
            data: 抖音JSON数据

        Returns:
            主参数字典
        """
        video_id = data.get("videoId")
        source_url = data.get("videoUrl")

        # Unix时间戳转ISO格式
        create_time = data.get("createTime")
        if create_time:
            try:
                publish_time = datetime.fromtimestamp(create_time).isoformat()
            except (ValueError, TypeError, OSError):
                publish_time = None
        else:
            publish_time = None

        return {
            "koubei_id": video_id,
            "channel": "douyin",
            "title": data.get("title", ""),
            "author": data.get("author", {}).get("nickname", ""),
            "contents": data.get("title", ""),  # 标题作为唯一内容
            "publish_time": publish_time,
            "average_score": None,  # 抖音无评分系统
            "car_name": None,
            "spec_name": None,
            "buy_price": None,
            "buy_place": None,
            "bought_date": None,
            "location": None,
            "distance": None,
            "car_ownership_period": None,
            "dealer_name": None,
            "crawl_time": data.get("fetchTime"),
            "source_url": source_url,
            "raw_content": data.get("title", ""),  # 保留原始标题用于段落提取
            "comments_data": data.get("comments", []),  # 保存原始评论数据

            # 抖音特有字段（视频元数据）
            "play_count": data.get("playCount", 0),
            "video_like_count": data.get("likeCount", 0),
            "comment_count": data.get("commentCount", 0),
            "share_count": data.get("shareCount", 0),
            "duration": data.get("duration", 0)
        }

    def _serialize_contents(self, contents: list) -> str:
        """
        序列化contents字段为用户友好的格式

        汽车之家的contents是数组，每个元素包含structuredname和content
        转换为：【标签】内容格式

        示例：
        - 输入：{"structuredname": "最满意", "content": "空间很大"}
        - 输出：【最满意】空间很大

        - 输入：{"structuredname": "空间4", "content": "空间很大"}
        - 输出：【空间：4分】空间很大
        """
        import re

        if not isinstance(contents, list) or not contents:
            return ""

        formatted_parts = []

        for item in contents:
            if not isinstance(item, dict):
                continue

            # 提取structuredname和content
            structuredname = item.get("structuredname", "")
            content = item.get("content", "")

            if not structuredname or not content:
                continue

            # 检查是否包含评分（如"空间4"、"性价比5"）
            # 匹配末尾的数字
            match = re.search(r'(.*?)(\d+)$', structuredname)

            if match:
                # 包含评分，格式化为"【标签：X分】"
                label = match.group(1).strip()
                score = match.group(2)
                if label:
                    # 有标签名称
                    formatted_parts.append(f"【{label}：{score}分】{content}")
                else:
                    # 只有评分，没有标签
                    formatted_parts.append(f"【{score}分】{content}")
            else:
                # 不包含评分，直接使用"【标签】"
                formatted_parts.append(f"【{structuredname}】{content}")

        return "\n".join(formatted_parts) if formatted_parts else ""

    def _parse_score(self, score) -> float:
        """
        解析评分字段

        Args:
            score: 可能是字符串、浮点数或整数

        Returns:
            浮点数评分，如果无效返回None
        """
        if score is None:
            return None

        try:
            return float(score)
        except (ValueError, TypeError):
            return None


# 使用示例
if __name__ == "__main__":
    import json
    import sys

    # 测试汽车之家
    print("=" * 50)
    print("测试汽车之家提取器")
    print("=" * 50)

    extractor = ETLExtractor()

    # 读取测试文件（使用绝对路径）
    autohome_path = r"C:\Users\yangb\Desktop\0202-数据清洗逻辑更新\原始JSON示例文件\汽车之家（autohome）\koubei_5702899.json"

    try:
        with open(autohome_path, "r", encoding="utf-8") as f:
            autohome_data = json.load(f)

        result = extractor.extract_owner_review(autohome_data, "autohome")

        print("\n提取结果：")
        for key, value in result.items():
            print(f"{key}: {value}")
    except FileNotFoundError as e:
        print(f"错误：找不到文件 - {e}")
        sys.exit(1)

    # 测试懂车帝
    print("\n" + "=" * 50)
    print("测试懂车帝提取器")
    print("=" * 50)

    dongchedi_path = r"C:\Users\yangb\Desktop\0202-数据清洗逻辑更新\原始JSON示例文件\懂车帝（dongchedi）\review_7586533499876691992.json"

    try:
        with open(dongchedi_path, "r", encoding="utf-8") as f:
            dongchedi_data = json.load(f)

        result = extractor.extract_owner_review(dongchedi_data, "dongchedi")

        print("\n提取结果：")
        for key, value in result.items():
            print(f"{key}: {value}")
    except FileNotFoundError as e:
        print(f"错误：找不到文件 - {e}")
        sys.exit(1)
