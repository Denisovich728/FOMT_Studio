# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QCheckBox, QPushButton, QLabel, QHBoxLayout
from PyQt6.QtCore import Qt
from Consola_de_Comando.i18n import t as _t

class DecorationControlDialog(QDialog):
    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        self.setWindowTitle(_t("dec_title"))
        self.setMinimumSize(320, 250)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        
        self.settings = settings or {
            "strings": True,
            "items": True,
            "characters": True,
            "flags": True,
            "coords": True
        }
        
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        layout.addWidget(QLabel(_t("dec_header")))
        layout.addWidget(QLabel(_t("dec_desc")))
        
        self.chk_strings = QCheckBox(_t("dec_chk_strings"))
        self.chk_items = QCheckBox(_t("dec_chk_items"))
        self.chk_chars = QCheckBox(_t("dec_chk_chars"))
        self.chk_flags = QCheckBox(_t("dec_chk_flags"))
        self.chk_coords = QCheckBox(_t("dec_chk_coords"))
        
        self.chk_strings.setChecked(self.settings.get("strings", True))
        self.chk_items.setChecked(self.settings.get("items", True))
        self.chk_chars.setChecked(self.settings.get("characters", True))
        self.chk_flags.setChecked(self.settings.get("flags", True))
        self.chk_coords.setChecked(self.settings.get("coords", True))
        
        layout.addWidget(self.chk_strings)
        layout.addWidget(self.chk_items)
        layout.addWidget(self.chk_chars)
        layout.addWidget(self.chk_flags)
        layout.addWidget(self.chk_coords)
        
        layout.addStretch()
        
        btn_layout = QHBoxLayout()
        self.btn_apply = QPushButton(_t("dec_btn_apply"))
        self.btn_apply.clicked.connect(self.accept)
        self.btn_apply.setProperty("variant", "primary")
        
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_apply)
        layout.addLayout(btn_layout)

    def get_settings(self):
        return {
            "strings": self.chk_strings.isChecked(),
            "items": self.chk_items.isChecked(),
            "characters": self.chk_chars.isChecked(),
            "flags": self.chk_flags.isChecked(),
            "coords": self.chk_coords.isChecked()
        }
