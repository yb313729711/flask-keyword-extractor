# 免费云部署指南

本指南介绍如何将项目免费部署到公网，实现生产环境URL访问。

---

## 方案一：Railway.app（最推荐）

**优势**：
- 免费 $5/月 额度（约 500小时/月）
- 部署最简单，连接 GitHub 自动部署
- 支持自定义域名
- 国内访问速度良好

### 部署步骤：

1. **准备代码仓库**
   ```bash
   # 初始化 Git 仓库（如果还没有）
   git init
   git add .
   git commit -m "Initial commit"

   # 推送到 GitHub
   # 在 GitHub 创建新仓库后：
   git remote add origin https://github.com/你的用户名/仓库名.git
   git branch -M main
   git push -u origin main
   ```

2. **注册 Railway**
   - 访问 https://railway.app/
   - 使用 GitHub 账号登录

3. **创建新项目**
   - 点击 "New Project" → "Deploy from GitHub repo"
   - 选择你的仓库
   - Railway 会自动检测 Python 项目并部署

4. **配置环境变量**
   - 在项目页面点击 "Variables"
   - 添加变量：
     ```
     ZHIPU_API_KEYS = 你的智谱AI_KEY（多个用逗号分隔）
     PORT = 5010
     ```

5. **获取访问地址**
   - 部署完成后，点击 "View Logs"
   - 在 "Networking" 标签页可以看到分配的 URL
   - 格式：`https://你的项目名.up.railway.app`

---

## 方案二：Render.com

**优势**：
- 免费层 750 小时/月
- 更稳定，支持后台任务
- 自动 SSL 证书

### 部署步骤：

1. **注册 Render**
   - 访问 https://render.com/
   - 使用 GitHub 账号登录

2. **创建 Web Service**
   - 点击 "New" → "Web Service"
   - 连接你的 GitHub 仓库
   - 配置如下：
     - Name: `flask-keyword-extractor`
     - Environment: `Python 3`
     - Branch: `main`
     - Build Command: `pip install -r requirements.txt`
     - Start Command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120`

3. **配置环境变量**
   - 在 "Environment" 标签页添加：
     - `ZHIPU_API_KEYS`: 你的API KEY
     - `PORT`: `5010`

4. **部署完成**
   - 自动部署开始，约 3-5 分钟完成
   - 访问地址：`https://flask-keyword-extractor.onrender.com`

---

## 方案三：Zeabur（国内访问最快）

**优势**：
- 国内节点，访问速度极快
- 有免费额度
- 支持国内支付

### 部署步骤：

1. **注册 Zeabur**
   - 访问 https://zeabur.com
   - 使用 GitHub/GitLab 账号登录

2. **创建新项目**
   - 点击 "New Project"
   - 选择 "Deploy from Git"
   - 授权并选择你的 GitHub 仓库

3. **配置服务**
   - 服务类型选择：`Python`
   - 构建命令：`pip install -r requirements.txt`
   - 启动命令：`gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120`

4. **环境变量配置**
   - 添加变量：
     - `ZHIPU_API_KEYS`: 你的API KEY
     - `PORT`: `5010`

5. **获取域名**
   - 部署完成后获得：`https://你的项目名.zeabur.app`

---

## 重要配置说明

### 1. API KEY 管理

所有平台都需要在环境变量中配置智谱AI的API KEY：

```bash
# 单个KEY
ZHIPU_API_KEYS=your_key_here

# 多个KEY（用逗号分隔）
ZHIPU_API_KEYS=key1,key2,key3
```

### 2. 数据持久化注意

免费平台的文件系统是临时的，重启后数据会丢失。建议：
- 验证结果可临时保存在内存中
- 如需永久存储，考虑使用云数据库（如 Supabase 免费版）

### 3. 冷启动问题

免费服务无流量时会休眠，首次访问需要 30-60 秒启动。

---

## 快速开始（推荐 Railway）

```bash
# 1. 推送代码到 GitHub
git init
git add .
git commit -m "Ready for deploy"
git push

# 2. 在 Railway 点击 "Deploy from GitHub"
# 3. 设置环境变量 ZHIPU_API_KEYS
# 4. 等待部署完成，获得公网URL
```

---

## 成本对比

| 平台 | 免费额度 | 超出后费用 |
|------|---------|-----------|
| Railway | $5/月 | $0.05/小时 |
| Render | 750小时/月 | $7/月起 |
| Zeabur | 有免费额度 | 按使用量计费 |

---

## 推荐选择

- **最简单**：Railway.app
- **最稳定**：Render.com
- **国内最快**：Zeabur

建议先用 Railway 快速部署体验，再根据需求选择其他平台。
