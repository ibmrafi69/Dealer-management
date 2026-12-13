import io
from datetime import datetime
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to dynamically render 'Page X of Y' in header.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#334155"))
        self.drawRightString(
            A4[0] - 8 * mm,
            A4[1] - 8 * mm,
            f"Page {self._pageNumber} of {page_count}",
        )
        self.restoreState()


def generate_partner_ledger_pdf(statement_data: dict) -> bytes:
    """
    Generates an official Business Partner Ledger PDF statement
    matching the exact reference document layout (100486.pdf).
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=8 * mm,
        rightMargin=8 * mm,
        topMargin=8 * mm,
        bottomMargin=8 * mm,
    )

    styles = getSampleStyleSheet()

    company_style = ParagraphStyle(
        "PDFCompany",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        alignment=1,
        textColor=colors.HexColor("#0f172a"),
    )
    title_style = ParagraphStyle(
        "PDFTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        alignment=1,
        textColor=colors.HexColor("#1e293b"),
    )

    info_label = ParagraphStyle(
        "InfoLabel",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#0f172a"),
    )
    info_val = ParagraphStyle(
        "InfoVal",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1e293b"),
    )
    info_val_bold = ParagraphStyle(
        "InfoValBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10.5,
        textColor=colors.HexColor("#0f172a"),
    )

    th_center = ParagraphStyle(
        "THCenter",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=8.5,
        alignment=1,
        textColor=colors.HexColor("#0f172a"),
    )
    th_right = ParagraphStyle(
        "THRight",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=8.5,
        alignment=2,
        textColor=colors.HexColor("#0f172a"),
    )

    td_left = ParagraphStyle(
        "TDLeft",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.8,
        leading=8.2,
        textColor=colors.HexColor("#0f172a"),
    )
    td_center = ParagraphStyle(
        "TDCenter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.8,
        leading=8.2,
        alignment=1,
        textColor=colors.HexColor("#0f172a"),
    )
    td_right = ParagraphStyle(
        "TDRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.8,
        leading=8.2,
        alignment=2,
        textColor=colors.HexColor("#0f172a"),
    )
    td_right_bold = ParagraphStyle(
        "TDRightBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=7,
        leading=8.5,
        alignment=2,
        textColor=colors.HexColor("#0f172a"),
    )

    story = []

    partner = statement_data["partner"]
    group = statement_data["group"]
    month_label = statement_data.get("month_label", "")

    company_heading = group.name if group else partner.name
    story.append(Paragraph(company_heading, company_style))
    story.append(Paragraph("Business Partner Ledger", title_style))
    story.append(Spacer(1, 2 * mm))

    cl_str = statement_data.get("closing_balance_formatted") or f"{statement_data['closing_balance']:,.2f}"

    meta_table_data = [
        [
            Paragraph("Partner Code &amp; Name", info_label),
            Paragraph(":", info_label),
            Paragraph(f"<b>{partner.code}</b> {partner.name}", info_val_bold),
            Paragraph("Month Period", info_label),
            Paragraph(":", info_label),
            Paragraph(f"<b>{month_label}</b>", info_val_bold),
        ],
        [
            Paragraph("Partner Address", info_label),
            Paragraph(":", info_label),
            Paragraph(partner.address or "-", info_val),
            Paragraph("Total Debit (Tk.)", info_label),
            Paragraph(":", info_label),
            Paragraph(f"<b>{statement_data['total_debit']:,.2f}</b>", info_val),
        ],
        [
            Paragraph("Phone Number", info_label),
            Paragraph(":", info_label),
            Paragraph(partner.phone or "-", info_val),
            Paragraph("Net Balance (Tk.)", info_label),
            Paragraph(":", info_label),
            Paragraph(f"<b>{cl_str}</b>", info_val_bold),
        ],
    ]

    meta_table = Table(meta_table_data, colWidths=[110, 10, 180, 110, 10, 130])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 1.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 2.5 * mm))

    col_widths = [48, 56, 56, 106, 50, 50, 60, 56, 36, 32]
    headers = [
        Paragraph("Date", th_center),
        Paragraph("Document No", th_center),
        Paragraph("Doc Type", th_center),
        Paragraph("Narration", th_center),
        Paragraph("Debit(Tk.)", th_right),
        Paragraph("Credit(Tk.)", th_right),
        Paragraph("Balance(Tk.)", th_right),
        Paragraph("Bank/Cash", th_center),
        Paragraph("Allocation<br/>No", th_center),
        Paragraph("UNAllocated<br/>Amount", th_center),
    ]

    table_data = [headers]

    for r in statement_data["rows"]:
        alloc_str = r.get("allocation_no") or ""
        unalloc_val = r.get("unallocated_amount") or Decimal("0.00")
        unalloc_str = f"{unalloc_val:,.2f}" if unalloc_val else "0"

        table_data.append([
            Paragraph(r["date"].strftime("%d.%m.%Y"), td_center),
            Paragraph(r["document_number"], td_center),
            Paragraph(r["document_type"], td_left),
            Paragraph(r["narration"] or "-", td_left),
            Paragraph(f"{r['debit']:,.2f}" if r["debit"] > 0 else "0", td_right),
            Paragraph(f"{r['credit']:,.2f}" if r["credit"] > 0 else "0", td_right),
            Paragraph(r["balance_formatted"], td_right_bold),
            Paragraph(r["bank_cash"] or "-", td_center),
            Paragraph(alloc_str, td_center),
            Paragraph(unalloc_str, td_center),
        ])

    tx_table_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#334155")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]

    tx_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    tx_table.setStyle(TableStyle(tx_table_style))
    story.append(tx_table)
    story.append(Spacer(1, 3 * mm))

    summary_data = [
        [
            Paragraph("<b>Total Debit:</b>", info_label),
            Paragraph(f"<b>Tk. {statement_data['total_debit']:,.2f}</b>", td_right_bold),
            Paragraph("<b>Total Credit:</b>", info_label),
            Paragraph(f"<b>Tk. {statement_data['total_credit']:,.2f}</b>", td_right_bold),
            Paragraph("<b>Net Balance:</b>", info_label),
            Paragraph(f"<b>{cl_str}</b>", td_right_bold),
        ]
    ]
    summary_table = Table(summary_data, colWidths=[80, 100, 80, 100, 90, 100])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(summary_table)

    doc.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()
