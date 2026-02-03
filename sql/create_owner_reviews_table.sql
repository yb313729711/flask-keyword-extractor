-- ============================================
-- 汽车口碑分析系统 - 车主口碑主表
-- 版本: v1.0
-- 创建时间: 2026-02-02
-- ============================================

-- 删除旧表（如果存在）
DROP TABLE IF EXISTS owner_reviews;

-- 创建车主口碑主表
CREATE TABLE owner_reviews (
    -- 主键
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- 业务主键（来自JSON）
    koubei_id TEXT NOT NULL UNIQUE,

    -- 渠道信息
    channel TEXT NOT NULL,

    -- 主参数（Rule C-1提取）
    title TEXT,
    author TEXT,
    contents TEXT,
    publish_time TEXT,
    average_score REAL,
    car_name TEXT,
    spec_name TEXT,
    buy_price TEXT,
    buy_place TEXT,
    bought_date TEXT,
    location TEXT,

    -- 扩展字段
    distance TEXT,
    car_ownership_period TEXT,
    dealer_name TEXT,

    -- 元数据
    crawl_time TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 创建索引
CREATE INDEX idx_koubei_id ON owner_reviews(koubei_id);
CREATE INDEX idx_channel ON owner_reviews(channel);
CREATE INDEX idx_publish_time ON owner_reviews(publish_time);
CREATE INDEX idx_created_at ON owner_reviews(created_at);

-- 添加注释
-- SQLite不支持COMMENT，这里用PRAGMA说明
PRAGMA table_info(owner_reviews);
