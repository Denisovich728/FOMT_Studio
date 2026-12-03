# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, 
    QTableWidget, QTableWidgetItem, QPushButton, QLabel, QHeaderView
)
from PyQt6.QtCore import Qt
import struct
from Consola_de_Comando.i18n import tr, get_lang_from_widget
from Consola_de_Comando.themes import style

class MasterPointerEditor(QWidget):
    """
    Submódulo de PyQt6: Editor estilo "AdvanceMap" puro de la Tabla Maestra.
    Permite redirigir manualmente el puntero de un evento hacia otro offset de la ROM.
    """
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.setup_ui()
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        lang = get_lang_from_widget(self)
        
        # Toolbar Top
        toolbar = QHBoxLayout()
        self.lbl_title = QLabel(f"<h3>{tr('ptr_editor_title', lang)}</h3>")
        
        self.btn_refresh = QPushButton(tr('btn_refresh_ptr', lang))
        self.btn_refresh.clicked.connect(self.load_pointers)
        
        self.btn_save = QPushButton(tr('btn_save_ptr', lang))
        self.btn_save.setProperty("variant", "primary")
        self.btn_save.clicked.connect(self.save_pointers)
        
        self.btn_relocate = QPushButton(tr('btn_relocate', lang))
        self.btn_relocate.setProperty("variant", "danger")
        self.btn_relocate.clicked.connect(self.relocate_table)
        
        toolbar.addWidget(self.lbl_title)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_refresh)
        toolbar.addWidget(self.btn_save)
        toolbar.addWidget(self.btn_relocate)
        layout.addLayout(toolbar)
        
        # Table Grid
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels([
            tr('col_ptr_id', lang), tr('col_ptr_hint', lang), tr('col_ptr_val', lang)
        ])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        
        style(self.table, "QTableWidget {{ font-family: 'Consolas'; font-size: 14px; }}")
        
        layout.addWidget(self.table)
        
        self.load_pointers()

    def refresh_translations(self):
        lang = get_lang_from_widget(self)
        self.lbl_title.setText(f"<h3>{tr('ptr_editor_title', lang)}</h3>")
        self.btn_refresh.setText(tr('btn_refresh_ptr', lang))
        self.btn_save.setText(tr('btn_save_ptr', lang))
        self.btn_relocate.setText(tr('btn_relocate', lang))
        self.table.setHorizontalHeaderLabels([
            tr('col_ptr_id', lang), tr('col_ptr_hint', lang), tr('col_ptr_val', lang)
        ])
        
    def load_pointers(self):
        """Lee los 1329 punteros de la memoria cruda y los lista."""
        self.table.setRowCount(0)
        
        if not self.project.super_lib:
            return
            
        limit = self.project.super_lib.event_limit
        table_base = self.project.super_lib.table_offset
        
        self.table.setRowCount(limit)
        
        for i in range(limit):
            # Leemos el pointer puro de 4 bytes
            ptr_loc = table_base + (i * 4)
            data = self.project.read_rom(ptr_loc, 4)
            ptr_val = struct.unpack('<I', data)[0]
            
            hint = self.project.super_lib.get_event_name_hint(i)
            
            # Column 1: ID
            item_id = QTableWidgetItem(f"{i} (0x{i:04X})")
            item_id.setFlags(item_id.flags() & ~Qt.ItemFlag.ItemIsEditable) 
            self.table.setItem(i, 0, item_id)
            
            # Column 2: Hint
            item_hint = QTableWidgetItem(hint)
            item_hint.setFlags(item_hint.flags() & ~Qt.ItemFlag.ItemIsEditable) 
            self.table.setItem(i, 1, item_hint)
            
            # Column 3: The Pointer
            # Formateamos bonito: 0x08123456
            item_ptr = QTableWidgetItem(f"0x{ptr_val:08X}")
            self.table.setItem(i, 2, item_ptr)
            
    def save_pointers(self):
        """
        Recorre la tabla, verifica si algún puntero ha sido cambiado por el usuario (modding explícito)
        y lo escribe como Parche en el Virtual File (.fsp).
        """
        limit = self.project.super_lib.event_limit
        table_base = self.project.super_lib.table_offset
        cambios = 0
        
        for i in range(limit):
            item_ptr = self.table.item(i, 2)
            if not item_ptr:
                continue
                
            txt_val = item_ptr.text().strip()
            # Try to parse el valor
            try:
                if txt_val.lower().startswith("0x"):
                    new_val = int(txt_val, 16)
                else:
                    new_val = int(txt_val)
                if not (0 <= new_val <= 0xFFFFFFFF):
                    raise ValueError(f"Puntero fuera de rango de 32 bits: {txt_val}")
                    
                # Leemos el valor actual en RAM virtual para comparar
                ptr_loc = table_base + (i * 4)
                data_old = self.project.read_rom(ptr_loc, 4)
                old_val = struct.unpack('<I', data_old)[0]
                
                if new_val != old_val:
                    # Empaquetamos y escribimos el parche!
                    new_bytes = struct.pack('<I', new_val)
                    self.project.write_patch(ptr_loc, new_bytes)
                    cambios += 1
                    
            except Exception as e:
                print(f"Error parseando puntero de evento {i}: {e}")
                
        if cambios > 0:
            self.project.save()
            from PyQt6.QtWidgets import QMessageBox
            lang = get_lang_from_widget(self)
            msg = tr('msg_pointers_saved', lang).format(count=cambios)
            QMessageBox.information(self, tr('btn_save_ptr', lang), msg)

    def relocate_table(self):
        """Maneja el diálogo y la llamada a la reubicación de la tabla."""
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        
        old_limit = self.project.super_lib.event_limit
        lang = get_lang_from_widget(self)
        new_capacity, ok = QInputDialog.getInt(
            self, 
            tr('title_expand', lang), 
            tr('msg_expand_limit', lang).format(old_limit=old_limit, new_hint=old_limit + 500), 
            value=old_limit + 500, 
            min=old_limit + 1, 
            max=10000
        )
        
        if ok:
            new_offset, msg = self.project.memory.relocate_master_event_table(new_capacity)
            if new_offset:
                self.project.save()  # Guardar el parche
                QMessageBox.information(self, tr('msg_success', lang), msg)
                self.load_pointers()  # Recargar tabla con nuevos límites
            else:
                QMessageBox.warning(self, tr('msg_error', lang), msg)
