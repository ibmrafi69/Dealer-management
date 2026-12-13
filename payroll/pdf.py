import io
from datetime import datetime
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _fmt(val):
    if val is None:
        return "0.00"
    try:
        return f"{float(val):,.2f}"
    except Exception:
        return str(val)


def generate_salary_slip_pdf(group, employee, salary_month, salary_summary, payments, deductions):
    """
    Generates a professional single-page A4 Payslip PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    # Palette
    c_brand = colors.HexColor("#0f62fe")
    c_ink = colors.HexColor("#161616")
    c_muted = colors.HexColor("#525252")
    c_border = colors.HexColor("#e0e0e0")
    c_subtle = colors.HexColor("#f4f6f8")

    # Header
    title_style = ParagraphStyle("SlipTitle", parent=styles["Heading1"], fontSize=18, leading=22, textColor=c_ink, fontName="Helvetica-Bold")
    sub_style = ParagraphStyle("SlipSub", parent=styles["Normal"], fontSize=9, leading=13, textColor=c_muted)
    bold_sub = ParagraphStyle("BoldSub", parent=styles["Normal"], fontSize=10, leading=14, textColor=c_ink, fontName="Helvetica-Bold")

    header_table = Table(
        [
            [
                Paragraph("<b>AAFIA ENTERPRISE</b><br/><font size=8 color='#525252'>Universal Payroll | Mokrobpur Nangolkot Cumilla | Tel: 01815978808</font>", sub_style),
                Paragraph(f"<b>MONTHLY SALARY PAYSLIP</b><br/><font size=9 color='#0f62fe'><b>Month: {salary_month}</b></font>", ParagraphStyle("RightH", parent=title_style, alignment=2, fontSize=12, leading=16)),
            ]
        ],
        colWidths=[110 * mm, 72 * mm],
    )
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(header_table)
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_brand, spaceBefore=4, spaceAfter=8))

    # Employee Information Card
    emp_info_data = [
        [
            Paragraph(f"<b>Employee Name:</b> {employee.name}", sub_style),
            Paragraph(f"<b>Employee ID:</b> {employee.employee_id}", sub_style),
            Paragraph(f"<b>Designation:</b> {employee.designation}", sub_style),
        ],
        [
            Paragraph(f"<b>Phone:</b> {employee.phone}", sub_style),
            Paragraph(f"<b>Joining Date:</b> {employee.joining_date}", sub_style),
            Paragraph(f"<b>Status:</b> {salary_summary.get('status', 'Unpaid')}", sub_style),
        ],
    ]
    emp_table = Table(emp_info_data, colWidths=[65 * mm, 55 * mm, 62 * mm])
    emp_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_subtle),
        ("BOX", (0, 0), (-1, -1), 0.5, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(emp_table)
    story.append(Spacer(1, 10))

    # Earnings & Deductions Breakdown
    col_w = 91 * mm
    summary_data = [
        [
            Paragraph("<b>EARNINGS & SALARY BASE</b>", bold_sub),
            Paragraph("<b>DEDUCTIONS & ADJUSTMENTS</b>", bold_sub),
        ],
        [
            Paragraph(f"Monthly Base Salary: <b>BDT {_fmt(salary_summary.get('base_salary'))}</b>", sub_style),
            Paragraph(f"Total Deductions Applied: <b>BDT {_fmt(salary_summary.get('total_deductions'))}</b>", sub_style),
        ],
        [
            Paragraph(f"Gross Earned: <b>BDT {_fmt(salary_summary.get('gross_earned_salary', salary_summary.get('base_salary')))}</b>" + (f" <font color='#007a33'><b>(OT: +{_fmt(salary_summary.get('overtime_pay'))})</b></font>" if (salary_summary.get('overtime_pay') or 0) > 0 else ""), sub_style),
            Paragraph(f"Deduction Count: <b>{len(deductions)}</b>", sub_style),
        ],
        [
            Paragraph(f"<b>NET PAYABLE:</b> <font color='#0f62fe'><b>BDT {_fmt(salary_summary.get('net_payable'))}</b></font>", bold_sub),
            Paragraph(f"Remaining Advance Loan: <b>BDT {_fmt(salary_summary.get('advance_balance'))}</b>", sub_style),
        ],
    ]
    fin_table = Table(summary_data, colWidths=[col_w, col_w])
    fin_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf5ff")),
        ("BOX", (0, 0), (-1, -1), 0.5, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(fin_table)
    story.append(Spacer(1, 10))

    # Itemized Deductions list (if any)
    has_absent_ded = salary_summary.get("absent_deduction", 0) > 0
    if deductions or has_absent_ded:
        story.append(Paragraph("<b>Itemized Deductions for this Month:</b>", bold_sub))
        story.append(Spacer(1, 3))
        ded_rows = [["Date", "Reason / Explanation", "Amount (BDT)"]]
        if has_absent_ded:
            ded_rows.append([
                f"{salary_month}",
                f"Absenteeism ({salary_summary.get('absent_days')} days absent @ BDT {_fmt(salary_summary.get('per_day_salary'))}/day)",
                _fmt(salary_summary.get("absent_deduction")),
            ])
        for d in deductions:
            ded_rows.append([str(d.deduction_date), str(d.reason), _fmt(d.amount)])
        ded_table = Table(ded_rows, colWidths=[35 * mm, 115 * mm, 32 * mm])
        ded_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fff0f1")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#da1e28")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOX", (0, 0), (-1, -1), 0.5, c_border),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
            ("ALIGN", (2, 0), (2, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(ded_table)
        story.append(Spacer(1, 10))

    # Disbursements / Weekly Installments
    story.append(Paragraph("<b>Disbursement & Payment History for this Month:</b>", bold_sub))
    story.append(Spacer(1, 3))
    pay_rows = [["Trx ID", "Date", "Type", "Method", "Reference / Notes", "Amount (BDT)"]]
    for p in payments:
        pay_rows.append([
            p.transaction_id,
            str(p.payment_date),
            p.payment_type,
            p.payment_method,
            (p.reference_no or p.notes or "-")[:25],
            _fmt(p.amount),
        ])
    if not payments:
        pay_rows.append(["-", "-", "No disbursements recorded yet", "-", "-", "0.00"])

    pay_table = Table(pay_rows, colWidths=[38 * mm, 24 * mm, 30 * mm, 28 * mm, 32 * mm, 30 * mm])
    pay_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#defbe6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#198038")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BOX", (0, 0), (-1, -1), 0.5, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
        ("ALIGN", (5, 0), (5, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(pay_table)
    story.append(Spacer(1, 12))

    # Summary Totals Banner
    tot_data = [
        [
            Paragraph(f"Net Payable: <b>BDT {_fmt(salary_summary.get('net_payable'))}</b>", sub_style),
            Paragraph(f"Total Paid: <font color='#198038'><b>BDT {_fmt(salary_summary.get('total_paid'))}</b></font>", bold_sub),
            Paragraph(f"Remaining Due: <font color='#da1e28'><b>BDT {_fmt(salary_summary.get('remaining_salary'))}</b></font>", bold_sub),
            Paragraph(f"Status: <b>{salary_summary.get('status')}</b>", bold_sub),
        ]
    ]
    tot_table = Table(tot_data, colWidths=[45 * mm, 45 * mm, 48 * mm, 44 * mm])
    tot_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_subtle),
        ("BOX", (0, 0), (-1, -1), 1, c_brand),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    story.append(tot_table)
    story.append(Spacer(1, 35))

    # Signatures
    sig_data = [
        [
            Paragraph("____________________________<br/><b>Prepared By / Accountant</b>", sub_style),
            Paragraph("____________________________<br/><b>Employee Signature</b>", sub_style),
            Paragraph("____________________________<br/><b>Authorized Director / Owner</b>", sub_style),
        ]
    ]
    sig_table = Table(sig_data, colWidths=[60 * mm, 60 * mm, 62 * mm])
    sig_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
    ]))
    story.append(sig_table)

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def generate_payment_receipt_pdf(group, payment, employee, salary_summary):
    """
    Generates an official Payment Receipt Voucher PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    c_brand = colors.HexColor("#0f62fe")
    c_ink = colors.HexColor("#161616")
    c_muted = colors.HexColor("#525252")
    c_border = colors.HexColor("#e0e0e0")

    title_style = ParagraphStyle("VoucherTitle", parent=styles["Heading1"], fontSize=16, leading=20, textColor=c_ink, fontName="Helvetica-Bold")
    sub_style = ParagraphStyle("VoucherSub", parent=styles["Normal"], fontSize=9, leading=13, textColor=c_muted)
    bold_style = ParagraphStyle("VoucherBold", parent=styles["Normal"], fontSize=10, leading=14, textColor=c_ink, fontName="Helvetica-Bold")

    # Header
    head_table = Table(
        [
            [
                Paragraph("<b>AAFIA ENTERPRISE</b><br/><font size=8 color='#525252'>Mokrobpur Nangolkot Cumilla | Tel: 01815978808</font>", sub_style),
                Paragraph(f"<b>OFFICIAL SALARY PAYMENT VOUCHER</b><br/><font size=9 color='#0f62fe'><b>Voucher No: {payment.transaction_id}</b></font>", ParagraphStyle("RightH", parent=title_style, alignment=2, fontSize=12, leading=16)),
            ]
        ],
        colWidths=[105 * mm, 77 * mm],
    )
    story.append(head_table)
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_brand, spaceBefore=4, spaceAfter=10))

    # Payment details card
    details_data = [
        [
            Paragraph(f"<b>Payment Date:</b> {payment.payment_date}", sub_style),
            Paragraph(f"<b>Salary Month:</b> {payment.salary_month}", sub_style),
        ],
        [
            Paragraph(f"<b>Employee Name:</b> {employee.name}", bold_style),
            Paragraph(f"<b>Employee ID:</b> {employee.employee_id}", sub_style),
        ],
        [
            Paragraph(f"<b>Designation:</b> {employee.designation}", sub_style),
            Paragraph(f"<b>Phone:</b> {employee.phone}", sub_style),
        ],
        [
            Paragraph(f"<b>Payment Type:</b> {payment.payment_type}", sub_style),
            Paragraph(f"<b>Payment Channel:</b> {payment.payment_method}", sub_style),
        ],
        [
            Paragraph(f"<b>Reference / Cheque:</b> {payment.reference_no or 'N/A'}", sub_style),
            Paragraph(f"<b>Status:</b> {'REVERSED / CANCELLED' if payment.is_reversed else 'CONFIRMED'}", ParagraphStyle("Stat", parent=bold_style, textColor=colors.HexColor("#da1e28") if payment.is_reversed else colors.HexColor("#198038"))),
        ],
    ]
    card_table = Table(details_data, colWidths=[91 * mm, 91 * mm])
    card_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, c_border),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(card_table)
    story.append(Spacer(1, 15))

    # Big Amount Highlight Box
    amt_box = [
        [
            Paragraph("<b>AMOUNT DISBURSED</b>", ParagraphStyle("AmtLbl", parent=sub_style, alignment=1, fontSize=10)),
            Paragraph(f"<b>BDT {_fmt(payment.amount)}</b>", ParagraphStyle("AmtVal", parent=title_style, alignment=1, fontSize=22, textColor=colors.HexColor("#198038"))),
        ]
    ]
    amt_table = Table(amt_box, colWidths=[60 * mm, 122 * mm])
    amt_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#defbe6")),
        ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#198038")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(amt_table)
    story.append(Spacer(1, 15))

    if payment.notes:
        story.append(Paragraph(f"<b>Transaction Remarks:</b> {payment.notes}", sub_style))
        story.append(Spacer(1, 10))

    if payment.is_reversed:
        rev_box = [
            [Paragraph(f"<b>REVERSAL AUDIT NOTICE:</b> Reversed on {payment.reversal_date}. Reason: {payment.reversal_reason}", ParagraphStyle("Rev", parent=sub_style, textColor=colors.HexColor("#da1e28")))]
        ]
        rev_table = Table(rev_box, colWidths=[182 * mm])
        rev_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff0f1")),
            ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#da1e28")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(rev_table)
        story.append(Spacer(1, 15))

    # Balance Summary
    if salary_summary:
        bal_data = [
            [
                Paragraph(f"Month Net Payable: <b>BDT {_fmt(salary_summary.get('net_payable'))}</b>", sub_style),
                Paragraph(f"Paid So Far: <b>BDT {_fmt(salary_summary.get('total_paid'))}</b>", sub_style),
                Paragraph(f"Remaining Due: <b>BDT {_fmt(salary_summary.get('remaining_salary'))}</b>", bold_style),
            ]
        ]
        bal_table = Table(bal_data, colWidths=[60 * mm, 60 * mm, 62 * mm])
        bal_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f4f6f8")),
            ("BOX", (0, 0), (-1, -1), 0.5, c_border),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(bal_table)

    story.append(Spacer(1, 40))

    # Signatures
    sig_data = [
        [
            Paragraph("____________________________<br/><b>Received By (Employee)</b>", sub_style),
            Paragraph("____________________________<br/><b>Paid / Disbursed By</b>", sub_style),
            Paragraph("____________________________<br/><b>Authorized Manager</b>", sub_style),
        ]
    ]
    sig_table = Table(sig_data, colWidths=[60 * mm, 60 * mm, 62 * mm])
    sig_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
    ]))
    story.append(sig_table)

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()


def generate_monthly_salary_sheet_pdf(group, salary_month, sheet_data):
    """
    Generates Landscape Multi-Column Consolidated Monthly Salary Sheet PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )

    styles = getSampleStyleSheet()
    story = []

    c_brand = colors.HexColor("#0f62fe")
    c_ink = colors.HexColor("#161616")
    c_muted = colors.HexColor("#525252")
    c_border = colors.HexColor("#c6c6c6")

    title_style = ParagraphStyle("SheetTitle", parent=styles["Heading1"], fontSize=14, leading=18, textColor=c_ink, fontName="Helvetica-Bold")
    sub_style = ParagraphStyle("SheetSub", parent=styles["Normal"], fontSize=8, leading=11, textColor=c_muted)
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=8, leading=10, textColor=c_ink)
    bold_cell = ParagraphStyle("BoldCell", parent=styles["Normal"], fontSize=8, leading=10, textColor=c_ink, fontName="Helvetica-Bold")

    # Header
    head_table = Table(
        [
            [
                Paragraph("<b>AAFIA ENTERPRISE</b> — Universal Payroll<br/><font size=8 color='#525252'>Comprehensive Monthly Salary Sheet</font>", sub_style),
                Paragraph(f"<b>SALARY SHEET: {salary_month}</b><br/><font size=7 color='#525252'>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</font>", ParagraphStyle("RightH", parent=title_style, alignment=2)),
            ]
        ],
        colWidths=[160 * mm, 113 * mm],
    )
    story.append(head_table)
    story.append(HRFlowable(width="100%", thickness=1, color=c_brand, spaceBefore=3, spaceAfter=8))

    records = sheet_data["records"]
    totals = sheet_data["totals"]

    # Table columns: SL, ID, Name, Role, Base, Deductions, Net Payable, Paid, Remaining, Status
    headers = ["#", "Emp ID", "Staff Name", "Designation", "Base (৳)", "Deduct (৳)", "Net Pay (৳)", "Paid (৳)", "Due (৳)", "Status"]
    table_rows = [headers]

    for idx, r in enumerate(records, start=1):
        table_rows.append([
            str(idx),
            r["employee_code"],
            r["name"],
            r["designation"][:18],
            _fmt(r["base_salary"]),
            _fmt(r["total_deductions"]),
            _fmt(r["net_payable"]),
            _fmt(r["total_paid"]),
            _fmt(r["remaining_salary"]),
            r["status"],
        ])

    # Totals row
    table_rows.append([
        "TOTAL",
        "",
        f"{totals['total_employees']} Staff",
        "",
        _fmt(totals["total_base_expense"]),
        _fmt(totals["total_deductions"]),
        _fmt(totals["total_net_payable"]),
        _fmt(totals["total_paid"]),
        _fmt(totals["total_remaining"]),
        f"{totals['fully_paid_count']} Paid",
    ])

    col_widths = [10 * mm, 22 * mm, 45 * mm, 38 * mm, 28 * mm, 26 * mm, 28 * mm, 28 * mm, 28 * mm, 20 * mm]
    t = Table(table_rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f62fe")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (4, 0), (8, -1), "RIGHT"),
        ("ALIGN", (0, 0), (1, -1), "CENTER"),
        ("ALIGN", (9, 0), (9, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e0e0e0")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        # Totals row style
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f1f3f5")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#161616")),
    ]))

    story.append(t)
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()
