"""PDF quotation and OR rendering for project allocations."""
from __future__ import annotations

from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from config.settings import PROJECT_DOCUMENT_DIR, THEME
from models.project_allocation import ProjectAllocation, AllocationItem, QuotationReceipt


def render_project_document(allocation: ProjectAllocation, lines: list[AllocationItem], receipt: QuotationReceipt) -> Path:
    PROJECT_DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
    path = PROJECT_DOCUMENT_DIR / f'{receipt.document_number}.pdf'
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=15*mm, leftMargin=15*mm, topMargin=15*mm, bottomMargin=15*mm)
    styles = getSampleStyleSheet()
    story = [Paragraph('<b>SUNWISE SOLAR PHILIPPINES</b>', styles['Title']),
             Paragraph('Project Material ' + ('Quotation' if receipt.document_type == 'QUOTATION' else 'Official Receipt'), styles['Heading2']),
             Spacer(1, 5*mm), Paragraph(f'<b>Document:</b> {receipt.document_number}<br/><b>Date:</b> {receipt.document_date}<br/><b>Project:</b> {allocation.project_code} - {allocation.project_name}<br/><b>Customer:</b> {allocation.customer_name}', styles['BodyText']), Spacer(1, 5*mm)]
    data = [['Item Code', 'Description', 'Qty', 'UOM', 'Unit Price', 'Amount']]
    for line in lines:
        data.append([line.item_code, line.item_name, str(line.requested_quantity), line.unit_of_measure, f'{line.unit_price:,.2f}', f'{line.amount:,.2f}'])
    data.append(['', '', '', '', 'TOTAL', f'{receipt.amount:,.2f}'])
    table = Table(data, colWidths=[25*mm, 55*mm, 15*mm, 18*mm, 28*mm, 28*mm], repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,0), colors.HexColor(THEME.green)), ('TEXTCOLOR', (0,0), (-1,0), colors.white), ('GRID', (0,0), (-1,-1), .4, colors.grey), ('ALIGN', (2,1), (-1,-1), 'RIGHT'), ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor('#FFF8D6')), ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold')]))
    story.extend([table, Spacer(1, 10*mm), Paragraph('Prepared by Sunwise Solar Philippines ERP', styles['Italic'])])
    doc.build(story)
    return path
