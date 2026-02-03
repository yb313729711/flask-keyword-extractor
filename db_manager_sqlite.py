# -*- coding: utf-8 -*-
"""
SQLite数据库管理模块
提供轻量级的本地数据库存储方案
"""

import sqlite3
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Tuple, Optional
import json


class SQLiteDatabaseManager:
    """SQLite数据库管理类"""

    def __init__(self, db_path: str):
        """
        初始化SQLite数据库

        Args:
            db_path: 数据库文件路径
        """
        self.db_path = db_path
        self.connection = None
        self.cursor = None

        # 确保目录存在
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

    def connect(self):
        """建立数据库连接"""
        try:
            self.connection = sqlite3.connect(self.db_path)
            self.connection.row_factory = sqlite3.Row  # 支持字典访问
            self.cursor = self.connection.cursor()
            print(f"[OK] SQLite数据库连接成功: {self.db_path}")
            return True
        except Exception as e:
            print(f"[ERROR] SQLite数据库连接失败: {e}")
            return False

    def disconnect(self):
        """关闭数据库连接"""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
        # print("SQLite数据库连接已关闭")

    def __enter__(self):
        """上下文管理器入口"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器退出"""
        self.disconnect()

    def create_tables(self):
        """创建数据表"""
        try:
            # 创建评论事实表
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS fact_car_comments (
                    comment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    car_model_id INTEGER,
                    data_source_id INTEGER,
                    original_content TEXT,
                    original_content_clean TEXT,
                    comment_date DATE,
                    extraction_time DATETIME,
                    data_type VARCHAR(20),
                    segment_count INTEGER,
                    keyword_count INTEGER
                )
            """)

            # 创建段落维度表
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS dim_comment_segments (
                    segment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    comment_id INTEGER,
                    segment_index INTEGER,
                    segment_text TEXT,
                    segment_text_clean TEXT,
                    start_position INTEGER,
                    end_position INTEGER,
                    extracted_keyword_count INTEGER,
                    FOREIGN KEY (comment_id) REFERENCES fact_car_comments(comment_id)
                )
            """)

            # 创建关键词维度表
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS dim_extracted_keywords (
                    keyword_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    segment_id INTEGER,
                    comment_id INTEGER,
                    keyword_object VARCHAR(200),
                    keyword_attribute VARCHAR(200),
                    keyword_evaluation VARCHAR(200),
                    keyword_sentiment VARCHAR(20),
                    is_validated BOOLEAN DEFAULT 0,
                    validation_result TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (segment_id) REFERENCES dim_comment_segments(segment_id),
                    FOREIGN KEY (comment_id) REFERENCES fact_car_comments(comment_id)
                )
            """)

            # 创建索引以提高查询性能
            self.cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_segment_comment
                ON dim_comment_segments(comment_id)
            """)

            self.cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_keyword_segment
                ON dim_extracted_keywords(segment_id)
            """)

            self.cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_keyword_comment
                ON dim_extracted_keywords(comment_id)
            """)

            self.connection.commit()
            print("[OK] SQLite数据表创建成功")
            return True

        except Exception as e:
            print(f"[ERROR] 创建数据表失败: {e}")
            return False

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
                    ]
                }

        Returns:
            (是否成功, comment_id)
        """
        try:
            # 开始事务
            self.connection.execute("BEGIN TRANSACTION")

            # 1. 清洗数据（简化版，只做基本清理）
            content_clean = extraction_data['content'].strip()

            # 计算关键词总数
            keyword_count = sum(len(seg.get('keywords', [])) for seg in extraction_data['segments'])

            # 2. 插入评论事实表
            self.cursor.execute("""
                INSERT INTO fact_car_comments
                (car_model_id, data_source_id, original_content, original_content_clean,
                 comment_date, extraction_time, data_type, segment_count, keyword_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                None,  # car_model_id
                None,  # data_source_id
                extraction_data['content'],
                content_clean,
                datetime.now().date(),
                datetime.now(),
                extraction_data['data_type'],
                len(extraction_data['segments']),
                keyword_count
            ))

            comment_id = self.cursor.lastrowid
            # print(f"✅ 评论已保存，comment_id: {comment_id}")

            # 3. 插入段落表和关键词表
            for seg_index, segment in enumerate(extraction_data['segments'], start=1):
                # 插入段落
                self.cursor.execute("""
                    INSERT INTO dim_comment_segments
                    (comment_id, segment_index, segment_text, segment_text_clean,
                     start_position, end_position, extracted_keyword_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    comment_id,
                    seg_index,
                    segment['text'],
                    segment['text'].strip(),
                    segment.get('start_index', 0),
                    segment.get('end_index', 0),
                    len(segment.get('keywords', []))
                ))

                segment_id = self.cursor.lastrowid

                # 插入该段落的关键词
                for keyword in segment.get('keywords', []):
                    self.cursor.execute("""
                        INSERT INTO dim_extracted_keywords
                        (segment_id, comment_id, keyword_object, keyword_attribute,
                         keyword_evaluation, keyword_sentiment)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        segment_id,
                        comment_id,
                        keyword.get('对象', ''),
                        keyword.get('属性', ''),
                        keyword.get('评价', ''),
                        keyword.get('正负面情绪', '')
                    ))

            # 提交事务
            self.connection.commit()
            return True, comment_id

        except Exception as e:
            self.connection.rollback()
            print(f"[ERROR] 保存数据失败: {e}")
            import traceback
            traceback.print_exc()
            return False, -1

    def trace_keyword_origin(self, keyword_id: int) -> Optional[Dict[str, Any]]:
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
                WHERE k.keyword_id = ?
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
                        'is_validated': bool(result[5]),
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
                print(f"[WARN] 未找到关键词：keyword_id={keyword_id}")
                return None

        except Exception as e:
            print(f"[ERROR] 追溯关键词失败: {e}")
            return None

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取统计信息

        Returns:
            统计数据字典
        """
        try:
            stats = {}

            # 评论总数
            self.cursor.execute("SELECT COUNT(*) FROM fact_car_comments")
            stats['total_comments'] = self.cursor.fetchone()[0]

            # 段落总数
            self.cursor.execute("SELECT COUNT(*) FROM dim_comment_segments")
            stats['total_segments'] = self.cursor.fetchone()[0]

            # 关键词总数
            self.cursor.execute("SELECT COUNT(*) FROM dim_extracted_keywords")
            stats['total_keywords'] = self.cursor.fetchone()[0]

            # 按情绪统计关键词
            self.cursor.execute("""
                SELECT keyword_sentiment, COUNT(*) as count
                FROM dim_extracted_keywords
                GROUP BY keyword_sentiment
            """)
            stats['by_sentiment'] = {row[0]: row[1] for row in self.cursor.fetchall()}

            # 今天的提取数量
            self.cursor.execute("""
                SELECT COUNT(*) FROM fact_car_comments
                WHERE DATE(extraction_time) = DATE('now')
            """)
            stats['today_extractions'] = self.cursor.fetchone()[0]

            return stats

        except Exception as e:
            print(f"[ERROR] 获取统计信息失败: {e}")
            return {}
