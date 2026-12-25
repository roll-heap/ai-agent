from pathlib import Path
from collections import defaultdict

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption


PDF_PATH = Path(
    "/Users/wwzhong/code/python/ai-agent/learn_partner/AI-Agents-in-Depth-zh-CN.pdf"
)

OUTPUT_PATH = Path("code_recovery_result.txt")

# 同一视觉行内，多个文本片段的 Y 坐标允许存在的误差（PDF points）
LINE_Y_TOLERANCE = 2.0


def get_bbox(cell):
    """获取文本单元格的 BoundingBox。"""
    return cell.rect.to_bounding_box()


def get_center_y(bbox):
    """获取文本单元格垂直中心坐标。"""
    return (bbox.t + bbox.b) / 2


def get_center_x(bbox):
    """获取文本单元格水平中心坐标。"""
    return (bbox.l + bbox.r) / 2


def extract_code_lines(parsed_page, code_bbox):
    """
    从 PDF 页面中提取指定代码块区域内的文本行。

    1. 根据代码块 bbox 筛选文本单元格。
    2. 按 Y 坐标分组，合并同一行的文本片段。
    3. 按 X 坐标排列同一行的文本片段。
    4. 按从上到下的顺序输出。
    """

    page_height = parsed_page.dimension.height

    # textline_cells 在 Docling Parse 后端中已经转换为 TOPLEFT。
    # 将代码块 bbox 转换为相同坐标系。
    code_bbox = code_bbox.to_top_left_origin(page_height)

    matched_cells = []

    for cell in parsed_page.textline_cells:
        cell_bbox = get_bbox(cell)

        # 与 Docling 后端 get_text_in_rect 使用相同的重叠比例判断。
        overlap = cell_bbox.intersection_over_self(code_bbox)

        if overlap > 0.5:
            matched_cells.append({
                "text": cell.orig or cell.text,
                "bbox": cell_bbox,
                "center_y": get_center_y(cell_bbox),
                "center_x": get_center_x(cell_bbox),
                "height": cell_bbox.height,
            })

    # 从上到下排序
    matched_cells.sort(
        key=lambda item: (
            item["center_y"],
            item["center_x"],
        )
    )

    # 将同一视觉行的文本片段合并
    lines = []

    for cell in matched_cells:
        if not lines:
            lines.append({
                "center_y": cell["center_y"],
                "height": cell["height"],
                "cells": [cell],
            })
            continue

        current_line = lines[-1]

        tolerance = max(
            LINE_Y_TOLERANCE,
            min(current_line["height"], cell["height"]) * 0.35,
        )

        if abs(
            cell["center_y"] - current_line["center_y"]
        ) <= tolerance:
            current_line["cells"].append(cell)

            # 更新当前行中心，减少不同字号带来的误差
            current_line["center_y"] = sum(
                item["center_y"]
                for item in current_line["cells"]
            ) / len(current_line["cells"])
        else:
            lines.append({
                "center_y": cell["center_y"],
                "height": cell["height"],
                "cells": [cell],
            })

    # 每一行内部按 X 坐标排序，再拼接
    result = []

    for line in lines:
        line["cells"].sort(
            key=lambda item: item["center_x"]
        )

        line_text = "".join(
            item["text"]
            for item in line["cells"]
        )

        result.append(line_text)

    return result


def main():
    if not PDF_PATH.exists():
        raise FileNotFoundError(PDF_PATH)

    # 保留 PDF 每一页的解析结果
    pipeline_options = PdfPipelineOptions(
        do_ocr=False,
        do_table_structure=True,
        generate_parsed_pages=True,
    )

    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=pipeline_options
            )
        },
    )

    conversion_result = converter.convert(
        PDF_PATH,
        raises_on_error=False,
    )

    # 建立页码与解析页面的映射
    pages = {
        page.page_no: page
        for page in conversion_result.pages
    }

    output = []

    code_index = 0

    for item, _ in conversion_result.document.iterate_items(
        with_groups=False,
        traverse_pictures=True,
    ):
        label = getattr(item.label, "value", str(item.label))

        if label != "code":
            continue

        code_index += 1

        output.append("=" * 80)
        output.append(f"代码块 #{code_index}")
        output.append(f"Docling 原始文本：\n{item.orig}")

        provenance_list = getattr(item, "prov", None) or []

        for provenance_index, provenance in enumerate(
            provenance_list,
            start=1,
        ):
            page_no = provenance.page_no
            page = pages.get(page_no)

            output.append("")
            output.append(
                f"--- 来源区域 #{provenance_index}，页码：{page_no} ---"
            )

            if page is None or page.parsed_page is None:
                output.append("页面解析数据不存在")
                continue

            recovered_lines = extract_code_lines(
                parsed_page=page.parsed_page,
                code_bbox=provenance.bbox,
            )

            recovered_text = "\n".join(recovered_lines)

            output.append("恢复后的文本：")
            output.append(recovered_text)

            output.append("")
            output.append("逐行 repr（用于检查空格和缩进）：")

            for line in recovered_lines:
                output.append(repr(line))

    OUTPUT_PATH.write_text(
        "\n".join(output),
        encoding="utf-8",
    )

    print(f"代码块数量：{code_index}")
    print(f"验证结果已写入：{OUTPUT_PATH.resolve()}")


if __name__ == "__main__":
    main()