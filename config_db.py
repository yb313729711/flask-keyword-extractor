# -*- coding: utf-8 -*-
"""
数据库配置
"""

import os

# MySQL数据库配置
MYSQL_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'your_password',  # 请修改为实际密码
    'database': 'car_analysis_dw',
    'charset': 'utf8mb4',
    'autocommit': False
}

# SQLite数据库配置（主要方案）
# 项目根目录的 data/database/car_analysis.db
SQLITE_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'database', 'car_analysis.db')

# 数据表前缀
TABLE_PREFIX = 'dim_'
FACT_TABLE_PREFIX = 'fact_'
