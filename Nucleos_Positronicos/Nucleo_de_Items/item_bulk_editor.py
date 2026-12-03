# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QTextEdit, QPushButton, 
    QHBoxLayout, QLabel, QMessageBox
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from Consola_de_Comando.i18n import t as _t
from Consola_de_Comando.themes import style
import re

class ItemBulkEditorWidget(QWidget):
    def __init__(self, project, category_label, category_filter, parent=None):
        super().__init__(parent)
        self.project = project
        self.category_label = category_label
        self.category_filter = category_filter
        self._init_ui()
        self.refresh_data()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        
        # BANNER DE ADVERTENCIA EXPERIMENTAL
        self.warning_box = QLabel(_t("bulk_warning"))
        style(
            self.warning_box,
            "QLabel {{ background-color: {danger}; color: {on_accent}; padding: 10px; "
            "font-weight: bold; border-radius: 5px; }}",
        )
        self.warning_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.warning_box)
        
        self.header = QLabel(f"<b>{_t('bulk_title', category=self.category_label)}</b>")
        style(self.header, "QLabel {{ font-size: 14px; color: {accent}; margin-top: 10px; }}")
        layout.addWidget(self.header)
        
        self.editor = QTextEdit()
        self.editor.setFont(QFont("Consolas", 10))
        self.editor.setPlaceholderText(_t("bulk_placeholder"))
        layout.addWidget(self.editor)
        
        btn_layout = QHBoxLayout()
        self.btn_save = QPushButton(_t("btn_bulk_sync", category=self.category_label.upper()))
        self.btn_save.setFixedHeight(45)
        self.btn_save.setProperty("variant", "primary")
        self.btn_save.clicked.connect(self.save_to_rom)
        
        self.btn_refresh = QPushButton(_t("btn_bulk_refresh"))
        self.btn_refresh.clicked.connect(self.refresh_data)
        
        btn_layout.addWidget(self.btn_refresh)
        btn_layout.addWidget(self.btn_save)
        layout.addLayout(btn_layout)

    def refresh_translations(self):
        param_key = self.property("tab_i18n_param_key")
        if param_key:
            self.category_label = _t(param_key)
        self.warning_box.setText(_t("bulk_warning"))
        self.header.setText(f"<b>{_t('bulk_title', category=self.category_label)}</b>")
        self.editor.setPlaceholderText(_t("bulk_placeholder"))
        self.btn_save.setText(_t("btn_bulk_sync", category=self.category_label.upper()))
        self.btn_refresh.setText(_t("btn_bulk_refresh"))

    def refresh_data(self):
        """Carga los datos en formato CSV-like para edición rápida."""
        items = [itm for itm in self.project.item_parser.items if itm.category == self.category_filter]
        lines = []
        for itm in items:
            lines.append(f"[0x{itm.index:02X}] {itm.name_str} | {itm.desc_str}")
        self.editor.setPlainText("\n".join(lines))

    def save_to_rom(self):
        """Aplica los cambios uno a uno con repunteo SlipSpace."""
        text = self.editor.toPlainText()
        lines = text.split("\n")
        
        items = [itm for itm in self.project.item_parser.items if itm.category == self.category_filter]
        changes = 0
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith("//"): continue
            
            # Regex para capturar [ID] Nombre | Descripción
            match = re.search(r'\[0x([A-Fa-f0-9]+)\]\s*(.*?)\s*\|\s*(.*)', line)
            if match:
                idx = int(match.group(1), 16)
                new_name = match.group(2).strip()
                new_desc = match.group(3).strip()
                
                itm = next((it for it in items if it.index == idx), None)
                if itm:
                    changed_item = False
                    if new_name != itm.name_str:
                        itm.save_name_in_place(new_name)
                        changed_item = True
                    if new_desc != itm.desc_str:
                        itm.save_desc_in_place(new_desc)
                        changed_item = True
                    
                    if changed_item:
                        changes += 1
                        
        if changes > 0:
            QMessageBox.information(self, _t("title_bulk_sync"), 
                                  _t("msg_bulk_success", count=changes))
            self.project.save_rom()
        else:
            QMessageBox.warning(self, _t("title_no_changes"), _t("msg_no_changes"))
        self.refresh_data()
