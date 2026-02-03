# -*- coding: utf-8 -*-
"""
ETL数据库管理器
负责SQLite数据库的CRUD操作
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional


class ETLDatabaseManager:
    """ETL数据库管理器"""

    def __init__(self, db_path: str = None):
        """
        初始化数据库管理器

        Args:
            db_path: 数据库文件路径，默认为data/database/car_analysis.db
        """
        if db_path is None:
            # 默认路径：web_app/data/database/car_analysis.db
            current_file = Path(__file__).resolve()
            db_path = current_file.parent / 'data' / 'database' / 'car_analysis.db'

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        print(f"[ETL DB] 数据库路径: {self.db_path}")

        # 测试连接并更新表结构
        self._update_schema()

    def _update_schema(self):
        """
        更新数据库表结构（向后兼容）
        自动添加新字段到已存在的表
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 检查owner_reviews表是否有source_url字段
            cursor.execute("PRAGMA table_info(owner_reviews)")
            owner_reviews_columns = {row[1] for row in cursor.fetchall()}

            if 'source_url' not in owner_reviews_columns:
                try:
                    cursor.execute("ALTER TABLE owner_reviews ADD COLUMN source_url TEXT")
                    print("[ETL DB] 已添加新列: owner_reviews.source_url")
                    conn.commit()
                except Exception as e:
                    print(f"[ETL DB] 添加列 owner_reviews.source_url 失败: {e}")

            # 检查tourist_comments表是否有新字段
            cursor.execute("PRAGMA table_info(tourist_comments)")
            tourist_comments_columns = {row[1] for row in cursor.fetchall()}

            # 需要添加的新字段
            tourist_new_columns = {
                'parent_comment_id': 'TEXT',
                'depth': 'INTEGER DEFAULT 0',
                'content_with_context': 'TEXT'
            }

            for col_name, col_def in tourist_new_columns.items():
                if col_name not in tourist_comments_columns:
                    try:
                        cursor.execute(f"ALTER TABLE tourist_comments ADD COLUMN {col_name} {col_def}")
                        print(f"[ETL DB] 已添加新列: tourist_comments.{col_name}")
                        conn.commit()
                    except Exception as e:
                        print(f"[ETL DB] 添加列 tourist_comments.{col_name} 失败: {e}")

            # 检查owner_review_segments表是否有parent_segment_id字段
            cursor.execute("PRAGMA table_info(owner_review_segments)")
            segments_columns = {row[1] for row in cursor.fetchall()}

            if 'parent_segment_id' not in segments_columns:
                try:
                    cursor.execute("ALTER TABLE owner_review_segments ADD COLUMN parent_segment_id INTEGER")
                    print(f"[ETL DB] 已添加新列: owner_review_segments.parent_segment_id")
                    conn.commit()
                except Exception as e:
                    print(f"[ETL DB] 添加列 owner_review_segments.parent_segment_id 失败: {e}")

        except Exception as e:
            print(f"[ETL DB] 更新表结构失败: {e}")
        finally:
            conn.close()

    def get_connection(self):
        """获取数据库连接"""
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row  # 返回字典格式
        return conn

    def save_owner_review(self, data: Dict[str, Any]) -> int:
        """
        保存车主口碑到数据库

        Args:
            data: 主参数字典

        Returns:
            插入记录的ID
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO owner_reviews (
                    koubei_id, channel, title, author, contents,
                    publish_time, average_score, car_name, spec_name,
                    buy_price, buy_place, bought_date, location,
                    distance, car_ownership_period, dealer_name,
                    crawl_time, source_url, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("koubei_id"),
                data.get("channel"),
                data.get("title"),
                data.get("author"),
                data.get("contents"),
                data.get("publish_time"),
                data.get("average_score"),
                data.get("car_name"),
                data.get("spec_name"),
                data.get("buy_price"),
                data.get("buy_place"),
                data.get("bought_date"),
                data.get("location"),
                data.get("distance"),
                data.get("car_ownership_period"),
                data.get("dealer_name"),
                data.get("crawl_time"),
                data.get("source_url"),
                datetime.now().isoformat()
            ))

            conn.commit()
            return cursor.lastrowid

        except sqlite3.IntegrityError:
            # 唯一约束冲突（koubei_id重复）
            print(f"[ETL DB] 警告：koubei_id {data.get('koubei_id')} 已存在")
            raise ValueError(f"koubei_id {data.get('koubei_id')} 已存在")

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] 错误：保存车主口碑失败 - {e}")
            raise

        finally:
            conn.close()

    def get_owner_review(self, koubei_id: str) -> Optional[Dict[str, Any]]:
        """
        根据koubei_id查询车主口碑

        Args:
            koubei_id: 口碑ID

        Returns:
            车主口碑字典，如果不存在返回None
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT * FROM owner_reviews WHERE koubei_id = ?
            """, (koubei_id,))

            row = cursor.fetchone()
            if row:
                return dict(row)
            return None

        finally:
            conn.close()

    def exists_owner_review(self, koubei_id: str) -> bool:
        """
        检查车主口碑是否已存在

        Args:
            koubei_id: 口碑ID

        Returns:
            True if exists, False otherwise
        """
        return self.get_owner_review(koubei_id) is not None

    def batch_save_owner_reviews(self, data_list: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        批量保存车主口碑

        Args:
            data_list: 主参数字典列表

        Returns:
            {
                "success": 成功数量,
                "failed": 失败数量,
                "skipped": 跳过数量
            }
        """
        success = 0
        failed = 0
        skipped = 0

        for data in data_list:
            try:
                self.save_owner_review(data)
                success += 1
            except ValueError as e:
                # koubei_id重复
                if "已存在" in str(e):
                    skipped += 1
                else:
                    failed += 1
            except Exception as e:
                print(f"[ETL DB] 批量保存失败: {e}")
                failed += 1

        return {
            "success": success,
            "failed": failed,
            "skipped": skipped
        }

    def get_all_owner_reviews(self, channel: str = None, limit: int = None) -> List[Dict[str, Any]]:
        """
        获取所有车主口碑

        Args:
            channel: 渠道过滤（可选）
            limit: 限制数量（可选）

        Returns:
            车主口碑列表
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            query = "SELECT * FROM owner_reviews"
            params = []

            if channel:
                query += " WHERE channel = ?"
                params.append(channel)

            query += " ORDER BY created_at DESC"

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            cursor.execute(query, params)
            rows = cursor.fetchall()

            return [dict(row) for row in rows]

        finally:
            conn.close()

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取数据库统计信息

        Returns:
            统计信息字典
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 总数
            cursor.execute("SELECT COUNT(*) as total FROM owner_reviews")
            total = cursor.fetchone()["total"]

            # 按渠道统计
            cursor.execute("""
                SELECT channel, COUNT(*) as count
                FROM owner_reviews
                GROUP BY channel
            """)
            by_channel = {row["channel"]: row["count"] for row in cursor.fetchall()}

            # 按日期统计（最近7天）
            cursor.execute("""
                SELECT DATE(created_at) as date, COUNT(*) as count
                FROM owner_reviews
                WHERE created_at >= datetime('now', '-7 days')
                GROUP BY DATE(created_at)
                ORDER BY date DESC
            """)
            by_date = {row["date"]: row["count"] for row in cursor.fetchall()}

            return {
                "total": total,
                "by_channel": by_channel,
                "by_date": by_date
            }

        finally:
            conn.close()

    # ==================== 阶段二：段落管理 ====================

    def init_segments_table(self):
        """
        初始化段落表（如果不存在）

        表结构：owner_review_segments
        - segment_id: 段落ID（自增主键）
        - koubei_id: 关联的口碑ID
        - segment_type: 段落类型（如"空间"、"动力"等）
        - content: 段落内容
        - score: 评分（可能为NULL）
        - order_index: 段落顺序
        - created_at: 创建时间
        - is_relevant: 是否相关（0/1，内容筛查结果）
        - relevance_level: 相关性等级（'高'/'中'/'低'）
        - matched_keywords: 匹配的关键词（JSON数组字符串）
        - match_count: 匹配关键词数量
        - filter_reason: 筛查原因说明
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 创建表（如果不存在）
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS owner_review_segments (
                    segment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    koubei_id TEXT NOT NULL,
                    segment_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    score INTEGER,
                    order_index REAL NOT NULL,
                    parent_segment_id INTEGER,
                    created_at TEXT,
                    is_sub_segment INTEGER DEFAULT 0,
                    is_relevant INTEGER DEFAULT 1,
                    relevance_level TEXT DEFAULT '中',
                    matched_keywords TEXT,
                    match_count INTEGER DEFAULT 0,
                    filter_reason TEXT,
                    FOREIGN KEY (koubei_id) REFERENCES owner_reviews(koubei_id),
                    FOREIGN KEY (parent_segment_id) REFERENCES owner_review_segments(segment_id)
                )
            """)

            # 检查并添加新列（用于已存在的表）
            cursor.execute("PRAGMA table_info(owner_review_segments)")
            existing_columns = {row[1] for row in cursor.fetchall()}

            new_columns = {
                'parent_segment_id': 'INTEGER',
                'is_sub_segment': 'INTEGER DEFAULT 0',
                'is_relevant': 'INTEGER DEFAULT 1',
                'relevance_level': "TEXT DEFAULT '中'",
                'matched_keywords': 'TEXT',
                'match_count': 'INTEGER DEFAULT 0',
                'filter_reason': 'TEXT'
            }

            for col_name, col_def in new_columns.items():
                if col_name not in existing_columns:
                    try:
                        cursor.execute(f"ALTER TABLE owner_review_segments ADD COLUMN {col_name} {col_def}")
                        print(f"[ETL DB] 已添加新列: {col_name}")
                    except Exception as alter_error:
                        print(f"[ETL DB] 添加列 {col_name} 失败: {alter_error}")

            conn.commit()
            print("[ETL DB] 段落表已初始化")

        except Exception as e:
            print(f"[ETL DB] 初始化段落表失败: {e}")
        finally:
            conn.close()

    def save_segments(self, koubei_id: str, segments: List[Dict[str, Any]]) -> int:
        """
        批量保存段落到数据库（支持父子关系）

        Args:
            koubei_id: 口碑ID
            segments: 段落列表（可包含筛查结果字段和parent_segment_id）

        Returns:
            保存的段落数量
        """
        if not segments:
            return 0

        # 确保段落表存在
        self.init_segments_table()

        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            saved_count = 0
            parent_id_map = {}  # 用于记录父段落的数据库ID

            # 第一遍：先保存父段落（is_sub_segment=False或未设置）
            for segment in segments:
                if not segment.get('is_sub_segment', False):
                    matched_keywords = segment.get('matched_keywords', [])
                    if isinstance(matched_keywords, list):
                        import json
                        matched_keywords_json = json.dumps(matched_keywords, ensure_ascii=False)
                    else:
                        matched_keywords_json = str(matched_keywords) if matched_keywords else None

                    cursor.execute("""
                        INSERT INTO owner_review_segments (
                            koubei_id, segment_type, content,
                            score, order_index, parent_segment_id, created_at,
                            is_sub_segment,
                            is_relevant, relevance_level, matched_keywords,
                            match_count, filter_reason
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        segment['koubei_id'],
                        segment['segment_type'],
                        segment['content'],
                        segment['score'],
                        segment['order_index'],
                        segment.get('parent_segment_id'),  # 父段落ID（通常为None）
                        segment['created_at'],
                        # 子段落标记
                        0,  # 父段落
                        # 筛查结果字段
                        segment.get('is_relevant', 1),
                        segment.get('relevance_level', '中'),
                        matched_keywords_json,
                        segment.get('match_count', 0),
                        segment.get('filter_reason')
                    ))

                    # 记录数据库生成的segment_id
                    parent_id_map[segment['order_index']] = cursor.lastrowid
                    saved_count += 1

            # 第二遍：保存子段落（is_sub_segment=True）
            for segment in segments:
                if segment.get('is_sub_segment', False):
                    matched_keywords = segment.get('matched_keywords', [])
                    if isinstance(matched_keywords, list):
                        import json
                        matched_keywords_json = json.dumps(matched_keywords, ensure_ascii=False)
                    else:
                        matched_keywords_json = str(matched_keywords) if matched_keywords else None

                    # 从order_index推断父段落（如1.1的父段落是1.0）
                    parent_order_index = int(segment['order_index'])  # 1.1 -> 1
                    parent_segment_id = parent_id_map.get(parent_order_index)

                    cursor.execute("""
                        INSERT INTO owner_review_segments (
                            koubei_id, segment_type, content,
                            score, order_index, parent_segment_id, created_at,
                            is_sub_segment,
                            is_relevant, relevance_level, matched_keywords,
                            match_count, filter_reason
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        segment['koubei_id'],
                        segment['segment_type'],
                        segment['content'],
                        segment['score'],
                        segment['order_index'],
                        parent_segment_id,  # 设置父段落ID
                        segment['created_at'],
                        # 子段落标记
                        1,  # 子段落
                        # 筛查结果字段
                        segment.get('is_relevant', 1),
                        segment.get('relevance_level', '中'),
                        matched_keywords_json,
                        segment.get('match_count', 0),
                        segment.get('filter_reason')
                    ))
                    saved_count += 1

            conn.commit()
            return saved_count

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] 保存段落失败: {e}")
            return 0

        finally:
            conn.close()

    def get_segments_by_koubei_id(self, koubei_id: str) -> List[Dict[str, Any]]:
        """
        根据口碑ID获取段落列表

        Args:
            koubei_id: 口碑ID

        Returns:
            段落列表
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT segment_id, koubei_id, segment_type,
                       content, score, order_index, created_at
                FROM owner_review_segments
                WHERE koubei_id = ?
                ORDER BY order_index ASC
            """, (koubei_id,))

            rows = cursor.fetchall()
            return [dict(row) for row in rows]

        finally:
            conn.close()

    def get_all_segments(self, channel: str = None, limit: int = None) -> List[Dict[str, Any]]:
        """
        获取所有段落（可按渠道过滤）

        Args:
            channel: 渠道过滤（可选）
            limit: 限制返回数量（可选）

        Returns:
            段落列表
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            query = """
                SELECT s.segment_id, s.koubei_id, s.segment_type,
                       s.content, s.score, s.order_index, r.channel, r.title
                FROM owner_review_segments s
                LEFT JOIN owner_reviews r ON s.koubei_id = r.koubei_id
                WHERE 1=1
            """
            params = []

            if channel:
                query += " AND r.channel = ?"
                params.append(channel)

            query += " ORDER BY s.created_at DESC"

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

        finally:
            conn.close()

    def get_segment_statistics(self) -> Dict[str, Any]:
        """
        获取段落统计信息

        Returns:
            统计信息字典
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 总段落数
            cursor.execute("SELECT COUNT(*) as total FROM owner_review_segments")
            total = cursor.fetchone()["total"]

            # 按类型统计（Top 10）
            cursor.execute("""
                SELECT segment_type, COUNT(*) as count
                FROM owner_review_segments
                GROUP BY segment_type
                ORDER BY count DESC
                LIMIT 10
            """)
            by_type = {row["segment_type"]: row["count"] for row in cursor.fetchall()}

            return {
                "total": total,
                "by_type": by_type
            }

        finally:
            conn.close()

    def delete_segments(self, koubei_id: str) -> int:
        """
        删除指定口碑的所有段落

        Args:
            koubei_id: 口碑ID

        Returns:
            删除的段落数量
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("DELETE FROM owner_review_segments WHERE koubei_id = ?", (koubei_id,))
            conn.commit()
            return cursor.rowcount

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] 删除段落失败: {e}")
            return 0

        finally:
            conn.close()

    # ==================== 阶段五：游客评论管理 ====================

    def init_tourist_comments_table(self):
        """
        初始化游客评论表（如果不存在）

        表结构：tourist_comments
        - comment_id: 评论ID（主键）
        - koubei_id: 关联的口碑ID
        - channel: 渠道
        - user_id: 用户ID
        - user_name: 用户名
        - user_url: 用户URL
        - user_avatar: 用户头像URL
        - content: 评论内容
        - zan_count: 点赞数
        - reply_id: 回复ID
        - publish_time: 发布时间
        - crawl_time: 爬取时间
        - order_index: 评论顺序
        - created_at: 创建时间
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS tourist_comments (
                    comment_id TEXT PRIMARY KEY,
                    koubei_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    parent_comment_id TEXT,
                    depth INTEGER DEFAULT 0,
                    user_id TEXT,
                    user_name TEXT,
                    user_url TEXT,
                    user_avatar TEXT,
                    content TEXT NOT NULL,
                    content_with_context TEXT,
                    zan_count INTEGER DEFAULT 0,
                    reply_id TEXT,
                    publish_time TEXT,
                    crawl_time TEXT,
                    order_index INTEGER NOT NULL,
                    created_at TEXT,
                    FOREIGN KEY (koubei_id) REFERENCES owner_reviews(koubei_id),
                    FOREIGN KEY (parent_comment_id) REFERENCES tourist_comments(comment_id)
                )
            """)
            conn.commit()
            print("[ETL DB] 游客评论表已初始化")

        except Exception as e:
            print(f"[ETL DB] 初始化游客评论表失败: {e}")
        finally:
            conn.close()

    def save_tourist_comment(self, data: Dict[str, Any]) -> bool:
        """
        保存单条游客评论

        Args:
            data: 评论数据字典

        Returns:
            True if 保存成功
        """
        # 确保表存在
        self.init_tourist_comments_table()

        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT OR REPLACE INTO tourist_comments (
                    comment_id, koubei_id, channel, parent_comment_id, depth,
                    user_id, user_name, user_url, user_avatar,
                    content, content_with_context, zan_count, reply_id,
                    publish_time, crawl_time, order_index, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data.get('comment_id'),
                data.get('koubei_id'),
                data.get('channel'),
                data.get('parent_comment_id'),
                data.get('depth', 0),
                data.get('user_id'),
                data.get('user_name'),
                data.get('user_url'),
                data.get('user_avatar'),
                data.get('content'),
                data.get('content_with_context'),
                data.get('zan_count', 0),
                data.get('reply_id'),
                data.get('publish_time'),
                data.get('crawl_time'),
                data.get('order_index'),
                data.get('created_at', datetime.now().isoformat())
            ))

            conn.commit()
            print(f"[ETL DB] [OK] 游客评论保存成功: {data.get('comment_id')}, koubei_id: {data.get('koubei_id')}")
            return True

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] [FAIL] 保存游客评论失败: {e}")
            print(f"[ETL DB]   comment_id: {data.get('comment_id')}")
            print(f"[ETL DB]   koubei_id: {data.get('koubei_id')}")
            print(f"[ETL DB]   channel: {data.get('channel')}")
            import traceback
            print(f"[ETL DB]   异常详情: {traceback.format_exc()}")
            return False

        finally:
            conn.close()

    def batch_save_tourist_comments(self, comments: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        批量保存游客评论

        Args:
            comments: 评论列表

        Returns:
            {
                "success": 成功数量,
                "failed": 失败数量
            }
        """
        success = 0
        failed = 0

        print(f"[ETL DB] 开始批量保存游客评论，总数: {len(comments)}")

        for comment in comments:
            if self.save_tourist_comment(comment):
                success += 1
            else:
                failed += 1

        print(f"[ETL DB] 批量保存游客评论完成: 成功{success}, 失败{failed}")

        return {
            "success": success,
            "failed": failed
        }

    def get_tourist_comments(self, koubei_id: str = None,
                           channel: str = None, limit: int = None) -> List[Dict[str, Any]]:
        """
        获取游客评论列表

        Args:
            koubei_id: 口碑ID过滤（可选）
            channel: 渠道过滤（可选）
            limit: 限制数量（可选）

        Returns:
            评论列表
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            query = "SELECT * FROM tourist_comments WHERE 1=1"
            params = []

            if koubei_id:
                query += " AND koubei_id = ?"
                params.append(koubei_id)

            if channel:
                query += " AND channel = ?"
                params.append(channel)

            query += " ORDER BY order_index ASC"

            if limit:
                query += " LIMIT ?"
                params.append(limit)

            cursor.execute(query, params)
            rows = cursor.fetchall()

            return [dict(row) for row in rows]

        finally:
            conn.close()

    def get_tourist_comment_statistics(self) -> Dict[str, Any]:
        """
        获取游客评论统计信息

        Returns:
            统计信息字典
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 总评论数
            cursor.execute("SELECT COUNT(*) as total FROM tourist_comments")
            total = cursor.fetchone()["total"]

            # 按渠道统计
            cursor.execute("""
                SELECT channel, COUNT(*) as count
                FROM tourist_comments
                GROUP BY channel
            """)
            by_channel = {row["channel"]: row["count"] for row in cursor.fetchall()}

            # 按日期统计（最近7天）
            cursor.execute("""
                SELECT DATE(publish_time) as date, COUNT(*) as count
                FROM tourist_comments
                WHERE publish_time >= datetime('now', '-7 days')
                GROUP BY DATE(publish_time)
                ORDER BY date DESC
            """)
            by_date = {row["date"]: row["count"] for row in cursor.fetchall()}

            # 平均点赞数
            cursor.execute("SELECT AVG(zan_count) as avg_zan FROM tourist_comments")
            avg_zan = cursor.fetchone()["avg_zan"] or 0

            return {
                "total": total,
                "by_channel": by_channel,
                "by_date": by_date,
                "avg_zan": round(avg_zan, 2)
            }

        finally:
            conn.close()

    def delete_tourist_comments(self, koubei_id: str) -> int:
        """
        删除指定口碑的所有游客评论

        Args:
            koubei_id: 口碑ID

        Returns:
            删除的评论数量
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("DELETE FROM tourist_comments WHERE koubei_id = ?", (koubei_id,))
            conn.commit()
            return cursor.rowcount

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] 删除游客评论失败: {e}")
            return 0

        finally:
            conn.close()

    def delete_owner_review(self, koubei_id: str) -> bool:
        """
        删除车主口碑及其关联的数据（段落+游客评论）

        Args:
            koubei_id: 口碑ID

        Returns:
            True if deleted, False otherwise
        """
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            # 先删除关联的段落
            self.delete_segments(koubei_id)

            # 删除关联的游客评论
            self.delete_tourist_comments(koubei_id)

            # 再删除口碑记录
            cursor.execute("DELETE FROM owner_reviews WHERE koubei_id = ?", (koubei_id,))
            conn.commit()

            return cursor.rowcount > 0

        except Exception as e:
            conn.rollback()
            print(f"[ETL DB] 删除失败: {e}")
            return False

        finally:
            conn.close()


# 使用示例
if __name__ == "__main__":
    import sys

    print("=" * 50)
    print("测试ETL数据库管理器")
    print("=" * 50)

    # 创建数据库管理器
    db = ETLDatabaseManager()

    # 测试数据
    test_data = {
        "koubei_id": "test_001",
        "channel": "autohome",
        "title": "测试标题",
        "author": "测试作者",
        "contents": "测试内容",
        "publish_time": "2026-02-02",
        "average_score": 4.5,
        "car_name": "测试车型",
        "spec_name": "2025款 测试版",
        "buy_price": "20.00万",
        "buy_place": "北京",
        "bought_date": "2025-01",
        "location": "北京",
        "crawl_time": "2026-02-02 14:00:00"
    }

    # 保存测试
    print("\n1. 保存测试数据...")
    try:
        record_id = db.save_owner_review(test_data)
        print(f"[OK] 保存成功，ID: {record_id}")
    except Exception as e:
        print(f"[FAIL] 保存失败: {e}")
        sys.exit(1)

    # 查询测试
    print("\n2. 查询测试数据...")
    result = db.get_owner_review("test_001")
    if result:
        print(f"[OK] 查询成功: {result['title']}")
    else:
        print("[FAIL] 查询失败")

    # 统计测试
    print("\n3. 统计信息...")
    stats = db.get_statistics()
    print(f"总数: {stats['total']}")
    print(f"按渠道: {stats['by_channel']}")

    # 清理测试数据
    print("\n4. 清理测试数据...")
    if db.delete_owner_review("test_001"):
        print("[OK] 删除成功")
    else:
        print("[FAIL] 删除失败")

    print("\n测试完成！")
