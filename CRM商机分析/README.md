# CRM 商机结构化分析

> AI 驱动的销售商机分析工具 — 把拜访记录在 1 分钟内变成结构化商机画像

## 项目简介

CRM 商机结构化分析是一个 AI 驱动的销售赋能工具，能够自动从销售拜访记录中提取 10 个维度的结构化信息，评估商机健康度，生成优先级行动计划，并支持字段级 AI 深度对话。

## 核心功能

- **结构化提取**：自动提取客户名称、需求、预算、决策链、竞品等 10 个维度，标注事实/推断/未确认
- **健康度评估**：基于销售阶段模型（S0-S5），AI 自动给商机打分
- **行动计划**：生成优先级排序的行动项、信息缺口清单和推进策略
- **字段级对话**：针对具体字段与 AI 深入探讨，生成建议并一键应用
- **深度分析**：赢单概率仪表盘、行业洞察和新闻动态
- **图片 OCR**：支持手写笔记图片自动识别文字

## 快速开始

### 环境要求

- Python 3.8+
- 现代浏览器（Chrome / Edge / Firefox）

### 安装与运行

```bash
# 克隆仓库
git clone https://github.com/wenmozhi0912/works.git
cd works/crm-opportunity-analysis

# 启动服务
python server.py

# 打开浏览器访问
# http://localhost:8080
```

### 配置

API Key 已内置，开箱即用。如需自定义，编辑 `config.json`：

```json
{
  "api_key": "your-api-key",
  "base_url": "https://ark.cn-beijing.volces.com/api/v3",
  "model": "glm-5-2-260617",
  "vision_model": "doubao-seed-2-1-turbo-260628",
  "use_vision_for_ocr": true
}
```

## 文件结构

```
crm-opportunity-analysis/
├── server.py                  # Python 后端服务（标准库，零依赖）
├── crm-agent.html             # 前端单页应用
├── config.json                # API 配置
├── crm-demo-presentation.html # 产品演示 PPT（20 页 HTML）
└── README.md                  # 项目说明
```

## 技术架构

```
┌─────────────────────────────────────┐
│          前端层 (HTML + JS)          │
│  原生 HTML / SVG 可视化 / OCR       │
│  localStorage 数据持久化            │
├─────────────────────────────────────┤
│        服务端层 (Python)            │
│  HTTP Server / 6 个 REST API         │
│  零第三方依赖 / 自动重试            │
├─────────────────────────────────────┤
│          AI 层 (大模型 API)          │
│  结构化提取 / 字段级对话 / 深度分析  │
└─────────────────────────────────────┘
```

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/analyze` | POST | 提交拜访记录，返回结构化分析 |
| `/api/chat` | POST | 字段级 AI 对话 |
| `/api/ocr` | POST | 图片文字识别 |
| `/api/insights` | GET | 行业动态与新闻 |
| `/api/status` | GET | 服务状态检查 |
| `/api/config` | POST | 更新配置 |
| `/api/test` | GET | 测试 API 连通性 |

## 核心设计理念

1. **结构化优先，对话做深** — 先全局视图，再字段级深入
2. **从展示到使用** — 行动可勾选、结果可对话修改、数据可持久化
3. **零依赖单文件** — 即开即用，一条命令启动

## License

MIT
