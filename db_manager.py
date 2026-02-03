# -*- coding: utf-8 -*-
"""
数据落表管理模块
提供将提取结果保存到数据库的功能
"""

import mysql.connector
from mysql.connector import Error
from datetime import datetime
import re
from typing import Dict, List, Any, Tuple
import logging

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatabaseManager:
    """数据库管理类"""

    def __init__(self, config: dict):
        """
        初始化数据库连接

        Args:
            config: 数据库配置字典
        """
        self.config = config
        self.connection = None
        self.cursor = None

    def connect(self):
        """建立数据库连接"""
        try:
            self.connection = mysql.connector.connect(**self.config)
            self.cursor = self.connection.cursor()
            logger.info("✅ 数据库连接成功")
            return True
        except Error as e:
            logger.error(f"❌ 数据库连接失败: {e}")
            return False

    def disconnect(self):
        """关闭数据库连接"""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
        logger.info("数据库连接已关闭")

    def __enter__(self):
        """上下文管理器入口"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        self.disconnect()

    def apply_etl_rules(self, text: str) -> str:
        """
        应用ETL清洗规则

        Args:
            text: 待清洗的文本

        Returns:
            清洗后的文本
        """
        if not text:
            return text

        # 从数据库加载清洗规则
        try:
            self.cursor.execute("""
                SELECT rule_pattern, rule_replacement
                FROM config_etl_rules
                WHERE is_active = TRUE
                AND rule_type = 'cleaning'
                ORDER BY rule_order ASC
            """)
            rules = self.cursor.fetchall()

            for pattern, replacement in rules:
                try:
                    text = re.sub(pattern, replacement, text)
                except re.error as e:
                    logger.warning(f"⚠️ 正则表达式执行失败: {pattern}, 错误: {e}")

        except Error as e:
            logger.warning(f"⚠️ 加载ETL规则失败: {e}")

        return text

    def save_extraction_result(self, extraction_data: Dict[str, Any]) -> Tuple[bool, int]:
        """
        保存提取结果到数据库

        Args:
            extraction_data: 提取结果数据
                {
                    'content': '原始评论内容',
                    'data_type': 'owner/visitor',
                    'segments': [
                        {
                            'text': '段落文本',
                            'start_index': 0,
                            'end_index': 10,
                            'keywords': [
                                {'对象': '外观', '属性': '设计', '评价': '漂亮', '正负面情绪': '正面'}
                            ]
                        }
                    ],
                    'car_model_id': 1,  # 可选
                    'data_source_id': 1,  # 可选
                }

        Returns:
            (是否成功, comment_id)
        """
        try:
            # 开始事务
            self.connection.start_transaction()

            # 1. 清洗数据
            content_clean = self.apply_etl_rules(extraction_data['content'])

            # 计算关键词总数
            keyword_count = sum(len(seg.get('keywords', [])) for seg in extraction_data['segments'])

            # 2. 插入评论事实表
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO fact_car_comments
                (car_model_id, data_source_id, original_content, original_content_clean,
                 comment_date, extraction_time, data_type, segment_count, keyword_count)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                extraction_data.get('car_model_id'),
                extraction_data.get('data_source_id'),
                extraction_data['content'],
                content_clean,
                datetime.now().date(),
                datetime.now(),
                extraction_data['data_type'],
                len(extraction_data['segments']),
                keyword_count
            ))

            comment_id = cursor.lastrowid
            logger.info(f"✅ 评论已保存，comment_id: {comment_id}")

            # 3. 插入段落表和关键词表
            for seg_index, segment in enumerate(extraction_data['segments'], start=1):
                # 清洗段落文本
                segment_text_clean = self.apply_etl_rules(segment['text'])

                # 插入段落
                cursor.execute("""
                    INSERT INTO dim_comment_segments
                    (comment_id, segment_index, segment_text, segment_text_clean,
                     start_position, end_position, extracted_keyword_count)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """, (
                    comment_id,
                    seg_index,
                    segment['text'],
                    segment_text_clean,
                    segment.get('start_index', 0),
                    segment.get('end_index', 0),
                    len(segment.get('keywords', []))
                ))

                segment_id = cursor.lastrowid

                # 插入该段落的关键词
                for keyword in segment.get('keywords', []):
                    cursor.execute("""
                        INSERT INTO dim_extracted_keywords
                        (segment_id, comment_id, keyword_object, keyword_attribute,
                         keyword_evaluation, keyword_sentiment)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    """, (
                        segment_id,
                        comment_id,
                        keyword.get('对象', ''),
                        keyword.get('属性', ''),
                        keyword.get('评价', ''),
                        keyword.get('正负面情绪', '')
                    ))

                logger.info(f"  ✅ 段落 {seg_index} 已保存，包含 {len(segment.get('keywords', []))} 个关键词")

            # 提交事务
            self.connection.commit()
            logger.info(f"🎉 数据保存成功！comment_id: {comment_id}")
            return True, comment_id

        except Error as e:
            # 回滚事务
            self.connection.rollback()
            logger.error(f"❌ 数据保存失败: {e}")
            return False, 0

    def update_keyword_validation(self, comment_id: int, segment_index: int,
                                  keyword_index: int, is_correct: bool) -> bool:
        """
        更新关键词验证结果

        Args:
            comment_id: 评论ID
            segment_index: 段落序号（从1开始）
            keyword_index: 关键词序号（从1开始）
            is_correct: 验证结果

        Returns:
            是否成功
        """
        try:
            # 查找关键词ID
            self.cursor.execute("""
                SELECT k.keyword_id
                FROM dim_extracted_keywords k
                JOIN dim_comment_segments s ON k.segment_id = s.segment_id
                WHERE s.comment_id = %s
                  AND s.segment_index = %s
                  AND k.keyword_id = (
                      SELECT keyword_id
                      FROM dim_extracted_keywords
                      WHERE segment_id = s.segment_id
                      LIMIT 1 OFFSET %s
                  )
            """, (comment_id, segment_index, keyword_index - 1))

            result = self.cursor.fetchone()

            if not result:
                logger.warning(f"⚠️ 未找到关键词：comment_id={comment_id}, segment_index={segment_index}, keyword_index={keyword_index}")
                return False

            keyword_id = result[0]

            # 更新验证结果
            self.cursor.execute("""
                UPDATE dim_extracted_keywords
                SET is_validated = TRUE,
                    validation_result = %s,
                    validated_at = %s
                WHERE keyword_id = %s
            """, (is_correct, datetime.now(), keyword_id))

            self.connection.commit()
            logger.info(f"✅ 关键词验证结果已更新：keyword_id={keyword_id}, is_correct={is_correct}")
            return True

        except Error as e:
            self.connection.rollback()
            logger.error(f"❌ 更新验证结果失败: {e}")
            return False

    def trace_keyword_origin(self, keyword_id: int) -> Dict[str, Any]:
        """
        追溯关键词来源

        Args:
            keyword_id: 关键词ID

        Returns:
            包含完整追溯信息的字典
        """
        try:
            self.cursor.execute("""
                SELECT
                    k.keyword_id,
                    k.keyword_object,
                    k.keyword_attribute,
                    k.keyword_evaluation,
                    k.keyword_sentiment,
                    k.is_validated,
                    k.validation_result,
                    s.segment_id,
                    s.segment_index,
                    s.segment_text,
                    s.segment_text_clean,
                    c.comment_id,
                    c.original_content,
                    c.original_content_clean,
                    c.car_model_id,
                    c.data_source_id,
                    c.extraction_time
                FROM dim_extracted_keywords k
                JOIN dim_comment_segments s ON k.segment_id = s.segment_id
                JOIN fact_car_comments c ON k.comment_id = c.comment_id
                WHERE k.keyword_id = %s
            """, (keyword_id,))

            result = self.cursor.fetchone()

            if result:
                return {
                    'keyword': {
                        'id': result[0],
                        'object': result[1],
                        'attribute': result[2],
                        'evaluation': result[3],
                        'sentiment': result[4],
                        'is_validated': result[5],
                        'validation_result': result[6]
                    },
                    'segment': {
                        'id': result[7],
                        'index': result[8],
                        'text': result[9],
                        'text_clean': result[10]
                    },
                    'comment': {
                        'id': result[11],
                        'content': result[12],
                        'content_clean': result[13],
                        'car_model_id': result[14],
                        'data_source_id': result[15],
                        'extraction_time': result[16]
                    }
                }
            else:
                logger.warning(f"⚠️ 未找到关键词：keyword_id={keyword_id}")
                return None

        except Error as e:
            logger.error(f"❌ 追溯关键词失败: {e}")
            return None

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取统计信息

        Returns:
            统计数据字典
        """
        try:
            stats = {}

            # 总评论数
            self.cursor.execute("SELECT COUNT(*) FROM fact_car_comments")
            stats['total_comments'] = self.cursor.fetchone()[0]

            # 总段落数
            self.cursor.execute("SELECT COUNT(*) FROM dim_comment_segments")
            stats['total_segments'] = self.cursor.fetchone()[0]

            # 总关键词数
            self.cursor.execute("SELECT COUNT(*) FROM dim_extracted_keywords")
            stats['total_keywords'] = self.cursor.fetchone()[0]

            # 已验证关键词数
            self.cursor.execute("SELECT COUNT(*) FROM dim_extracted_keywords WHERE is_validated = TRUE")
            stats['validated_keywords'] = self.cursor.fetchone()[0]

            # 按情绪统计
            self.cursor.execute("""
                SELECT keyword_sentiment, COUNT(*) as count
                FROM dim_extracted_keywords
                GROUP BY keyword_sentiment
            """)
            stats['by_sentiment'] = {row[0]: row[1] for row in self.cursor.fetchall()}

            # 按对象统计
            self.cursor.execute("""
                SELECT keyword_object, COUNT(*) as count
                FROM dim_extracted_keywords
                GROUP BY keyword_object
                ORDER BY count DESC
                LIMIT 10
            """)
            stats['top_objects'] = {row[0]: row[1] for row in self.cursor.fetchall()}

            return stats

        except Error as e:
            logger.error(f"❌ 获取统计信息失败: {e}")
            return {}


# 便捷函数
def save_to_database(extraction_data: Dict[str, Any], db_config: dict) -> Tuple[bool, int]:
    """
    保存提取结果到数据库的便捷函数

    Args:
        extraction_data: 提取结果数据
        db_config: 数据库配置

    Returns:
        (是否成功, comment_id)
    """
    with DatabaseManager(db_config) as db:
        return db.save_extraction_result(extraction_data)


def update_validation(comment_id: int, segment_index: int,
                    keyword_index: int, is_correct: bool, db_config: dict) -> bool:
    """
    更新验证结果的便捷函数

    Args:
        comment_id: 评论ID
        segment_index: 段落序号
        keyword_index: 关键词序号
        is_correct: 验证结果
        db_config: 数据库配置

    Returns:
        是否成功
    """
    with DatabaseManager(db_config) as db:
        return db.update_keyword_validation(comment_id, segment_index, keyword_index, is_correct)
