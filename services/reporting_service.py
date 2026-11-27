"""Read-only reporting queries plus PDF and Excel export services."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from config.settings import DATABASE_PATH, EXPORT_DIR

REPORTS = {
    'Inventory Summary': ("""SELECT item_code AS 'Item Code', item_name AS 'Item Name', unit_of_measure AS UOM,
        physical_stock AS 'Physical Stock', reserved_stock AS 'Reserved Stock', available_stock AS 'Available Stock',
        reorder_level AS 'Reorder Level', CASE WHEN available_stock=0 THEN 'OUT OF STOCK' WHEN available_stock<=reorder_level THEN 'LOW STOCK' ELSE 'OK' END AS Status
        FROM inventory_items WHERE is_active=1 ORDER BY item_name""", 'Inventory Summary'),
    'Material Consumption': ("""SELECT i.item_code AS 'Item Code', i.item_name AS 'Item Name',
        SUM(CASE WHEN sm.movement_type='OR_DEDUCTION' THEN sm.quantity ELSE 0 END) AS 'Consumed Units',
        SUM(CASE WHEN sm.movement_type='PURCHASE_CONFIRMATION' THEN sm.quantity ELSE 0 END) AS 'Purchased Units'
        FROM stock_movements sm JOIN inventory_items i ON i.id=sm.item_id GROUP BY i.id ORDER BY i.item_name""", 'Material Consumption'),
    'Project Material Usage': ("""SELECT p.project_code AS 'Project Code', p.project_name AS Project, p.customer_name AS Customer,
        i.item_code AS 'Item Code', i.item_name AS Material, ai.requested_quantity AS Requested,
        ai.reserved_quantity AS Reserved, ai.issued_quantity AS Issued, ai.unit_price AS 'Unit Price',
        ai.issued_quantity * ai.unit_price AS Amount
        FROM project_material_allocation_items ai JOIN project_material_allocations a ON a.id=ai.allocation_id
        JOIN projects p ON p.id=a.project_id JOIN inventory_items i ON i.id=ai.item_id ORDER BY p.project_code,i.item_name""", 'Project Material Usage'),
    'Purchase Orders': ("""SELECT po.po_number AS 'PO Number', s.supplier_name AS Supplier, po.status AS Status,
        po.order_date AS 'Order Date', po.expected_delivery_date AS 'Expected Delivery', po.total_amount AS Amount,
        COUNT(poi.id) AS 'Line Count', COALESCE(SUM(poi.received_quantity),0) AS 'Received Units'
        FROM purchase_orders po JOIN suppliers s ON s.id=po.supplier_id LEFT JOIN purchase_order_items poi ON poi.purchase_order_id=po.id
        GROUP BY po.id ORDER BY po.order_date DESC""", 'Purchase Orders'),
    'Stock Movement': ("""SELECT sm.created_at AS Date, i.item_code AS 'Item Code', i.item_name AS Material,
        sm.movement_type AS Type, sm.quantity AS Quantity, sm.physical_quantity_delta AS 'Physical Delta',
        sm.reserved_quantity_delta AS 'Reserved Delta', sm.reference_type AS 'Reference Type', sm.remarks AS Remarks
        FROM stock_movements sm JOIN inventory_items i ON i.id=sm.item_id ORDER BY sm.created_at DESC""", 'Stock Movement'),
    'Low Stock': ("""SELECT item_code AS 'Item Code', item_name AS 'Item Name', unit_of_measure AS UOM,
        physical_stock AS 'Physical Stock', reserved_stock AS 'Reserved Stock', available_stock AS 'Available Stock', reorder_level AS 'Reorder Level'
        FROM inventory_items WHERE is_active=1 AND available_stock<=reorder_level ORDER BY available_stock,item_name""", 'Low Stock'),
}

class ReportingService:
    def __init__(self, database_path: Path = DATABASE_PATH, export_dir: Path = EXPORT_DIR):
        self.database_path=Path(database_path); self.export_dir=Path(export_dir)
    def report_names(self): return list(REPORTS)
    def rows(self, report_name: str) -> tuple[list[str], list[tuple[Any,...]]]:
        if report_name not in REPORTS: raise ValueError('Unknown report')
        with sqlite3.connect(self.database_path) as c:
            cursor=c.execute(REPORTS[report_name][0]); return [x[0] for x in cursor.description], cursor.fetchall()
    def export_excel(self, report_name: str) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        headers, rows=self.rows(report_name); self.export_dir.mkdir(parents=True,exist_ok=True)
        path=self.export_dir / f"{REPORTS[report_name][1].replace(' ','_')}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        book=Workbook(); sheet=book.active; sheet.title=report_name[:31]; sheet.append(headers)
        for cell in sheet[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='1B5E20')
        for row in rows: sheet.append(list(row))
        sheet.freeze_panes='A2'; sheet.auto_filter.ref=sheet.dimensions
        for column in sheet.columns:
            letter=column[0].column_letter; sheet.column_dimensions[letter].width=min(max(max(len(str(x.value or '')) for x in column)+2,10),35)
        book.save(path); return path
    def export_pdf(self, report_name: str) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        headers, rows=self.rows(report_name); self.export_dir.mkdir(parents=True,exist_ok=True)
        path=self.export_dir / f"{REPORTS[report_name][1].replace(' ','_')}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        doc=SimpleDocTemplate(str(path),pagesize=landscape(A4),leftMargin=8*mm,rightMargin=8*mm,topMargin=8*mm,bottomMargin=8*mm)
        styles=getSampleStyleSheet(); data=[headers]+[[str(x if x is not None else '') for x in row] for row in rows]
        table=Table(data,repeatRows=1)
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#1B5E20')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('GRID',(0,0),(-1,-1),.25,colors.grey),('FONTSIZE',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP')]))
        doc.build([Paragraph('SUNWISE SOLAR PHILIPPINES',styles['Title']),Paragraph(report_name,styles['Heading2']),Paragraph(f'Generated: {datetime.now():%Y-%m-%d %H:%M:%S}',styles['BodyText']),Spacer(1,4*mm),table])
        return path
