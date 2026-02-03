# 汽车口碑数据清洗逻辑设计文档

## 概述
本文档记录汽车之家和懂车帝两个渠道的数据清洗逻辑结构设计。

## 一、汽车之家 (Autohome) 渠道

### 1.1 数据文件规范
- **文件命名**: `autohome__"koubei_id"`
- **文件内容**: 车主口碑 + 游客评论（不含评论中的再次回复内容）

### 1.2 车主口碑数据维度（父级）
| 字段名 | 说明 | 备注 |
|--------|------|------|
| koubei_id | 口碑ID | 主键 |
| channel | 渠道 | "autohome" |
| author | 作者 | |
| buy_place | 购买地点 | |
| bought_date | 购买时间 | |
| publish_time | 发布时间 | |
| location | 定位 | |
| average_score | 综合评分 | |
| source_url | 原文链接 | 需要拼接: `https://k.autohome.com.cn/detail/view_` + `show_id` |
| title | 口碑标题 | |
| contents | 口碑正文 | 目前为结构化内容，使用【标签】格式 |
| car_name | 车型 | 目前为null |
| spec_name | 型号 | |

### 1.3 车主口碑内容维度

#### 评分部分（1-5分）
主维度：`score_list`

子维度选项：
1. **空间** - 乘坐空间及载物空间大小
2. **驾驶感受** - 动力大小及操控水平
3. **油耗** - 平均使用油耗或者能耗是否满意
4. **外观** - 外观样式的接受程度
5. **内饰** - 内饰样式及用料做工的满意程度
6. **性价比** - 总体性能和价格满意程度
7. **智能化** - 车机等配置多少及实用性
8. **续航** - 续航多少和电耗大小
9. **价格政策** - 价格政策相关

#### 感受评价部分（不涉及打分）
- **最满意** - 有的数据显示为"新车好评"
- **最不满意** - 有的数据显示为"新车差评"或"新车槽点"

### 1.4 游客评论数据维度（子集）
| 字段名 | 说明 |
|--------|------|
| comments | 全部评论（数组） |
| user_id | 用户ID |
| user_name | 用户名 |
| content | 评论内容 |
| time | 评论时间 |
| reply_id | 评论内容ID |
| koubei_id | 父级口碑ID |

### 1.5 处理规则
- **规则A**: 识别并汇总车主口碑
- **规则B**: 长评论拆分成短段落（四段式结构）
- **规则C-1**: 提取游客评论主参数信息

---

## 二、抖音 (Douyin) 渠道

### 2.1 数据文件规范
- **文件命名**: `douyin_"videoId"`
- **文件内容**: 短视频元数据 + 评论数据（包括嵌套回复）
- **数据特点**: 视频标题短（几十字），评论内容丰富

### 2.2 车主口碑数据维度（父级）
| 字段名 | 说明 | 备注 |
|--------|------|------|
| videoId | 视频ID | 主键（对应autohome的koubei_id） |
| channel | 渠道 | "douyin" |
| author.nickname | 作者昵称 | 对应autohome的author |
| title | 视频标题 | **唯一文本内容**（非结构化口碑） |
| createTime | 发布时间 | Unix时间戳，需转换为ISO格式 |
| videoUrl | 原文链接 | 视频链接 |
| playCount | 播放量 | 抖音特有字段 |
| likeCount | 点赞数 | 抖音特有字段 |
| commentCount | 评论数 | 抖音特有字段 |
| shareCount | 分享数 | 抖音特有字段 |
| duration | 视频时长 | 秒，抖音特有字段 |
| fetchTime | 抓取时间 | ISO格式 |

### 2.3 ⚠️ 段落提取 - **不适配**
**特点**：
- 抖音数据为短视频+标题
- 标题长度通常几十字
- 无结构化内容，无【标签】格式

**处理策略**：
- **跳过段落提取**（返回空数组）
- 不保存段落数据到数据库
- 数据价值主要体现在评论，而非视频标题

### 2.4 游客评论数据维度（子集）
| 字段名 | 说明 | 与autohome字段对应关系 |
|--------|------|----------------------|
| comments | 全部评论（数组） | |
| commentId | 评论ID | ⚠️ 对应autohome的`reply_id` |
| content | 评论内容 | ✅ 对应autohome的`content` |
| createTime | 评论时间 | ⚠️ Unix时间戳，需转换 |
| likeCount | 点赞数 | ✅ 对应autohome的`zan_count` |
| user.userId | 用户ID | ✅ 对应autohome的`user_id` |
| user.nickname | 用户昵称 | ✅ 对应autohome的`user_name` |
| user.avatarUrl | 用户头像 | ✅ 对应autohome的`user_avatar` |
| ipLocation | IP归属地 | ⚠️ 抖音特有字段 |
| replies | 回复内容（评论的下一级） | ⚠️ 嵌套结构，支持两层 |

### 2.5 特殊处理

**时间戳转换**：
```python
# Unix时间戳 → ISO格式
datetime.fromtimestamp(createTime).isoformat()
```

**用户信息提取**：
```python
user_info = comment_item.get('user', {})
user_id = user_info.get('userId')
user_name = user_info.get('nickname')
user_avatar = user_info.get('avatarUrl')
```

### 2.6 处理规则
- **无规则编号**：抖音为短视频平台，数据结构与传统口碑平台完全不同

---

## 三、懂车帝 (Dongchedi) 渠道

### 2.1 数据文件规范
- **文件命名**: `dongchedi_"review_id"`
- **文件内容**: 车主口碑 + 游客评论（包括评论中的再次回复内容）

### 2.2 车主口碑数据维度（父级）
| 字段名 | 说明 | 备注 |
|--------|------|------|
| review_id | 口碑ID | 主键（对应autohome的koubei_id） |
| channel | 渠道 | "dongchedi" |
| user_name | 作者 | （对应autohome的author） |
| buy_place | 购买地点 | null |
| create_time_str | 发布时间 | （对应autohome的publish_time） |
| location | 定位 | |
| total_score | 综合评分 | （对应autohome的average_score） |
| source_url | 原文链接 | 需要拼接: `https://www.dongchedi.com/koubei/` + `review_id` |
| title | 口碑标题 | null |
| content | 口碑正文 | **目前为长文纯文本**（与autohome的结构化内容不同） |
| car_name | 车型 | 目前为null |
| series_name | 型号 | **目前数据"错行"**（数据质量问题） |

### 2.3 车主口碑内容维度

#### 评分部分（1-5分）
字段命名方式：`{维度}_score`

评分维度：
1. **舒适性** (comfort_score) - [雷达图主维度]
2. **外观** (appearance_score) - [雷达图主维度]
3. **配置** (configuration_score) - [雷达图主维度]
4. **操控** (control_score) - [雷达图主维度]
5. **动力** (power_score) - [雷达图主维度]
6. **空间** (space_score) - [雷达图主维度]
7. **内饰** (interiors_score) - [雷达图主维度]
8. **辅助驾驶** (assist_driving_score)
9. **智能座舱** (smart_cockpit_score)
10. **动力操控** (power_control_score)
11. **油耗** (oil_consumption_score)
12. **续航** (continuation_score)
13. **驾驶感受** (driving_score)

#### 感受评价部分（不涉及打分）
- **最满意**
- **最不满意**
- **购车经历**
- **驾驶感受**
- **乘坐体验**
- **保养**
- **油耗**
- **续航**
- **提车价格**

### 2.4 游客评论数据维度（子集）
| 字段名 | 说明 | 与autohome字段对应关系 |
|--------|------|----------------------|
| comments | 全部评论（数组） | |
| user_id | 用户ID | |
| user_name | 用户名 | |
| **text** | 评论内容 | ⚠️ 对应autohome的`content` |
| **create_time_str** | 评论时间 | ⚠️ 对应autohome的`time` |
| **comment_id** | 评论内容ID | ⚠️ 对应autohome的`reply_id` |
| review_id | 父级口碑ID | 对应autohome的koubei_id |
| replies | 回复内容（评论的下一级） | ⚠️ 嵌套结构 |
| **is_author** | 是否为作者 | 标准游客用户: `"is_author": false` |

### 2.5 处理规则
- **规则C-2**: 提取懂车帝主参数信息

---

## 五、关键差异汇总

### 5.1 三渠道字段名映射
| 功能 | 汽车之家 | 懂车帝 | 抖音 |
|------|---------|--------|------|
| 口碑ID | `koubei_id` | `review_id` | `videoId` ⚠️ |
| 作者 | `author` | `user_name` | `author.nickname` ⚠️ |
| 发布时间 | `publish_time` | `create_time_str` | `createTime`（时间戳）⚠️ |
| 综合评分 | `average_score` | `total_score` | ❌ 无 |
| 口碑内容 | `contents`（结构化） | `content`（纯文本长文） | `title`（短标题）⚠️ |
| 型号 | `spec_name` | `series_name`（数据错行） | ❌ 无 |
| 原文链接 | `https://k.autohome.com.cn/detail/view_{show_id}` | `https://www.dongchedi.com/koubei/{review_id}` | `videoUrl` ⚠️ |

### 5.2 游客评论字段映射
| 功能 | 汽车之家 | 懂车帝 | 抖音 |
|------|---------|--------|------|
| 评论内容 | `content` | `text` | `content` ✅ |
| 评论时间 | `time` | `create_time_str` | `createTime`（时间戳）⚠️ |
| 评论ID | `reply_id` | `comment_id` | `commentId` ⚠️ |
| 父级口碑ID | `koubei_id` | `review_id` | `videoId` ⚠️ |
| 点赞数 | `zan_count` | `digg_count` | `likeCount` ⚠️ |
| 用户ID | `user_id` | `user_id` | `user.userId` ⚠️ |
| 用户昵称 | `user_name` | `user_name` | `user.nickname` ⚠️ |
| 回复结构 | - | `replies`（嵌套） | `replies`（两层）⚠️ |
| IP归属地 | - | - | `ipLocation` ⚠️（独有） |

### 5.3 内容结构差异
| 维度 | 汽车之家 | 懂车帝 | 抖音 |
|------|---------|--------|------|
| 口碑正文 | **结构化**：使用【标签】格式 | **纯文本长文**：需智能分割 | **短视频标题**：几十字 ❌ |
| 段落类型 | 从【标签】中提取 | 基于关键词分类 | ❌ 不适用 |
| 段落提取 | ✅ 支持 | ✅ 支持 | ❌ 跳过（返回空） |
| 评分维度 | 9个维度（1-5分） | 13个维度（1-5分） | ❌ 无评分系统 |
| 评论数据价值 | 中等 | 高 | **极高**（主要数据来源） |

---

## 四、ETL处理要点

### 4.1 主参数提取（阶段一）

**汽车之家**:
- 字段直接映射，结构清晰
- contents字段需要序列化为【标签】格式

**懂车帝**:
- 字段名映射（review_id, user_name等）
- contents为纯文本，raw_content用于段落提取
- 时间格式：create_time_str

**抖音** ⚠️ **新增**:
- 字段名映射（videoId, author.nickname等）
- **Unix时间戳转换**：createTime → publish_time（需fromtimestamp）
- title作为唯一内容（非结构化）
- 保留视频元数据：playCount, likeCount, duration等

### 4.2 段落提取（阶段二）
**汽车之家**:
- 使用正则表达式 `r'【(.+?)】(.+?)(?=【|$)'` 提取段落
- 直接从【标签】获取段落类型
- 支持长段落自动拆分（>200字符）

**懂车帝**:
- 按换行符、句号、问号、感叹号拆分纯文本
- 使用关键词匹配进行段落分类（空间、动力、操控等10+类别）
- 智能合并过短段落（<80字符）
- 处理数据错行问题（series_name字段）

**抖音** ⚠️ **新增**:
- **跳过段落提取**（返回空数组）
- 原因：短视频+标题，无结构化内容
- 标题太短（几十字），无段落价值
- 数据价值体现在评论，不在视频标题

### 4.3 游客评论提取（阶段五）
**汽车之家**:
- 字段：`content`, `time`, `reply_id`
- 相对简单的扁平结构

**懂车帝**:
- 字段映射：`text` → `content`, `create_time_str` → `time`, `comment_id` → `reply_id`
- **嵌套结构处理**：主评论 → `replies`数组 → 回复内容
- 仅主评论需要提取（depth=0）
- 仅提取问答回复的上下文组合

**抖音** ⚠️ **新增**:
- 字段映射：`commentId` → `reply_id`, `likeCount` → `zan_count`, `createTime` → `time`
- **Unix时间戳转换**：需要fromtimestamp处理
- **用户信息嵌套**：从`user`对象中提取userId、nickname、avatarUrl
- **独有字段**：`ipLocation`（IP归属地）
- **嵌套结构**：支持replies数组（仅两层，评论+回复）
- 复用现有的问答回复检测逻辑

### 4.4 数据质量注意事项
1. **懂车帝series_name字段错行**：需要在提取时进行数据清洗
2. **懂车帝content为纯文本**：不能使用【标签】解析逻辑
3. **抖音Unix时间戳**：需要转换为ISO格式（fromtimestamp）
4. **游客评论回复嵌套**：需要递归处理replies数组
5. **字段名不一致**：需要根据channel参数动态映射
6. **抖音无段落**：跳过段落提取，避免空数据污染

---

## 五、实现状态

### 5.1 已完成 ✅
1. **三渠道完整支持** ✅
   - 汽车之家：主参数+段落+游客评论
   - 懂车帝：主参数+段落+游客评论
   - 抖音：主参数+游客评论（跳过段落）⚠️ **新增**

2. **主参数提取器**（`etl_extractor.py`）✅
   - `_extract_autohome()` - 汽车之家
   - `_extract_dongchedi()` - 懂车帝
   - `_extract_douyin()` - 抖音 ⚠️ **新增**
     - Unix时间戳转换
     - 用户信息嵌套提取
     - 视频元数据保留

3. **段落提取器**（`etl_segment_extractor.py`）✅
   - 汽车之家：结构化【标签】解析
   - 懂车帝：纯文本拆分+关键词分类
   - 抖音：跳过（返回空） ⚠️ **新增**

4. **游客评论提取器**（`etl_tourist_extractor.py`）✅
   - 支持三渠道字段映射
   - 懂车帝：text→content, digg_count→zan_count
   - 抖音：commentId→reply_id, likeCount→zan_count, Unix时间戳 ⚠️ **新增**
   - 嵌套replies支持（两层）
   - 问答回复上下文组合

5. **通用功能** ✅
   - 原文链接自动生成（三个渠道）
   - 数据库自动迁移（`_update_schema`）
   - 段落父子关系（parent_segment_id）
   - 游客评论层级结构（parent_comment_id, depth, content_with_context）

### 5.2 已完成 ✅
1. **懂车帝段落提取**：已实现`_extract_dongchedi_segments()`方法
   - ✅ 纯文本拆分逻辑（按换行符、句号、问号、感叹号）
   - ✅ 关键词分类逻辑（10+类别：空间、动力、操控等）
   - ✅ 智能段落合并（过短段落合并处理）

2. **懂车帝游客评论提取**：已修改`etl_tourist_extractor.py`
   - ✅ 字段名映射（text→content, digg_count→zan_count, create_time_str→time, comment_id→reply_id）
   - ✅ 嵌套replies结构处理（递归提取）
   - ✅ 上下文组合支持（问答回复）

3. **抖音渠道完整适配** ⚠️ **新增完成**
   - ✅ `_extract_douyin()` - 主参数提取
     - videoId→koubei_id映射
     - Unix时间戳→ISO格式转换
     - author.nickname→author映射
     - 视频元数据保留（playCount, likeCount, duration等）
   - ✅ 段落提取器抖音分支
     - 返回空数组（跳过段落提取）
   - ✅ 游客评论提取抖音支持
     - commentId→reply_id映射
     - likeCount→zan_count映射
     - Unix时间戳转换
     - user对象信息提取（userId, nickname, avatarUrl）
     - ipLocation字段保留

### 5.3 待处理 📋
1. **测试抖音ETL流程** ⚠️ **新增**
   - 上传抖音JSON文件测试
   - 验证主参数提取（时间戳转换）
   - 验证段落提取为空（符合预期）
   - 验证游客评论提取（字段映射+嵌套结构）
   - 检查Excel导出完整性

2. **测试懂车帝ETL流程**
   - 上传懂车帝JSON文件测试
   - 验证段落提取效果
   - 验证游客评论提取效果
   - 检查Excel导出完整性

3. **数据质量优化**
   - 处理懂车帝series_name数据错行问题
   - 优化懂车帝关键词分类准确率
   - 添加数据校验日志
   - 考虑是否扩展数据库字段（抖音视频元数据）

---

## 六、技术实现说明

### 6.1 游客评论字段映射实现

**修改文件**: `etl_tourist_extractor.py`

**关键改动**:

1. **`_parse_comment()` 方法增强**
```python
# 根据渠道映射字段名
if channel == "dongchedi":
    content = comment_item.get('text', '').strip()  # 懂车帝用text
    time_str = comment_item.get('create_time_str', '')  # 懂车帝用create_time_str
    reply_id_field = comment_item.get('comment_id', order_index)  # 懂车帝用comment_id
    zan_count = comment_item.get('digg_count', 0)  # 懂车帝用digg_count
else:
    # 汽车之家字段名
    content = comment_item.get('content', '').strip()
    time_str = comment_item.get('time', '')
    reply_id_field = comment_item.get('reply_id', order_index)
    zan_count = comment_item.get('zan_count', 0)
```

2. **`_extract_comment_recursive()` 方法增强**
```python
# 根据渠道获取当前评论内容字段（用于上下文组合）
if channel == "dongchedi":
    current_content = comment_item.get('text', '').strip()
else:
    current_content = comment_item.get('content', '').strip()

content_with_context = f"【上文】{parent_content}\n【回复】{current_content}"
```

3. **递归处理replies嵌套结构**
- 支持三种格式：`replies`, `subComments`, `reply_list`
- 懂车帝主要使用`replies`数组
- 自动处理主评论→回复的层级关系

### 6.2 段落提取实现说明

**修改文件**: `etl_segment_extractor.py`

**关键改动**:

1. **`extract_segments()` 方法签名更新**
```python
def extract_segments(self, contents: str, koubei_id: str,
                     channel: str = None, raw_content: str = None) -> List[Dict[str, Any]]:
```

2. **懂车帝专用提取方法**
```python
# 懂车帝：处理纯文本内容
if channel == "dongchedi" and raw_content:
    return self._extract_dongchedi_segments(raw_content, koubei_id)
```

3. **纯文本拆分策略**
- 优先按换行符拆分
- 单行超过150字时按句号、问号、感叹号拆分
- 拆分后段落过多时智能合并短段落

4. **关键词分类实现**
```python
type_keywords = {
    "空间": ["空间", "座椅", "前排", "后排", "腿部", "头部", "乘坐", "储物", "后备箱"],
    "动力": ["动力", "加速", "油门", "起步", "超车", "提速", "发动机"],
    "操控": ["操控", "方向盘", "转向", "底盘", "悬挂", "刹车", "制动"],
    # ... 更多类别
}
```

### 6.3 主参数提取器改动

**修改文件**: `etl_extractor.py`

**关键改动**:
```python
def _extract_dongchedi(self, data: Dict[str, Any]) -> Dict[str, Any]:
    return {
        ...
        "raw_content": data.get("content", ""),  # 保留原始内容用于段落提取
        "comments_data": data.get("comments", [])  # 保存原始评论数据
    }
```

### 6.4 ETL流程集成

**修改文件**: `etl_routes.py`

**关键改动**:
```python
# 阶段二：提取段落（传递channel和raw_content参数）
segments = segment_extractor.extract_segments(
    main_params.get('contents', ''),
    koubei_id,
    channel=etl_manager.channel,  # 新增
    raw_content=main_params.get('raw_content')  # 新增
)
```

---

## 七、下一步行动计划

---

*文档创建时间: 2026-02-02*
*最后更新: 完成懂车帝段落提取逻辑设计*
