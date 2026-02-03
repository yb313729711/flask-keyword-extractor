# AI关键词提取验证工具 - Web应用

基于Flask框架的关键词提取效果验证工具,用于测试和验证AI大模型从汽车评论中提取关键词的准确性。

## 功能特性

### 1. 单条评论测试
- 支持车主口碑和游客评论两种数据类型
- 输入评论内容,实时调用AI提取关键词
- 可对提取结果进行验证(标记正确/错误)
- 提取结果按照"对象-属性-评价-正负面情绪"四段式结构展示

### 2. 效果对比
- 对同一评论进行3次提取
- 对比AI提取的一致性
- 帮助评估AI模型的稳定性

### 3. 统计分析
- 实时统计验证数据
- 显示总体准确率
- 按数据类型(车主/游客)分类统计
- 查看最近20条验证记录
- 支持导出验证数据为JSON格式

## 技术架构

### 后端
- **Flask**: 轻量级Python Web框架
- **智谱AI GLM-4-Flash**: 关键词提取AI模型
- **JSON**: 验证结果存储

### 前端
- **HTML5**: 页面结构
- **CSS3**: 响应式设计,支持移动端
- **JavaScript**: 前端交互逻辑
- **Fetch API**: 与后端通信

## 目录结构

```
web_app/
├── app.py                  # Flask应用主文件
├── requirements.txt        # Python依赖
├── start.bat              # Windows启动脚本
├── README.md              # 说明文档
├── templates/
│   └── index.html         # 主页面
├── static/
│   ├── css/
│   │   └── style.css      # 样式文件
│   └── js/
│       └── app.js         # 前端JavaScript
└── validation_results.json # 验证结果存储(自动生成)
```

## 安装与运行

### 方法1: 使用启动脚本(推荐)

双击运行 `start.bat` 文件,脚本会自动:
1. 检查Python环境
2. 创建虚拟环境
3. 安装依赖
4. 启动Web应用

### 方法2: 手动启动

1. **安装Python依赖**
```bash
pip install -r requirements.txt
```

2. **启动应用**
```bash
python app.py
```

3. **访问应用**
打开浏览器访问: `http://localhost:5010`

## 使用说明

### 单条测试

1. 选择数据类型(车主口碑/游客评论)
2. 输入要测试的评论内容
3. 点击"提取关键词"按钮
4. 查看AI提取的结果
5. 点击"正确"或"错误"按钮验证结果
6. 验证结果会自动保存到统计中

### 效果对比

1. 切换到"效果对比"标签页
2. 选择数据类型
3. 输入评论内容
4. 点击"开始对比"按钮
5. 查看3次提取结果的对比
6. 分析AI的一致性

### 统计分析

1. 切换到"统计分析"标签页
2. 查看总体统计(总数、正确数、错误数、准确率)
3. 查看分类统计(车主口碑 vs 游客评论)
4. 查看最近20条验证记录
5. 点击"导出数据"按钮可下载完整验证数据

## API接口

### 1. 提取关键词
```http
POST /api/extract
Content-Type: application/json

{
  "content": "外观设计的挺漂亮的",
  "data_type": "owner"
}
```

### 2. 保存验证结果
```http
POST /api/validate
Content-Type: application/json

{
  "content": "外观设计的挺漂亮的",
  "data_type": "owner",
  "extracted_keywords": [...],
  "is_correct": true
}
```

### 3. 效果对比
```http
POST /api/compare
Content-Type: application/json

{
  "content": "外观设计的挺漂亮的",
  "data_type": "owner"
}
```

### 4. 获取统计数据
```http
GET /api/statistics
```

### 5. 导出数据
```http
GET /api/export
```

## 配置说明

### API KEY配置
应用会自动读取父目录的 `glm_api_keys.txt` 文件中的API KEY。

确保API KEY文件路径正确:
```
../glm_api_keys.txt
```

### 端口配置
默认端口: `5010`

如需修改,编辑 `app.py` 最后一行:
```python
app.run(debug=True, host='0.0.0.0', port=5010)
```

## 数据存储

验证结果保存在 `validation_results.json` 文件中,格式如下:

```json
[
  {
    "content": "外观设计的挺漂亮的",
    "data_type": "owner",
    "extracted_keywords": [
      {
        "对象": "外观",
        "属性": "整体设计",
        "评价": "漂亮",
        "正负面情绪": "正面"
      }
    ],
    "is_correct": true,
    "timestamp": "2026-01-29T12:00:00"
  }
]
```

## 常见问题

### Q1: 启动失败,提示找不到API KEY
**A:** 检查父目录是否存在 `glm_api_keys.txt` 文件,并确保文件中包含有效的API KEY。

### Q2: 提取关键词失败
**A:** 可能原因:
- 网络连接问题
- API KEY无效或余额不足
- API调用频率限制

### Q3: 统计数据显示为0
**A:** 这是正常的,需要先进行单条测试并验证结果后,统计数据才会更新。

### Q4: 如何修改提取规则?
**A:** 编辑 `app.py` 中的 `get_extraction_prompt()` 函数,修改prompt内容。

## 技术支持

如有问题,请检查:
1. Python版本 >= 3.7
2. 依赖包已正确安装
3. API KEY配置正确
4. 端口5000未被占用

## 更新日志

### V1.0 (2026-01-29)
- 初始版本发布
- 支持单条评论测试
- 支持效果对比
- 支持统计分析
- 支持数据导出

## 关于SQLite

**SQLite是什么?**

SQLite是一个轻量级的嵌入式关系数据库管理系统,特点:
- 无需独立服务器进程
- 零配置,开箱即用
- 单个文件存储整个数据库
- 支持标准SQL语法
- 非常适合小型应用和移动应用

**本应用为什么没有使用SQLite?**

当前版本使用JSON文件存储验证数据,因为:
1. 数据量较小,JSON足够使用
2. 无需额外依赖,部署简单
3. 易于查看和编辑

**未来可能集成SQLite用于:**
- 存储大量历史验证数据
- 支持更复杂的查询和统计
- 提高数据读写性能

---

**祝使用愉快!**
