# -*- coding: utf-8 -*-
"""创建SQLite数据库"""
import sqlite3
import os

db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'database', 'car_analysis.db')

# 创建数据库和表
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 创建表结构
cursor.execute("""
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

cursor.execute("""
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

cursor.execute("""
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

# 创建索引
cursor.execute("CREATE INDEX IF NOT EXISTS idx_segment_comment ON dim_comment_segments(comment_id)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_keyword_segment ON dim_extracted_keywords(segment_id)")
cursor.execute("CREATE INDEX IF NOT EXISTS idx_keyword_comment ON dim_extracted_keywords(comment_id)")

conn.commit()
conn.close()

print(f"SQLite database created successfully!")
print(f"Location: {os.path.abspath(db_path)}")
