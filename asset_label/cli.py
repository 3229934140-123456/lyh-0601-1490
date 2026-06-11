import os
import sys
from typing import List, Optional

import click
from tabulate import tabulate

from . import database as db
from . import importer
from . import exporter
from .label_renderer import render_label, LABEL_SIZES


FIELD_LABELS = {
    "asset_no": "资产编号",
    "name": "资产名称",
    "category": "资产类别",
    "location": "存放位置",
    "owner": "责任人",
}


def _echo_header(title: str) -> None:
    click.secho(f"\n{'=' * 60}", fg="cyan")
    click.secho(f"  {title}", fg="cyan", bold=True)
    click.secho(f"{'=' * 60}\n", fg="cyan")


def _echo_ok(msg: str) -> None:
    click.secho(f"✓ {msg}", fg="green")


def _echo_warn(msg: str) -> None:
    click.secho(f"⚠ {msg}", fg="yellow")


def _echo_err(msg: str) -> None:
    click.secho(f"✗ {msg}", fg="red", err=True)


@click.group(
    context_settings={"help_option_names": ["-h", "--help"]},
    help="企业资产标签打印命令行工具 - 批量生成条码和标签文件",
)
@click.version_option(version="1.0.0", prog_name="asset-label")
def cli() -> None:
    db.init_db()


SIZE_CHOICES = list(LABEL_SIZES.keys())
SIZE_HELP = " | ".join(f"{k}={v['name']}" for k, v in LABEL_SIZES.items())

BARCODE_CHOICES = ["qrcode", "code128", "code39", "ean13", "ean8"]


@cli.command("import", short_help="从 CSV 或 Excel 文件导入资产清单")
@click.argument("file_path", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--auto-gen/--no-auto-gen",
    default=False,
    help="自动为缺少编号的资产生成连续编号",
)
@click.option("--prefix", default="AST-", help="自动生成编号的前缀 (默认: AST-)")
@click.option("--start", default=1, type=int, help="自动生成编号的起始数字")
@click.option("--digits", default=6, type=int, help="自动生成编号的数字位数")
def import_cmd(
    file_path: str, auto_gen: bool, prefix: str, start: int, digits: int
) -> None:
    _echo_header("导入资产清单")
    click.echo(f"源文件: {click.format_filename(file_path)}")
    if auto_gen:
        click.echo(f"自动生成编号: 前缀={prefix}, 起始={start}, 位数={digits}")
    click.echo()

    try:
        result = importer.import_file(
            file_path,
            auto_generate_nos=auto_gen,
            prefix=prefix,
            start=start,
            digits=digits,
        )
    except Exception as e:
        _echo_err(f"导入失败: {e}")
        sys.exit(1)

    _echo_ok(f"读取行数: {result['total_read']}")
    _echo_ok(f"成功导入: {result['inserted_count']} 条")
    if result["skipped_count"]:
        _echo_warn(f"跳过重复: {result['skipped_count']} 条")
        for s in result["skipped"][:10]:
            click.echo(f"  - {s['asset_no']}: {s['reason']}")
        if result["skipped_count"] > 10:
            click.echo(f"  ... 等共 {result['skipped_count']} 条")
    if result["error_count"]:
        _echo_err(f"错误: {result['error_count']} 条")
        for e in result["errors"][:10]:
            click.echo(f"  - 行 {e.get('row', '?')}: {e['error']}")

    total = db.get_assets()
    click.echo()
    _echo_ok(f"当前资产总数: {len(total)}")


@cli.command("preview", short_help="预览资产数据和缺失字段检查")
@click.option("--category", "-c", default=None, help="按类别筛选")
@click.option("--keyword", "-k", default=None, help="按关键字搜索")
@click.option(
    "--limit",
    "-n",
    default=20,
    type=int,
    show_default=True,
    help="显示前 N 条记录（0 表示全部）",
)
@click.option(
    "--missing-only",
    is_flag=True,
    help="只显示缺失字段的记录",
)
def preview_cmd(
    category: Optional[str], keyword: Optional[str], limit: int, missing_only: bool
) -> None:
    assets = db.get_assets(category=category, keyword=keyword)
    if not assets:
        _echo_warn("没有找到资产记录")
        return

    missing = importer.detect_missing_fields(assets)

    _echo_header(
        f"预览: 共 {missing['total_count']} 条"
        + (f" (类别: {category})" if category else "")
        + (f" (关键字: {keyword})" if keyword else "")
    )

    fm = missing["field_missing_count"]
    click.secho("字段缺失统计:", fg="cyan")
    for f, c in fm.items():
        if c > 0:
            click.echo(f"  {FIELD_LABELS.get(f, f)}: {c} 条缺失")
    click.echo()
    _echo_ok(f"记录完整: {missing['complete_count']} 条")
    if missing["incomplete_count"]:
        _echo_warn(f"字段缺失: {missing['incomplete_count']} 条")
    click.echo()

    show_assets = assets
    if missing_only:
        show_nos = {x["asset_no"] for x in missing["incomplete_items"]}
        show_assets = [a for a in assets if a["asset_no"] in show_nos]

    if limit > 0:
        show_assets = show_assets[:limit]

    if show_assets:
        table_data = []
        for a in show_assets:
            row = [
                a.get("asset_no", ""),
                (a.get("name") or "")[:20],
                a.get("category", ""),
                a.get("location", ""),
                a.get("owner", ""),
            ]
            table_data.append(row)
        click.echo(
                tabulate(
                    table_data,
                    headers=["资产编号", "名称", "类别", "位置", "责任人"],
                    tablefmt="simple",
                )
            )

    if missing["incomplete_count"] and (not missing_only or limit >= missing["incomplete_count"]):
        click.echo()
        click.secho("缺失字段详情（前20条):", fg="yellow")
        miss_items = missing["incomplete_items"][:20]
        miss_data = [
            [
                x["asset_no"],
                (x.get("name") or "")[:16],
                ", ".join(FIELD_LABELS.get(f, f) for f in x["missing_fields"]),
            ]
            for x in miss_items
        ]
        click.echo(
            tabulate(
                miss_data,
                headers=["资产编号", "名称", "缺失字段"],
                tablefmt="simple",
            )
        )

    cats = db.get_all_categories()
    if cats:
        click.echo()
        click.secho("资产类别列表:", fg="cyan")
        click.echo(", ".join(cats))


@cli.command("print", short_help="生成打印文件（创建批次并标记）")
@click.option("--category", "-c", default=None, help="按类别筛选打印范围")
@click.option(
    "--asset-no",
    "-a",
    "asset_nos",
    multiple=True,
    help="指定资产编号（可多次指定）",
)
@click.option(
    "--keyword",
    "-k",
    default=None,
    help="按关键字搜索打印",
)
@click.option(
    "--size",
    "-s",
    type=click.Choice(SIZE_CHOICES),
    default="medium",
    show_default=True,
    help=f"标签尺寸: {SIZE_HELP}",
)
@click.option(
    "--barcode",
    "-b",
    type=click.Choice(BARCODE_CHOICES),
    default="qrcode",
    show_default=True,
    help="条码/二维码类型",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["pdf", "png", "sheet"]),
    default="pdf",
    show_default=True,
    help="输出格式: pdf=PDF文件, png=单张图片, sheet=整页图片",
)
@click.option(
    "--output",
    "-o",
    "output_path",
    type=click.Path(dir_okay=False),
    help="输出文件路径",
)
@click.option("--remark", "-r", default=None, help="批次备注")
@click.option(
    "--yes",
    is_flag=True,
    help="跳过确认，直接生成",
)
def print_cmd(
    category: Optional[str],
    asset_nos: tuple,
    keyword: Optional[str],
    size: str,
    barcode: str,
    format: str,
    output_path: Optional[str],
    remark: Optional[str],
    yes: bool,
) -> None:
    nos_list = list(asset_nos) if asset_nos else None
    assets = db.get_assets(
        category=category, asset_nos=nos_list, keyword=keyword
    )

    if not assets:
        _echo_err("没有符合条件的资产记录")
        sys.exit(1)

    _echo_header("生成打印文件")
    click.echo(f"标签尺寸: {LABEL_SIZES[size]['name']}")
    click.echo(f"条码类型: {barcode}")
    click.echo(f"输出格式: {format.upper()}")
    click.echo(f"筛选条件: "
               + (f"类别={category} " if category else "")
               + (f"关键字={keyword} " if keyword else "")
               + (f"指定编号 {len(asset_nos)}个" if asset_nos else "全部"))
    _echo_ok(f"待打印: {len(assets)} 条记录")
    click.echo()

    missing = importer.detect_missing_fields(assets)
    if missing["incomplete_count"]:
        _echo_warn(
            f"注意: 有 {missing['incomplete_count']} 条记录存在字段缺失，"
            "打印可能影响标签质量"
        )
        if not yes:
            if not click.confirm("是否继续打印这些记录？", default=True):
                _echo_warn("已取消")
                return

    if not yes:
        if not click.confirm(f"确认生成 {len(assets)} 个标签？", default=True):
            _echo_warn("已取消")
            return

    asset_ids = [a["id"] for a in assets]
    try:
        result = exporter.print_labels(
            asset_ids,
            size_key=size,
            barcode_type=barcode,
            output_path=output_path,
            remark=remark,
            format=format,
        )
    except Exception as e:
        _echo_err(f"生成失败: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    batch = result["batch"]
    _echo_ok(f"批次编号: {batch['batch_no']} (ID={batch['batch_id']})")
    _echo_ok(f"标签数量: {batch['total_count']}")
    click.echo()
    click.secho("生成文件:", fg="cyan")
    for f in result["output_files"]:
        click.echo(f"  {f}")
    db.mark_batch_printed(batch["batch_id"])
    _echo_ok("已标记为已打印")


@cli.command("export", short_help="导出标签文件（不创建打印批次）")
@click.option("--category", "-c", default=None, help="按类别筛选")
@click.option(
    "--asset-no",
    "-a",
    "asset_nos",
    multiple=True,
    help="指定资产编号（可多次指定）",
)
@click.option("--keyword", "-k", default=None, help="按关键字搜索")
@click.option(
    "--size",
    "-s",
    type=click.Choice(SIZE_CHOICES),
    default="medium",
    show_default=True,
)
@click.option(
    "--barcode",
    "-b",
    type=click.Choice(BARCODE_CHOICES),
    default="qrcode",
    show_default=True,
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["pdf", "png", "sheet"]),
    default="pdf",
    show_default=True,
)
@click.option(
    "--output",
    "-o",
    "output_path",
    type=click.Path(dir_okay=False),
    required=True,
    help="输出文件路径",
)
@click.option(
    "--paper",
    "-p",
    type=click.Choice(["a4", "a5"]),
    default="a4",
    show_default=True,
    help="纸张大小（仅 PDF/sheet 格式有效）",
)
def export_cmd(
    category: Optional[str],
    asset_nos: tuple,
    keyword: Optional[str],
    size: str,
    barcode: str,
    format: str,
    output_path: str,
    paper: str,
) -> None:
    nos_list = list(asset_nos) if asset_nos else None
    assets = db.get_assets(
        category=category, asset_nos=nos_list, keyword=keyword
    )
    if not assets:
        _echo_err("没有符合条件的资产记录")
        sys.exit(1)

    _echo_header("导出标签文件")
    click.echo(f"导出数量: {len(assets)}")
    click.echo(f"标签尺寸: {LABEL_SIZES[size]['name']}")
    click.echo(f"条码类型: {barcode}")
    click.echo(f"输出: {output_path}")
    click.echo()

    try:
        if format == "pdf":
            out = exporter.export_pdf(
                assets,
                output_path,
                size_key=size,
                barcode_type=barcode,
                paper_size=paper,
            )
            files = [out]
        elif format == "png":
            out_dir = os.path.splitext(output_path)[0] + "_images"
            files = exporter.export_images(
                assets, out_dir, size_key=size, barcode_type=barcode
            )
        else:
            out_dir = os.path.splitext(output_path)[0] + "_sheets"
            files = exporter.export_sheet_images(
                assets,
                out_dir,
                size_key=size,
                barcode_type=barcode,
                paper_size=paper,
            )
    except Exception as e:
        _echo_err(f"导出失败: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    _echo_ok(f"成功导出 {len(files)} 个文件")
    for f in files:
        click.echo(f"  {f}")


@cli.command("check", short_help="检查打印批次和补打标签")
@click.option("--list", "-l", "list_batches", is_flag=True, help="列出所有打印批次")
@click.option(
    "--batch",
    "batch_id",
    default=None,
    help="查看指定批次详情（批次ID或编号）",
)
@click.option(
    "--reprint",
    "reprint_batch",
    default=None,
    help="补打指定批次（批次ID或编号）",
)
@click.option(
    "--asset-no",
    "-a",
    "reprint_nos",
    multiple=True,
    help="补打指定编号（配合 --reprint 使用）",
)
@click.option(
    "--all",
    "reprint_all",
    is_flag=True,
    help="补打整批所有标签",
)
@click.option(
    "--size",
    type=click.Choice(SIZE_CHOICES),
    default=None,
    help="补打时覆盖标签尺寸",
)
@click.option(
    "--barcode",
    type=click.Choice(BARCODE_CHOICES),
    default=None,
    help="补打时覆盖条码类型",
)
@click.option(
    "--output",
    "-o",
    "output_path",
    type=click.Path(dir_okay=False),
    help="补打输出文件路径",
)
@click.option(
    "--format",
    "-f",
    type=click.Choice(["pdf", "png"]),
    default="pdf",
    show_default=True,
    help="补打输出格式",
)
def check_cmd(
    list_batches: bool,
    batch_id: Optional[str],
    reprint_batch: Optional[str],
    reprint_nos: tuple,
    reprint_all: bool,
    size: Optional[str],
    barcode: Optional[str],
    output_path: Optional[str],
    format: str,
) -> None:
    if reprint_batch:
        _echo_header("补打标签")
        nos = list(reprint_nos) if reprint_nos else None
        try:
            result = exporter.reprint_labels(
                reprint_batch,
                asset_nos=nos,
                all_items=reprint_all,
                size_key=size,
                barcode_type=barcode,
                output_path=output_path,
                format=format,
            )
        except ValueError as e:
            _echo_err(str(e))
            sys.exit(1)
        except Exception as e:
            _echo_err(f"补打失败: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
        _echo_ok(f"批次: {result['batch']['batch_no']}")
        _echo_ok(f"补打数量: {len(result['reprinted_items'])}")
        for item in result["reprinted_items"]:
            click.echo(
                f"  {item['asset_no']} ({item.get('name','')} - 补打#{item['reprint']}"
            )
        click.echo()
        click.secho("补打文件:", fg="cyan")
        for f in result["output_files"]:
            click.echo(f"  {f}")
        return

    if batch_id:
        batch = db.get_batch(batch_id)
        if not batch:
            _echo_err(f"批次不存在: {batch_id}")
            sys.exit(1)
        _echo_header(f"批次详情: {batch['batch_no']}")
        info_rows = [
            ["批次编号", batch["batch_no"]],
            ["批次ID", batch["id"]],
            ["标签尺寸", LABEL_SIZES.get(batch["label_size"], {}).get("name", batch["label_size"])],
            ["条码类型", batch["barcode_type"]],
            ["标签总数", batch["total_count"]],
            ["已打印数", batch["printed_count"]],
            ["状态", batch["status"]],
            ["备注", batch.get("remark", "-")],
            ["创建时间", batch["created_at"]],
        ]
        click.echo(tabulate(info_rows, tablefmt="simple"))
        click.echo()
        click.secho(f"标签列表:", fg="cyan")
        items = batch["items"]
        rows = []
        asset_cache = {a["id"]: a for a in db.get_assets()}
        for it in items:
            a = asset_cache.get(it["asset_id"], {})
            rows.append([
                it["asset_no"], a.get("name", ""),
                "补#{}".format(it["reprint"]) if it["reprint"] else "-",
                it["printed_at"] or "-",
            ])
        click.echo(tabulate(rows, headers=["资产编号", "名称", "补打", "打印时间"], tablefmt="simple"))
        return

    _echo_header("打印批次列表")
    batches = db.list_batches()
    if not batches:
        _echo_warn("暂无打印批次")
        return
    rows = []
    for b in batches:
        rows.append([
            b["id"],
            b["batch_no"],
            LABEL_SIZES.get(b["label_size"], {}).get("name", b["label_size"]),
            b["barcode_type"],
            f"{b['printed_count']}/{b['total_count']}",
            b["status"],
            b["created_at"][:19].replace("T", " "),
        ])
    click.echo(
        tabulate(
            rows,
            headers=["ID", "批次号", "尺寸", "条码", "进度", "状态", "时间"],
            tablefmt="simple",
        )
    )


if __name__ == "__main__":
    cli()
