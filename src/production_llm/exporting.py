"""Export the computed result; source strings are never spreadsheet formulas."""
from io import BytesIO
import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment


def workbook_bytes(result):
    wb = Workbook()
    meta = wb.active
    meta.title = "查詢與來源"
    rows = [("指標", result["metric"]), ("單位", result["unit"]),
            ("來源", result["source"]["filename"]), ("SHA-256", result["source"]["sha256"]),
            ("查詢條件", json.dumps(result["filters"], ensure_ascii=False)),
            ("總完成量", result["total_qty"]), ("型號數", result["model_count"]),
            ("型號＋規格數", result["product_count"]), ("客戶數", result["customer_count"]),
            ("零量列", result["zero_rows"]), ("負量列", result["negative_rows"]), ("空量列", result["null_qty_rows"]),
            ("來源涵蓋天數", result["coverage"]["available_days"]), ("請求天數", result["coverage"]["requested_days"]),
            ("明細限制", "明細僅前500列；彙總工作表完整" if result["details_truncated"] else "明細完整"),
            *[("注意事項", w) for w in result["warnings"]]]
    for row in rows:
        meta.append(row)
    groups = [("每日班別", "daily"), ("產線班別", "lines"), ("客戶", "customers"),
              ("型號與規格", "products"), ("客戶產品", "customer_products"), ("產線每日", "heatmap"), ("班別", "shifts"), ("明細最多500列", "details")]
    titles = {"date":"日期", "shift":"班別", "qty":"完成量（件）", "line":"產線", "customer":"客戶", "model":"型號", "spec":"規格", "share_pct":"完成量佔比（%）"}
    for title, key in groups:
        ws = wb.create_sheet(title)
        data = result[key]
        if not data:
            ws.append(["無符合條件的正量資料"])
            continue
        keys = list(data[0])
        ws.append([titles.get(k,k) for k in keys])
        for row in data:
            ws.append([row[k] for k in keys])
        ws.auto_filter.ref = ws.dimensions
    for ws in wb:
        ws.freeze_panes = "A2"
        for row in ws:
            for cell in row:
                if isinstance(cell.value,str):
                    cell.data_type = "s"
                if cell.row == 1:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="163B3B")
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(65, max(14, max(len(str(c.value or "")) for c in col[:100]) + 2))
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
