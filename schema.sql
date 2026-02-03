-- ============================================================
-- 汽车评论数据仓库 - 表结构创建脚本
-- 数据库：car_analysis_dw
-- 版本：1.0
-- 创建日期：2026-01-29
-- ============================================================

-- ============================================================
-- 1. 维度表：车型维度表
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_car_models (
    car_model_id           INT PRIMARY KEY AUTO_INCREMENT COMMENT '车型ID',
    car_model_name         VARCHAR(100) NOT NULL COMMENT '车型名称',
    car_brand              VARCHAR(50) COMMENT '品牌',
    car_series             VARCHAR(50) COMMENT '车系',
    car_category           VARCHAR(50) COMMENT '级别（小型SUV/紧凑型SUV等）',

    INDEX idx_model_name (car_model_name),
    INDEX idx_brand (car_brand)
) COMMENT='车型维度表';

-- ============================================================
-- 2. 维度表：数据源维度表
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_data_sources (
    data_source_id         INT PRIMARY KEY AUTO_INCREMENT COMMENT '数据源ID',
    source_name            VARCHAR(50) NOT NULL COMMENT '数据源名称（汽车之家/懂车帝等）',
    source_type            VARCHAR(20) COMMENT '数据源类型（web/api/file）',
    source_url             VARCHAR(500) COMMENT '数据源URL',

    INDEX idx_source_name (source_name)
) COMMENT='数据源维度表';

-- ============================================================
-- 3. 事实表：评论提取事实表
-- ============================================================
CREATE TABLE IF NOT EXISTS fact_car_comments (
    -- 主键
    comment_id              BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '评论ID',

    -- 外键（关联维度表）
    car_model_id           INT COMMENT '车型ID',
    data_source_id         INT COMMENT '数据源ID',

    -- 原始数据
    original_content       TEXT COMMENT '原始评论内容',
    original_content_clean TEXT COMMENT '清理后的评论内容（移除\\n等）',
    comment_date           DATE COMMENT '评论日期',
    comment_url            VARCHAR(500) COMMENT '评论来源URL',

    -- 提取信息
    extraction_time        DATETIME COMMENT '提取时间',
    data_type              VARCHAR(20) COMMENT '数据类型：owner/visitor',
    segment_count          INT COMMENT '分段数量',
    keyword_count          INT COMMENT '关键词总数',

    -- 元数据
    created_at             DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at             DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_car_model (car_model_id),
    INDEX idx_data_source (data_source_id),
    INDEX idx_extraction_time (extraction_time),
    INDEX idx_comment_date (comment_date),
    INDEX idx_data_type (data_type),

    FOREIGN KEY (car_model_id) REFERENCES dim_car_models(car_model_id),
    FOREIGN KEY (data_source_id) REFERENCES dim_data_sources(data_source_id)
) COMMENT='汽车评论提取事实表';

-- ============================================================
-- 4. 维度表：段落维度表
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_comment_segments (
    -- 主键
    segment_id             BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '段落ID',

    -- 外键（关联事实表）
    comment_id             BIGINT NOT NULL COMMENT '评论ID',

    -- 段落信息
    segment_index          INT NOT NULL COMMENT '段落序号（从1开始）',
    segment_text           TEXT COMMENT '段落原始文本',
    segment_text_clean     TEXT COMMENT '清理后的段落文本',
    start_position         INT COMMENT '在原评论中的起始位置',
    end_position           INT COMMENT '在原评论中的结束位置',

    -- 提取结果
    extracted_keyword_count INT COMMENT '该段落提取的关键词数量',

    -- 元数据
    created_at             DATETIME DEFAULT CURRENT_TIMESTAMP,

    UNIQUE KEY uk_comment_segment (comment_id, segment_index),
    INDEX idx_comment_id (comment_id),
    FOREIGN KEY (comment_id) REFERENCES fact_car_comments(comment_id) ON DELETE CASCADE
) COMMENT='评论段落维度表';

-- ============================================================
-- 5. 维度表：关键词维度表
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_extracted_keywords (
    -- 主键
    keyword_id             BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '关键词ID',

    -- 外键（关联段落表）
    segment_id             BIGINT NOT NULL COMMENT '段落ID',
    comment_id             BIGINT NOT NULL COMMENT '评论ID（冗余字段，优化查询）',

    -- 关键词四段式结构
    keyword_object         VARCHAR(50) COMMENT '对象（外观/内饰/空间等）',
    keyword_attribute      VARCHAR(50) COMMENT '属性（设计/材质/大小等）',
    keyword_evaluation     VARCHAR(50) COMMENT '评价（漂亮/好/差等）',
    keyword_sentiment      VARCHAR(20) COMMENT '正负面情绪（正面/负面/中性）',

    -- 验证信息
    is_validated           BOOLEAN DEFAULT FALSE COMMENT '是否已验证',
    validation_result      BOOLEAN COMMENT '验证结果：true=正确，false=错误',
    validated_at           DATETIME COMMENT '验证时间',
    validator_id           INT COMMENT '验证人ID',

    -- 元数据
    created_at             DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at             DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    INDEX idx_segment_id (segment_id),
    INDEX idx_comment_id (comment_id),
    INDEX idx_object (keyword_object),
    INDEX idx_sentiment (keyword_sentiment),
    INDEX idx_validation_result (validation_result),
    INDEX idx_validated (is_validated),

    FOREIGN KEY (segment_id) REFERENCES dim_comment_segments(segment_id) ON DELETE CASCADE,
    FOREIGN KEY (comment_id) REFERENCES fact_car_comments(comment_id) ON DELETE CASCADE
) COMMENT='提取关键词维度表';

-- ============================================================
-- 6. 配置表：ETL清洗规则
-- ============================================================
CREATE TABLE IF NOT EXISTS config_etl_rules (
    rule_id            INT PRIMARY KEY AUTO_INCREMENT COMMENT '规则ID',
    rule_name          VARCHAR(100) NOT NULL COMMENT '规则名称',
    rule_type          VARCHAR(50) COMMENT '规则类型：cleaning/validation/transformation',
    rule_pattern       VARCHAR(500) COMMENT '匹配模式（正则表达式）',
    rule_replacement   VARCHAR(500) COMMENT '替换内容',
    rule_description   TEXT COMMENT '规则说明',
    rule_order         INT COMMENT '执行顺序',
    is_active          BOOLEAN DEFAULT TRUE COMMENT '是否启用',
    created_at         DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at         DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_rule_type (rule_type),
    INDEX idx_rule_order (rule_order),
    INDEX idx_is_active (is_active)
) COMMENT='ETL清洗规则配置表';

-- ============================================================
-- 7. 插入初始数据
-- ============================================================

-- 插入车型示例数据
INSERT INTO dim_car_models (car_model_name, car_brand, car_series, car_category) VALUES
('比亚迪元PLUS', '比亚迪', '元系列', '小型SUV'),
('吉利缤越', '吉利', '缤越', '小型SUV'),
('长安CS35 PLUS', '长安', 'CS系列', '小型SUV')
ON DUPLICATE KEY UPDATE car_model_name = VALUES(car_model_name);

-- 插入数据源示例数据
INSERT INTO dim_data_sources (source_name, source_type, source_url) VALUES
('汽车之家', 'web', 'https://www.autohome.com.cn'),
('懂车帝', 'web', 'https://www.dongchedi.com')
ON DUPLICATE KEY UPDATE source_name = VALUES(source_name);

-- 插入ETL清洗规则
INSERT INTO config_etl_rules (rule_name, rule_type, rule_pattern, rule_replacement, rule_description, rule_order, is_active) VALUES
('移除换行符', 'cleaning', '\\\\n', '', '移除文本中的\\n换行符', 1, TRUE),
('移除多余空格', 'cleaning', '  ', ' ', '将连续两个空格替换为一个', 2, TRUE),
('移除制表符', 'cleaning', '\\\\t', ' ', '将制表符替换为空格', 3, TRUE),
('移除特殊字符', 'cleaning', '[\\x00-\\x08\\x0B\\x0C\\x0E-\\x1F]', '', '移除不可见控制字符', 4, TRUE)
ON DUPLICATE KEY UPDATE rule_name = VALUES(rule_name);
