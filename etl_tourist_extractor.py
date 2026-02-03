# -*- coding: utf-8 -*-
"""
ETL游客评论提取器
负责从车主口碑JSON中提取游客评论数据
"""

from typing import Dict, Any, List, Optional
from datetime import datetime


class TouristCommentExtractor:
    """游客评论提取器"""

    def __init__(self):
        """初始化提取器"""
        pass

    def extract_tourist_comments(self, json_data: Dict[str, Any],
                                koubei_id: str, channel: str) -> List[Dict[str, Any]]:
        """
        从车主口碑JSON中提取游客评论（支持层级结构）

        Args:
            json_data: 车主口碑JSON数据
            koubei_id: 口碑ID
            channel: 渠道（autohome/dongchedi）

        Returns:
            游客评论列表（扁平化，通过parent_comment_id建立层级关系）
        """
        comments_data = json_data.get('comments', [])

        if not comments_data or not isinstance(comments_data, list):
            return []

        comments = []

        for idx, comment_item in enumerate(comments_data):
            try:
                # 递归提取评论及其回复（depth=0表示顶级评论）
                top_level_comments = self._extract_comment_recursive(
                    comment_item,
                    koubei_id,
                    idx + 1,
                    channel,
                    parent_id=None,
                    depth=0
                )
                comments.extend(top_level_comments)

            except Exception as e:
                # 跳过解析失败的评论
                print(f"[Tourist Comment] Warning: Failed to parse comment {idx + 1}: {e}")
                continue

        return comments

    def _extract_comment_recursive(self, comment_item: Dict[str, Any],
                                   koubei_id: str, order_index: int,
                                   channel: str, parent_id: str = None,
                                   depth: int = 0, parent_content: str = None) -> List[Dict[str, Any]]:
        """
        递归提取评论及其回复

        Args:
            comment_item: 评论JSON对象
            koubei_id: 关联的口碑ID
            order_index: 评论顺序
            channel: 渠道
            parent_id: 父评论ID（用于回复）
            depth: 层级深度（0=顶级评论，1=一级回复）
            parent_content: 父评论内容（用于上下文组合）

        Returns:
            评论列表（包含当前评论及其所有子回复）
        """
        comments = []

        # 判断是否需要组合上下文
        content_with_context = None
        if depth > 0 and parent_content:
            # 只有回复才需要判断是否组合上下文
            if self._is_question_answer_pair(parent_content):
                # 根据渠道获取当前评论内容字段
                if channel == "dongchedi":
                    current_content = comment_item.get('text', '').strip()
                else:
                    current_content = comment_item.get('content', '').strip()

                content_with_context = f"【上文】{parent_content}\n【回复】{current_content}"

        # 解析当前评论
        current_comment = self._parse_comment(
            comment_item,
            koubei_id,
            order_index,
            channel,
            parent_id,
            depth,
            content_with_context
        )

        if current_comment:
            comments.append(current_comment)

            # 检查是否有子回复（支持三种常见格式）
            replies = None

            # 格式1: comment_item.replies（懂车帝常见格式）
            if 'replies' in comment_item:
                replies = comment_item.get('replies', [])

            # 格式2: comment_item.subComments（另一种常见格式）
            elif 'subComments' in comment_item:
                replies = comment_item.get('subComments', [])

            # 格式3: comment_item.reply_list
            elif 'reply_list' in comment_item:
                replies = comment_item.get('reply_list', [])

            # 递归处理子回复（只处理一级回复）
            if replies and isinstance(replies, list) and depth == 0:
                for reply_idx, reply_item in enumerate(replies):
                    try:
                        sub_comments = self._extract_comment_recursive(
                            reply_item,
                            koubei_id,
                            order_index * 100 + reply_idx + 1,  # 子顺序号（101, 102...）
                            channel,
                            parent_id=current_comment['comment_id'],  # 父ID为当前评论ID
                            depth=depth + 1,  # 深度+1
                            parent_content=current_comment['content']  # 传递当前评论内容
                        )
                        comments.extend(sub_comments)

                    except Exception as e:
                        print(f"[Tourist Comment] Warning: Failed to parse reply {reply_idx + 1}: {e}")
                        continue

        return comments

    def _is_question_answer_pair(self, content: str) -> bool:
        """
        判断主评论是否是问句（需要组合上下文的问答回复）

        Args:
            content: 主评论内容

        Returns:
            True if 是问句，需要组合上下文
        """
        if not content:
            return False

        content_clean = content.strip()

        # 规则1：包含问号
        if '？' in content_clean or '?' in content_clean:
            return True

        # 规则2：包含疑问词
        question_patterns = [
            r'怎么样', r'如何', r'吗\s*[？]?$', r'呢\s*[？]?$',
            r'好不好', r'行不行', r'能不能', r'可不可以',
            r'有人.*吗', r'有没有', r'是不是'
        ]

        import re
        for pattern in question_patterns:
            if re.search(pattern, content_clean):
                return True

        # 规则3：简短的疑问句（通常20字以内且没有明确陈述）
        if len(content_clean) <= 20 and not any(punct in content_clean for punct in ['。', '！', '.', '!']):
            # 排除纯表情或无意义短句
            if len(content_clean) >= 3:  # 至少3个字符
                return True

        return False

    def _parse_comment(self, comment_item: Dict[str, Any],
                      koubei_id: str, order_index: int,
                      channel: str, parent_id: str = None,
                      depth: int = 0, content_with_context: str = None) -> Optional[Dict[str, Any]]:
        """
        解析单条评论

        Args:
            comment_item: 评论JSON对象
            koubei_id: 关联的口碑ID
            order_index: 评论顺序
            channel: 渠道
            parent_id: 父评论ID（用于回复）
            depth: 层级深度（0=顶级评论）
            content_with_context: 组合后的上下文内容（用于问答回复）

        Returns:
            评论字典
        """
        # 根据渠道映射字段名
        if channel == "dongchedi":
            # 懂车帝字段名映射
            content = comment_item.get('text', '').strip()  # 懂车帝用text字段
            time_str = comment_item.get('create_time_str', '')  # 懂车帝用create_time_str字段
            reply_id_field = comment_item.get('comment_id', order_index)  # 懂车帝用comment_id字段
            zan_count = comment_item.get('digg_count', 0)  # 懂车帝用digg_count字段
        elif channel == "douyin":
            # 抖音字段名映射
            content = comment_item.get('content', '').strip()
            time_timestamp = comment_item.get('createTime')  # 抖音用Unix时间戳
            reply_id_field = comment_item.get('commentId', order_index)
            zan_count = comment_item.get('likeCount', 0)

            # Unix时间戳转ISO格式
            if time_timestamp:
                try:
                    parsed_time = datetime.fromtimestamp(time_timestamp).isoformat()
                except (ValueError, TypeError, OSError):
                    parsed_time = datetime.now().isoformat()
            else:
                parsed_time = datetime.now().isoformat()
        else:
            # 汽车之家字段名
            content = comment_item.get('content', '').strip()
            time_str = comment_item.get('time', '')
            reply_id_field = comment_item.get('reply_id', order_index)
            zan_count = comment_item.get('zan_count', 0)

        # 过滤空评论
        if not content:
            return None

        # 标准化koubei_id（移除可能的"koubei_"前缀，确保comment_id唯一性）
        normalized_koubei_id = koubei_id.replace('koubei_', '') if koubei_id else ''

        # 生成评论ID（使用标准化后的koubei_id）
        comment_id = f"{normalized_koubei_id}_c_{reply_id_field}"

        # 解析评论时间（抖音已转换，其他渠道需要转换）
        if channel != "douyin":
            parsed_time = self._parse_time(time_str)

        # 提取用户信息（根据渠道适配）
        if channel == "douyin":
            user_info = comment_item.get('user', {})
            user_id = user_info.get('userId', '')
            user_name = user_info.get('nickname', '')
            user_avatar = user_info.get('avatarUrl', '')
            user_url = ''
            ip_location = comment_item.get('ipLocation', '')
        else:
            user_id = comment_item.get('user_id', '')
            user_name = comment_item.get('user_name', '')
            user_url = comment_item.get('user_url', '')
            user_avatar = comment_item.get('user_avatar', '')
            ip_location = None

        comment = {
            # 唯一标识
            'comment_id': comment_id,
            'koubei_id': koubei_id,
            'channel': channel,

            # 层级信息
            'parent_comment_id': parent_id,
            'depth': depth,

            # 用户信息
            'user_id': user_id,
            'user_name': user_name,
            'user_url': user_url,
            'user_avatar': user_avatar,

            # 评论内容
            'content': content,
            'content_with_context': content_with_context,  # 组合上下文（仅问答回复有值）

            # 互动数据
            'zan_count': zan_count,
            'reply_id': reply_id_field,

            # 时间信息
            'publish_time': parsed_time,
            'crawl_time': datetime.now().isoformat(),

            # 元数据
            'order_index': order_index
        }

        # 抖音特有字段
        if channel == "douyin" and ip_location:
            comment['ip_location'] = ip_location

        return comment

    def _parse_time(self, time_str: str) -> str:
        """
        解析时间字符串

        Args:
            time_str: 时间字符串

        Returns:
            ISO格式时间字符串
        """
        if not time_str:
            return datetime.now().isoformat()

        # 尝试解析常见时间格式
        time_formats = [
            '%Y-%m-%d',
            '%Y-%m-%d %H:%M:%S',
            '%Y/%m/%d',
            '%Y/%m/%d %H:%M:%S'
        ]

        for fmt in time_formats:
            try:
                parsed_dt = datetime.strptime(time_str, fmt)
                return parsed_dt.isoformat()
            except ValueError:
                continue

        # 解析失败，返回当前时间
        return datetime.now().isoformat()

    def is_tourist_comment(self, json_data: Dict[str, Any]) -> bool:
        """
        判断是否为游客评论（通过检查comments字段是否存在且有数据）

        Args:
            json_data: 车主口碑JSON数据

        Returns:
            True if 包含游客评论
        """
        comments = json_data.get('comments', [])

        return bool(comments and isinstance(comments, list) and len(comments) > 0)

    def get_comment_count(self, json_data: Dict[str, Any]) -> int:
        """
        获取游客评论数量

        Args:
            json_data: 车主口碑JSON数据

        Returns:
            评论数量
        """
        comments = json_data.get('comments', [])

        if not isinstance(comments, list):
            return 0

        return len(comments)
