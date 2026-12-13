import io
from datetime import datetime
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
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


def generate_memo_pdf(memo) -> bytes:
    """
    Generate a high-quality, professional printable A4 PDF for a CreditMemo.
    Matches the AAFiA ENTERPRISE official document design.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    styles = getSampleStyleSheet()

    # Base typography styles
    title_style = ParagraphStyle(
        "MemoTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=23,
        textColor=colors.HexColor("#0f172a"),
    )
    subtitle_style = ParagraphStyle(
        "MemoSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#1e3a8a"),
    )
    group_style = ParagraphStyle(
        "MemoGroup",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )

    doc_type_style = ParagraphStyle(
        "MemoDocType",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        alignment=2,  # Right aligned
        textColor=colors.HexColor("#1e293b"),
    )
    meta_val_style = ParagraphStyle(
        "MetaVal",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        alignment=2,
        textColor=colors.HexColor("#2563eb"),
    )
    meta_sub_style = ParagraphStyle(
        "MetaSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=colors.HexColor("#334155"),
    )

    body_style = ParagraphStyle(
        "TableBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#334155"),
    )
    body_bold = ParagraphStyle(
        "TableBodyBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#0f172a"),
    )
    body_center = ParagraphStyle(
        "TableBodyCenter",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        alignment=1,
        textColor=colors.HexColor("#475569"),
    )
    body_right = ParagraphStyle(
        "TableBodyRight",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=colors.HexColor("#0f172a"),
    )
    body_right_bold = ParagraphStyle(
        "TableBodyRightBold",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        alignment=2,
        textColor=colors.HexColor("#0f172a"),
    )

    story = []

    # 1. Header Section with AAFIA ENTERPRISE Details
    header_left = [
        Paragraph("AAFiA ENTERPRISE", title_style),
        Spacer(1, 1.5 * mm),
        Paragraph("Proprietor: <b>Ariful Islam</b> · Mobile: <b>01815978808</b>", subtitle_style),
        Spacer(1, 1 * mm),
        Paragraph("Address: <b>Mokrobpur Bazar, Nangalkot, Cumilla</b>", group_style),
        Spacer(1, 1 * mm),
        Paragraph(f"Business Portfolio: <b>{memo.group.name}</b>", group_style),
    ]

    status_label = "POSTED TO LEDGER" if memo.status == "FINALIZED" else "DRAFT"

    header_right = [
        Paragraph("SALES & DELIVERY MEMO", doc_type_style),
        Spacer(1, 2 * mm),
        Spacer(1, 1 * mm),
        Paragraph(f"Date: <b>{memo.date.strftime('%d %b, %Y')}</b>", meta_sub_style),
        Spacer(1, 1 * mm),
        Paragraph(f"Status: <b>{status_label}</b>", meta_sub_style),
    ]

    header_table = Table(
        [[header_left, header_right]],
        colWidths=[310, 213],
    )
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 3 * mm))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0f172a"), spaceAfter=3 * mm))

    # 2. Recipient / Customer Details Card Table
    recipient_name = memo.recipient_name
    recipient_phone = memo.recipient_phone or "Not recorded"
    recipient_address = memo.recipient_address or "Not recorded"

    customer_info_html = (
        f"<font color='#64748b' size='7.5'><b>BILL TO / DELIVERY RECIPIENT:</b></font><br/>"
        f"<b><font size='11' color='#0f172a'>{recipient_name}</font></b><br/>"
        f"<font color='#334155'>Mobile: <b>{recipient_phone}</b></font><br/>"
        f"<font color='#475569'>Address / Destination: {recipient_address}</font>"
    )
    if memo.dealer and memo.dealer.route:
        customer_info_html += f"<br/><font color='#64748b' size='7.5'>Route: {memo.dealer.route.route_name}</font>"

    meta_info_html = (
        f"<font color='#64748b' size='7.5'><b>INVOICE DETAILS:</b></font><br/>"
        f"Date: <b>{memo.date.strftime('%d %b, %Y')}</b>"
    )
    if memo.dealer:
        meta_info_html += f"<br/>Shop Code: <b>{memo.dealer.code}</b>"

    shop_card_data = [
        [
            Paragraph(customer_info_html, body_style),
            Paragraph(meta_info_html, body_style),
        ]
    ]
    shop_table = Table(shop_card_data, colWidths=[330, 193])
    shop_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(shop_table)
    story.append(Spacer(1, 4 * mm))

    # 3. Product Line Items Table
    products_table_data = [
        [
            Paragraph("<b>SL</b>", body_center),
            Paragraph("<b>Product Description</b>", body_style),
            Paragraph("<b>CTN & PCS</b>", body_center),
            Paragraph("<b>Rate (Tk.)</b>", body_right_bold),
            Paragraph("<b>Total (Tk.)</b>", body_right_bold),
        ]
    ]

    if hasattr(memo.items, "all"):
        items_qs = memo.items.all()
        items = list(items_qs.order_by("sort_order", "id") if hasattr(items_qs, "order_by") else items_qs)
    elif hasattr(memo.items, "__iter__"):
        items = list(memo.items)
    else:
        items = []
    if not items:
        products_table_data.append([
            Paragraph("1", body_center),
            Paragraph(f"General Credit Entry ({memo.notes or 'Credit supply'})", body_style),
            Paragraph("1 LOT", body_center),
            Paragraph(f"{memo.total_amount:0.2f} / LOT", body_right),
            Paragraph(f"{memo.total_amount:0.2f}", body_right_bold),
        ])
    else:
        for idx, item in enumerate(items, start=1):
            packing_info = ""
            if item.product and item.product.ctn_size and item.product.ctn_size > 1:
                packing_info = f"<br/><font size='7' color='#64748b'>({item.product.ctn_size} PCS/CTN)</font>"
            basis = " / CTN" if getattr(item, "rate_basis", None) == "CTN" else (" / PCS" if getattr(item, "rate_basis", None) == "PCS" else "")
            rate_label = f"{item.unit_price:0.2f}<font size='7.5' color='#64748b'>{basis}</font>"
            products_table_data.append([
                Paragraph(str(idx), body_center),
                Paragraph(f"<b>{item.product_name}</b>{packing_info}", body_style),
                Paragraph(f"<b>{item.display_ctn_pcs}</b>", body_center),
                Paragraph(rate_label, body_right),
                Paragraph(f"{item.total:0.2f}", body_right_bold),
            ])

    items_table = Table(
        products_table_data,
        colWidths=[25, 230, 115, 75, 78],
    )
    table_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
        ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.HexColor("#94a3b8")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    # Alternating row background
    for row_idx in range(1, len(products_table_data)):
        if row_idx % 2 == 0:
            table_styles.append(("BACKGROUND", (0, row_idx), (-1, row_idx), colors.HexColor("#f8fafc")))
    items_table.setStyle(TableStyle(table_styles))
    story.append(items_table)
    story.append(Spacer(1, 3 * mm))

    # 4. Remarks & Totals Block
    remarks_text = memo.notes.strip() if memo.notes else "No special instructions recorded."
    remarks_content = [
        Paragraph("<b>REMARKS / DELIVERY NOTES:</b>", ParagraphStyle("RemHead", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#64748b"))),
        Spacer(1, 1.5 * mm),
        Paragraph(remarks_text, body_style),
    ]

    totals_table_data = [
        [Paragraph("Subtotal:", body_style), Paragraph(f"Tk. {memo.subtotal:0.2f}", body_right_bold)],
        [Paragraph("Discount:", body_style), Paragraph(f"- Tk. {memo.discount:0.2f}", body_right)],
        [
            Paragraph("<b>Total Amount:</b>", ParagraphStyle("TotL", parent=styles["Normal"], fontSize=9.5, leading=12, textColor=colors.HexColor("#0f172a"))),
            Paragraph(f"<b>Tk. {memo.total_amount:0.2f}</b>", ParagraphStyle("TotR", parent=styles["Normal"], fontSize=11, leading=13, alignment=2, textColor=colors.HexColor("#2563eb"))),
        ],
    ]
    totals_table = Table(totals_table_data, colWidths=[110, 100])
    totals_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 1), (-1, 1), 1, colors.HexColor("#0f172a")),
    ]))

    bottom_grid = Table(
        [[remarks_content, totals_table]],
        colWidths=[303, 220],
    )
    bottom_grid.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (0, 0), 0.5, colors.HexColor("#e2e8f0")),
        ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#f8fafc")),
        ("BOX", (1, 0), (1, 0), 0.5, colors.HexColor("#e2e8f0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(bottom_grid)

    # 5. Formal Signatures Section
    sig_data = [
        [
            Paragraph("____________________________<br/><b>Customer / Receiver Signature</b>", body_center),
            Paragraph("____________________________<br/><b>Prepared By</b>", body_center),
            Paragraph("____________________________<br/><b>Authorized Signature</b>", body_center),
        ]
    ]
    sig_table = Table(sig_data, colWidths=[174, 174, 175])
    sig_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("TOPPADDING", (0, 0), (-1, -1), 16 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2 * mm),
    ]))

    footer_text = Paragraph(
        f"<font color='#94a3b8' size='7'>AAFiA ENTERPRISE · Mokrobpur Bazar · Mobile: 01815978808 · Generated on {datetime.now().strftime('%d %b, %Y %H:%M')}</font>",
        body_center,
    )

    story.append(KeepTogether([sig_table, Spacer(1, 4 * mm), footer_text]))

    doc.build(story)
    return buffer.getvalue()


def generate_due_report_pdf(rows, route_name="", group_name="", generated_by="Administrator") -> bytes:
    """Generate a print-friendly PDF of shops with positive outstanding balances."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "DueReportTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#0f172a"),
    )
    small = ParagraphStyle(
        "DueReportSmall",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#475569"),
    )

    story = [
        Paragraph("AAFiA ENTERPRISE", title),
        Paragraph("Route-wise Outstanding Due Report", ParagraphStyle(
            "DueReportSub",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=colors.HexColor("#2563eb"),
        )),
        Spacer(1, 2 * mm),
    ]
    filters = []
    if route_name:
        filters.append(f"Route: <b>{route_name}</b>")
    if group_name:
        filters.append(f"Group: <b>{group_name}</b>")
    story.append(Paragraph(" · ".join(filters) or "All outstanding shops", small))
    story.append(Spacer(1, 4 * mm))

    table_data = [[
        Paragraph("<b>Shop Name</b>", small),
        Paragraph("<b>Contact</b>", small),
        Paragraph("<b>Location</b>", small),
        Paragraph("<b>Route</b>", small),
        Paragraph("<b>Group</b>", small),
        Paragraph("<b>Outstanding</b>", small),
    ]]
    total = Decimal("0.00")
    for row in rows:
        dealer = row["dealer"]
        due = Decimal(row["due"])
        total += due
        table_data.append([
            Paragraph(dealer.name, small),
            Paragraph(dealer.phone or "-", small),
            Paragraph(dealer.location or dealer.address or "-", small),
            Paragraph(dealer.route.route_name if dealer.route else "-", small),
            Paragraph(dealer.group.name if not dealer.is_all_groups and dealer.group else "All Groups", small),
            Paragraph(f"{due:.2f}", ParagraphStyle(
                "DueAmount",
                parent=small,
                alignment=2,
                fontName="Helvetica-Bold",
                textColor=colors.HexColor("#b91c1c"),
            )),
        ])
    if not rows:
        table_data.append([
            Paragraph("No shops with outstanding balances found.", small),
            "", "", "", "", "",
        ])

    table = Table(table_data, colWidths=[88, 62, 92, 63, 72, 68])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        f"<b>Total Outstanding: Tk. {total:.2f}</b>",
        ParagraphStyle("DueTotal", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=12, alignment=2, textColor=colors.HexColor("#0f172a")),
    ))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        f"Generated {datetime.now().strftime('%d %b, %Y %H:%M')} · {generated_by}",
        small,
    ))
    doc.build(story)
    return buffer.getvalue()
