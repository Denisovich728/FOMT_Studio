# ============================================================
# FOMT Studio - Suite de Ingenieria Inversa (v4.0.1 "The Greatest Show"-Update Release)
# Desarrollado por: Denisovich728
# ============================================================
import os
import sys
import re
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QTabWidget, QSplitter, QTreeView, QMenuBar, QMenu,
    QStatusBar, QFileDialog, QMessageBox, QLabel, QLineEdit, QPushButton,
    QDialog, QApplication
)
from PyQt6.QtCore import Qt, QSettings, QThread, pyqtSignal, QUrl, QTimer
from PyQt6.QtGui import QAction, QActionGroup, QStandardItemModel, QStandardItem, QDesktopServices, QShortcut, QKeySequence, QCursor

from Consola_de_Comando.themes import build_stylesheet, refresh_styles, style
from Consola_de_Comando.i18n import tr
from Nucleos_Positronicos.Nucleo_de_Imagenes.tile_editor_extreme import TileEditorWidget

from Banco_de_Datos.proyecto import FoMTProject
from Nucleos_Positronicos.Nucleo_de_Items.item_editor import ItemEditorWidget
from Nucleos_Positronicos.Nucleo_de_Scripts.script_ide import ScriptIDEWidget
from Nucleos_Positronicos.Nucleo_de_Scripts.block_puzzle import BlockPuzzleEditor
from Nucleos_Positronicos.Nucleo_de_Scripts.teatro_eventos import TeatroEventosWidget
from Consola_de_Comando.pointer_editor import MasterPointerEditor
from Nucleos_Positronicos.Nucleo_de_Aldeanos.npc_editor import NpcEditorWidget
from Consola_de_Comando.menu_editor import MenuEditorWidget
from Nucleos_Positronicos.Nucleo_de_Mapas.map_editor import MapEditorWidget
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.native_proc_viewer import NativeProcViewerWidget
from Nucleos_Positronicos.Nucleo_de_Items.item_bulk_editor import ItemBulkEditorWidget
from Nucleos_Positronicos.Nucleo_de_Mapas.tile_viewer import TileViewerWidget
from Consola_de_Comando.intro_text_editor import IntroTextEditorWidget
from Consola_de_Comando.help_widget import HelpWidget
from Nucleos_Positronicos.Nucleo_de_Sonido.visor_sonido import SappyAudioViewer
from Nucleos_Positronicos.Nucleo_de_Sprites.visor_sprites import VisorSprites
from Nucleos_Positronicos.Nucleo_de_Sprites.visor_metasprites import VisorMetasprites
from Consola_de_Comando.settings_dialog import SettingsDialog

class FloatingWindow(QMainWindow):
    def __init__(self, widget, title, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.setCentralWidget(widget)
        self.window_id = None
        self.win_i18n_key = None
        self.win_i18n_kwargs = {}
        self.orig_parent = parent
        self.resize(1300, 850)

    def closeEvent(self, event):
        if self.orig_parent:
            if hasattr(self.orig_parent, 'floating_windows') and self in self.orig_parent.floating_windows:
                self.orig_parent.floating_windows.remove(self)
            if hasattr(self.orig_parent, '_release_cached_widget'):
                self.orig_parent._release_cached_widget(self.centralWidget())
        self.deleteLater()
        super().closeEvent(event)

class ProjectLoaderThread(QThread):
    progress = pyqtSignal(int, str)
    step_finished = pyqtSignal(int)
    finished = pyqtSignal(bool, str)
    def __init__(self, mode, rom_path, proj_path):
        super().__init__()
        self.mode = mode
        self.rom_path = rom_path
        self.proj_path = proj_path
        self.project = None

    def run(self):
        try:
            self.project = FoMTProject()
            if self.mode == 'session':
                self.progress.emit(10, "status_ready")
                proj_dir = self.project.open_rom_session(self.rom_path)
                self.proj_path = os.path.join(proj_dir, f"{self.project.name}.fsp")
                self.progress.emit(25, "status_scanning_events")
                self.project.step_2_scan_events()
                self.step_finished.emit(2)
                self.progress.emit(50, "status_scanning_graphics")
                self.project.step_3_scan_graphics()
                self.step_finished.emit(3)
                self.progress.emit(80, "status_scanning_audio")
                self.project.step_4_scan_audio()
                self.step_finished.emit(4)

            elif self.mode == 'new':
                self.progress.emit(10, "status_ready")
                self.project.step_1_detect_rom(self.rom_path, self.proj_path)
                self.progress.emit(25, "status_scanning_events")
                self.project.step_2_scan_events()
                self.step_finished.emit(2)
                self.progress.emit(50, "status_scanning_graphics")
                self.project.step_3_scan_graphics()
                self.step_finished.emit(3)
                self.progress.emit(80, "status_scanning_audio")
                self.project.step_4_scan_audio()
                self.step_finished.emit(4)
                self.project.save()
            else:
                self.progress.emit(20, "menu_load")
                from Banco_de_Datos.Utilidades.rutas import resolve_project_fsp_path
                resolved = resolve_project_fsp_path(self.proj_path)
                if resolved:
                    self.proj_path = resolved
                self.project.load(self.proj_path)
                self.project.step_2_scan_events()
                self.step_finished.emit(2)
                self.progress.emit(50, "status_scanning_graphics")
                self.project.step_3_scan_graphics()
                self.step_finished.emit(3)
                self.progress.emit(80, "status_scanning_audio")
                self.project.step_4_scan_audio()
                self.step_finished.emit(4)
            
            self.progress.emit(100, "status_scan_complete")
            self.finished.emit(True, "")
        except Exception as e:
            self.finished.emit(False, str(e))

class FoMTStudioApp(QMainWindow):
    _CACHED_EDITOR_ATTRS = (
        "item_editor", "npc_editor", "pointer_editor", "menu_editor",
        "script_ide", "block_editor", "theater_editor", "map_editor",
        "tile_viewer", "tile_editor", "audio_viewer", "sprite_viewer",
        "metasprite_viewer", "visor_animaciones", "intro_editor",
    )

    def __init__(self):
        super().__init__()
        self.floating_windows = []
        self.project = None
        self.setWindowTitle('FoMT Studio v4.0.1 "The Greatest Show"-Update Release')
        self.setMinimumSize(600, 400) # Reduced to allow small laptop screens
        self.showMaximized()
        
        for attr in self._CACHED_EDITOR_ATTRS:
            setattr(self, attr, None)
        self.cat_events_item = None
        self.cat_npcs = None
        self.cat_items = None
        self.cat_bulk_items = None
        self.cat_maps = None
        self.item_bulk = None
        
        self.settings = QSettings("FoMTStudio", "ModdingSuite")
        self.current_lang = self.settings.value("language", "es")
        self.current_theme = self.settings.value("theme", "forerunner")
        self.last_rom_dir = self.settings.value("last_rom_dir", "")
        # Sanitizar last_rom_dir: si apunta a Documents o no existe, limpiar para forzar inicio en carpeta local
        if self.last_rom_dir:
            normalized_last = os.path.normpath(str(self.last_rom_dir))
            if ("Documents" in normalized_last or "Documentos" in normalized_last or "Session_" in normalized_last or not os.path.isdir(normalized_last)):
                self.last_rom_dir = ""
                self.settings.setValue("last_rom_dir", "")
        self.ai_copilot_active = self.settings.value("ai_copilot_active", False, type=bool)
        
        self._setup_ui()
        self._setup_menu()
        self.apply_theme(self.current_theme)
        self.apply_language(self.current_lang)
        
        QShortcut(QKeySequence("Ctrl+O"), self, self.action_open_rom)
        QShortcut(QKeySequence("Ctrl+S"), self, self.action_save_project)
        QShortcut(QKeySequence("Ctrl+P"), self, self._on_shortcut_event_up)
        QShortcut(QKeySequence("Ctrl+L"), self, self._on_shortcut_event_down)
        QShortcut(QKeySequence("Ctrl+Shift+L"), self, self.open_decoration_control)
        
        self.konami_code = [
            Qt.Key.Key_Up, Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Down,
            Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Right,
            Qt.Key.Key_B, Qt.Key.Key_A, Qt.Key.Key_Return
        ]
        self.konami_index = 0
        self._setup_ai_dock() # Inicializar terminal lateral
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        QTimer.singleShot(500, self._check_for_crash_report)

    def _require_project(self, title_key="tab_notice") -> bool:
        if not self.project:
            QMessageBox.warning(
                self,
                tr(title_key, self.current_lang),
                tr("msg_must_load_rom", self.current_lang),
            )
            return False
        return True

    def _clear_cached_editors(self):
        for attr in self._CACHED_EDITOR_ATTRS:
            setattr(self, attr, None)

    def _release_cached_widget(self, widget):
        if widget is None:
            return
        for attr in self._CACHED_EDITOR_ATTRS:
            if getattr(self, attr, None) is widget:
                setattr(self, attr, None)
        
    def keyPressEvent(self, event):
        # Konami Code logic
        if event.key() == self.konami_code[self.konami_index]:
            self.konami_index += 1
            if self.konami_index == len(self.konami_code):
                self.konami_index = 0
                self.unlock_gemini_ia()
                self.toggle_ai_copilot()
        else:
            self.konami_index = 0
        super().keyPressEvent(event)

    def _open_settings_dialog(self):
        dlg = SettingsDialog(self)
        dlg.exec()

    def toggle_ai_copilot(self):
        self.ai_copilot_active = not self.ai_copilot_active
        self.settings.setValue("ai_copilot_active", self.ai_copilot_active)
        lang = self.current_lang
        status = tr("app_state_enabled" if self.ai_copilot_active else "app_state_disabled", lang)
        QMessageBox.information(
            self,
            tr("app_copilot_title", lang),
            tr("app_copilot_toggled", lang).format(state=status),
        )
        
        if self.script_ide:
            self.script_ide.update_ai_status(self.ai_copilot_active)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, ScriptIDEWidget):
                w.update_ai_status(self.ai_copilot_active)
        for win in self.floating_windows:
            w = win.centralWidget()
            if isinstance(w, ScriptIDEWidget):
                w.update_ai_status(self.ai_copilot_active)

    def _setup_ai_dock(self):
        """Crea el panel lateral de la terminal de IA integrado en el splitter."""
        from Nucleos_Positronicos.Nucleo_de_Scripts.gemini_editor import GeminiEditorWidget
        
        self.ai_terminal = GeminiEditorWidget(self.project, self)
        # Lo añadimos al splitter principal (será el tercer componente)
        self.main_splitter.addWidget(self.ai_terminal)
        self.ai_terminal.hide() # Empieza oculta hasta el código Konami

    def log(self, message):
        """Muestra un mensaje en la barra de estado."""
        self.status.showMessage(message, 5000)

    def unlock_gemini_ia(self):
        lang = self.current_lang
        self.log(tr('msg_konami_activated', lang))
        self.ai_terminal.show()
        # El splitter se ajusta dinámicamente empujando el centro
        # Intentamos mantener el explorador pequeño y dar espacio a la IA
        width = self.width()
        self.main_splitter.setSizes([200, int(width*0.5), int(width*0.3)])
        self.main_splitter.setStretchFactor(2, 2)
        self.ai_terminal.refresh_context()
        self.status.showMessage(tr('msg_aether_unlocked', lang))
        
    def _toggle_explorer(self, visible):
        """Oculta o muestra el panel lateral dinámicamente."""
        if self.main_splitter.count() > 0:
            self.main_splitter.widget(0).setVisible(visible)
        
    def _switch_to_tab_by_name(self, name_to_match):
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == name_to_match:
                self.tabs.setCurrentIndex(i)
                return

    def _open_default_event_editor(self):
        """Abre o enfoca la pestaña del editor de código de eventos."""
        if not self._require_project("tb_event_editor"):
            return None
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if type(widget).__name__ == "ScriptIDEWidget":
                self.tabs.setCurrentIndex(i)
                return widget
        if self.project and self.project.event_parser:
            return self.open_event(1)

    def open_or_switch_tab(self, tab_key):
        """Abre un editor como pestaña bajo demanda o cambia a él si ya existe."""
        if not self._require_project("tab_notice"):
            return None
        lang = self.current_lang
        tab_i18n_map = {
            "items": "tab_items",
            "npcs": "tab_npcs",
            "pointers": "tab_pointers",
            "menu_editor": "tab_menu_editor",
            "tile_editor": "tab_tile_editor",
            "sprites": "tab_sprites",
            "audio": "tab_audio",
            "metasprites": "tab_metasprites",
            "animaciones": "menu_anim_viewer",
        }
        i18n_key = tab_i18n_map.get(tab_key, tab_key)
        target_title = tr(i18n_key, lang)
        for i in range(self.tabs.count()):
            existing = self.tabs.widget(i)
            if existing and existing.property("tab_key") == tab_key:
                self.tabs.setCurrentIndex(i)
                return existing

        widget = None
        if tab_key == "items":
            if not getattr(self, 'item_editor', None):
                self.item_editor = ItemEditorWidget(self.project, self)
            widget = self.item_editor
        elif tab_key == "npcs":
            if not getattr(self, 'npc_editor', None):
                self.npc_editor = NpcEditorWidget(self.project, self)
            widget = self.npc_editor
        elif tab_key == "pointers":
            if not getattr(self, 'pointer_editor', None):
                self.pointer_editor = MasterPointerEditor(self.project, self)
            widget = self.pointer_editor
        elif tab_key == "menu_editor":
            if not getattr(self, 'menu_editor', None):
                self.menu_editor = MenuEditorWidget(self.project, self)
            widget = self.menu_editor
        elif tab_key == "tile_editor":
            if not getattr(self, 'tile_editor', None):
                self.tile_editor = TileEditorWidget(project=self.project)
                self.tile_editor.dataPersisted.connect(self._on_tile_editor_persisted)
            widget = self.tile_editor
        elif tab_key == "sprites":
            if not getattr(self, 'sprite_viewer', None):
                self.sprite_viewer = VisorSprites(self)
                self.sprite_viewer.set_project(self.project)
            widget = self.sprite_viewer
        elif tab_key == "audio":
            if not getattr(self, 'audio_viewer', None):
                self.audio_viewer = SappyAudioViewer(self.project, self)
            widget = self.audio_viewer

        if widget:
            widget.setProperty("tab_key", tab_key)
            widget.setProperty("tab_i18n_key", i18n_key)
            idx = self.tabs.addTab(widget, target_title)
            self.tabs.setCurrentIndex(idx)
            self.apply_theme(self.current_theme)
            return widget
        return None

    def _build_toolbar(self):
        """Construye (o reconstruye al cambiar de idioma) la barra de herramientas principal."""
        from PyQt6.QtWidgets import QMenu, QToolButton
        explorer_visible = self.action_toggle_explorer.isChecked() if hasattr(self, "action_toggle_explorer") else True
        self.toolbar.clear()

        # 1. Explorador lateral
        self.action_toggle_explorer = QAction(tr("tb_explorer", self.current_lang), self)
        self.action_toggle_explorer.setCheckable(True)
        self.action_toggle_explorer.setChecked(explorer_visible)
        self.action_toggle_explorer.toggled.connect(self._toggle_explorer)
        self.toolbar.addAction(self.action_toggle_explorer)
        
        self.toolbar.addSeparator()

        # 2. Proyecto y ROM
        act_save = QAction(tr("tb_save_rom", self.current_lang), self)
        act_save.triggered.connect(self.action_save_project)
        self.toolbar.addAction(act_save)
        save_btn = self.toolbar.widgetForAction(act_save)
        if save_btn is not None:
            save_btn.setProperty("variant", "primary")

        act_compile = QAction(tr("tb_compile_rom", self.current_lang), self)
        act_compile.triggered.connect(self.action_compile_rom)
        self.toolbar.addAction(act_compile)

        self.toolbar.addSeparator()

        # 3. Editor Principal de Espacio de Trabajo y Base de Datos de NPCs
        act_code = QAction(tr("tb_event_editor", self.current_lang), self)
        act_code.setToolTip(tr("tb_event_editor_tip", self.current_lang))
        act_code.triggered.connect(self._open_default_event_editor)
        self.toolbar.addAction(act_code)

        act_npcs = QAction(tr("tb_npc_db", self.current_lang), self)
        act_npcs.setToolTip(tr("tb_npc_db_tip", self.current_lang))
        act_npcs.triggered.connect(lambda: self.open_or_switch_tab("npcs"))
        self.toolbar.addAction(act_npcs)

        self.toolbar.addSeparator()

        # 4. Cuadro desplegable de Más Herramientas (Centralizado)
        btn_more = QToolButton(self)
        btn_more.setText(tr("tb_more_tools", self.current_lang))
        btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu_more = QMenu(self)

        # --- Editores de Interfaz ---
        m_ui = menu_more.addMenu(tr("cat_editors_ui", self.current_lang))
        m_ui.addAction(tr("menu_ui_texts", self.current_lang), self.open_menu_editor)
        m_ui.addAction(tr("menu_intro_texts", self.current_lang), self.open_intro_editor)

        # --- Gráficos & Audio ---
        m_ga = menu_more.addMenu(tr("cat_graphics_audio", self.current_lang))
        m_ga.addAction(tr("tab_metasprites", self.current_lang), self._open_visor_metasprites)
        m_ga.addAction(tr("tab_sprites", self.current_lang), lambda: self.open_or_switch_tab("sprites"))
        m_ga.addAction(tr("menu_anim_viewer", self.current_lang), self._open_visor_animaciones)
        m_ga.addAction(tr("menu_anim_extractor", self.current_lang), self._open_anim_extractor)
        m_ga.addAction(tr("tab_tile_editor", self.current_lang), self._open_tile_editor_extreme)
        m_ga.addAction(tr("tab_audio_sappy", self.current_lang), lambda: self.open_or_switch_tab("audio"))

        # --- Datos y Mapas ---
        m_dm = menu_more.addMenu(tr("cat_data_maps", self.current_lang))
        m_dm.addAction(tr("tab_map_editor", self.current_lang), self._open_map_viewer)
        m_dm.addAction(tr("tab_npc_visual", self.current_lang), self._open_visor_npc)
        m_dm.addAction(tr("menu_npc_routines", self.current_lang), self._open_editor_rutinas_npc)

        # --- Base de Datos Interna (RAW) ---
        m_db = menu_more.addMenu(tr("cat_internal_db", self.current_lang))
        m_db.addAction(tr("tab_npc_raw", self.current_lang), lambda: self.open_or_switch_tab("npcs"))
        m_db.addAction(tr("tab_item_raw", self.current_lang), lambda: self.open_or_switch_tab("items"))
        m_db.addAction(tr("tab_menu_editor", self.current_lang), self.open_menu_editor)
        m_db.addAction(tr("tab_pointer_editor", self.current_lang), lambda: self.open_or_switch_tab("pointers"))

        # --- Volcado Masivo ---
        m_bulk = menu_more.addMenu(tr("menu_bulk_items", self.current_lang))
        m_bulk.addAction(
            tr("bulk_tools", self.current_lang),
            lambda: self.open_bulk_items(tr("bulk_tools", self.current_lang), "Herramienta", param_key="bulk_tools"),
        )
        m_bulk.addAction(
            tr("bulk_foods", self.current_lang),
            lambda: self.open_bulk_items(tr("bulk_foods", self.current_lang), "Consumible/Comida", param_key="bulk_foods"),
        )
        m_bulk.addAction(
            tr("bulk_misc", self.current_lang),
            lambda: self.open_bulk_items(tr("bulk_misc", self.current_lang), "Artículo", param_key="bulk_misc"),
        )

        menu_more.addSeparator()

        # --- Parches y Modificaciones del Juego ---
        m_patch = menu_more.addMenu(tr("menu_patches", self.current_lang))
        m_patch.addAction(tr("patch_n", self.current_lang), self._apply_n_patch)
        m_patch.addAction(tr("patch_z_sort", self.current_lang), self._apply_z_sorting_patch)
        m_patch.addAction(tr("patch_stairs", self.current_lang), self._apply_stairs_patch)
        m_patch.addAction(tr("patch_teleport", self.current_lang), self._apply_teleport_stone_patch)

        menu_more.addSeparator()

        # --- Apartado de Herramientas ---
        m_tools = menu_more.addMenu(tr("cat_tools", self.current_lang))
        m_tools.addAction(tr("patch_flags_expand", self.current_lang), self._open_memory_extend_dialog)
        m_tools.addAction(tr("menu_save_editor", self.current_lang), self.open_save_editor)
        m_tools.addAction(tr("menu_shop_editor", self.current_lang), self.open_shop_editor)

        btn_more.setMenu(menu_more)
        self.toolbar.addWidget(btn_more)

        # 5. Aviso compacto del soporte de la N (a la derecha de la barra)
        from PyQt6.QtWidgets import QSizePolicy
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer)
        self.btn_n = QPushButton()
        self.btn_n.setObjectName("chipN")
        self.btn_n.clicked.connect(self._apply_n_patch)
        self.toolbar.addWidget(self.btn_n)
        self._refresh_n_chip()

    def _set_n_state(self, state):
        """Estado del soporte de la N: 'sin_rom', 'pendiente' o 'activo'."""
        self._n_state = state
        self._refresh_n_chip()

    def _refresh_n_chip(self):
        state = getattr(self, "_n_state", "sin_rom")
        self.btn_n.setText(tr("btn_n_active" if state == "activo" else "btn_install_n", self.current_lang))
        self.btn_n.setToolTip(tr("patch_n", self.current_lang))
        self.btn_n.setEnabled(state == "pendiente")
        self.btn_n.setProperty("estado", state)
        self.btn_n.style().unpolish(self.btn_n)
        self.btn_n.style().polish(self.btn_n)

    def _setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget) # Cambiar a Vertical para poner la barra arriba
        
        # --- BARRA DE HERRAMIENTAS PRINCIPAL (TOOLBAR) ---
        from PyQt6.QtWidgets import QToolBar
        self.toolbar = QToolBar(tr("app_toolbar_title", self.current_lang))
        self.toolbar.setMovable(False)
        self.addToolBar(self.toolbar)
        self._build_toolbar()
        
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setHandleWidth(6)
        self.main_splitter.setChildrenCollapsible(True)
        self.main_splitter.setOpaqueResize(True)
        main_layout.addWidget(self.main_splitter)
        
        left_panel = QVBoxLayout()
        
        
        self.search_bar = QLineEdit()
        self.search_bar.setMinimumWidth(0)
        self.search_bar.setPlaceholderText(tr("search_placeholder", self.current_lang))
        from PyQt6.QtCore import QTimer
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(150)
        self.search_timer.timeout.connect(self._apply_search_filter)
        self.search_bar.textChanged.connect(self.on_search_text_changed)
        
        self.tree_view = QTreeView()
        self.tree_view.setMinimumWidth(0)
        self.tree_model = QStandardItemModel()
        self.tree_model.setHorizontalHeaderLabels([tr("explorer_header", self.current_lang)])
        self.tree_view.setModel(self.tree_model)
        self.tree_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree_view.customContextMenuRequested.connect(self._on_tree_context_menu)
        
        left_panel.addWidget(self.search_bar)
        left_panel.addWidget(self.tree_view)
        
        left_widget = QWidget()
        left_widget.setMinimumWidth(0)
        left_widget.setLayout(left_panel)
        self.main_splitter.addWidget(left_widget)
        
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._on_tab_context_menu)
        self.main_splitter.addWidget(self.tabs)

        self.help_dialog = None
        
        # Ajustes de estiramiento dinámico (Explorer: 1, Tabs: 5, IA: 2)
        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setStretchFactor(1, 5)
        # El tercer widget (IA) se añadirá luego y tendrá su propio factor
        
        # Inicialización de tamaños proporcionales
        self.main_splitter.setSizes([250, 950])
        
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        
        # Magic Circle
        import importlib.util
        mc_path = os.path.join(os.path.dirname(__file__), "Logo de Carga", "magic_circle.py")
        spec = importlib.util.spec_from_file_location("magic_circle", mc_path)
        mc_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mc_mod)
        self.magic_circle = mc_mod.MagicCircleLoader()
        self.magic_circle.hide()
        self.status.addPermanentWidget(self.magic_circle)
        
        from PyQt6.QtWidgets import QProgressBar
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(150)
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet("QProgressBar { height: 12px; font-size: 10px; }")
        self.status.addPermanentWidget(self.progress_bar)
        
        self.status.showMessage(tr("status_ready", self.current_lang))
        
        # Large Splash Overlay for Startup
        self.large_splash = QWidget(self)
        self.large_splash.setStyleSheet("background-color: rgba(0, 0, 0, 180);")
        self.large_splash.hide()
        splash_layout = QVBoxLayout(self.large_splash)
        splash_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.large_magic_circle = mc_mod.MagicCircleLoader(parent=self.large_splash, size=400)
        splash_layout.addWidget(self.large_magic_circle)
        
        # Show splash on startup
        self.show_startup_splash()

        # Connect the signal so the large splash hides only when the animation completes
        self.large_magic_circle.animationFinished.connect(self.force_hide_startup_splash)

    def show_startup_splash(self):
        self.large_splash.resize(self.size())
        self.large_splash.show()
        self.large_magic_circle.start_animation()
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(7000, self.force_hide_startup_splash)

    def force_hide_startup_splash(self):
        if getattr(self, '_hiding_splash', False):
            return
        self._hiding_splash = True
        if hasattr(self, 'large_magic_circle') and self.large_magic_circle:
            try:
                self.large_magic_circle.animationFinished.disconnect(self.force_hide_startup_splash)
            except Exception:
                pass
            self.large_magic_circle.stop_animation()
        if hasattr(self, 'large_splash') and self.large_splash:
            self.large_splash.hide()
            self.large_splash.deleteLater()
            self.large_splash = None

    def showEvent(self, event):
        super().showEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'large_splash') and self.large_splash is not None:
            try:
                if self.large_splash.isVisible():
                    self.large_splash.resize(self.size())
            except RuntimeError:
                # El widget ya fue eliminado por force_hide_startup_splash
                pass
            
    def _setup_menu(self):
        menubar = self.menuBar()
        lang = self.current_lang
        
        file_menu = menubar.addMenu(tr("menu_file", lang))
        new_proj_action = QAction(tr("menu_new", lang), self)
        new_proj_action.triggered.connect(self.action_new_project)
        file_menu.addAction(new_proj_action)
        load_proj_action = QAction(tr("menu_load", lang), self)
        load_proj_action.triggered.connect(self.action_load_project)
        file_menu.addAction(load_proj_action)
        file_menu.addSeparator()
        save_action = QAction(tr("menu_save", lang), self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.action_save_project)
        file_menu.addAction(save_action)
        compile_action = QAction(tr("menu_compile", lang), self)
        compile_action.triggered.connect(self.action_compile_rom)
        file_menu.addAction(compile_action)
        
        config_menu = menubar.addMenu(tr("menu_config", lang))
        theme_menu = config_menu.addMenu(tr("menu_theme", lang))
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_actions = {}
        theme_items = [
            ("dracula", tr("theme_dracula", lang)),
            ("matrix", tr("theme_matrix", lang)),
            ("forerunner", tr("theme_forerunner", lang)),
            ("light", tr("theme_light", lang)),
            ("dark", tr("theme_dark", lang)),
        ]
        for t_code, t_label in theme_items:
            act = QAction(t_label, self)
            act.setCheckable(True)
            act.setChecked(t_code == self.current_theme)
            act.triggered.connect(lambda checked, tc=t_code: self.apply_theme(tc))
            self._theme_group.addAction(act)
            theme_menu.addAction(act)
            self._theme_actions[t_code] = act
        
        lang_menu = config_menu.addMenu(tr("menu_lang", lang))
        lang_group = QActionGroup(self)
        lang_group.setExclusive(True)
        for l_code in ["es", "en", "jp", "ru", "de", "zh", "hi", "pt"]:
            act = QAction(tr(f"lang_{l_code}", lang), self)
            act.setCheckable(True)
            act.setChecked(l_code == lang)
            act.triggered.connect(lambda checked, lc=l_code: self.apply_language(lc))
            lang_group.addAction(act)
            lang_menu.addAction(act)
            
        config_menu.addSeparator()
        settings_action = QAction(tr("menu_sys_settings", self.current_lang), self)
        settings_action.setShortcut("Ctrl+Alt+S")
        settings_action.triggered.connect(self._open_settings_dialog)
        config_menu.addAction(settings_action)

        tools_menu = menubar.addMenu(tr("cat_tools", lang))
        tools_menu.addAction(tr("patch_flags_expand", lang), self._open_memory_extend_dialog)
        tools_menu.addAction(tr("menu_save_editor", lang), self.open_save_editor)
        tools_menu.addAction(tr("menu_shop_editor", lang), self.open_shop_editor)
        
        help_menu = menubar.addMenu(tr("menu_help", lang))
        shortcuts_action = QAction(tr("tab_help", lang), self)
        shortcuts_action.triggered.connect(self._on_action_help)
        help_menu.addAction(shortcuts_action)

    def apply_theme(self, theme_name):
        self.current_theme = theme_name
        self.settings.setValue("theme", theme_name)
        qss = build_stylesheet(theme_name)
        app_inst = QApplication.instance()
        if app_inst is not None:
            self.setStyleSheet("")
            app_inst.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)

        if hasattr(self, "_theme_actions") and theme_name in self._theme_actions:
            self._theme_actions[theme_name].setChecked(True)

        # Paneles ya abiertos: volver a aplicar sus estilos con los colores del tema nuevo
        refresh_styles()
        
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if hasattr(widget, "highlighter") and widget.highlighter and hasattr(widget.highlighter, "update_colors"):
                widget.highlighter.update_colors(theme_name)
            if hasattr(widget, "on_theme_changed"):
                widget.on_theme_changed(theme_name)
        
        for win in self.floating_windows:
            w = win.centralWidget()
            if hasattr(w, "highlighter") and w.highlighter and hasattr(w.highlighter, "update_colors"):
                w.highlighter.update_colors(theme_name)
            if hasattr(w, "on_theme_changed"):
                w.on_theme_changed(theme_name)

        if hasattr(self, "ai_terminal") and self.ai_terminal and hasattr(self.ai_terminal, "on_theme_changed"):
            self.ai_terminal.on_theme_changed(theme_name)

    def apply_language(self, lang_code):
        self.current_lang = lang_code
        self.settings.setValue("language", lang_code)
        self.menuBar().clear()
        self._setup_menu()
        self._build_toolbar()
        self.toolbar.setWindowTitle(tr("app_toolbar_title", lang_code))
        self.search_bar.setPlaceholderText(tr("search_placeholder", lang_code))
        if hasattr(self, "btn_n") and self.btn_n:
            self._refresh_n_chip()
        title_hint = tr('explorer_title', lang_code)
        self.setWindowTitle(f"FoMT Studio - {title_hint}")
        self.status.showMessage(tr("status_ready", lang_code))

        if self.project:
            proj_label = tr("explorer_proj", lang_code).format(name=self.project.name)
            self.tree_model.setHorizontalHeaderLabels([proj_label])
            if getattr(self, "cat_npcs", None):
                self.cat_npcs.setText(tr("cat_npcs", lang_code))
            if getattr(self, "cat_items", None):
                self.cat_items.setText(tr("cat_items", lang_code))
            if getattr(self, "cat_bulk_items", None):
                self.cat_bulk_items.setText(tr("app_cat_bulk_items", lang_code))
                if getattr(self, "item_bulk", None):
                    self.item_bulk.setText(tr("app_item_bulk_entry", lang_code))
            if getattr(self, "cat_events_item", None):
                ev_count = self.cat_events_item.rowCount()
                self.cat_events_item.setText(f"{tr('cat_events', lang_code)} ({ev_count})")
                for r in range(ev_count):
                    ev_item = self.cat_events_item.child(r)
                    if ev_item is not None:
                        eid = ev_item.data(Qt.ItemDataRole.UserRole)
                        if eid is not None:
                            ev_item.setText(self.project.super_lib.get_baptized_name(eid, "", lang=lang_code))
            if getattr(self, "cat_maps", None):
                self.cat_maps.setText(tr("cat_maps", lang_code))
                map_prefix = tr("app_map_prefix", lang_code)
                for r in range(self.cat_maps.rowCount()):
                    m_item = self.cat_maps.child(r)
                    if m_item is not None:
                        mid = m_item.data(Qt.ItemDataRole.UserRole)
                        if mid is not None:
                            m_name = self.project.super_lib.get_map_name_hint(mid, lang=lang_code)
                            m_item.setText(f"{map_prefix} {mid:03d}: {m_name}")
        else:
            header_text = tr("explorer_header", lang_code)
            self.tree_model.setHorizontalHeaderLabels([header_text])

        tab_name_keys = {
            "ItemEditorWidget": "tab_items",
            "NpcEditorWidget": "tab_npcs",
            "MasterPointerEditor": "tab_pointers",
            "MenuEditorWidget": "tab_menu_editor",
            "TileEditorWidget": "tab_tile_editor",
            "SappyAudioViewer": "tab_audio",
            "EditorRutinasNPCWidget": "menu_npc_routines",
        }
        # Actualizar pestañas y ventanas flotantes abiertas sin destruir su contenido
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if not widget:
                continue
            tab_i18n_key = widget.property("tab_i18n_key")
            if tab_i18n_key:
                param_key = widget.property("tab_i18n_param_key")
                if param_key:
                    self.tabs.setTabText(i, tr(tab_i18n_key, lang_code).format(label=tr(param_key, lang_code)))
                else:
                    self.tabs.setTabText(i, tr(tab_i18n_key, lang_code))
            else:
                cname = type(widget).__name__
                if cname in tab_name_keys:
                    self.tabs.setTabText(i, tr(tab_name_keys[cname], lang_code))
            if hasattr(widget, "refresh_translations"):
                widget.refresh_translations()
            elif hasattr(widget, "retranslate_ui"):
                try:
                    widget.retranslate_ui(lang_code)
                except Exception:
                    pass

        for win in self.floating_windows:
            if win.win_i18n_key:
                param_key = getattr(win, "win_i18n_param_key", None)
                if param_key:
                    win.setWindowTitle(tr(win.win_i18n_key, lang_code).format(label=tr(param_key, lang_code)))
                elif win.win_i18n_kwargs:
                    win.setWindowTitle(tr(win.win_i18n_key, lang_code).format(**win.win_i18n_kwargs))
                else:
                    win.setWindowTitle(tr(win.win_i18n_key, lang_code))
            elif getattr(win, "window_id", None) == "editor_rutinas_npc":
                win.setWindowTitle(tr("rut_window_title", lang_code))
            w = win.centralWidget()
            if w:
                if hasattr(w, "refresh_translations"):
                    w.refresh_translations()
                elif hasattr(w, "retranslate_ui"):
                    try:
                        w.retranslate_ui(lang_code)
                    except Exception:
                        pass

        if hasattr(self, "ai_terminal") and self.ai_terminal and hasattr(self.ai_terminal, "refresh_translations"):
            self.ai_terminal.refresh_translations()

    def _check_close_project(self) -> bool:
        if self.project:
            ret = QMessageBox.warning(
                self, 
                tr("title_close_project", self.current_lang),
                tr("msg_close_project", self.current_lang),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            return ret == QMessageBox.StandardButton.Yes
        return True
            
    def action_open_rom(self):
        if not self._check_close_project(): return
        from Banco_de_Datos.Utilidades.rutas import get_default_workspace_dir, get_sessions_dir
        initial_dir = self.last_rom_dir
        if not initial_dir or not os.path.isdir(initial_dir) or "Documents" in initial_dir or "Documentos" in initial_dir or "Session_" in initial_dir:
            initial_dir = get_sessions_dir()
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("app_dlg_open_rom", self.current_lang),
            initial_dir,
            tr("app_filter_gba", self.current_lang),
        )
        if not path: return
        self.last_rom_dir = os.path.dirname(path)
        self.settings.setValue("last_rom_dir", self.last_rom_dir)
        self._start_async_load('session', path, None)

    def action_new_project(self):
        if not self._check_close_project(): return
        from Banco_de_Datos.Utilidades.rutas import get_default_workspace_dir
        initial_dir = self.last_rom_dir
        if not initial_dir or not os.path.isdir(initial_dir) or "Documents" in initial_dir or "Documentos" in initial_dir:
            initial_dir = get_default_workspace_dir()
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("menu_new", self.current_lang),
            initial_dir,
            tr("app_filter_gba", self.current_lang),
        )
        if not path: return
        self.last_rom_dir = os.path.dirname(path)
        self.settings.setValue("last_rom_dir", self.last_rom_dir)
        proj_dir = QFileDialog.getExistingDirectory(self, tr("app_dlg_select_proj_dir", self.current_lang), initial_dir)
        if not proj_dir: return
        self._start_async_load('new', path, proj_dir)
            
    def action_load_project(self):
        if not self._check_close_project(): return
        from Banco_de_Datos.Utilidades.rutas import get_sessions_dir, get_default_workspace_dir
        initial_dir = self.last_rom_dir
        if not initial_dir or not os.path.isdir(initial_dir) or "Documents" in initial_dir or "Documentos" in initial_dir:
            initial_dir = get_sessions_dir()
        path, _ = QFileDialog.getOpenFileName(
            self, 
            tr("menu_load", self.current_lang), 
            initial_dir, 
            tr("app_filter_proj", self.current_lang)
        )
        if not path: return
        from Banco_de_Datos.Utilidades.rutas import resolve_project_fsp_path
        resolved = resolve_project_fsp_path(path)
        target_path = resolved or path
        if not os.path.exists(target_path):
            QMessageBox.warning(
                self,
                tr("err_fatal", self.current_lang),
                tr("app_err_proj_not_found", self.current_lang).format(path=path),
            )
            return
        if os.path.isfile(target_path):
            self.last_rom_dir = os.path.dirname(target_path)
        else:
            self.last_rom_dir = target_path
        self.settings.setValue("last_rom_dir", self.last_rom_dir)
        self._start_async_load('load', None, target_path)

    def _start_async_load(self, mode, rom_path, proj_path):
        self.status.showMessage(tr("msg_bg_task_starting", self.current_lang))
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
            
        if hasattr(self, 'magic_circle'):
            self.magic_circle.start_animation()
            
        self.loader_thread = ProjectLoaderThread(mode, rom_path, proj_path)
        self.loader_thread.progress.connect(self._on_load_progress)
        self.loader_thread.step_finished.connect(self._on_project_step_finished)
        self.loader_thread.finished.connect(self._on_async_load_finished)
        self.loader_thread.start()
        self.menuBar().setEnabled(False)
        self.tree_view.setEnabled(False)

    def _on_load_progress(self, value, status_key):
        self.progress_bar.setValue(value)
        self.status.showMessage(tr(status_key, self.current_lang))

    def _on_project_step_finished(self, step):
        if self.loader_thread:
            self.project = self.loader_thread.project
        if step == 2:
            self._on_project_loaded()
            self.menuBar().setEnabled(True)
            self.tree_view.setEnabled(True)
        else:
            self._populate_ui_step(step)

    def _on_async_load_finished(self, success, error_msg):
        self.menuBar().setEnabled(True)
        self.tree_view.setEnabled(True)
        self.progress_bar.setVisible(False)
        if hasattr(self, 'magic_circle'):
            self.magic_circle.stop_animation()
            
        if success:
            self.status.showMessage(tr("status_scan_complete", self.current_lang), 5000)
            if self.tabs.count() == 0:
                self.open_event(1)
            if self.project:
                game_label = "FOMT" if not self.project.is_mfomt else "MFOMT"
                csv_name = "Fomt_Events_Listname.csv" if not self.project.is_mfomt else "MFomt_Events_Listname.csv"
                reply = QMessageBox.question(
                    self, 
                    tr("title_detection", self.current_lang),
                    tr("msg_fomt_detected", self.current_lang).format(game=game_label),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.Yes:
                    if self.project.super_lib.load_event_names_from_csv(csv_name):
                        if self.cat_events_item:
                            self.cat_events_item.removeRows(0, self.cat_events_item.rowCount())
                            self._populate_ui_step(2)
                        self.status.showMessage(tr("app_event_names_loaded", self.current_lang).format(game=game_label))
        else:
            QMessageBox.critical(self, tr("err_fatal", self.current_lang), error_msg)
            self.status.showMessage(tr("msg_load_error", self.current_lang))

    def _sync_open_map_viewers(self):
        """Sincroniza estructuras dinamicas de cualquier VisorMapas abierto antes de guardar o compilar."""
        for win in getattr(self, 'floating_windows', []):
            w = win.centralWidget() if hasattr(win, 'centralWidget') else None
            if w and hasattr(w, 'map_parser') and hasattr(w, 'renderer') and getattr(w, 'current_map_header', None):
                try:
                    w.map_parser.save_dynamic_structure_positions_to_rom(w.current_map_header.map_id, w.renderer)
                except Exception:
                    pass

    def action_save_project(self):
        if not self.project: return
        try:
            self._sync_open_map_viewers()
            if hasattr(self, 'magic_circle'):
                self.magic_circle.start_animation()
            QApplication.processEvents()
            self.project.save()
            self.status.showMessage(tr("msg_saved_proj", self.current_lang))
            if hasattr(self, 'magic_circle'):
                self.magic_circle.stop_animation()
        except Exception as e:
            if hasattr(self, 'magic_circle'):
                self.magic_circle.stop_animation()
            QMessageBox.critical(
                self,
                tr("msg_error", self.current_lang),
                tr("app_err_save_proj", self.current_lang).format(err=str(e)),
            )
            
    def action_compile_rom(self):
        if not self.project: return
        self._sync_open_map_viewers()
        initial_dir = self.last_rom_dir
        if not initial_dir or not os.path.isdir(initial_dir) or "Documents" in initial_dir or "Documentos" in initial_dir:
            initial_dir = getattr(self.project, 'project_dir', "")
        if not initial_dir or not os.path.isdir(initial_dir) or "Documents" in initial_dir or "Documentos" in initial_dir:
            from Banco_de_Datos.Utilidades.rutas import get_default_workspace_dir
            initial_dir = get_default_workspace_dir()
            
        default_file = os.path.join(initial_dir, f"{getattr(self.project, 'name', 'Modded')}.gba")
        dest, _ = QFileDialog.getSaveFileName(
            self,
            tr("app_dlg_export_rom", self.current_lang),
            default_file,
            tr("app_filter_gba", self.current_lang),
        )
        if dest:
            if not dest.lower().endswith(".gba"):
                dest += ".gba"
            try:
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.start_animation()
                QApplication.processEvents()
                actual_dest = self.project.compile_to_rom(dest)
                final_path = actual_dest or dest
                self.last_rom_dir = os.path.dirname(final_path)
                self.settings.setValue("last_rom_dir", self.last_rom_dir)
                self.status.showMessage(tr("app_rom_exported", self.current_lang).format(path=final_path))
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.stop_animation()
            except Exception as e:
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.stop_animation()
                QMessageBox.critical(
                    self,
                    tr("app_err_compile_rom_title", self.current_lang),
                    tr("app_err_compile_rom", self.current_lang).format(err=str(e)),
                )

    def _add_tab(self, widget, title: str):
        """Añade una nueva pestaña al área de trabajo y la enfoca."""
        for i in range(self.tabs.count()):
            if self.tabs.widget(i) is widget or self.tabs.tabText(i) == title:
                self.tabs.setCurrentIndex(i)
                return
        idx = self.tabs.addTab(widget, title)
        self.tabs.setCurrentIndex(idx)
        self.apply_theme(self.current_theme)

    def _open_map_viewer(self):
        if not self._require_project("tab_map_editor"):
            return
        from Nucleos_Positronicos.Nucleo_de_Mapas.visor_mapas import VisorMapas
        viewer = VisorMapas(self.project)
        win = FloatingWindow(viewer, tr("tab_map_editor", self.current_lang), self)
        win.win_i18n_key = "tab_map_editor"
        self.floating_windows.append(win)
        win.show()
        self.apply_theme(self.current_theme)

    def _open_visor_animaciones(self):
        if not self._require_project("menu_anim_viewer"):
            return
        from Nucleos_Positronicos.Nucleo_de_Sprites.visor_animaciones import VisorAnimaciones
        if not getattr(self, 'visor_animaciones', None):
            self.visor_animaciones = VisorAnimaciones(self)
            self.visor_animaciones.set_project(self.project)
            self.visor_animaciones.openEditorRequested.connect(self._open_anim_editor)
            self.visor_animaciones.setProperty("tab_key", "animaciones")
            self.visor_animaciones.setProperty("tab_i18n_key", "menu_anim_viewer")
            self.tabs.addTab(self.visor_animaciones, tr("menu_anim_viewer", self.current_lang))
        
        for i in range(self.tabs.count()):
            if self.tabs.widget(i) is self.visor_animaciones:
                self.tabs.setCurrentIndex(i)
                break

    def _open_anim_editor(self, anim_name):
        if not self._require_project("tab_tile_editor"):
            return
        import csv
        from Banco_de_Datos.Utilidades.rutas import get_data_path
        from Nucleos_Positronicos.Nucleo_de_Sprites.negrozma_engine import NegrozmaEngine
        csv_path = get_data_path("fomt", "Fomt_Animations.csv")
        anim_id = None
        if os.path.exists(csv_path):
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row.get("Animation_Name") == anim_name:
                        id_str = row.get("Animation_ID")
                        anim_id = int(id_str, 16) if id_str.startswith('0x') else int(id_str)
                        break
        if anim_id is None:
            return
            
        engine = NegrozmaEngine(self.project.base_rom_path)
        script = engine.parse_animation_script(anim_id)
        if not script: return
        
        frame_idx = script[0]["frame_index"]
        FRAME_ARRAY_PTR = 0x0858E20C
        GFX_BASE = 0x085A33FC
        PAL_BASE = 0x08661DC0
        
        frame = engine.parse_frame_struct(FRAME_ARRAY_PTR, frame_idx)
        final_gfx, final_pal = engine.resolve_graphics_pointers(GFX_BASE, PAL_BASE, frame)
        
        tile_editor = self.open_or_switch_tab("tile_editor")
            
        if tile_editor:
            self.current_editing_anim = anim_name
            self.current_editing_anim_id = anim_id
            
            tile_editor.edit_off.setText(f"{engine.get_rom_address(final_gfx):X}")
            tile_editor.palette_input.setText(f"{engine.get_rom_address(final_pal):X}")
            tile_editor.combo_bpp.setCurrentIndex(2) # 4 bpp
            tile_editor._load_palette_from_rom()
            tile_editor._refresh()

    def _on_tile_editor_persisted(self):
        if not hasattr(self, 'current_editing_anim') or not hasattr(self, 'current_editing_anim_id'): return
        if not hasattr(self, 'visor_animaciones') or not self.visor_animaciones or not self.visor_animaciones.current_folder: return
        
        from Nucleos_Positronicos.Nucleo_de_Sprites.negrozma_engine import NegrozmaEngine
        # Instanciar el motor directo a la RAM (virtual_rom)
        engine = NegrozmaEngine(rom_data=self.project.virtual_rom)
        
        FRAME_ARRAY_PTR = 0x0858E20C
        GFX_BASE = 0x085A33FC
        PAL_BASE = 0x08661DC0
        out_dir = self.visor_animaciones.current_folder
        
        try:
            # Reexportar el GIF con los nuevos tiles de la RAM
            engine.export_animation(
                self.current_editing_anim_id, 
                FRAME_ARRAY_PTR, GFX_BASE, PAL_BASE, 
                out_dir, self.current_editing_anim
            )
            # Refrescar la celda en el visor
            self.visor_animaciones.reload_cell(self.current_editing_anim)
        except Exception as e:
            print(f"Error en Live Reload: {e}")

    def _open_anim_extractor(self):
        if not self.project or not self.project.base_rom_path:
            QMessageBox.warning(self, tr("menu_anim_extractor", self.current_lang), tr("msg_must_load_rom", self.current_lang))
            return
            
        out_dir = QFileDialog.getExistingDirectory(self, tr("app_dlg_export_anims", self.current_lang))
        if not out_dir:
            return
            
        try:
            from Banco_de_Datos.Utilidades.rutas import get_data_path
            from Nucleos_Positronicos.Nucleo_de_Sprites.negrozma_engine import NegrozmaEngine
            
            self.status.showMessage(tr("msg_extracting_anim", self.current_lang))
            QApplication.processEvents() # Forzar actualización de la UI
            
            engine = NegrozmaEngine(self.project.base_rom_path)
            csv_path = get_data_path("fomt", "Fomt_Animations.csv")
            
            engine.batch_export_all_animations(csv_path, out_dir)
            
            self.status.showMessage(tr("msg_extract_complete", self.current_lang))
            QMessageBox.information(self, tr("menu_anim_extractor", self.current_lang), tr("msg_anims_exported", self.current_lang).format(path=out_dir))
            
        except Exception as e:
            QMessageBox.critical(
                self,
                tr("app_err_extractor_title", self.current_lang),
                tr("app_err_extractor", self.current_lang).format(err=str(e)),
            )
            self.status.showMessage(tr("msg_extract_error", self.current_lang))

    def _on_project_loaded(self):
        self.tabs.clear()
        self.tree_model.clear()
        self._clear_cached_editors()
        
        # Limpieza ligera sin I/O bloqueante masivo en el hilo de interfaz
                        
        if self.project:
            self.ai_terminal.project = self.project # Actualizar panel de IA
            self._set_n_state("pendiente")
            try:
                # La firma N_MODE se encuentra en el espacio libre del sistema (0x13AA24)
                flag = self.project.read_rom(0x0013AA24, 6)
                self._set_n_state("activo" if flag == b'N_MODE' else "pendiente")
            except Exception:
                pass
                
        proj_label = tr("explorer_proj", self.current_lang).format(name=self.project.name)
        self.tree_model.setHorizontalHeaderLabels([proj_label])
        root = self.tree_model.invisibleRootItem()
        self.cat_npcs = QStandardItem(tr("cat_npcs", self.current_lang))
        self.cat_items = QStandardItem(tr("cat_items", self.current_lang))
        self.cat_bulk_items = QStandardItem(tr("app_cat_bulk_items", self.current_lang))
        self.cat_events_item = QStandardItem(tr("cat_events", self.current_lang))
        # self.cat_native_procs = QStandardItem("Rutinas Nativas (THUMB)")
        self.cat_maps = QStandardItem(tr("cat_maps", self.current_lang))
        root.appendRow(self.cat_npcs)
        root.appendRow(self.cat_items)
        root.appendRow(self.cat_bulk_items)
        root.appendRow(self.cat_events_item)
        # root.appendRow(self.cat_native_procs)
        root.appendRow(self.cat_maps)
        
        # Aplicar configuraciones de decoración al cargar el proyecto
        if self.project and self.project.event_parser:
            dec_cfg = self.settings.value("decoration_settings", {
                "strings": True, "items": True, "characters": True, "flags": True, "coords": True
            })
            self.project.event_parser.decoration_settings = dec_cfg
            
        self._populate_ui_step(2)
        self.item_bulk = QStandardItem(tr("app_item_bulk_entry", self.current_lang))
        self.item_bulk.setData("BULK_ITEMS", Qt.ItemDataRole.UserRole + 1)
        self.cat_bulk_items.appendRow(self.item_bulk)
        try: self.tree_view.doubleClicked.disconnect()
        except: pass
        self.tree_view.doubleClicked.connect(self._on_tree_double_click)
        
        # ── Pestañas Limpias (Solo Editor de Eventos por defecto) ─────
        try: self.tabs.currentChanged.disconnect()
        except: pass
        self.tabs.currentChanged.connect(self._on_tab_changed)
        
        self.apply_theme(self.current_theme)

    def _apply_n_patch(self):
        if not self._require_project("patch_n") or not self.project.base_rom_path:
            return
        lang = self.current_lang
        reply = QMessageBox.question(
            self,
            tr("patch_n", lang),
            tr("app_confirm_n_patch", lang),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            from Banco_de_Datos.parche_n import aplicar_parche_n
            reply = QMessageBox.warning(
                self, 
                tr("patch_n", lang), 
                tr("app_warn_n_patch", lang),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return

            try:
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.start_animation()
                from PyQt6.QtWidgets import QApplication
                QApplication.processEvents()
                aplicar_parche_n(self.project)
                self._set_n_state("activo")
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.stop_animation()
                QMessageBox.information(self, tr("title_info", lang), tr("msg_n_installed", lang))
                
                # Refrescar Tile Editor si está abierto
                for i in range(self.tabs.count()):
                    if isinstance(self.tabs.widget(i), TileEditorWidget):
                        self.tabs.widget(i).set_project(self.project)
                        
            except Exception as e:
                if hasattr(self, 'magic_circle'):
                    self.magic_circle.stop_animation()
                QMessageBox.critical(self, tr("msg_error", lang), tr("app_err_install_n", lang).format(err=str(e)))

    def _populate_ui_step(self, step):
        if not self.project: return
        
        if step == 2:
            self.tree_view.setUpdatesEnabled(False)
            try:
                # NPCs
                self.cat_npcs.removeRows(0, self.cat_npcs.rowCount())
                npc_items = []
                for i, npc in enumerate(self.project.npc_parser.npcs):
                    item = QStandardItem(f"[{i:02d}] {npc.name_str.strip('\x00')}")
                    item.setData("NPC", Qt.ItemDataRole.UserRole + 1)
                    item.setData(i, Qt.ItemDataRole.UserRole)
                    npc_items.append(item)
                self.cat_npcs.appendRows(npc_items)
                
                # Events (Batch Insertion para eliminar tirones de UI)
                self.cat_events_item.removeRows(0, self.cat_events_item.rowCount())
                ev_count = self.project.event_parser.get_event_count()
                self.cat_events_item.setText(f"{tr('cat_events', self.current_lang)} ({ev_count})")
                ev_items = []
                for i in range(1, ev_count + 1):
                    ev_item = QStandardItem(self.project.super_lib.get_baptized_name(i, "", lang=self.current_lang))
                    ev_item.setData("EVENT", Qt.ItemDataRole.UserRole + 1)
                    ev_item.setData(i, Qt.ItemDataRole.UserRole)
                    ev_items.append(ev_item)
                self.cat_events_item.appendRows(ev_items)
                
                # Maps
                self.cat_maps.removeRows(0, self.cat_maps.rowCount())
                map_label = tr("app_map_prefix", self.current_lang)
                map_items = []
                for i, m in enumerate(self.project.map_parser.maps):
                    m_name = self.project.super_lib.get_map_name_hint(m.map_id, lang=self.current_lang)
                    map_item = QStandardItem(f"{map_label} {m.map_id:03d}: {m_name}")
                    map_item.setData("MAP", Qt.ItemDataRole.UserRole + 1)
                    map_item.setData(m.map_id, Qt.ItemDataRole.UserRole)
                    map_items.append(map_item)
                self.cat_maps.appendRows(map_items)
                
                self.tree_view.expand(self.cat_events_item.index())
            finally:
                self.tree_view.setUpdatesEnabled(True)
            
            # Native Procs (Oculto temporalmente por petición del usuario)
            # self.cat_native_procs.removeRows(0, self.cat_native_procs.rowCount())
            # try:
            #     from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.native_proc_viewer import NativeProcDecompiler
            #     import struct
            #     rom_path = self.project.base_rom_path
            #     with open(rom_path, 'rb') as f:
            #         rom_data = f.read()
            #     cilixes_dir = os.path.join(
            #         os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            #         "Banco_de_Datos", "Cilixes", "fomt"
            #     )
            #     decomp = NativeProcDecompiler(rom_data, cilixes_dir, self.project)
            #     proc_list = decomp.get_proc_list()
            #     native_count = 0
            #     for cid, name, etype, rom_off, args in proc_list:
            #         label = "[0x%03X] %s" % (cid, name)
            #         if args:
            #             label += "(%s)" % args
            #         proc_item = QStandardItem(label)
            #         proc_item.setData("NATIVE_PROC", Qt.ItemDataRole.UserRole + 1)
            #         proc_item.setData(cid, Qt.ItemDataRole.UserRole)
            #         self.cat_native_procs.appendRow(proc_item)
            #         native_count += 1
            #         if native_count % 50 == 0: QApplication.processEvents()
            #     self.cat_native_procs.setText("Rutinas Nativas (%d)" % native_count)
            # except Exception as e:
            #     pass
            #     self.cat_native_procs.appendRow(err_item)

        elif step == 3:
            # Gráficos cargados en memoria. Se acceden bajo demanda desde la barra de herramientas.
            pass
        elif step == 4:
            # Audio cargado en memoria. Se accede bajo demanda desde la barra de herramientas.
            pass
        elif step == 5:
            # Solo dejamos abierta una única pestaña por defecto: el Editor de Código de Eventos (Evento 1)
            if self.project and self.project.event_parser:
                if self.tabs.count() == 0:
                    self.open_event(1)

    def open_map_editor(self, map_id):
        if not self._require_project("tab_map_editor"):
            return
        map_header = self.project.map_parser.get_map_by_id(map_id)
        if map_header:
            window_id = f"map_editor_{map_id}"
            for win in self.floating_windows:
                if getattr(win, 'window_id', None) == window_id:
                    win.show()
                    win.raise_()
                    win.activateWindow()
                    return
            editor = MapEditorWidget(self)
            editor.project = self.project
            editor.load_map(map_header)
            editor.openScriptRequested.connect(self.open_event)
            float_win = FloatingWindow(
                editor,
                tr("app_map_editor_title", self.current_lang).format(id=f"{map_id:03d}"),
                self,
            )
            float_win.window_id = window_id
            float_win.win_i18n_key = "app_map_editor_title"
            float_win.win_i18n_kwargs = {"id": f"{map_id:03d}"}
            float_win.resize(1200, 800)
            self.floating_windows.append(float_win)
            float_win.show()
            self.apply_theme(self.current_theme)
        
    def _on_tree_double_click(self, index):
        item = self.tree_model.itemFromIndex(index)
        if not item: return
        type = item.data(Qt.ItemDataRole.UserRole + 1)
        val = item.data(Qt.ItemDataRole.UserRole)
        if type == "EVENT":
            self.open_event(val)
        elif type == "NPC":
            self.open_npc_routine(val)
        elif type == "MAP":
            self.open_map_editor(val)
        elif type == "BULK_ITEMS":
            self.open_bulk_items(tr("bulk_tools", self.current_lang), "Herramienta", param_key="bulk_tools")
        elif type == "NATIVE_PROC":
            self.open_native_proc(val)

    def open_bulk_items(self, label, category_filter, param_key=None):
        if not self._require_project("menu_bulk_items"):
            return
        lang = self.current_lang
        tab_key = f"bulk_{category_filter}"
        # 1. Verificar si la pestaña ya está abierta
        for i in range(self.tabs.count()):
            existing = self.tabs.widget(i)
            if existing and existing.property("tab_key") == tab_key:
                self.tabs.setCurrentIndex(i)
                return
                
        # 2. Crear el nuevo editor DEDICADO de ítems
        editor = ItemBulkEditorWidget(self.project, label, category_filter, self)
        editor.setProperty("tab_key", tab_key)
        editor.setProperty("tab_i18n_key", "app_tab_bulk")
        if param_key:
            editor.setProperty("tab_i18n_param_key", param_key)
        tab_name = tr("app_tab_bulk", lang).format(label=label)
        self.tabs.addTab(editor, tab_name)
        self.tabs.setCurrentWidget(editor)

    def open_menu_editor(self):
        """Abre el editor de textos de sistema / interfaz."""
        if not self._require_project("app_tab_menu"):
            return
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, MenuEditorWidget) or (w and w.property("tab_key") == "menu_editor"):
                self.tabs.setCurrentIndex(i)
                return w
        editor = MenuEditorWidget(self.project, self)
        self.menu_editor = editor
        editor.setProperty("tab_key", "menu_editor")
        editor.setProperty("tab_i18n_key", "app_tab_menu")
        self.tabs.addTab(editor, tr("app_tab_menu", self.current_lang))
        self.tabs.setCurrentWidget(editor)
        return editor

    def _open_visor_metasprites(self):
        if not self._require_project("tab_metasprites"):
            return None
        for i in range(self.tabs.count()):
            if self.tabs.widget(i) is self.metasprite_viewer:
                self.tabs.setCurrentIndex(i)
                return self.tabs.widget(i)
        if not self.metasprite_viewer:
            self.metasprite_viewer = VisorMetasprites(self)
            self.metasprite_viewer.set_project(self.project)
        self.metasprite_viewer.setProperty("tab_key", "metasprites")
        self.metasprite_viewer.setProperty("tab_i18n_key", "tab_metasprites")
        self.tabs.addTab(self.metasprite_viewer, tr("tab_metasprites", self.current_lang))
        self.tabs.setCurrentWidget(self.metasprite_viewer)
        return self.metasprite_viewer

    def _open_visor_npc(self):
        return self.open_or_switch_tab("npcs")

    def _open_editor_rutinas_npc(self, target_npc_id=None):
        """Abre el Editor de Rutinas Diarias de NPCs y Macromapa interactivo en ventana independiente."""
        if not self._require_project("rut_window_title"):
            return
        window_id = "editor_rutinas_npc"
        for win in self.floating_windows:
            if getattr(win, 'window_id', None) == window_id:
                win.show()
                win.raise_()
                win.activateWindow()
                if target_npc_id is not None and hasattr(win.centralWidget(), 'combo_npc'):
                    combo = win.centralWidget().combo_npc
                    for idx in range(combo.count()):
                        if combo.itemData(idx) == target_npc_id:
                            combo.setCurrentIndex(idx)
                            break
                return
        from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.editor_rutinas_npc import EditorRutinasNPCWidget
        editor = EditorRutinasNPCWidget(self.project, self)
        float_win = FloatingWindow(editor, tr("rut_window_title", self.current_lang), self)
        float_win.window_id = window_id
        float_win.win_i18n_key = "rut_window_title"
        float_win.resize(1400, 900)
        self.floating_windows.append(float_win)
        float_win.show()
        if target_npc_id is not None and hasattr(editor, 'combo_npc'):
            combo = editor.combo_npc
            for idx in range(combo.count()):
                if combo.itemData(idx) == target_npc_id:
                    combo.setCurrentIndex(idx)
                    break
        self.apply_theme(self.current_theme)

    def open_intro_editor(self):
        """Abre el editor global de textos de la introducción."""
        if not self._require_project("app_tab_intro"):
            return None
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, IntroTextEditorWidget) or (w and w.property("tab_key") == "intro_editor"):
                self.tabs.setCurrentIndex(i)
                return w
        editor = IntroTextEditorWidget(self.project, self)
        self.intro_editor = editor
        editor.setProperty("tab_key", "intro_editor")
        editor.setProperty("tab_i18n_key", "app_tab_intro")
        self.tabs.addTab(editor, tr("app_tab_intro", self.current_lang))
        self.tabs.setCurrentWidget(editor)
        return editor

    def open_event(self, event_id):
        if not getattr(self.project, 'event_parser', None):
            self.project.step_2_scan_events()
        tab_name = self.project.super_lib.get_baptized_name(event_id, "", lang=self.current_lang)
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == tab_name:
                self.tabs.setCurrentIndex(i)
                return
        ide = ScriptIDEWidget(self.project, self)
        ide.load_event(event_id)
        self.tabs.addTab(ide, tab_name)
        self.tabs.setCurrentWidget(ide)

    def open_script_at(self, rom_offset, title=None):
        """Abre un script arbitrario de la ROM por desplazamiento en una pestaña IDE."""
        if not self._require_project("tb_event_editor"):
            return None
        if not getattr(self.project, 'event_parser', None):
            self.project.step_2_scan_events()
        clean_off = rom_offset & 0x01FFFFFF
        tab_title = title or f"Script 0x{clean_off:06X}"
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == tab_title:
                self.tabs.setCurrentIndex(i)
                return self.tabs.widget(i)
        ide = ScriptIDEWidget(self.project, self)
        ide.load_rom_script(clean_off)
        self.tabs.addTab(ide, tab_title)
        self.tabs.setCurrentWidget(ide)
        return ide

    def open_script_offset(self, offset, tab_title=None):
        """Abre un script descompilado desde un offset físico en una nueva pestaña."""
        clean_off = offset & 0x01FFFFFF
        return self.open_script_at(clean_off, title=tab_title or f"Script: 0x{clean_off:06X}")

    def open_npc_routine(self, npc_id):
        """Abre el Editor de Rutinas Diarias y Orquestador de Movimientos en ventana independiente."""
        self._open_editor_rutinas_npc(target_npc_id=npc_id)

    def open_native_proc(self, call_id):
        """Abre un pseudo-decompilador de rutina nativa en una pestaña nueva."""
        name_info = None
        # Try to get name from existing viewer or lib
        try:
            from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.native_proc_viewer import NativeProcDecompiler
            cilixes_dir = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "Banco_de_Datos", "Cilixes", "fomt"
            )
            import csv as csv_mod
            lib_path = os.path.join(cilixes_dir, "Fomt_Lib.csv")
            with open(lib_path, 'r') as f:
                reader = csv_mod.reader(f)
                next(reader)
                for row in reader:
                    if len(row) >= 4 and int(row[2].strip()) == call_id:
                        name_info = row[3].strip()
                        break
        except:
            pass
        
        tab_name = "Native: %s" % (name_info or "Proc%03X" % call_id)
        for i in range(self.tabs.count()):
            if self.tabs.tabText(i) == tab_name:
                self.tabs.setCurrentIndex(i)
                return
        
        viewer = NativeProcViewerWidget(self.project, self)
        viewer.load_proc(call_id)
        self.tabs.addTab(viewer, tab_name)
        self.tabs.setCurrentWidget(viewer)

    def _open_tile_editor_extreme(self):
        """Abre el editor de tiles avanzado en su pestaña integrada."""
        try:
            self.open_or_switch_tab("tile_editor")
        except Exception as e:
            lang = self.current_lang
            QMessageBox.warning(
                self,
                tr("msg_error", lang),
                tr("app_err_tile_editor", lang).format(err=str(e)),
            )

    def open_decoration_control(self):
        from Nucleos_Positronicos.Nucleo_de_Scripts.decoration_control import DecorationControlDialog
        
        # Obtener configuraciones actuales
        current_cfg = self.settings.value("decoration_settings", {
            "strings": True, "items": True, "characters": True, "flags": True, "coords": True
        })
        
        dialog = DecorationControlDialog(self, current_cfg)
        if dialog.exec():
            new_cfg = dialog.get_settings()
            self.settings.setValue("decoration_settings", new_cfg)
            
            # Aplicar al parser si existe el proyecto
            if self.project and self.project.event_parser:
                self.project.event_parser.decoration_settings = new_cfg
                
            # Recargar la pestaña actual si es un editor de scripts
            current_widget = self.tabs.currentWidget()
            if isinstance(current_widget, ScriptIDEWidget):
                if current_widget.current_event_id is not None:
                    current_widget.load_event(current_widget.current_event_id)
                elif hasattr(current_widget, 'last_offset') and current_widget.last_offset:
                    current_widget.load_rom_script(current_widget.last_offset)

    def open_script_by_ref(self, ref):
        """Busca un script por nombre o ID y lo abre."""
        if not self._require_project("tb_event_editor"):
            return
        event_id = None
        if ref.startswith("0x"):
            try: event_id = int(ref, 16)
            except: pass
        elif ref.isdigit():
            event_id = int(ref)
        else:
            for eid, name in self.project.super_lib.event_names.items():
                if name == ref:
                    event_id = eid
                    break
            if event_id is None and ref.startswith("Script_"):
                try: event_id = int(ref.replace("Script_", ""), 16)
                except: pass
        
        if event_id is not None:
            self.open_event(event_id)
        else:
            self.status.showMessage(
                tr("app_script_not_found", self.current_lang).format(ref=ref),
                3000,
            )

    def append_new_event_to_tree(self, event_id: int):
        """Agrega un evento recién creado al árbol de eventos y actualiza el contador."""
        if not self.cat_events_item or not getattr(self.project, 'super_lib', None):
            return
        ev_count = self.project.event_parser.get_event_count()
        self.cat_events_item.setText(f"{tr('cat_events', self.current_lang)} ({ev_count})")
        ev_item = QStandardItem(self.project.super_lib.get_baptized_name(event_id, "", lang=self.current_lang))
        ev_item.setData("EVENT", Qt.ItemDataRole.UserRole + 1)
        ev_item.setData(event_id, Qt.ItemDataRole.UserRole)
        self.cat_events_item.appendRow(ev_item)
        self.tree_view.expand(self.cat_events_item.index())
        self.tree_view.setCurrentIndex(ev_item.index())

    def open_save_editor(self):
        """Abre el editor de partidas (.sav) para FoMT y MFoMT."""
        from Consola_de_Comando.save_editor_dialog import SaveEditorDialog
        dlg = SaveEditorDialog(self.project, self)
        dlg.exec()

    def open_shop_editor(self):
        """Abre el editor de tiendas nativas (ítems y precios) para FoMT y MFoMT."""
        if not self.project or not getattr(self.project, "base_rom_data", None):
            QMessageBox.warning(
                self,
                tr("menu_shop_editor", self.current_lang),
                tr("msg_must_load_rom", self.current_lang),
            )
            return
        from Nucleos_Positronicos.Nucleo_de_Tiendas.editor_tiendas import ShopEditorDialog
        dlg = ShopEditorDialog(self.project, self)
        dlg.exec()

    def _close_tab(self, index):
        widget = self.tabs.widget(index)
        if widget:
            if hasattr(widget, 'editor') and hasattr(widget.editor, 'parse_timer'):
                try:
                    widget.editor.parse_timer.stop()
                except Exception:
                    pass
            self._release_cached_widget(widget)
            widget.deleteLater()
        self.tabs.removeTab(index)

    def _on_tab_context_menu(self, position):
        index = self.tabs.tabBar().tabAt(position)
        if index == -1: return
        
        lang = self.current_lang
        menu = QMenu(self)
        float_action = QAction(tr("tab_make_floating", lang), self)
        float_action.triggered.connect(lambda: self._float_tab(index))
        menu.addAction(float_action)
        
        close_action = QAction(tr("tab_close", lang), self)
        close_action.triggered.connect(lambda: self._close_tab(index))
        menu.addAction(close_action)
        
        menu.exec(self.tabs.tabBar().mapToGlobal(position))

    def _float_tab(self, index):
        widget = self.tabs.widget(index)
        title = self.tabs.tabText(index)
        tab_i18n_key = widget.property("tab_i18n_key") if widget else None
        tab_i18n_param_key = widget.property("tab_i18n_param_key") if widget else None
        
        # Remover del tab widget sin destruir
        self.tabs.removeTab(index)
        
        # Crear ventana flotante
        float_win = FloatingWindow(widget, title, self)
        if tab_i18n_key:
            float_win.win_i18n_key = tab_i18n_key
        if tab_i18n_param_key:
            float_win.win_i18n_param_key = tab_i18n_param_key
        float_win.show()
        self.floating_windows.append(float_win)

    def _on_shortcut_event_up(self):
        self._navigate_event(-1)

    def _on_shortcut_event_down(self):
        self._navigate_event(1)

    def _navigate_event(self, direction):
        if not self.cat_events_item or self.cat_events_item.rowCount() == 0:
            return
        
        # Obtener índice seleccionado actual en el árbol
        current_index = self.tree_view.currentIndex()
        if not current_index.isValid():
            # Si no hay nada seleccionado, empezamos por el primero de eventos
            new_idx = self.cat_events_item.child(0).index()
        else:
            # Seleccionar el siguiente/anterior relativo al actual
            row = current_index.row()
            parent = current_index.parent()
            
            # Si el padre es la categoría de eventos
            if parent == self.cat_events_item.index():
                new_row = (row + direction) % self.cat_events_item.rowCount()
                new_idx = self.cat_events_item.child(new_row).index()
            else:
                # Si no estamos en eventos, forzamos ir al primero de eventos
                new_idx = self.cat_events_item.child(0).index()
        
        self.tree_view.setCurrentIndex(new_idx)
        self._on_tree_double_click(new_idx)

    def _on_action_help(self):
        """Abre el Centro de Ayuda como un Pop-up independiente."""
        from PyQt6.QtWidgets import QDialog
        
        # Crear diálogo si no existe
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("help_title", self.current_lang))
        dialog.setMinimumWidth(600)
        dialog.setMinimumHeight(500)
        
        lay = QVBoxLayout(dialog)
        help_content = HelpWidget(self)
        lay.addWidget(help_content)
        
        dialog.exec()

    def _check_for_crash_report(self):
        """Busca el archivo de log y pregunta al usuario si desea enviarlo (si está PENDING)."""
        root_dir = os.path.dirname(os.path.abspath(sys.argv[0])) # Usar sys.argv[0] para main.py
        log_path = os.path.join(root_dir, "fomt_studio_error.log")
        
        if not os.path.exists(log_path):
            return

        try:
            with open(log_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            if "[STATUS: PENDING]" not in content:
                return

            # Preguntar al usuario
            reply = QMessageBox.question(
                self, 
                tr("crash_detected_title", self.current_lang),
                tr("crash_detected_msg", self.current_lang),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply == QMessageBox.StandardButton.Yes:
                self._send_error_report(content)

            # Marcar como HANDLED re-escribiendo el archivo
            new_content = content.replace("[STATUS: PENDING]", "[STATUS: HANDLED]")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(new_content)
        except Exception as e:
            print(f"Error al procesar el log de fallos: {e}")

    def _send_error_report(self, log_text):
        """Abre el cliente de correo con el log codificado."""
        email = "fomtstudio.logs@gmail.com" # Placeholder solicitado
        subject = tr("crash_report_subject", self.current_lang)
        
        # Limpiar el texto para el mailto (escapar caracteres especiales)
        # Solo enviamos el contenido útil (después del tag)
        body = log_text.replace("[STATUS: PENDING]", "").strip()
        
        from urllib.parse import quote
        mailto_url = f"mailto:{email}?subject={quote(subject)}&body={quote(body)}"
        
        QDesktopServices.openUrl(QUrl(mailto_url))

    def filter_events(self, event_ids):
        """Oculta todos los eventos excepto los que coinciden con los resultados de búsqueda global."""
        if not self.cat_events_item: return
        self.tree_view.setUpdatesEnabled(False)
        try:
            for row in range(self.cat_events_item.rowCount()):
                item = self.cat_events_item.child(row)
                eid = item.data(Qt.ItemDataRole.UserRole)
                # Ocultar si el ID no está en los resultados
                self.tree_view.setRowHidden(row, self.cat_events_item.index(), eid not in event_ids)
            
            self.tree_view.expand(self.cat_events_item.index())
            self.status.showMessage(
                tr("app_filter_active", self.current_lang).format(count=len(event_ids))
            )
        finally:
            self.tree_view.setUpdatesEnabled(True)

    def clear_event_filter(self):
        """Muestra todos los eventos nuevamente."""
        if not self.cat_events_item: return
        self.tree_view.setUpdatesEnabled(False)
        try:
            for row in range(self.cat_events_item.rowCount()):
                self.tree_view.setRowHidden(row, self.cat_events_item.index(), False)
            self.status.showMessage(tr("msg_clean_filter", self.current_lang))
        finally:
            self.tree_view.setUpdatesEnabled(True)

    def on_search_text_changed(self, text):
        """Debounce de 150ms para filtrado fluido y sin bloqueos al escribir."""
        self._pending_search_text = text
        if hasattr(self, 'search_timer'):
            self.search_timer.start(150)
        else:
            self._apply_search_filter()

    def _apply_search_filter(self):
        """Filtra el árbol de forma ultrarrápida (O(N) plano) sin recursión pesada."""
        if not self.tree_model or self.tree_model.rowCount() == 0: return
        text = getattr(self, '_pending_search_text', '').lower().strip()
        
        self.tree_view.setUpdatesEnabled(False)
        try:
            if not text:
                for i in range(self.tree_model.rowCount()):
                    cat_item = self.tree_model.item(i)
                    if not cat_item: continue
                    cat_idx = cat_item.index()
                    self.tree_view.setRowHidden(cat_idx.row(), cat_idx.parent(), False)
                    for j in range(cat_item.rowCount()):
                        self.tree_view.setRowHidden(j, cat_idx, False)
                self.tree_view.collapseAll()
                if self.cat_events_item:
                    self.tree_view.expand(self.cat_events_item.index())
                return

            for i in range(self.tree_model.rowCount()):
                cat_item = self.tree_model.item(i)
                if not cat_item: continue
                cat_idx = cat_item.index()
                cat_matches = text in cat_item.text().lower()
                has_visible_child = False

                for j in range(cat_item.rowCount()):
                    child = cat_item.child(j)
                    if not child: continue
                    child_matches = cat_matches or (text in child.text().lower())
                    self.tree_view.setRowHidden(j, cat_idx, not child_matches)
                    if child_matches:
                        has_visible_child = True

                cat_visible = cat_matches or has_visible_child
                self.tree_view.setRowHidden(cat_idx.row(), cat_idx.parent(), not cat_visible)
                if has_visible_child:
                    self.tree_view.setExpanded(cat_idx, True)
        finally:
            self.tree_view.setUpdatesEnabled(True)

    def _on_tab_changed(self, index):
        """Inicializa los editores pesados bajo demanda para evitar el congelamiento al abrir la ROM."""
        if not self.project: return
        
        tab_text = self.tabs.tabText(index)
        lang = self.current_lang
        
        # Si la pestaña tiene un widget vacío (placeholder), lo reemplazamos con el editor real
        current_widget = self.tabs.widget(index)
        if current_widget and current_widget.layout() is None:
            from PyQt6.QtWidgets import QApplication
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                if tab_text == tr("tab_items", lang):
                    self.item_editor = ItemEditorWidget(self.project, self)
                    self.tabs.removeTab(index)
                    self.tabs.insertTab(index, self.item_editor, tr("tab_items", lang))
                    self.tabs.setCurrentIndex(index)
                elif tab_text == tr("tab_npcs", lang):
                    self.npc_editor = NpcEditorWidget(self.project, self)
                    self.tabs.removeTab(index)
                    self.tabs.insertTab(index, self.npc_editor, tr("tab_npcs", lang))
                    self.tabs.setCurrentIndex(index)
                elif tab_text == tr("tab_pointers", lang):
                    self.pointer_editor = MasterPointerEditor(self.project, self)
                    self.tabs.removeTab(index)
                    self.tabs.insertTab(index, self.pointer_editor, tr("tab_pointers", lang))
                    self.tabs.setCurrentIndex(index)
                elif tab_text == tr("tab_menu_editor", lang):
                    self.menu_editor = MenuEditorWidget(self.project, self)
                    self.tabs.removeTab(index)
                    self.tabs.insertTab(index, self.menu_editor, tr("tab_menu_editor", lang))
                    self.tabs.setCurrentIndex(index)
                elif tab_text in ("Teatro de Eventos", "Bloques", tr("tab_block_puzzle", lang)):
                    self.theater_editor = TeatroEventosWidget(self.project, self)
                    self.block_editor = self.theater_editor
                    self.tabs.removeTab(index)
                    self.tabs.insertTab(index, self.theater_editor, tr("tab_block_puzzle", lang))
                    self.tabs.setCurrentIndex(index)
                    
                    # Cargar evento actual si hay uno seleccionado en el arbol
                    current_index = self.tree_view.currentIndex()
                    if current_index.isValid():
                        item = self.tree_model.itemFromIndex(current_index)
                        if item and item.data(Qt.ItemDataRole.UserRole + 1) == "EVENT":
                            self.theater_editor.load_event(item.data(Qt.ItemDataRole.UserRole))
                
                self.apply_theme(self.current_theme)
            finally:
                QApplication.restoreOverrideCursor()


    def _on_tree_context_menu(self, pos):
        index = self.tree_view.indexAt(pos)
        if not index.isValid():
            return
        item = self.tree_model.itemFromIndex(index)
        if not item:
            return
        item_type = item.data(Qt.ItemDataRole.UserRole + 1)
        val = item.data(Qt.ItemDataRole.UserRole)
        if item_type == "EVENT":
            menu = QMenu(self)
            act_ide = menu.addAction(tr("app_tree_open_ide", self.current_lang))
            act_rename = menu.addAction(tr("app_tree_rename", self.current_lang))
            chosen = menu.exec(self.tree_view.viewport().mapToGlobal(pos))
            if chosen == act_ide:
                self.open_event(val)
            elif chosen == act_rename:
                from PyQt6.QtWidgets import QInputDialog
                curr_name = ""
                if self.project and hasattr(self.project, "super_lib"):
                    curr_name = self.project.super_lib.custom_event_names.get(str(val), "")
                title = tr("app_rename_title", self.current_lang)
                prompt = tr("app_rename_prompt", self.current_lang).format(id=val)
                new_name, ok = QInputDialog.getText(self, title, prompt, text=curr_name)
                if ok and new_name.strip() and self.project:
                    clean_name = new_name.strip()
                    if self.project.update_event_name_in_csv(val, clean_name):
                        item.setText(self.project.super_lib.get_baptized_name(val, "", lang=self.current_lang))
                        self.status.showMessage(
                            tr("app_renamed_status", self.current_lang).format(id=val, name=clean_name)
                        )

    def open_event_theater(self, event_id=None):
        """Teatro de Eventos desconectado temporalmente por directiva del usuario."""
        pass

    def _apply_z_sorting_patch(self):
        if not self._require_project("menu_patches"):
            return
        from Banco_de_Datos.Parches.parche_cultivos_caminables import aplicar_parche_cultivos
        lang = self.current_lang
        try:
            aplicar_parche_cultivos(self.project)
            QMessageBox.information(self, tr("msg_success", lang), tr("app_patch_crops_ok", lang))
        except Exception as e:
            QMessageBox.critical(self, tr("msg_error", lang), str(e))

    def _apply_stairs_patch(self):
        if not self._require_project("menu_patches"):
            return
        from Banco_de_Datos.Parches.parche_escaleras_minas import aplicar_parche_escaleras
        lang = self.current_lang
        try:
            aplicar_parche_escaleras(self.project)
            QMessageBox.information(self, tr("msg_success", lang), tr("app_patch_stairs_ok", lang))
        except Exception as e:
            QMessageBox.critical(self, tr("msg_error", lang), str(e))

    def _apply_teleport_stone_patch(self):
        if not self._require_project("menu_patches"):
            return
        from Banco_de_Datos.Parches.parche_teleport_stone import aplicar_parche_teleport_stone
        lang = self.current_lang
        try:
            aplicar_parche_teleport_stone(self.project)
            QMessageBox.information(self, tr("msg_success", lang), tr("app_patch_teleport_ok", lang))
        except Exception as e:
            QMessageBox.critical(self, tr("msg_error", lang), str(e))

    def _open_memory_extend_dialog(self):
        if not self._require_project("patch_flags_expand"):
            return
        from Nucleos_Positronicos.Nucleo_de_Scripts.memory_extend_engine import MemoryExtendDialog
        dlg = MemoryExtendDialog(self, self.project)
        dlg.exec()

