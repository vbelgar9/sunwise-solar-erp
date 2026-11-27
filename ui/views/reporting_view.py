"""Report selection and PDF/Excel export UI."""
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
from qfluentwidgets import BodyLabel, PrimaryPushButton, PushButton, StrongBodyLabel
from services.reporting_service import ReportingService
from utils.ui_helpers import style_table
class ReportingView(QWidget):
    def __init__(self,user,service:ReportingService,parent=None):
        super().__init__(parent); self.service=service; root=QVBoxLayout(self); root.addWidget(StrongBodyLabel('Reports')); root.addWidget(BodyLabel('Export operational reports to PDF or Excel.'))
        bar=QHBoxLayout(); self.report=QComboBox(); self.report.addItems(service.report_names()); self.preview=PushButton('Preview'); self.pdf=PrimaryPushButton('Export PDF'); self.excel=PushButton('Export Excel'); bar.addWidget(QLabel('Report')); bar.addWidget(self.report,1); bar.addWidget(self.preview); bar.addWidget(self.pdf); bar.addWidget(self.excel); root.addLayout(bar)
        self.table=QTableWidget(); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); root.addWidget(self.table)
        self.preview.clicked.connect(self.load); self.pdf.clicked.connect(lambda:self.export('pdf')); self.excel.clicked.connect(lambda:self.export('excel')); self.load()
    def load(self):
        headers,rows=self.service.rows(self.report.currentText()); self.table.setColumnCount(len(headers)); self.table.setHorizontalHeaderLabels(headers); style_table(self.table); self.table.setRowCount(0)
        for row in rows:
            index=self.table.rowCount(); self.table.insertRow(index)
            for col,value in enumerate(row): self.table.setItem(index,col,QTableWidgetItem('' if value is None else str(value)))
    def export(self,kind):
        try:
            path=self.service.export_pdf(self.report.currentText()) if kind=='pdf' else self.service.export_excel(self.report.currentText()); QMessageBox.information(self,'Report Export',f'Created:\n{path}')
        except Exception as exc: QMessageBox.critical(self,'Report Export',str(exc))
