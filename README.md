# 企业资产标签打印命令行工具

批量生成企业资产条码 / 二维码标签，支持从清单导入、按类别筛选、多种尺寸和条码样式、预览缺失字段、批次记录与补打。

## 功能特性

- **import**: 从 CSV / Excel 导入资产清单，自动跳过重复编号、为缺失编号生成连续编号
- **preview**: 预览资产数据，检查缺失字段，按类别 / 关键字筛选
- **print**: 创建打印批次并生成 PDF / PNG 打印文件，自动记录已打印
- **export**: 导出标签文件（不创建批次），支持 PDF、单张 PNG、整页 PNG
- **check**: 查看批次历史，按资产编号补打单张或整组标签
- 支持 5 种标签尺寸（40×30mm ~ 100×60mm，A7 纸）
- 支持二维码（QR Code）和多种条形码（Code128、Code39、EAN13、EAN8）
- 自动识别中英文字体（微软雅黑 / 思源黑体 / PingFang）
- 数据本地存储于 SQLite 数据库 `asset_labels.db`

## 快速安装

```powershell
# 推荐 Python 3.9+
pip install -r requirements.txt
```

或直接安装为可执行命令：

```powershell
pip install -e .
```

## 快速开始

```powershell
# 1. 安装依赖
pip install -r requirements.txt

# 2. 查看帮助
python -m asset_label --help
# 或安装后直接： asset-label --help

# 3. 导入示例数据（自动为缺失编号生成连续编号）
python -m asset_label import examples/assets_sample.csv --auto-gen

# 4. 预览资产数据和缺失字段
python -m asset_label preview
python -m asset_label preview --category "IT设备-笔记本电脑" --missing-only

# 5. 生成打印文件（默认中标签 60×40mm，二维码，PDF）
python -m asset_label print --category "IT设备-笔记本电脑" --size large --yes

# 6. 补打标签
python -m asset_label check                # 查看批次列表
python -m asset_label check --batch 1       # 查看批次详情
python -m asset_label check --reprint 1 -a IT-001 -a IT-002   # 补打单张
python -m asset_label check --reprint Bxxxxxxxxx --all        # 补打整批
```

## 命令详解

### 1. import - 导入资产清单

```
asset-label import FILE [OPTIONS]
```

| 参数 | 说明 | 默认 |
|------|------|------|
| `FILE` | CSV 或 Excel 文件路径（必填） | - |
| `--auto-gen / --no-auto-gen` | 为缺失编号自动生成连续编号 | 关闭 |
| `--prefix` | 自动生成编号前缀 | `AST-` |
| `--start` | 起始数字 | `1` |
| `--digits` | 数字部分位数 | `6` |

**支持的列名**（中英文自动匹配，表头不区分大小写）：

| 字段 | 中文列名示例 | 英文列名示例 |
|------|-------------|-------------|
| 资产编号 (必填) | 资产编号, 资产编码, 编号 | asset_no, code, no |
| 资产名称 | 资产名称, 名称 | name, asset_name |
| 资产类别 | 类别, 分类 | category, type |
| 存放位置 | 存放位置, 位置, 地点 | location, place |
| 责任人 | 责任人, 保管人, 使用人, 负责人 | owner, manager, user |
| 备注 / 描述 | 备注, 说明, 描述 | description, remark, note |

示例：

```powershell
# 导入 CSV，自动补全缺失编号（沿用已有编号前缀和格式）
asset-label import examples/assets_sample.csv --auto-gen

# 导入 Excel，自定义编号前缀为 DEV-，起始 100，8 位数字
asset-label import my_assets.xlsx --auto-gen --prefix DEV- --start 100 --digits 8
```

### 2. preview - 预览与缺失字段检查

```
asset-label preview [OPTIONS]
```

| 参数 | 说明 |
|------|------|
| `-c, --category` | 按类别筛选 |
| `-k, --keyword` | 按关键字搜索（编号/名称/位置/责任人） |
| `-n, --limit` | 显示前 N 条（0=全部），默认 20 |
| `--missing-only` | 只显示有缺失字段的记录 |

示例：

```powershell
# 查看所有资产，并列出缺失字段
asset-label preview

# 筛选类别并只看缺失记录
asset-label preview -c "IT设备-笔记本电脑" --missing-only

# 关键字搜索"研发部"的所有设备
asset-label preview -k 研发部 -n 50
```

### 3. print - 生成打印文件（创建批次）

```
asset-label print [OPTIONS]
```

| 参数 | 说明 | 默认 |
|------|------|------|
| `-c, --category` | 按类别筛选打印范围 | - |
| `-a, --asset-no` | 指定资产编号（可多次指定） | - |
| `-k, --keyword` | 按关键字筛选 | - |
| `-s, --size` | 标签尺寸：small / medium / large / xlarge / a7 | `medium` |
| `-b, --barcode` | 条码类型：qrcode / code128 / code39 / ean13 / ean8 | `qrcode` |
| `-f, --format` | 输出格式：pdf / png / sheet（整页PNG） | `pdf` |
| `-o, --output` | 输出文件路径 | 自动生成到 `output/` |
| `-r, --remark` | 批次备注 | - |
| `--yes` | 跳过交互确认 | 关闭 |

**标签尺寸表**：

| 键值 | 尺寸 | 适用场景 |
|------|------|---------|
| `small` | 40 × 30 mm | 小型设备、配件 |
| `medium` | 60 × 40 mm | 通用标签（默认） |
| `large` | 80 × 50 mm | 大型家具、设备 |
| `xlarge` | 100 × 60 mm | 机房服务器、机柜 |
| `a7` | 74 × 105 mm | A7 整页纸 |

示例：

```powershell
# 打印所有 IT 笔记本电脑，大标签，二维码，PDF
asset-label print -c "IT设备-笔记本电脑" -s large --yes

# 打印指定 3 个编号，中标签，Code128 条形码，导出单张 PNG
asset-label print -a IT-001 -a IT-002 -a IT-008 -b code128 -f png -o labels.png

# 打印机房所有设备（关键字），特大标签，直接输出到指定文件
asset-label print -k 机房 -s xlarge -o output/server_labels.pdf --yes
```

### 4. export - 导出标签（不创建批次）

```
asset-label export -o OUTPUT [OPTIONS]
```

与 `print` 相似但**不写入打印批次记录**，适用于测试或重复导出。

额外参数：

| 参数 | 说明 | 默认 |
|------|------|------|
| `-p, --paper` | 纸张：a4 / a5（仅 PDF/sheet 有效） | `a4` |
| `-o, --output` | 输出文件路径（必填） | - |

### 5. check - 批次管理与补打标签

```
asset-label check [OPTIONS]
```

| 参数 | 说明 |
|------|------|
| `-l, --list` | 列出所有批次（默认行为） |
| `--batch <ID或编号>` | 查看指定批次详情 |
| `--reprint <ID或编号>` | 补打该批次（配合 -a 或 --all） |
| `-a, --asset-no` | 补打指定资产编号（可多次） |
| `--all` | 补打整批所有标签 |
| `--size` | 补打时覆盖标签尺寸（可选） |
| `--barcode` | 补打时覆盖条码类型（可选） |
| `-o, --output` | 补打输出文件路径 |
| `-f, --format` | 补打格式：pdf / png |

示例：

```powershell
# 查看批次列表
asset-label check

# 查看批次 1 详细明细
asset-label check --batch 1
# 或用批次号查询
asset-label check --batch B20250611120000

# 补打批次 1 中 IT-001 和 IT-002（会自动标注"补#1"等序号）
asset-label check --reprint 1 -a IT-001 -a IT-002

# 补打整批所有标签
asset-label check --reprint 1 --all

# 补打同时切换尺寸和条码类型
asset-label check --reprint B20250611120000 -a IT-007 -s large -b code128
```

## 输出目录结构

```
项目根目录/
├── asset_labels.db           # SQLite 数据库（首次运行自动创建）
├── output/                   # 默认输出目录
│   ├── labels_Bxxxxxxxxx.pdf      # print 命令输出
│   └── reprint_Bxxxxxxxxx_*.pdf   # 补打输出
├── examples/
│   └── assets_sample.csv     # 示例资产清单
└── asset_label/              # 源码
    ├── cli.py                # CLI 入口
    ├── database.py           # SQLite 数据层
    ├── importer.py           # CSV/Excel 导入
    ├── barcode_generator.py  # 条码/二维码生成
    ├── label_renderer.py     # 标签图像渲染
    └── exporter.py           # PDF/PNG 导出
```

## 常见问题

**Q1: 导入时有些行的资产编号为空？**
使用 `--auto-gen` 参数，程序会根据现有编号的前缀格式自动生成；如果没有参考编号，则使用 `--prefix --start --digits` 指定的规则。

**Q2: Windows 下打印中文是乱码/方块？**
程序优先使用系统内的「微软雅黑」「黑体」等中文 TTF。若仍异常，请确认 `C:\Windows\Fonts\msyh.ttc` 是否存在。

**Q3: 如何自定义布局（每页列数、边距）？**
修改 `asset_label/exporter.py` 中 `export_pdf` 的 `columns / rows / margin_mm / gap_mm` 参数调用，或在代码中扩展 CLI 选项。

**Q4: 如何清空所有数据重新导入？**
直接删除 `asset_labels.db` 文件，下次运行会自动重建。
