# 豆瓣电影 Top 250 爬虫 & AI 分析系统 — 设计文档

> 日期：2026-07-16 | 状态：已评审

## 1. 项目概述

从本地数据 API（`http://192.168.30.138:8000/api/movies/all`，返回豆瓣 Top 电影的结构化 JSON）获取影片数据，存储到 SQLite，以卡片形式在网页中展示，并接入 Dify AI 能力对影片进行统计分析和内容洞察，结果以可视化图表呈现。

### 数据源说明

数据源为本地 API 而非豆瓣官网直爬。接口一次性返回全部影片（当前 50 部），JSON 字段映射：

| API 字段 | 数据库字段 | 说明 |
|---------|-----------|------|
| `rank` | `rank` | 排名 |
| `title` | `title` | 电影名 |
| `source_url` | `detail_url` | 豆瓣详情页链接（去重键） |
| `rate` | `rating` | 评分 |
| `vote_count` | `rating_count` | 评分人数 |
| `actors`（逗号分隔字符串） | `cast`（JSON 数组） | 主演 |
| `release_date` | `release_date` | 上映日期 |
| `genres`（空格分隔字符串） | `genres`（JSON 数组） | 类型 |
| `reviews`（数组，取前 5 条 author/content） | `short_reviews` | 短评 |
| `poster` / `cover` | `poster_url` | 海报 |

## 2. 技术选型

| 层 | 技术 | 理由 |
|---|------|------|
| 后端框架 | FastAPI | 原生 async 支持，爬虫和 Dify 调用天然适合异步；自动生成 API 文档 |
| HTTP 客户端 | httpx | 异步支持，替代 requests |
| HTML 解析 | BeautifulSoup4 | 成熟稳定，解析豆瓣页面结构 |
| 数据库 | SQLite | 零配置，单文件，足够本项目使用 |
| 前端 | 原生 HTML/CSS/JS | 无需构建工具，直接可用 |
| 图表库 | ECharts | 国内 CDN 快速，图表类型全覆盖 |
| AI 集成 | Dify API (后端代理) | API Key 不暴露前端，可缓存结果 |

## 3. Dify 配置

用户通过环境变量提供 Dify 连接信息，不硬编码到代码中：

```bash
export DIFY_API_URL="https://your-dify-instance/v1"
export DIFY_API_KEY="app-xxxxxxxxxxxxx"
```

应用启动时从环境变量读取，未设置则 AI 分析功能不可用但其他功能不受影响。

## 4. 项目结构

```
kaixiangyang/
├── app.py                  # FastAPI 入口，挂载路由 + 静态文件托管
├── crawler.py              # 豆瓣 Top 250 爬虫
├── database.py             # SQLite 建表 + CRUD 操作
├── dify_client.py          # Dify API 客户端（后端代理）
├── api.py                  # 所有 API 路由定义
├── static/
│   ├── index.html          # 前端页面（电影卡片 + 图表仪表盘）
│   ├── style.css           # 暖色毛玻璃风格样式
│   └── app.js              # 交互逻辑 + ECharts 图表渲染
├── douban.db               # SQLite 数据库（运行后自动生成）
└── requirements.txt        # Python 依赖
```

## 5. 数据库设计

### movies 表

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK | 自增主键 |
| `rank` | INTEGER | 豆瓣排名 (1-250) |
| `title` | TEXT | 电影名 |
| `detail_url` | TEXT | 影片详情页链接，唯一索引用于去重 |
| `rating` | REAL | 豆瓣评分 |
| `rating_count` | INTEGER | 评分人数（如 1234567），用于散点图"评分 vs 热度" |
| `cast` | TEXT | 主演，JSON 数组 |
| `release_date` | TEXT | 上映日期 |
| `genres` | TEXT | 影片类型，JSON 数组 |
| `short_reviews` | TEXT | 5 条短评，JSON 数组 `[{"author":"...","content":"..."}]` |
| `poster_url` | TEXT | 电影海报图片链接（爬自列表页缩略图） |
| `created_at` | TEXT | 爬取时间 |

### analysis_results 表

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK | 自增主键 |
| `movie_id` | INTEGER FK | 关联 movies.id，唯一约束（一部电影只分析一次） |
| `stats` | TEXT | 统计分析结果 JSON |
| `insights` | TEXT | 内容洞察结果 JSON |
| `created_at` | TEXT | 分析时间 |

**设计决策**：主演、类型、短评存为 JSON 字符串而非关联表 —— SQLite 原生支持 `json_extract()`，本项目规模不需要外键关联。统计和洞察分开两个字段，前端可独立更新不耦合。

## 6. API 设计

| 方法 | 路由 | 说明 |
|------|------|------|
| `GET` | `/api/movies` | 返回全部电影列表，含 `has_analysis` 标记 |
| `POST` | `/api/crawl` | 触发爬虫，返回 `{"status":"started","existing":N}` |
| `GET` | `/api/crawl/status` | 爬虫进度轮询，返回 `{"page":3,"total":10,"new":15}` |
| `POST` | `/api/analyze/{movie_id}` | 调 Dify 分析单部电影，返回 stats + insights |
| `GET` | `/api/analysis/{movie_id}` | 查询已有分析结果（命中缓存直接返回） |
| `GET` | `/api/analysis/summary` | 聚合全部已分析电影数据，供图表使用 |

### 关键行为

- **数据获取**：单次 GET `http://192.168.30.138:8000/api/movies/all`，解析 JSON 并按 `detail_url` 去重增量插入。无需分页、延迟或反爬处理。前端轮询 `/api/crawl/status` 获取进度（单请求，进度粒度为 开始/完成）。
- **AI 分析**：先查 `analysis_results` 缓存 → 命中直接返回；未命中调 Dify，30s 超时，结果入库后返回。
- **聚合接口**：返回已分析电影的评分分布、类型占比、年份趋势、主演出镜率、评分-评论数散点数据，格式化为 ECharts 可直接消费的结构。

## 7. 前端设计

### 视觉风格

暖色调 + 毛玻璃质感 + 微动效：
- 暖橙 → 深紫渐变背景
- 卡片 `backdrop-filter: blur` 毛玻璃效果
- 金色星级评分
- 标题衬线字体增强电影感
- hover 浮起 + 微光扫过
- AI 分析完成卡片边缘金色流光
- 图表区弹性展开动画

### 页面布局（三区）

```
┌────────────────────────────────────────────┐
│  🔴 豆瓣电影 Top 250 · AI 分析             │  顶部标题栏
│  [🐛 爬取数据]  [📊 查看分析仪表盘]        │  操作按钮
│  状态：已爬取 250 部 | 已分析 47 部         │  状态栏
├────────────────────────────────────────────┤
│  4 列响应式卡片网格                         │  电影卡片区
│  每张卡片：海报 / 标题 / 评分 / 主演 /       │
│  上映年份 / 类型标签 / [🔍 AI 深度分析]      │
│  海报从列表页缩略图获取，加载失败显示渐变占位  │
├────────────────────────────────────────────┤
│  📊 AI 分析仪表盘（可折叠）                 │  图表区
│  评分分布柱状图 | 类型占比饼图              │  2×2 + 1 布局
│  年份趋势折线图 | 主演出镜柱状图            │
│  评分 vs 评论散点图                         │
└────────────────────────────────────────────┘
```

### 交互流程

1. **首次打开** → 数据库为空，显示胶片图标 + "等待探索..."空状态，引导点击爬取
2. **点击爬取** → 按钮变 loading，进度条显示"第 3/10 页..."，完成后卡片渐入渲染
3. **点击 AI 分析** → 按钮变 loading，完成后卡片右上角出现 ✨ 徽章，图表区实时刷新
4. **展开仪表盘** → 弹性动画展开，5 张图表以暖色系配色渲染
5. **筛选** → 支持按评分区间、年份、类型筛选卡片

### 5 张图表

| 图表 | 类型 | 数据来源 |
|------|------|---------|
| 评分分布 | 柱状图 | Dify stats → rating_distribution |
| 类型占比 | 环形图 | Dify stats → genre_breakdown |
| 年份趋势 | 折线图 | Dify stats → year_trend |
| 主演出镜率 | 横向柱状图 | Dify stats → top_actors |
| 评分 vs 评论数 | 散点图 | Dify stats → rating_vs_reviews |

## 8. 错误处理

| 场景 | 处理方式 |
|------|---------|
| 豆瓣反爬/限流 | 捕获 HTTP 429/403，返回友好错误 + 建议稍后重试 |
| 网络超时 | httpx 设置 15s 超时，重试 2 次（指数退避） |
| Dify 超时/不可用 | 30s 超时，返回 `{"error":"AI 服务暂时不可用，请稍后重试"}` |
| 数据库写入失败 | 事务回滚，返回错误信息 |
| 爬虫中断 | 已爬取的数据已入库，下次爬取自动跳过已存在的 |
| 空数据 | 前端展示空状态占位，引导操作 |

## 9. 非功能需求

- **性能**：250 部电影爬取 ~3-5 分钟（间隔延迟），API 响应 < 200ms（不含 Dify 调用）
- **去重**：基于 `detail_url` 唯一索引，重复爬取幂等
- **可维护性**：每模块 < 200 行，单一职责
- **兼容性**：现代浏览器（Chrome/Firefox/Safari/Edge 最新两个大版本）

## 10. 依赖清单 (requirements.txt)

```
fastapi>=0.100.0
uvicorn[standard]>=0.23.0
httpx>=0.24.0
beautifulsoup4>=4.12.0
```
