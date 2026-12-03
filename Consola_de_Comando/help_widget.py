# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QHeaderView
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from Consola_de_Comando.i18n import tr
from Consola_de_Comando.themes import color, style, on_theme_change

class HelpWidget(QWidget):
    """
    Pestaña de Ayuda y Atajos.
    Muestra una tabla con los comandos rápidos del programa.
    """
    def __init__(self, main_window):
        super().__init__()
        self.window = main_window
        self.init_ui()
        on_theme_change(self, self._refresh_colors)

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        lang = self.window.current_lang

        # Título
        self.lbl_title = QLabel(f"<h1>{tr('help_title', lang)}</h1>")
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_title)

        # Descripción
        self.lbl_desc = QLabel(tr('help_desc', lang))
        style(self.lbl_desc, "font-size: 14px; color: {muted};")
        self.lbl_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_desc)

        # Tabla de Atajos
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([tr("col_shortcut", lang), tr("col_function", lang)])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        style(self.table, """
            QTableWidget {{ background-color: {surface}; gridline-color: {border}; color: {text}; border-radius: 6px; }}
            QHeaderView::section {{ background-color: {surface_alt}; color: {accent}; padding: 5px; border: 1px solid {border}; font-weight: bold; }}
        """)

        self.refresh_translations()
        layout.addWidget(self.table)
        
        layout.addStretch()

    def _refresh_colors(self):
        accent_color = QColor(color("accent"))
        for i in range(self.table.rowCount()):
            item = self.table.item(i, 0)
            if item is not None:
                item.setForeground(accent_color)

    def refresh_translations(self):
        lang = self.window.current_lang
        self.lbl_title.setText(f"<h1>{tr('help_title', lang)}</h1>")
        self.lbl_desc.setText(tr('help_desc', lang))
        
        shortcuts = [
            ("Ctrl + O", tr('key_open_proj', lang)),
            ("Ctrl + S", tr('menu_save', lang)),
            ("Ctrl + P", tr('key_event_up', lang)),
            ("Ctrl + L", tr('key_event_down', lang)),
            ("Ctrl + Shift + L", tr('key_decoration_control', lang)),
            ("Ctrl + Alt + S", tr('menu_sys_settings', lang)),
            ("Shift + / -", tr('key_tileset_up', lang) + " / " + tr('key_tileset_down', lang)),
            ("AltGr + / -", tr('key_palette_up', lang) + " / " + tr('key_palette_down', lang)),
            ("F5", tr('btn_refresh_ptr', lang)),
        ]

        self.table.setRowCount(len(shortcuts))
        accent_color = QColor(color("accent"))
        for i, (key, desc) in enumerate(shortcuts):
            item_key = QTableWidgetItem(key)
            item_key.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item_key.setForeground(accent_color)
            
            item_desc = QTableWidgetItem(desc)
            
            self.table.setItem(i, 0, item_key)
            self.table.setItem(i, 1, item_desc)
            
        self.table.setHorizontalHeaderLabels([tr("col_shortcut", lang), tr("col_function", lang)])
