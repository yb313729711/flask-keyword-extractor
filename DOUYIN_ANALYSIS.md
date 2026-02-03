# 抖音（Douyin）渠道数据适配性评估报告

## 一、抖音JSON数据结构分析

### 1.1 主数据结构
```json
{
  "videoId": "7598568512081449701",        // 视频ID（对应口碑ID）
  "title": "至境E7，内饰外观部分揭晓...",   // 视频标题（唯一文本内容）
  "videoUrl": "https://www.douyin.com/video/7598568512081449701",  // 原文链接
  "coverUrl": "...",                        // 封面图URL
  "playCount": 0,                           // 播放量
  "likeCount": 53,                          // 点赞数
  "commentCount": 80,                       // 评论数
  "shareCount": 12,                         // 分享数
  "duration": 95,                           // 视频时长（秒）
  "author": {
    "userId": "380891072565114",            // 作者ID
    "nickname": "冀州牧的车🚗",             // 作者昵称
    "avatarUrl": "..."                      // 头像URL
  },
  "createTime": 1769179601,                 // 创建时间（Unix时间戳）
  "comments": [...],                        // 评论数组
  "commentsFetched": 30,                    // 获取的评论数
  "fetchTime": "2026-01-26T01:14:58.823Z"  // 抓取时间
}
```

### 1.2 评论数据结构
```json
{
  "commentId": "7599446284567806783",       // 评论ID
  "content": "超过19提特斯拉[抠鼻]",         // 评论内容
  "user": {
    "userId": "62740418741",                // 用户ID
    "nickname": "琨岚",                     // 用户昵称
    "avatarUrl": "..."                      // 用户头像
  },
  "likeCount": 0,                           // 点赞数
  "replyCount": 0,                          // 回复数
  "createTime": 1769383976,                 // 创建时间（Unix时间戳）
  "isAuthorLiked": false,                   // 是否被作者点赞
  "ipLocation": "山东",                      // IP归属地
  "replies": [...]                          // 回复数组（嵌套结构）
}
```

### 1.3 回复数据结构（replies数组）
```json
{
  "commentId": "7599431744589218618",
  "content": "[赞]",
  "user": { ... },
  "likeCount": 0,
  "createTime": 1769380590,
  "ipLocation": "河北"
}
```

**注意**: 回复对象中**没有**`replyCount`和`replies`字段，说明抖音仅支持两级评论（评论+回复，不再有更深层的回复）。

---

## 二、与当前ETL流程的适配性评估

### 2.1 阶段一：主参数提取（etl_extractor.py）

#### ✅ **高度适配** - 字段映射关系清晰

| 抖音字段 | 对应数据库字段 | 适配性 | 备注 |
|---------|--------------|--------|------|
| videoId | koubei_id | ✅ 完美 | 直接映射 |
| videoUrl | source_url | ✅ 完美 | 已有完整链接 |
| author.nickname | author | ✅ 完美 | 直接映射 |
| author.userId | user_id | ✅ 完美 | 可保存为额外字段 |
| createTime | publish_time | ⚠️ 需转换 | Unix时间戳 → ISO格式 |
| fetchTime | crawl_time | ✅ 完美 | ISO格式，直接使用 |
| title | contents | ⚠️ 部分适配 | 唯一文本，但非结构化口碑 |
| playCount/likeCount | - | ❌ 无对应 | 需新增字段或舍弃 |

#### ❌ **缺失字段**
- `average_score`: 抖音无评分系统
- `car_name`: 无车型信息
- `spec_name`: 无型号信息
- `buy_price`: 无购买价格
- `buy_place`: 无购买地点
- `bought_date`: 无购买时间
- `location`: 无定位（有评论的ipLocation，但不属于视频本身）

#### 💡 **实现建议**
```python
def _extract_douyin(self, data: Dict[str, Any]) -> Dict[str, Any]:
    video_id = data.get("videoId")
    source_url = data.get("videoUrl")

    # Unix时间戳转ISO格式
    create_time = data.get("createTime")
    publish_time = datetime.fromtimestamp(create_time).isoformat() if create_time else None

    return {
        "koubei_id": video_id,
        "channel": "douyin",
        "title": data.get("title", ""),
        "author": data.get("author", {}).get("nickname", ""),
        "contents": data.get("title", ""),  # 标题作为唯一内容
        "publish_time": publish_time,
        "average_score": None,  # 抖音无评分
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
        "raw_content": data.get("title", ""),  # 保留原始标题
        "comments_data": data.get("comments", []),  # 原始评论数据

        # 抖音特有字段
        "play_count": data.get("playCount", 0),
        "like_count": data.get("likeCount", 0),
        "comment_count": data.get("commentCount", 0),
        "share_count": data.get("shareCount", 0),
        "duration": data.get("duration", 0)
    }
```

---

### 2.2 阶段二：段落提取（etl_segment_extractor.py）

#### ❌ **不适配** - 根本性差异

| 维度 | 汽车之家/懂车帝 | 抖音 | 适配性 |
|------|---------------|------|--------|
| 内容形式 | 长文本口碑（几百到几千字） | 短视频标题（几十字） | ❌ 完全不同 |
| 内容结构 | 结构化（【标签】内容） | 无结构 | ❌ 无法解析 |
| 段落数量 | 5-15个段落 | 1个标题 | ❌ 无法拆分 |
| 内容深度 | 详细评价（空间、动力等） | 简短描述 | ❌ 深度不足 |

#### 💡 **处理方案**

**方案A：跳过段落提取（推荐）**
```python
def extract_segments(self, contents: str, koubei_id: str,
                     channel: str = None, raw_content: str = None):
    # 抖音：跳过段落提取
    if channel == "douyin":
        return []  # 返回空数组，不保存段落数据
```

**方案B：标题作为单个段落**
```python
if channel == "douyin" and raw_content:
    # 将标题作为单个"综合评价"段落
    return [{
        "segment_type": "视频介绍",
        "content": raw_content,
        "score": None,
        "order_index": 1,
        "koubei_id": koubei_id,
        "created_at": datetime.now().isoformat(),
        "is_sub_segment": False
    }]
```

**推荐**: 方案A，因为抖音的数据价值主要体现在评论，而非视频标题。

---

### 2.3 阶段五：游客评论提取（etl_tourist_extractor.py）

#### ✅ **高度适配** - 仅需字段映射

| 抖音字段 | 数据库字段 | 汽车之家字段 | 懂车帝字段 | 适配性 |
|---------|-----------|-------------|-----------|--------|
| commentId | comment_id | reply_id | comment_id | ✅ 需映射 |
| videoId | koubei_id | koubei_id | review_id | ✅ 需映射 |
| content | content | content | text | ✅ 直接映射 |
| createTime | publish_time | time | create_time_str | ⚠️ 时间戳需转换 |
| user.nickname | user_name | user_name | user_name | ✅ 直接映射 |
| user.userId | user_id | user_id | user_id | ✅ 直接映射 |
| likeCount | zan_count | zan_count | digg_count | ✅ 直接映射 |
| ipLocation | - | - | - | ⚠️ 需新增字段 |
| replies | - | - | replies | ✅ 已支持嵌套 |

#### 💡 **实现建议**

在`etl_tourist_extractor.py`中添加抖音字段映射：

```python
def _parse_comment(self, comment_item: Dict[str, Any],
                  koubei_id: str, order_index: int,
                  channel: str, parent_id: str = None,
                  depth: int = 0, content_with_context: str = None):
    # 根据渠道映射字段名
    if channel == "douyin":
        content = comment_item.get('content', '').strip()
        time_str = comment_item.get('createTime')  # Unix时间戳
        reply_id_field = comment_item.get('commentId', order_index)
        zan_count = comment_item.get('likeCount', 0)

        # Unix时间戳转ISO格式
        if time_str:
            parsed_time = datetime.fromtimestamp(time_str).isoformat()
        else:
            parsed_time = datetime.now().isoformat()
    elif channel == "dongchedi":
        # 懂车帝字段映射
        ...
    else:
        # 汽车之家字段映射
        ...
```

#### ✅ **嵌套结构支持**
- 抖音的`replies`结构与当前系统兼容
- 已支持递归提取
- 仅两层深度（评论+回复）

---

## 三、总体适配性评分

| ETL阶段 | 适配性 | 评分 | 说明 |
|---------|--------|------|------|
| **阶段一：主参数提取** | ✅ 高度适配 | ⭐⭐⭐⭐☆ | 字段映射清晰，仅需时间戳转换 |
| **阶段二：段落提取** | ❌ 不适配 | ⭐☆☆☆☆☆ | 无结构化内容，建议跳过 |
| **阶段五：游客评论提取** | ✅ 高度适配 | ⭐⭐⭐⭐⭐ | 字段映射简单，嵌套结构已支持 |
| **总体评分** | ✅ 中度适配 | ⭐⭐⭐☆☆ | 评论数据价值高，主参数可适配，段落不适配 |

---

## 四、实现优先级建议

### 4.1 必须实现（P0）
1. ✅ **主参数提取器**：添加`_extract_douyin()`方法
   - 字段映射：videoId→koubei_id, title→contents
   - 时间戳转换：Unix → ISO格式
   - 原文链接：直接使用videoUrl

2. ✅ **游客评论提取器**：添加抖音字段映射
   - content字段：直接映射
   - 时间戳转换：createTime → publish_time
   - 嵌套replies：复用现有逻辑

### 4.2 建议实现（P1）
1. ⚠️ **数据库字段扩展**（可选）
   ```sql
   ALTER TABLE owner_reviews ADD COLUMN play_count INTEGER DEFAULT 0;
   ALTER TABLE owner_reviews ADD COLUMN video_like_count INTEGER DEFAULT 0;
   ALTER TABLE owner_reviews ADD COLUMN video_share_count INTEGER DEFAULT 0;
   ALTER TABLE owner_reviews ADD COLUMN duration INTEGER DEFAULT 0;
   ALTER TABLE tourist_comments ADD COLUMN ip_location TEXT;
   ```

2. ⚠️ **段落提取器**：添加抖音分支
   - 方案A（推荐）：返回空数组，跳过段落提取
   - 方案B：将标题作为单个段落保存

### 4.3 可选实现（P2）
1. 📊 **数据质量标注**
   - 添加`data_source_quality`字段（full/partial/title_only）
   - 区分完整口碑和标题-only数据

2. 📊 **视频元数据保存**
   - 保存duration、playCount等作为扩展字段
   - 用于后续分析和可视化

---

## 五、关键技术实现要点

### 5.1 时间戳处理（重要）
```python
# Unix时间戳 → ISO格式
def _parse_douyin_time(self, timestamp: int) -> str:
    try:
        return datetime.fromtimestamp(timestamp).isoformat()
    except (ValueError, TypeError, OSError):
        return datetime.now().isoformat()
```

### 5.2 唯一ID生成
```python
# 抖音评论ID已经是字符串，直接使用
comment_id = f"{videoId}_c_{commentItem.get('commentId')}"
```

### 5.3 嵌套回复处理
- 复用现有的`_extract_comment_recursive()`方法
- replies数组结构与懂车帝相同
- 无需额外处理

---

## 六、与汽车之家/懂车帝的对比

| 维度 | 汽车之家 | 懂车帝 | 抖音 |
|------|---------|--------|------|
| **数据类型** | 文本口碑 | 文本口碑 | 短视频 |
| **主ID字段** | koubei_id | review_id | videoId |
| **内容字段** | contents（结构化） | content（纯文本） | title（短标题） |
| **评分系统** | ✅ 有（1-5分） | ✅ 有（1-5分） | ❌ 无 |
| **购买信息** | ✅ 有 | ⚠️ 部分 | ❌ 无 |
| **评论ID** | reply_id | comment_id | commentId |
| **评论内容** | content | text | content |
| **评论时间** | time | create_time_str | createTime（时间戳） |
| **嵌套结构** | ❌ 无 | ✅ replies | ✅ replies（仅两层） |
| **段落提取** | ✅ 【标签】格式 | ⚠️ 纯文本拆分 | ❌ 不适用 |
| **关键词提取** | ✅ 基于段落 | ✅ 基于段落 | ❌ 仅基于标题 |

---

## 七、结论与建议

### ✅ **可以接入抖音渠道**
- 主参数提取：字段映射清晰，实现简单
- 游客评论：结构兼容，仅需字段名映射
- 数据价值：评论内容丰富，有价值

### ⚠️ **需要特殊处理**
- **段落提取**：建议跳过，或仅保存标题作为单个段落
- **时间戳**：需要Unix → ISO格式转换
- **数据质量**：标注为"短视频-标题only"类型

### 📋 **实施计划**
1. **第一步**：实现主参数提取器（`_extract_douyin()`）
2. **第二步**：实现游客评论提取（字段映射+时间戳转换）
3. **第三步**：处理段落提取（返回空数组）
4. **第四步**：测试完整ETL流程
5. **第五步**：（可选）扩展数据库字段，保存视频元数据

### 🎯 **预期效果**
- ✅ 能够提取抖音视频的基本信息
- ✅ 能够提取抖音评论及回复
- ✅ 数据能够存储到SQLite数据库
- ✅ 能够导出Excel（评论数据完整，主参数部分完整）
- ⚠️ 段落和关键词数据为空（符合预期）

---

*文档创建时间: 2026-02-02*
*分析对象: 抖音渠道原始JSON数据（文件: 7598568512081449701.json）*
