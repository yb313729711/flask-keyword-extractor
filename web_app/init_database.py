# -*- coding: utf-8 -*-
"""
数据库初始化脚本
用于创建数据库、表结构和初始数据
"""

import mysql.connector
from mysql.connector import Error
import sys

# 数据库配置
DB_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'your_password',  # 请修改为实际密码
    'charset': 'utf8mb4'
}

DB_NAME = 'car_analysis_dw'


def create_database():
    """创建数据库"""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        print(f"[OK] Database '{DB_NAME}' created successfully")
        cursor.close()
        conn.close()
        return True
    except Error as e:
        print(f"[ERROR] Failed to create database: {e}")
        return False


def execute_schema_sql():
    """执行schema.sql创建表结构"""
    try:
        # 连接到数据库
        config = DB_CONFIG.copy()
        config['database'] = DB_NAME
        conn = mysql.connector.connect(**config)
        cursor = conn.cursor()

        # 读取schema.sql文件
        with open('schema.sql', 'r', encoding='utf-8') as f:
            sql_script = f.read()

        # 分割SQL语句（以分号分隔）
        statements = []
        current_statement = []
        for line in sql_script.split('\n'):
            line = line.strip()
            # 跳过注释和空行
            if not line or line.startswith('--'):
                continue
            current_statement.append(line)
            if line.endswith(';'):
                statements.append(' '.join(current_statement))
                current_statement = []

        # 执行SQL语句
        for statement in statements:
            try:
                cursor.execute(statement)
            except Error as e:
                # 如果是表已存在的错误，可以忽略
                if 'already exists' not in str(e):
                    print(f"[WARNING] Error executing SQL: {e}")
                    print(f"   SQL: {statement[:100]}...")

        conn.commit()
        print(f"[OK] Table structure created successfully")
        cursor.close()
        conn.close()
        return True

    except Error as e:
        print(f"[ERROR] Failed to create table structure: {e}")
        return False
    except FileNotFoundError:
        print(f"[ERROR] schema.sql file not found")
        return False


def verify_tables():
    """验证表是否创建成功"""
    try:
        config = DB_CONFIG.copy()
        config['database'] = DB_NAME
        conn = mysql.connector.connect(**config)
        cursor = conn.cursor()

        # 查询所有表
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()

        print(f"\n[INFO] Tables created ({len(tables)} total):")
        for table in tables:
            print(f"   - {table[0]}")

        cursor.close()
        conn.close()
        return True

    except Error as e:
        print(f"[ERROR] Failed to verify tables: {e}")
        return False


def main():
    """主函数"""
    print("=" * 70)
    print("Car Comment Data Warehouse - Database Initialization")
    print("=" * 70)

    # 步骤1：创建数据库
    print("\nStep 1: Creating database...")
    if not create_database():
        print("[ERROR] Initialization failed, please check database configuration")
        sys.exit(1)

    # 步骤2：创建表结构
    print("\nStep 2: Creating table structure...")
    if not execute_schema_sql():
        print("[ERROR] Initialization failed, please check schema.sql file")
        sys.exit(1)

    # 步骤3：验证表
    print("\nStep 3: Verifying tables...")
    if not verify_tables():
        print("[ERROR] Initialization failed, table verification failed")
        sys.exit(1)

    print("\n" + "=" * 70)
    print("[SUCCESS] Database initialization completed!")
    print("=" * 70)
    print(f"\nDatabase name: {DB_NAME}")
    print(f"Database host: {DB_CONFIG['host']}:{DB_CONFIG['port']}")
    print("\nNext steps:")
    print("1. Update database password in config_db.py")
    print("2. Restart Flask application")
    print("3. Start using the system\n")


if __name__ == '__main__':
    # 检查密码是否已修改
    if DB_CONFIG['password'] == 'your_password':
        print("[WARNING] Please modify the database password in the script first!")
        password = input("Enter MySQL root password: ")
        if password:
            DB_CONFIG['password'] = password
        else:
            print("[ERROR] Password cannot be empty")
            sys.exit(1)

    main()
