# 房价整理工作台

这个目录是新的干净主线项目。旧项目继续保留，这里只迁移可复用的整理和分析逻辑。

## 目标

把各种奇怪的一房一价 Excel 先整理成统一标准表，再交给分析模块生成报表。

```text
原始 Excel
  -> normalize: 奇怪格式转标准长表
  -> analyze: 标准长表生成分析 Sheet
```

## 安装

### 基础安装（仅命令行）

```bash
pip install .
```

### 可编辑模式开发安装

```bash
pip install -e .
```

### 包含 GUI 依赖

```bash
pip install -e ".[gui]"
```

## 依赖

### 核心依赖

| 包 | 用途 |
|---|---|
| `numpy` | 数值计算 |
| `openpyxl` | Excel 读写 |
| `pandas` | 数据处理 |

### GUI 可选依赖（`gui` extra）

| 包 | 用途 |
|---|---|
| `pillow` | 图标渲染 |
| `pywebview` | 原生窗口 + Vue 前端容器 |
| `sv_ttk` | Sun Valley 主题（Tkinter） |

### 开发 / 构建

| 包 | 用途 |
|---|---|
| `Node.js 18+ / npm` | 构建 Vue 前端 |
| `setuptools>=64` | 构建后端 |
| `ruff` | 代码检查 / 格式化 |
| `pytest` | 测试框架 |

## 架构

```mermaid
graph TD
    subgraph 入口
        CLI["cli.py<br/>命令行入口"]
        GUI["web_main.py<br/>pywebview 图形界面"]
        TKG["gui.py<br/>Tkinter 回退入口"]
    end

    subgraph 核心
        SCHEMA["schema.py<br/>标准字段定义"]
        WORKBOOK["workbook.py<br/>工作簿读写"]
    end

    subgraph 整理层 normalizers
        REG["registry.py<br/>格式自动识别"]
        FM["floor_matrix.py"]
        AFM["actual_floor_matrix.py"]
        FRG["floor_room_grid.py"]
        HB["horizontal_blocks.py"]
        VD["vertical_detail.py"]
        FPG["filing_price_grid.py"]
        CIG["customer_intent_grid.py"]
        COM["common.py<br/>公共工具"]
    end

    subgraph 分析层 analyzer
        PROC["processor.py<br/>统计计算"]
        FMT["formatter.py<br/>Excel 格式化"]
        RPT["report.py<br/>报告生成"]
        VAL["validator.py<br/>数据校验"]
        CFG["config.py<br/>分析配置"]
    end

    CLI --> SCHEMA
    CLI --> REG
    CLI --> PROC
    GUI --> SCHEMA
    GUI --> REG
    GUI --> PROC
    TKG --> SCHEMA

    REG --> FM
    REG --> AFM
    REG --> FRG
    REG --> HB
    REG --> VD
    REG --> FPG
    REG --> CIG

    FM --> COM
    AFM --> COM
    FRG --> COM
    CIG --> COM

    PROC --> FMT
    PROC --> RPT
    PROC --> VAL
    PROC --> CFG
```

## 标准字段

标准表字段固定为：

```text
序号、幢号、单元号、室号、房屋类型、面积、单价、总价、户型
```

如果原始表里叫 `门牌号`，整理时会写入标准表的 `单元号`。

## 当前支持格式

- 楼层矩阵表：多个门牌横向排列，表头包含 `层次(实际) / 室号 / 建筑面积 / 单价 / 总价`
- 实际楼层矩阵表：楼幢可能写成 `3#`，左侧为 `实际楼层`，横向重复 `室号 / 建筑面积 / 单价 / 总价`
- 楼层横向房号表：表头包含 `楼层`，横向重复 `房号 / 面积 / 单价 / 总价`，也支持省略 `房号` 表头和同 sheet 多楼幢区块
- 横向叠墅表：按 `上叠 / 下叠` 分块，行里包含 `房号 / 建面 / 单价 / 总价`
- 竖向明细块表：表头包含 `房号 / 户型 / 室号或实际楼层 / 预测面积 / 单价 / 总价`
- 已经是标准长表的 sheet

## 使用

### 图形界面

本机可直接打开项目文件夹，双击 `房价整理工作台.app`，选择 Excel 后点击 `整理标准表`。

如果 `.app` 无法启动，可临时双击 `启动房价工具.command` 作为备用入口；`.command` 会额外打开一个终端窗口。

日常建议：

1. 先点 `整理标准表`
2. 在 `分析来源` 里确认/选择要分析的标准表
3. 打开整理后的 Excel，编辑 `户型` 并保存
4. 回到工具点 `生成分析表`

输出规则：

- `整理标准表` 会生成一个 `原文件名_整理后.xlsx`。
- `生成分析表` 会把分析结果继续写入这个整理文件，不再额外生成第二个文件。
- 命令行 `run` 仍可一步生成 `原文件名_整理分析后.xlsx`，但图形界面默认按"先整理、改户型、再分析"的流程走。

重建 Mac 启动器：

```bash
cd <project-root>
python3 scripts/build_mac_app.py
```

说明：打包脚本会自动执行前端构建；Git 仓库不提交本地生成的 `.app`、`build/`、`frontend/dist/` 和 `outputs/`。clone 到新机器后需要先按上面的命令重建 `.app`。

生成 Windows 可运行压缩包：

```bash
cd <project-root>
python3 scripts/build_windows_zip.py
```

生成物在 `dist/房价整理工作台-Windows.zip`。这个包不是 `.exe`，而是给 Windows 用户解压后双击
`启动房价整理工作台.bat` 使用；对方电脑需要先安装 Python 3.10 或更新版本，首次启动会自动创建 `.venv`
并安装运行依赖。前端资源已包含在压缩包里，对方不需要安装 Node.js。

生成 Windows 免安装包需要在 Windows 电脑上执行：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows_exe.ps1
```

生成物在 `dist\房价整理工作台-Windows-免安装.zip`。这个包会把 Python 和依赖一起打进去，对方解压后直接双击
`房价整理工作台.exe`，不需要安装 Python 或 Node.js。PyInstaller 不能在 macOS 上交叉生成 Windows exe，
所以这一步必须在 Windows 环境里跑。

也可以从命令行打开 GUI：

```bash
python3 -m house_price_tool.web_main
```

Tkinter 旧界面仍保留为回退入口：

```bash
python3 -m house_price_tool.gui
```

前端开发可单独启动 Vite，开发模式会使用 mock API：

```bash
cd frontend
npm run dev
```

### 命令行

整理全部可识别 sheet：

```bash
house-price-tool normalize /path/input.xlsx --all
```

分析标准表：

```bash
house-price-tool analyze /path/normalized.xlsx -s Sheet1_整理后 -i 50
```

一步完成：

```bash
house-price-tool run /path/input.xlsx --all -i 50
```

`run` 默认只输出一个 `原文件名_整理分析后.xlsx`。如果需要保留单独的整理阶段文件，再显式传 `--normalized-output`。

图形界面和命令行的输出都统一放在项目目录的 `outputs/` 里，避免散落在微信下载目录、桌面或系统隐藏目录。
也可以直接用界面里的 `打开结果` 或 `打开文件夹` 查看。

## 设计原则

- normalizer 负责识别各种原始表
- analyzer 只处理标准长表
- 新格式只新增 parser，不改分析流程

## 许可证

[MIT License](LICENSE)

## Changelog

### v0.1.0（当前）

- 支持 7 种 Excel 格式自动识别与整理
- 分析模块：统计计算、数据校验、Excel 格式化报告输出
- pywebview + Vue 3 GUI，保留 Tkinter 回退入口
- CLI 入口：`normalize` / `analyze` / `run` 子命令
- macOS `.app` 打包脚本
