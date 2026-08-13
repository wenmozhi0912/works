# Figurechange — PDF/SVG 矢量颜色字体编辑器

> 专业级 PDF/SVG 矢量编辑工具 · 支持颜色色板映射、渐变编辑、文字格式修改、线条粗细调整与自由拼图

## 📋 项目概述

Figurechange 是一款面向设计师和开发者的离线矢量编辑工具，专注于 PDF 和 SVG 文件的批量颜色处理与格式转换。所有处理均在本地完成，无需上传云端，保障数据安全。

## ✨ 核心功能

### 🎨 颜色管理
- **颜色组管理**：创建、编辑、删除颜色组，支持五级色板映射（主色、辅色、强调色、背景色、文字色）
- **智能替换**：选择源颜色和目标颜色，一键替换所有匹配元素
- **渐变编辑**：支持 PDF 渐变 shading 的自动还原与编辑

### ✏️ 文字编辑
- 字体、字号、粗体、斜体全套格式支持
- 文字拖拽移动与对齐
- 多行文本框编辑

### 📏 矢量编辑
- 线条粗细调整与分组管理
- 矢量路径的颜色与描边编辑
- 多选元素批量操作

### 🖼️ 图层与拼图
- 多图层自由拼图与对齐分布
- PDF/SVG 文件互相拼装
- `.fcproj` 项目文件保存与恢复

### 📤 导出格式
- PDF（矢量保持）
- SVG（矢量保持）
- PNG（高分辨率）
- `.fcproj`（项目工程文件）

## 🛠️ 技术栈

| 技术 | 用途 |
|------|------|
| **Python 3.8-3.14** | 后端服务与 PDF 解析引擎 |
| **PyMuPDF** | PDF 文件解析与文字提取 |
| **HTML/CSS/JavaScript** | 前端编辑器界面 |
| **SVG** | 矢量图形处理 |

## 🚀 快速开始

### 方式一：启动脚本（推荐）

```bash
# Windows
Start_Figurechange.cmd

# macOS
./Start_Figurechange_macOS.command
```

### 方式二：手动启动

```bash
# 1. 安装依赖（首次使用）
pip install -r requirements.txt

# 2. 启动服务
python figure_palette_mapper_server.py

# 3. 打开浏览器访问
# http://localhost:8765
```

### 方式三：纯前端体验

直接在浏览器打开 `figure_palette_mapper.html` 即可使用核心功能（部分高级功能需后端支持）。

## 📁 项目结构

```
Figurechange/
├── figure_palette_mapper.html          # 前端编辑器主页面
├── figure_palette_mapper_server.py     # 后端服务（PyMuPDF PDF 解析）
├── Start_Figurechange.cmd              # Windows 启动脚本
├── Start_Figurechange_macOS.command    # macOS 启动脚本
├── Install_Figurechange.cmd            # 依赖安装脚本
├── requirements.txt                    # Python 依赖列表
├── src/                                # 构建与打包脚本
├── runtime/                            # 运行时控制模块
├── tests/                              # 14 套自动化测试
├── validation/                         # 验证报告与测试结果
├── offline_wheels/                     # 离线 PyMuPDF 安装包
├── outputs/                            # 示例输出文件
└── licenses/                           # 第三方许可证
```

## 🧪 测试

```bash
# 运行全部测试
python tests/run_figurechange_tests.py

# 运行特定测试
python tests/run_server_lock_tests.py
python tests/run_wheel_matrix_tests.py
```

测试套件覆盖：颜色映射、PDF 解析、服务器锁、多平台兼容、启动器逻辑等核心模块。

## 📊 项目统计

| 指标 | 数值 |
|------|------|
| 代码行数 | 5,789+ |
| 自动化测试 | 14 套 |
| 支持平台 | Windows / macOS |
| Python 版本 | 3.8 - 3.14 |
| 版本 | v2.9.0 |

## 📄 许可证

本项目包含 PyMuPDF (AGPL-3.0) 等第三方组件，详细许可证见 `licenses/` 目录。

---

**Figurechange** — 让矢量编辑变得简单而强大 🎨