# 理想房间 — 室内风格图鉴

> 20 种房间风格图鉴 · 动态主题切换 · 配色方案与空间元素一览

## 📋 项目概述

理想房间是一个室内设计风格展示应用，收录了 20 种主流房间风格。每种风格都配有详细的配色方案、空间元素说明和氛围标签，支持一键切换全局配色，帮助设计师和装修爱好者快速获取灵感。

## ✨ 核心功能

### 🎨 20 种预设风格
- 北欧风 (Nordic)
- 日式禅意 (Japanese)
- 现代极简 (Minimalist)
- 工业风 (Loft/Industrial)
- 法式浪漫 (French)
- 波西米亚 (Bohemian)
- 地中海 (Mediterranean)
- 复古怀旧 (Vintage)
- 游戏电竞 (Gaming)
- 阅读角落 (Reading)
- 秋色温暖 (Autumn)
- 薄荷清新 (Sage)
- 薰衣草紫 (Lavender)
- 奶油纯白 (Cream)
- 原木自然 (Wood)
- 冷蓝调 (Blue)
- 粉调少女 (Pink)
- 黑白极简 (Monochrome)
- 热带雨林 (Tropical)
- 森林小屋 (Forest)

### 🌈 动态主题
- 切换风格时全局配色平滑过渡
- CSS 变量驱动的实时主题切换
- 支持自定义风格创建

### 📐 三栏布局
- 左侧：风格选择器
- 中间：风格预览
- 右侧：配色方案与元素详情

## 🛠️ 技术栈

| 技术 | 用途 |
|------|------|
| **HTML5** | 语义化结构 |
| **CSS3** | 动态主题与响应式布局 |
| **JavaScript** | 风格切换与交互逻辑 |
| **Node.js** | 本地开发服务器（可选） |
| **Design System** | CSS 变量设计令牌 |

## 🚀 快速开始

### 方式一：直接打开

```bash
# 直接双击打开
理想房间-风格图鉴/pages/index.html
```

### 方式二：本地服务器（推荐）

```bash
cd 理想房间-风格图鉴
node server.js

# 访问 http://localhost:3000
```

### 方式三：Python 服务器

```bash
cd 理想房间-风格图鉴
python -m http.server 8000

# 访问 http://localhost:8000/pages/index.html
```

## 📁 项目结构

```
理想房间-风格图鉴/
├── pages/
│   └── index.html                  # 主页面
├── assets/                         # 风格预览图片
│   ├── room-nordic.jpg
│   ├── room-japanese.jpg
│   └── ... (20 种风格)
├── colors_and_type.css             # 主题样式与排版
├── server.js                       # 本地开发服务器
├── room-designer.design            # 设计源文件
├── runtime-dispatch-manifest.json  # 运行时配置
└── validation-report.json          # 验证报告
```

## 🎯 使用指南

1. **浏览风格**：在左侧栏点击任意风格卡片
2. **查看详情**：右侧面板显示配色方案、空间元素和氛围标签
3. **切换主题**：点击风格卡片后，全局配色自动过渡
4. **自定义**：支持基于文字描述生成定制风格

## 📊 项目统计

| 指标 | 数值 |
|------|------|
| 代码行数 | 980+ |
| 房间风格 | 20 种 |
| 布局 | 三栏响应式 |
| 主题切换 | 动态 CSS 变量 |

---

**理想房间** — 探索你理想中的家居风格 🏠