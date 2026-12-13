import io
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def generate_salary_sheet_excel(group, salary_month, sheet_data):
    """
    Generates a professionally formatted Excel workbook (.xlsx) for the monthly salary sheet.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = f"Salary {salary_month}"

    # Fills & Fonts
    fill_header = PatternFill(start_color="0F62FE", end_color="0F62FE", fill_type="solid")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_title = Font(name="Calibri", size=14, bold=True, color="161616")
    font_sub = Font(name="Calibri", size=10, italic=True, color="525252")
    font_bold = Font(name="Calibri", size=10, bold=True)
    font_normal = Font(name="Calibri", size=10)

    thin_border = Border(
        left=Side(style="thin", color="E0E0E0"),
        right=Side(style="thin", color="E0E0E0"),
        top=Side(style="thin", color="E0E0E0"),
        bottom=Side(style="thin", color="E0E0E0"),
    )
    double_bottom_border = Border(
        top=Side(style="thin", color="161616"),
        bottom=Side(style="double", color="161616"),
    )

    # 1. Company Header
    ws.merge_cells("A1:J1")
    ws["A1"] = "AAFIA ENTERPRISE — Universal Payroll"
    ws["A1"].font = font_title
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws.merge_cells("A2:J2")
    ws["A2"] = f"Comprehensive Monthly Salary Sheet for Month: {salary_month}"
    ws["A2"].font = font_sub
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")

    # 2. Table Headers
    headers = [
        "SL #",
        "Employee ID",
        "Employee Name",
        "Designation",
        "Base Salary (৳)",
        "Deductions (৳)",
        "Net Payable (৳)",
        "Total Paid (৳)",
        "Remaining (৳)",
        "Status",
    ]

    header_row = 4
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=header)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center")

    records = sheet_data["records"]
    totals = sheet_data["totals"]

    # 3. Data Rows
    current_row = header_row + 1
    for idx, r in enumerate(records, start=1):
        ws.cell(row=current_row, column=1, value=idx).alignment = Alignment(horizontal="center")
        ws.cell(row=current_row, column=2, value=r["employee_code"]).alignment = Alignment(horizontal="center")
        ws.cell(row=current_row, column=3, value=r["name"])
        ws.cell(row=current_row, column=4, value=r["designation"])

        c_base = ws.cell(row=current_row, column=5, value=float(r["base_salary"]))
        c_base.number_format = "#,##0.00"

        c_ded = ws.cell(row=current_row, column=6, value=float(r["total_deductions"]))
        c_ded.number_format = "#,##0.00"

        c_net = ws.cell(row=current_row, column=7, value=float(r["net_payable"]))
        c_net.number_format = "#,##0.00"

        c_paid = ws.cell(row=current_row, column=8, value=float(r["total_paid"]))
        c_paid.number_format = "#,##0.00"

        c_rem = ws.cell(row=current_row, column=9, value=float(r["remaining_salary"]))
        c_rem.number_format = "#,##0.00"

        c_stat = ws.cell(row=current_row, column=10, value=r["status"])
        c_stat.alignment = Alignment(horizontal="center")

        for col_idx in range(1, 11):
            cell = ws.cell(row=current_row, column=col_idx)
            cell.font = font_normal
            cell.border = thin_border

        current_row += 1

    # 4. Totals Row
    ws.cell(row=current_row, column=1, value="TOTAL").alignment = Alignment(horizontal="center")
    ws.cell(row=current_row, column=2, value="")
    ws.cell(row=current_row, column=3, value=f"{totals['total_employees']} Staff").font = font_bold
    ws.cell(row=current_row, column=4, value="")

    t_base = ws.cell(row=current_row, column=5, value=float(totals["total_base_expense"]))
    t_base.number_format = "#,##0.00"

    t_ded = ws.cell(row=current_row, column=6, value=float(totals["total_deductions"]))
    t_ded.number_format = "#,##0.00"

    t_net = ws.cell(row=current_row, column=7, value=float(totals["total_net_payable"]))
    t_net.number_format = "#,##0.00"

    t_paid = ws.cell(row=current_row, column=8, value=float(totals["total_paid"]))
    t_paid.number_format = "#,##0.00"

    t_rem = ws.cell(row=current_row, column=9, value=float(totals["total_remaining"]))
    t_rem.number_format = "#,##0.00"

    ws.cell(row=current_row, column=10, value=f"{totals['fully_paid_count']} Paid").alignment = Alignment(horizontal="center")

    for col_idx in range(1, 11):
        cell = ws.cell(row=current_row, column=col_idx)
        cell.font = font_bold
        cell.border = double_bottom_border
        cell.fill = PatternFill(start_color="F1F3F5", end_color="F1F3F5", fill_type="solid")

    # 5. Column Width Autofit
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val_str = str(cell.value or "")
            if cell.row in (1, 2):  # skip merged titles
                continue
            max_len = max(max_len, len(val_str))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
