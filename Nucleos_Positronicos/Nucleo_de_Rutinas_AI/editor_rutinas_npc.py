# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
"""
editor_rutinas_npc.py
══════════════════════════════════════════════════════════════════
Editor y Orquestador de Rutinas Diarias de NPCs & Macromapa.
Soporta visualización dual (Por Aldeano y Por Mapa), visualización
de condiciones climáticas y temporales de activación de horarios,
nombres canónicos de mapas y visor interactivo de mapas con líneas
de movimiento vectoriales.
"""

import os
import json
import math
from typing import Optional, Dict, List, Tuple

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QGroupBox,
    QLabel, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QSpinBox, QDoubleSpinBox, QFormLayout, QMessageBox, QFileDialog,
    QToolBar, QStatusBar, QRadioButton, QButtonGroup, QLineEdit, QTabWidget,
    QFrame, QInputDialog
)
from PyQt6.QtCore import Qt, pyqtSignal, QPoint
from PyQt6.QtGui import QFont, QColor, QIcon, QAction, QMouseEvent

from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.world_graph import (
    WorldGraph, MapNode, WarpPoint, WarpConnection,
    DIR_DOWN, DIR_UP, DIR_LEFT, DIR_RIGHT, DIR_FACE
)
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.macro_map_view import MacroMapView
from Consola_de_Comando.i18n import active_lang, t as _t, tr
from Consola_de_Comando.themes import color, style
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.routine_codec import (
    RoutineCodec, NPCData, NPCSchedule, RoutineWaypoint, NPC_NAMES, NPC_COUNT
)
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.npc_schedule_conditions import (
    get_npc_schedule_condition, ScheduleCondition,
    WEATHER_MAP, DAYS_MAP, BADGE_MAP, SEASONS_MAP, get_localized_season
)
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.fomt_map_names import (
    get_map_display_name, unpack_fomt_map_id, CANONICAL_MAP_INFO
)
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.route_map_canvas import RouteMapCanvas, ensure_orthogonal_path
from Nucleos_Positronicos.Nucleo_de_Rutinas_AI.tile_pathfinder import TilePathfinder


class FloatingInspector(QWidget):
    """
    Inspector flotante independiente y libre de restricciones.
    Se despliega como ventana de herramientas (Tool Window) sobre el visor de mapas,
    permitiendo moverla con total libertad por toda la pantalla sin bloqueos de lienzo.
    """
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowCloseButtonHint)
        self.setObjectName("floating_inspector")
        self.setWindowTitle(_t("rut_inspector_title"))
        self.setFixedWidth(340)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._user_moved = False
        self._drag_pos = None

        style(
            self,
            """
            QWidget#floating_inspector {{
                background-color: {surface};
                border: 1px solid {border};
                border-radius: 8px;
            }}
            QLabel {{
                color: {text};
                font-size: 11px;
            }}
            QSpinBox, QComboBox {{
                background-color: {bg};
                color: {text};
                border: 1px solid {border};
                border-radius: 4px;
                padding: 3px 6px;
                font-size: 11px;
                font-weight: bold;
            }}
            QSpinBox:focus, QComboBox:focus {{
                border-color: {accent};
            }}
            QPushButton {{
                background-color: {surface_alt};
                color: {text};
                border: 1px solid {border};
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {border};
                color: {accent};
            }}
            QRadioButton {{
                color: {text};
                font-size: 11px;
                font-weight: bold;
            }}
            QRadioButton::indicator {{
                width: 13px;
                height: 13px;
            }}
            QRadioButton::indicator:checked {{
                background-color: {accent};
                border: 2px solid {on_accent};
                border-radius: 6px;
            }}
        """,
        )

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if event.buttons() == Qt.MouseButton.LeftButton and self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            self._user_moved = True
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def moveEvent(self, event):
        super().moveEvent(event)
        self._user_moved = True

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)



class EditorRutinasNPCWidget(QWidget):
    """Widget principal del Editor de Rutinas Diarias y Orquestador de Movimientos."""

    def __init__(self, project=None, parent=None):
        super().__init__(parent)
        self.project = project
        self.lang = getattr(parent, 'current_lang', None) or active_lang()
        self.setWindowTitle(tr("rut_window_title", self.lang))
        self.resize(1380, 880)

        # Rutas de persistencia de topología
        self.default_graph_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "Banco_de_Datos", "world_graph.json"
        )

        # Cargar grafo mundial
        self.world_graph = WorldGraph.load_from_json(self.default_graph_path)

        # Estado de datos
        self.all_npcs: Dict[int, NPCData] = {}
        self.current_npc: Optional[NPCData] = None
        self.current_schedule: Optional[NPCSchedule] = None
        self.current_mode = "BY_NPC"  # "BY_NPC" o "BY_MAP"
        self.current_segments: List[dict] = []
        self._updating_ui = False

        self._setup_ui()
        self._load_rom_routines()

    def _setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ==============================================================
        # PANEL IZQUIERDO: Selector de Modo, Orquestador y Controles
        # ==============================================================
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        # 1. Selector de Modo: Por NPC vs Por Mapa
        self.mode_group = QGroupBox(tr("rut_grp_mode", self.lang))
        mode_layout = QHBoxLayout(self.mode_group)
        self.rb_by_npc = QRadioButton(tr("rt_view_by_npc", self.lang))
        self.rb_by_map = QRadioButton(tr("rt_view_by_map", self.lang))
        self.rb_by_npc.setChecked(True)

        self.btn_group_mode = QButtonGroup(self)
        self.btn_group_mode.addButton(self.rb_by_npc)
        self.btn_group_mode.addButton(self.rb_by_map)
        self.rb_by_npc.toggled.connect(self._on_mode_toggled)

        mode_layout.addWidget(self.rb_by_npc)
        mode_layout.addWidget(self.rb_by_map)
        left_layout.addWidget(self.mode_group)

        # 2. Contenedor de Selectores (NPC / Mapa según el modo)
        self.sel_group = QGroupBox(tr("rut_grp_filter", self.lang))
        self.sel_form = QFormLayout(self.sel_group)

        # Fila NPC
        self.combo_npc = QComboBox()
        for nid in range(NPC_COUNT):
            name = NPC_NAMES.get(nid, f"NPC #{nid}")
            self.combo_npc.addItem(f"[{nid:02d}] {name}", nid)
        self.combo_npc.currentIndexChanged.connect(self._on_npc_changed)
        self.btn_add_npc = QPushButton("+")
        self.btn_add_npc.setFixedWidth(28)
        self.btn_add_npc.setToolTip(tr("rut_add_npc_tip", self.lang))
        self.btn_add_npc.clicked.connect(self._on_add_npc_clicked)
        npc_row_w = QWidget()
        npc_row_l = QHBoxLayout(npc_row_w)
        npc_row_l.setContentsMargins(0, 0, 0, 0)
        npc_row_l.setSpacing(4)
        npc_row_l.addWidget(self.combo_npc, 1)
        npc_row_l.addWidget(self.btn_add_npc)
        lang = self.lang
        self.lbl_npc_row = QLabel(tr("col_npc", lang) + ":")
        self.sel_form.addRow(self.lbl_npc_row, npc_row_w)

        # Fila Horario
        self.combo_schedule = QComboBox()
        self.combo_schedule.currentIndexChanged.connect(self._on_schedule_changed)
        self.btn_add_schedule = QPushButton("+")
        self.btn_add_schedule.setFixedWidth(28)
        self.btn_add_schedule.setToolTip(tr("rut_add_sched_tip", self.lang))
        self.btn_add_schedule.clicked.connect(self._on_add_schedule_clicked)
        sched_row_w = QWidget()
        sched_row_l = QHBoxLayout(sched_row_w)
        sched_row_l.setContentsMargins(0, 0, 0, 0)
        sched_row_l.setSpacing(4)
        sched_row_l.addWidget(self.combo_schedule, 1)
        sched_row_l.addWidget(self.btn_add_schedule)
        self.lbl_sched_row = QLabel(tr("rt_schedule", lang))
        self.sel_form.addRow(self.lbl_sched_row, sched_row_w)

        # Fila Mapa (para modo "Por Mapa")
        self.combo_filter_map = QComboBox()
        self.combo_filter_map.currentIndexChanged.connect(self._on_filter_map_changed)
        self.lbl_map_row = QLabel(tr("col_map", lang) + ":")
        self.sel_form.addRow(self.lbl_map_row, self.combo_filter_map)
        self.lbl_map_row.hide()
        self.combo_filter_map.hide()

        left_layout.addWidget(self.sel_group)

        # 2.1 Tarjeta Informativa de Condiciones de Activación
        self.cond_group = QGroupBox(tr("rt_cond_group", lang))
        style(
            self.cond_group,
            """
            QGroupBox {{
                font-weight: bold;
                color: {accent};
                border: 1px solid {border};
                border-radius: 6px;
                margin-top: 4px;
                padding-top: 8px;
                background-color: {bg};
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 8px;
                padding: 0 4px;
            }}
        """,
        )
        cond_layout = QVBoxLayout(self.cond_group)
        cond_layout.setContentsMargins(10, 6, 10, 8)
        cond_layout.setSpacing(3)

        self.lbl_cond_badge = QLabel(tr("rut_cond_badge_default", lang))
        style(self.lbl_cond_badge, "QLabel {{ font-weight: bold; color: {accent}; font-size: 11px; }}")

        self.lbl_cond_name = QLabel(tr("rt_main_schedule", lang))
        style(self.lbl_cond_name, "QLabel {{ font-size: 12px; font-weight: bold; color: {text}; }}")

        self.lbl_cond_desc = QLabel(tr("rt_cond_eval_rom", lang))
        self.lbl_cond_desc.setWordWrap(True)
        style(self.lbl_cond_desc, "QLabel {{ color: {muted}; font-size: 10px; }}")

        self.lbl_cond_loc = QLabel(tr("rt_zone_unknown", lang))
        style(self.lbl_cond_loc, "QLabel {{ color: {success}; font-size: 10px; font-weight: bold; }}")

        cond_layout.addWidget(self.lbl_cond_badge)
        cond_layout.addWidget(self.lbl_cond_name)
        cond_layout.addWidget(self.lbl_cond_desc)
        cond_layout.addWidget(self.lbl_cond_loc)

        # Boton para desplegar / ocultar panel de edicion interactiva
        self.btn_toggle_cond_edit = QPushButton(tr("cond_toggle_edit", lang))
        self.btn_toggle_cond_edit.setCheckable(True)
        self.btn_toggle_cond_edit.setChecked(False)
        style(
            self.btn_toggle_cond_edit,
            """
            QPushButton {{
                background-color: {surface_alt};
                color: {text};
                border: 1px solid {border};
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 10px;
                font-weight: bold;
                margin-top: 4px;
            }}
            QPushButton:hover {{
                background-color: {border};
                color: {accent};
            }}
            QPushButton:checked {{
                background-color: {accent};
                color: {on_accent};
                border-color: {accent};
            }}
        """,
        )
        self.btn_toggle_cond_edit.toggled.connect(self._on_toggle_cond_edit)
        cond_layout.addWidget(self.btn_toggle_cond_edit)

        # Contenedor de edicion interactiva
        self.cond_edit_container = QWidget()
        self.cond_edit_container.hide()
        edit_form = QFormLayout(self.cond_edit_container)
        edit_form.setContentsMargins(0, 4, 0, 0)
        edit_form.setSpacing(4)

        muted_label_qss = "QLabel {{ color: {muted}; font-size: 10px; }}"

        # Clima
        self.lbl_edit_weather = QLabel(tr("cond_edit_weather", lang) + ":")
        style(self.lbl_edit_weather, muted_label_qss)
        self.edit_cond_weather = QComboBox()
        edit_form.addRow(self.lbl_edit_weather, self.edit_cond_weather)

        # Temporada
        self.lbl_edit_season = QLabel(tr("cond_edit_season", lang) + ":")
        style(self.lbl_edit_season, muted_label_qss)
        self.edit_cond_season = QComboBox()
        edit_form.addRow(self.lbl_edit_season, self.edit_cond_season)

        # Dias
        self.lbl_edit_days = QLabel(tr("cond_edit_days", lang) + ":")
        style(self.lbl_edit_days, muted_label_qss)
        self.edit_cond_days = QComboBox()
        self.edit_cond_days.setEditable(True)
        edit_form.addRow(self.lbl_edit_days, self.edit_cond_days)

        # Hora Inicio
        self.lbl_edit_time = QLabel(tr("cond_edit_time", lang) + ":")
        style(self.lbl_edit_time, muted_label_qss)
        time_row = QHBoxLayout()
        self.edit_cond_time = QSpinBox()
        self.edit_cond_time.setRange(0, 1439)
        self.edit_cond_time.setSingleStep(30)
        self.edit_cond_time.setValue(360)
        self.lbl_time_formatted = QLabel("06:00")
        style(self.lbl_time_formatted, "QLabel {{ color: {accent}; font-weight: bold; min-width: 45px; font-size: 11px; }}")
        def _update_time_label(val):
            h = val // 60
            m = val % 60
            self.lbl_time_formatted.setText(f"{h:02d}:{m:02d}")
        self.edit_cond_time.valueChanged.connect(_update_time_label)
        time_row.addWidget(self.edit_cond_time, 1)
        time_row.addWidget(self.lbl_time_formatted)
        edit_form.addRow(self.lbl_edit_time, time_row)

        # Zona / Ubicacion
        self.lbl_edit_loc = QLabel(tr("cond_edit_location", lang) + ":")
        style(self.lbl_edit_loc, muted_label_qss)
        self.edit_cond_loc = QComboBox()
        self.edit_cond_loc.setEditable(True)
        edit_form.addRow(self.lbl_edit_loc, self.edit_cond_loc)

        # Mapa de Rutinas
        self.lbl_edit_map = QLabel(tr("cond_edit_map", lang) + ":")
        style(self.lbl_edit_map, muted_label_qss)
        self.edit_cond_map = QComboBox()
        edit_form.addRow(self.lbl_edit_map, self.edit_cond_map)

        # Poblar opciones multilingües
        self._populate_condition_controls(lang)

        # Botones de Accion
        self.btn_apply_map_to_sched = QPushButton(tr("cond_apply_map", lang))
        self.btn_apply_map_to_sched.setProperty("variant", "primary")
        self.btn_apply_map_to_sched.clicked.connect(self._on_apply_map_to_schedule)

        self.btn_save_cond = QPushButton(tr("cond_save_btn", lang))
        self.btn_save_cond.setProperty("variant", "secondary")
        self.btn_save_cond.clicked.connect(self._on_save_schedule_conditions)

        edit_form.addRow(self.btn_apply_map_to_sched)
        edit_form.addRow(self.btn_save_cond)

        cond_layout.addWidget(self.cond_edit_container)
        left_layout.addWidget(self.cond_group)

        # 3. Tabla Orquestadora de Tramos A -> B (Delays, Velocidades y Coordenadas)
        self.tbl_group = QGroupBox(tr("rt_table_group", lang))
        tbl_layout = QVBoxLayout(self.tbl_group)

        self.table_segments = QTableWidget()
        self.table_segments.setColumnCount(9)
        self.table_segments.setHorizontalHeaderLabels([
            tr("col_milestone", lang), tr("col_map", lang), tr("col_npc", lang),
            tr("col_pt_a", lang), tr("col_pt_b", lang), tr("col_distance", lang),
            tr("col_speed", lang), tr("col_wait", lang), tr("col_hour", lang)
        ])
        self.table_segments.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table_segments.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table_segments.setColumnWidth(1, 190)
        self.table_segments.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table_segments.setColumnHidden(2, True)
        self.table_segments.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_segments.itemSelectionChanged.connect(self._on_segment_selected)
        tbl_layout.addWidget(self.table_segments)

        # Botones de gestión de tramos
        btn_seg_layout = QHBoxLayout()
        self.btn_add_step = QPushButton(tr("rt_add_step", lang))
        self.btn_add_step.clicked.connect(self._on_add_waypoint)
        self.btn_del_step = QPushButton(tr("rt_del_step", lang))
        self.btn_del_step.clicked.connect(self._on_delete_waypoint)
        self.btn_edit_step = QPushButton(tr("rt_edit_step_map", lang))
        self.btn_edit_step.setProperty("variant", "secondary")
        self.btn_edit_step.clicked.connect(self._on_edit_step_clicked)

        btn_seg_layout.addWidget(self.btn_add_step)
        btn_seg_layout.addWidget(self.btn_del_step)
        btn_seg_layout.addWidget(self.btn_edit_step)
        tbl_layout.addLayout(btn_seg_layout)
        left_layout.addWidget(self.tbl_group)

        # 4. Botones de Inyección en ROM y Guardado
        rom_actions = QHBoxLayout()
        self.btn_inject_rom = QPushButton(tr("btn_inject_routine", lang))
        self.btn_inject_rom.setProperty("variant", "primary")
        self.btn_inject_rom.clicked.connect(self._on_inject_rom_clicked)

        self.btn_export_json = QPushButton(tr("btn_export_json", lang))
        self.btn_export_json.clicked.connect(self._on_export_json)

        rom_actions.addWidget(self.btn_inject_rom, 2)
        rom_actions.addWidget(self.btn_export_json, 1)
        left_layout.addLayout(rom_actions)

        splitter.addWidget(left_widget)

        # ==============================================================
        # PANEL DERECHO: Tabbed View (Vista General del Mapa & Macromapa)
        # ==============================================================
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(4)

        self.right_tabs = QTabWidget()
        style(
            self.right_tabs,
            """
            QTabWidget::pane {{
                border: 1px solid {border};
                background-color: {bg};
            }}
            QTabBar::tab {{
                background-color: {surface};
                color: {muted};
                padding: 7px 16px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                border: 1px solid {border};
                border-bottom: none;
                margin-right: 2px;
                font-weight: bold;
                font-size: 11px;
            }}
            QTabBar::tab:selected {{
                background-color: {surface_alt};
                color: {accent};
                border-bottom: 2px solid {accent};
            }}
            QTabBar::tab:hover {{
                color: {text};
            }}
        """,
        )

        # -------------------------------------------------------------
        # TAB 1: Vista General del Mapa & Líneas de Movimiento
        # -------------------------------------------------------------
        tab_route = QWidget()
        tab_route_layout = QVBoxLayout(tab_route)
        tab_route_layout.setContentsMargins(0, 0, 0, 0)
        tab_route_layout.setSpacing(2)

        # Barra de herramientas del visor de rutas
        self.route_toolbar = QToolBar(tr("rt_toolbar_title", lang))
        style(self.route_toolbar, "QToolBar {{ background-color: {surface}; border-bottom: 1px solid {border}; padding: 4px; }}")

        self.lbl_canvas_map_name = QLabel(tr('rt_map_unloaded', lang))
        style(self.lbl_canvas_map_name, "QLabel {{ font-weight: bold; color: {accent}; padding: 2px 8px; font-size: 11px; }}")
        self.route_toolbar.addWidget(self.lbl_canvas_map_name)

        self.act_open_in_map_editor = QAction(tr("rt_open_in_map_editor", lang), self)
        self.act_open_in_map_editor.setToolTip(tr("rt_open_in_map_editor_tip", lang))
        self.act_open_in_map_editor.triggered.connect(self._on_open_in_map_editor_clicked)
        self.route_toolbar.addAction(self.act_open_in_map_editor)

        self.route_toolbar.addSeparator()

        self.act_rc_zoom_in = QAction("+", self)
        self.act_rc_zoom_in.triggered.connect(lambda: self.route_canvas.zoom_in())
        self.route_toolbar.addAction(self.act_rc_zoom_in)

        self.act_rc_zoom_out = QAction("-", self)
        self.act_rc_zoom_out.triggered.connect(lambda: self.route_canvas.zoom_out())
        self.route_toolbar.addAction(self.act_rc_zoom_out)

        self.act_rc_zoom_fit = QAction(tr("rt_zoom_fit", lang), self)
        self.act_rc_zoom_fit.triggered.connect(lambda: self.route_canvas.zoom_fit())
        self.route_toolbar.addAction(self.act_rc_zoom_fit)

        self.act_rc_zoom_reset = QAction("100%", self)
        self.act_rc_zoom_reset.triggered.connect(lambda: self.route_canvas.zoom_reset())
        self.route_toolbar.addAction(self.act_rc_zoom_reset)

        self.route_toolbar.addSeparator()

        self.act_rc_vectors = QAction(tr("rt_vectors", lang), self)
        self.act_rc_vectors.setCheckable(True)
        self.act_rc_vectors.setChecked(True)
        self.act_rc_vectors.toggled.connect(lambda chk: self.route_canvas.toggle_vectors(chk))
        self.route_toolbar.addAction(self.act_rc_vectors)

        self.act_rc_labels = QAction(tr("rt_labels", lang), self)
        self.act_rc_labels.setCheckable(True)
        self.act_rc_labels.setChecked(True)
        self.act_rc_labels.toggled.connect(lambda chk: self.route_canvas.toggle_labels(chk))
        self.route_toolbar.addAction(self.act_rc_labels)

        self.act_rc_walkable = QAction(tr("rt_walkable_mesh", lang), self)
        self.act_rc_walkable.setCheckable(True)
        self.act_rc_walkable.setChecked(False)
        self.act_rc_walkable.toggled.connect(lambda chk: self.route_canvas.toggle_walkable_grid(chk))
        self.route_toolbar.addAction(self.act_rc_walkable)

        self.route_toolbar.addSeparator()

        self.act_rc_inspector = QAction(tr("rt_inspector_panel", lang), self)
        self.act_rc_inspector.setCheckable(True)
        self.act_rc_inspector.setChecked(True)
        self.act_rc_inspector.setToolTip(tr("rt_inspector_panel_tip", lang))
        self.act_rc_inspector.toggled.connect(self._toggle_floating_inspector)
        self.route_toolbar.addAction(self.act_rc_inspector)

        tab_route_layout.addWidget(self.route_toolbar)

        self.route_canvas = RouteMapCanvas(self.project, self)
        self.route_canvas.point_clicked.connect(self._on_canvas_point_clicked)
        self.route_canvas.node_selected.connect(self._on_canvas_node_selected)
        self.route_canvas.node_moved.connect(self._on_canvas_node_moved)
        self.route_canvas.node_drag_finished.connect(self._on_canvas_node_drag_finished)
        self.route_canvas.node_inserted.connect(self._on_canvas_node_inserted)
        self.route_canvas.node_deleted.connect(self._on_canvas_node_deleted)
        tab_route_layout.addWidget(self.route_canvas)

        # Inspector flotante sobre el visor de mapas
        self.floating_inspector = FloatingInspector(self)
        self._build_floating_inspector_ui()
        self.floating_inspector.closed.connect(lambda: self.act_rc_inspector.setChecked(False))
        self.route_canvas.on_view_resized = self._reposition_floating_inspector
        self._reposition_floating_inspector()

        self.right_tabs.addTab(tab_route, tr("rt_tab_routes", lang))

        # -------------------------------------------------------------
        # TAB 2: Macromapa Global de Mineral Town (Red A*)
        # -------------------------------------------------------------
        tab_macro = QWidget()
        tab_macro_layout = QVBoxLayout(tab_macro)
        tab_macro_layout.setContentsMargins(0, 0, 0, 0)
        tab_macro_layout.setSpacing(2)

        # Toolbar Macromapa
        self.map_toolbar = QToolBar(tr("rut_macro_toolbar", lang))
        style(self.map_toolbar, "QToolBar {{ background-color: {surface}; border-bottom: 1px solid {border}; padding: 4px; }}")

        self.act_connect = QAction(tr("rt_connect_warps", lang), self)
        self.act_connect.setCheckable(True)
        self.act_connect.triggered.connect(self._on_toggle_connect_mode)
        self.map_toolbar.addAction(self.act_connect)

        self.act_save_topo = QAction(tr("rt_save_topo", lang), self)
        self.act_save_topo.triggered.connect(self._on_save_topology)
        self.map_toolbar.addAction(self.act_save_topo)

        self.act_reload_topo = QAction(tr("rt_reload_topo", lang), self)
        self.act_reload_topo.triggered.connect(self._on_reload_topology)
        self.map_toolbar.addAction(self.act_reload_topo)

        self.map_toolbar.addSeparator()

        self.act_zoom_in = QAction("+", self)
        self.act_zoom_in.triggered.connect(lambda: self.macro_view.scale(1.2, 1.2))
        self.map_toolbar.addAction(self.act_zoom_in)

        self.act_zoom_out = QAction("-", self)
        self.act_zoom_out.triggered.connect(lambda: self.macro_view.scale(1.0 / 1.2, 1.0 / 1.2))
        self.map_toolbar.addAction(self.act_zoom_out)

        self.act_zoom_reset = QAction("100%", self)
        self.act_zoom_reset.triggered.connect(lambda: self.macro_view.resetTransform())
        self.map_toolbar.addAction(self.act_zoom_reset)

        tab_macro_layout.addWidget(self.map_toolbar)

        # Lienzo MacroMapView
        self.macro_view = MacroMapView(self.world_graph, self)
        self.macro_view.connection_created.connect(self._on_connection_created_signal)
        self.macro_view.map_selected.connect(self._on_macro_map_selected)
        tab_macro_layout.addWidget(self.macro_view)

        self.right_tabs.addTab(tab_macro, tr("rt_tab_macro", lang))

        right_layout.addWidget(self.right_tabs)

        # Barra de estado
        self.status_bar = QStatusBar()
        style(self.status_bar, "QStatusBar {{ background-color: {bg}; color: {muted}; font-size: 11px; }}")
        self.status_bar.showMessage(tr("rut_status_help", lang))
        right_layout.addWidget(self.status_bar)

        splitter.addWidget(right_widget)
        splitter.setSizes([520, 980])
        main_layout.addWidget(splitter)

    def _load_rom_routines(self):
        """Carga y decodifica las rutinas desde la ROM activa."""
        rom_data = None
        if self.project and getattr(self.project, "virtual_rom", None):
            rom_data = bytes(self.project.virtual_rom)
        elif self.project and getattr(self.project, "base_rom_data", None):
            rom_data = self.project.base_rom_data
        elif self.project and getattr(self.project, "base_rom_path", None):
            if os.path.exists(self.project.base_rom_path):
                with open(self.project.base_rom_path, "rb") as f:
                    rom_data = f.read()

        if self.project:
            from Banco_de_Datos.parche_splash import require_rom_signature
            require_rom_signature(self.project, auto_sign=True, module_name="NpcRoutineEditor")

        if rom_data:
            self.all_npcs = RoutineCodec.decode_all(rom_data)
            self.route_canvas.rom_data = rom_data
            if hasattr(self.route_canvas, "pathfinder") and self.route_canvas.pathfinder:
                self.route_canvas.pathfinder.rom_data = rom_data
        else:
            for nid in range(NPC_COUNT):
                self.all_npcs[nid] = NPCData(nid, NPC_NAMES.get(nid, f"NPC_{nid}"))

        self._populate_filter_maps()
        self._on_npc_changed(0)

    def _populate_filter_maps(self):
        """Llena el combo de filtrado por mapa con conteo de presencia de NPCs."""
        self.combo_filter_map.blockSignals(True)
        self.combo_filter_map.clear()

        # Calcular estadísticas de presencia por mapa (usando base_map_id con máscara canónica 0xFF)
        map_stats: Dict[int, set] = {}
        map_tramo_counts: Dict[int, int] = {}

        for nid, npc in self.all_npcs.items():
            for sched in npc.schedules:
                if not sched:
                    continue
                for wp in sched.waypoints:
                    base_mid = wp.map_id & 0xFF
                    map_stats.setdefault(base_mid, set()).add(nid)
                    map_tramo_counts[base_mid] = map_tramo_counts.get(base_mid, 0) + 1

        for mid, node in sorted(self.world_graph.nodes.items(), key=lambda x: x[0]):
            base_mid = mid & 0xFF
            npc_set = map_stats.get(base_mid, set())
            tramos = map_tramo_counts.get(base_mid, 0)
            map_name = get_map_display_name(base_mid, lang=self.lang)
            tramo_word = tr("rt_waypoints_count", self.lang)
            label = f"{map_name} ({len(npc_set)} NPCs, {tramos} {tramo_word})"
            self.combo_filter_map.addItem(label, base_mid)

        self.combo_filter_map.blockSignals(False)

    def _on_mode_toggled(self):
        """Alterna entre ver por NPC y ver por Mapa."""
        if self.rb_by_npc.isChecked():
            self.current_mode = "BY_NPC"
            self.table_segments.setColumnHidden(2, True)
            self.lbl_npc_row.show()
            self.combo_npc.show()
            self.lbl_sched_row.show()
            self.combo_schedule.show()
            self.lbl_map_row.hide()
            self.combo_filter_map.hide()
            self.cond_group.show()
            self.status_bar.showMessage(tr("rt_mode_npc_status", self.lang))
            self._refresh_npc_segments()
        else:
            self.current_mode = "BY_MAP"
            self.table_segments.setColumnHidden(2, False)
            self.lbl_npc_row.hide()
            self.combo_npc.hide()
            self.lbl_sched_row.hide()
            self.combo_schedule.hide()
            self.lbl_map_row.show()
            self.combo_filter_map.show()
            self.cond_group.hide()
            self.status_bar.showMessage(tr("rt_mode_map_status", self.lang))
            self._refresh_map_segments()

    def _on_npc_changed(self, index: int):
        npc_id = self.combo_npc.currentData()
        self.current_npc = self.all_npcs.get(npc_id)
        if not self.current_npc:
            return

        self.combo_schedule.blockSignals(True)
        self.combo_schedule.clear()
        for idx, sched in enumerate(self.current_npc.schedules):
            if sched:
                raw_cond = getattr(sched, "condition_info", None) or get_npc_schedule_condition(self.current_npc.npc_id, idx, sched)
                cond = ScheduleCondition.from_data(raw_cond)
                icon = getattr(cond, "icon", "") or ""
                badge = cond.get_localized_badge(self.lang)
                w_label = tr("rt_waypoints_count", self.lang)
                label = f"#{idx}: {icon} {cond.get_localized_name(self.lang)} [{badge}] ({len(sched.waypoints)} {w_label})"
                self.combo_schedule.addItem(label, idx)
            else:
                self.combo_schedule.addItem(tr('rt_sched_null', self.lang).format(idx=idx), idx)
        self.combo_schedule.blockSignals(False)

        if self.combo_schedule.count() > 0:
            first_valid = 0
            for idx, s in enumerate(self.current_npc.schedules):
                if s and len(s.waypoints) > 0:
                    first_valid = idx
                    break
            self.combo_schedule.setCurrentIndex(first_valid)
            self._on_schedule_changed(first_valid)

    def _on_schedule_changed(self, index: int):
        if not self.current_npc or index < 0 or index >= len(self.current_npc.schedules):
            self.current_schedule = None
            self._refresh_npc_segments()
            self._update_condition_banner(None)
            return

        self.current_schedule = self.current_npc.schedules[index]
        self._refresh_npc_segments()

        cond = None
        if self.current_schedule:
            raw_cond = getattr(self.current_schedule, "condition_info", None) or get_npc_schedule_condition(
                self.current_npc.npc_id, index, self.current_schedule
            )
            cond = ScheduleCondition.from_data(raw_cond)
        self._update_condition_banner(cond)

    def _on_toggle_cond_edit(self, checked: bool):
        """Muestra u oculta el contenedor de edicion de condiciones y mapa."""
        if hasattr(self, "cond_edit_container"):
            self.cond_edit_container.setVisible(checked)

    def _on_add_schedule_clicked(self):
        """Agrega una nueva rutina/horario (NPCSchedule) al NPC actual con un waypoint inicial."""
        if not self.current_npc:
            QMessageBox.warning(self, tr("rut_new_sched_title", self.lang), tr("rut_select_npc_first", self.lang))
            return
        new_sched_id = len(self.current_npc.schedules)
        new_sched = NPCSchedule(schedule_id=new_sched_id, npc_id=self.current_npc.npc_id)

        # Usar mapa y posición del primer waypoint existente si hay, si no Granja (mapa 0)
        init_map, init_x, init_y = 0, 160, 160
        for s in self.current_npc.schedules:
            if s and s.waypoints:
                init_map = s.waypoints[0].map_id
                init_x = s.waypoints[0].spawn_x
                init_y = s.waypoints[0].spawn_y
                break

        starter_wp = RoutineWaypoint(
            time_val=360,
            spawn_dir=0,
            spawn_x=init_x,
            spawn_y=init_y,
            map_id=init_map
        )
        new_sched.waypoints.append(starter_wp)
        new_sched.update_condition_info()
        self.current_npc.schedules.append(new_sched)

        self._on_npc_changed(self.combo_npc.currentIndex())
        self.combo_schedule.setCurrentIndex(new_sched_id)
        self._on_schedule_changed(new_sched_id)
        self.status_bar.showMessage(
            tr("rut_sched_added_status", self.lang).format(sched_id=new_sched_id, name=self.current_npc.name)
        )

    def _on_add_npc_clicked(self):
        """Crea un nuevo NPC clonando la función evaluadora de un NPC plantilla."""
        if not self.all_npcs:
            QMessageBox.warning(self, tr("rut_new_npc_title", self.lang), tr("rut_load_rom_npc_first", self.lang))
            return
        name, ok = QInputDialog.getText(
            self,
            tr("rut_new_npc_title", self.lang),
            tr("rut_new_npc_prompt", self.lang),
            text=tr("rut_new_npc_default", self.lang),
        )
        if not ok or not name.strip():
            return
        name = name.strip()

        template_npc = self.current_npc or next(iter(self.all_npcs.values()))
        new_id = max(self.all_npcs.keys()) + 1
        new_npc = NPCData(npc_id=new_id, name=name, evaluator_func=template_npc.evaluator_func)

        init_map, init_x, init_y = 0, 160, 160
        for s in template_npc.schedules:
            if s and s.waypoints:
                init_map = s.waypoints[0].map_id
                init_x = s.waypoints[0].spawn_x
                init_y = s.waypoints[0].spawn_y
                break

        sched = NPCSchedule(schedule_id=0, npc_id=new_id)
        sched.waypoints.append(RoutineWaypoint(time_val=360, spawn_dir=0, spawn_x=init_x, spawn_y=init_y, map_id=init_map))
        sched.update_condition_info()
        new_npc.schedules.append(sched)

        self.all_npcs[new_id] = new_npc
        self.combo_npc.addItem(f"[{new_id:02d}] {name}", new_id)
        self.combo_npc.setCurrentIndex(self.combo_npc.count() - 1)
        self.status_bar.showMessage(
            tr("rut_npc_created_status", self.lang).format(id=f"{new_id:02d}", name=name, template=template_npc.name)
        )

    def _on_apply_map_to_schedule(self):
        """Aplica el mapa y temporada seleccionados a todos los hitos del horario actual."""
        if not self.current_schedule or not self.current_schedule.waypoints:
            self.status_bar.showMessage(tr("rt_no_schedule_sel", self.lang), 3000)
            return

        base_mid = self.edit_cond_map.currentData()
        if base_mid is None:
            base_mid = 0
        season_code = self.edit_cond_season.currentData()
        if season_code is None:
            season_code = 0x10

        packed_map_id = (int(season_code) << 8) | (int(base_mid) & 0xFF)

        for wp in self.current_schedule.waypoints:
            wp.map_id = packed_map_id
            wp.is_edited = True
            wp.raw_bytes = None

        self.is_edited = True
        self.route_canvas.load_map_view(base_mid)
        self.lbl_canvas_map_name.setText(get_map_display_name(base_mid, lang=self.lang))
        self._refresh_npc_segments()

        map_name = get_map_display_name(base_mid, include_season=False, lang=self.lang)
        msg = tr("cond_map_applied_msg", self.lang).format(map=map_name, count=len(self.current_schedule.waypoints))
        self.status_bar.showMessage(msg, 4000)

    def _on_save_schedule_conditions(self):
        """Guarda las condiciones editadas (Dia, Hora, Lugar, Clima, Temporada) en el horario actual."""
        if not self.current_schedule:
            return

        weather = self.edit_cond_weather.currentData() or self.edit_cond_weather.currentText()
        days = self.edit_cond_days.currentData() or self.edit_cond_days.currentText()
        loc = self.edit_cond_loc.currentData() or self.edit_cond_loc.currentText()
        season_code = self.edit_cond_season.currentData()
        if season_code is None:
            season_code = 0x10
        base_mid = self.edit_cond_map.currentData()
        if base_mid is None:
            base_mid = 0
        start_time = self.edit_cond_time.value()

        if not hasattr(self.current_schedule, "condition_info") or not isinstance(self.current_schedule.condition_info, dict):
            self.current_schedule.condition_info = {}

        self.current_schedule.condition_info["weather"] = weather
        self.current_schedule.condition_info["days"] = days
        self.current_schedule.condition_info["location_badge"] = loc
        self.current_schedule.condition_info["season_code"] = season_code
        self.current_schedule.condition_info["base_map_id"] = base_mid

        map_name = get_map_display_name(base_mid, include_season=False, lang=self.lang)
        self.current_schedule.condition_info["short"] = f"{days} ({map_name})"
        self.current_schedule.condition_info["name"] = f"Rutina: {days} - {weather}"
        self.current_schedule.condition_info["detail"] = f"Activa en dias {days} con clima {weather} en {loc}."
        self.current_schedule.label = f"Horario #{self.current_schedule.schedule_id}: {self.current_schedule.condition_info['short']}"

        # Actualizar hora del primer waypoint si corresponde
        if self.current_schedule.waypoints:
            wp0 = self.current_schedule.waypoints[0]
            wp0.time_val = start_time
            wp0.is_edited = True
            wp0.raw_bytes = None

        self.is_edited = True

        cond = ScheduleCondition.from_data(self.current_schedule.condition_info)

        # Actualizar texto del combo de horarios
        curr_idx = self.combo_schedule.currentIndex()
        if curr_idx >= 0:
            w_label = tr("rt_waypoints_count", self.lang)
            new_combo_text = f"#{curr_idx}: {cond.get_localized_name(self.lang)} [{cond.get_localized_badge(self.lang)}] ({len(self.current_schedule.waypoints)} {w_label})"
            self.combo_schedule.setItemText(curr_idx, new_combo_text)

        # Actualizar banner informativo
        self._update_condition_banner(cond)

        # Refrescar tramos en la tabla
        self._refresh_npc_segments()

        self.status_bar.showMessage(tr("cond_saved_msg", self.lang), 4000)

    def _update_condition_banner(self, cond: Optional[ScheduleCondition]):
        """Actualiza la tarjeta visual informativa de condiciones de activacion y sus campos de edicion."""
        if not cond:
            self.lbl_cond_badge.setText(f" {tr('rt_no_schedule_sel', self.lang)}")
            self.lbl_cond_name.setText(tr('rt_sched_unavail', self.lang))
            self.lbl_cond_desc.setText(tr('rt_cond_desc_default', self.lang))
            self.lbl_cond_loc.setText(f" {tr('rt_loc_na', self.lang)}")
            return

        icon = getattr(cond, "icon", "") or ""
        weather_text = cond.get_localized_weather(self.lang)
        days_text = cond.get_localized_days(self.lang)
        badge_text = f"{icon} {tr('rt_weather', self.lang)}: {weather_text}  |  {tr('rt_days', self.lang)}: {days_text}"
        if getattr(cond, "is_festival", False):
            fest_label = "Festival" if self.lang != "es" else "Festival"
            badge_text += f"  |  {fest_label}"
        if getattr(cond, "is_marriage", False):
            marr_label = "Married" if self.lang == "en" else "Matrimonio"
            badge_text += f"  |  {marr_label}"

        self.lbl_cond_badge.setText(badge_text)
        self.lbl_cond_name.setText(cond.get_localized_name(self.lang))
        self.lbl_cond_desc.setText(cond.get_localized_desc(self.lang))
        self.lbl_cond_loc.setText(f" {tr('rt_main_zone', self.lang)}: {cond.get_localized_badge(self.lang)}")

        # Sincronizar controles del formulario de edicion
        if hasattr(self, "edit_cond_weather"):
            self.edit_cond_weather.blockSignals(True)
            w_idx = self.edit_cond_weather.findData(cond.weather)
            if w_idx < 0:
                w_idx = self.edit_cond_weather.findText(cond.get_localized_weather(self.lang))
            if w_idx >= 0:
                self.edit_cond_weather.setCurrentIndex(w_idx)
            self.edit_cond_weather.blockSignals(False)

        if hasattr(self, "edit_cond_days"):
            self.edit_cond_days.blockSignals(True)
            d_idx = self.edit_cond_days.findData(cond.days)
            if d_idx < 0:
                d_idx = self.edit_cond_days.findText(cond.get_localized_days(self.lang))
            if d_idx >= 0:
                self.edit_cond_days.setCurrentIndex(d_idx)
            else:
                self.edit_cond_days.setEditText(cond.get_localized_days(self.lang))
            self.edit_cond_days.blockSignals(False)

        if hasattr(self, "edit_cond_loc"):
            self.edit_cond_loc.blockSignals(True)
            loc_val = getattr(cond, "location_badge", "Mineral Town")
            l_idx = self.edit_cond_loc.findData(loc_val)
            if l_idx < 0:
                l_idx = self.edit_cond_loc.findText(cond.get_localized_badge(self.lang))
            if l_idx >= 0:
                self.edit_cond_loc.setCurrentIndex(l_idx)
            else:
                self.edit_cond_loc.setEditText(cond.get_localized_badge(self.lang))
            self.edit_cond_loc.blockSignals(False)

        # Sincronizar mapa, temporada y hora inicial desde waypoints
        if self.current_schedule and self.current_schedule.waypoints:
            wp0 = self.current_schedule.waypoints[0]
            b_mid, s_code = unpack_fomt_map_id(getattr(wp0, "map_id", 0))
            t_val = getattr(wp0, "time_val", 360)

            if hasattr(self, "edit_cond_season"):
                self.edit_cond_season.blockSignals(True)
                s_idx = self.edit_cond_season.findData(s_code)
                if s_idx >= 0:
                    self.edit_cond_season.setCurrentIndex(s_idx)
                self.edit_cond_season.blockSignals(False)

            if hasattr(self, "edit_cond_map"):
                self.edit_cond_map.blockSignals(True)
                m_idx = self.edit_cond_map.findData(b_mid)
                if m_idx >= 0:
                    self.edit_cond_map.setCurrentIndex(m_idx)
                self.edit_cond_map.blockSignals(False)

            if hasattr(self, "edit_cond_time"):
                self.edit_cond_time.blockSignals(True)
                self.edit_cond_time.setValue(t_val)
                h = t_val // 60
                m = t_val % 60
                if hasattr(self, "lbl_time_formatted"):
                    self.lbl_time_formatted.setText(f"{h:02d}:{m:02d}")
                self.edit_cond_time.blockSignals(False)

    def _populate_condition_controls(self, lang: str):
        """Puebla o re-traduce los combos de condiciones de activación preservando la selección actual."""
        # Clima
        if hasattr(self, 'edit_cond_weather'):
            cur_w = self.edit_cond_weather.currentData()
            self.edit_cond_weather.blockSignals(True)
            self.edit_cond_weather.clear()
            for key in ["Soleado", "Soleado / Nublado", "Lluvia", "Tormenta / Ventisca", "Cualquiera", "Condicional / Evento"]:
                trans = WEATHER_MAP.get(key, {})
                label = trans.get(lang, trans.get("en", key))
                self.edit_cond_weather.addItem(label, key)
            if cur_w:
                idx = self.edit_cond_weather.findData(cur_w)
                if idx >= 0:
                    self.edit_cond_weather.setCurrentIndex(idx)
            self.edit_cond_weather.blockSignals(False)

        # Temporada
        if hasattr(self, 'edit_cond_season'):
            cur_s = self.edit_cond_season.currentData()
            self.edit_cond_season.blockSignals(True)
            self.edit_cond_season.clear()
            for scode in [0x10, 0x00, 0x04, 0x08, 0x0C]:
                label = get_localized_season(scode, lang)
                self.edit_cond_season.addItem(label, scode)
            if cur_s is not None:
                idx = self.edit_cond_season.findData(cur_s)
                if idx >= 0:
                    self.edit_cond_season.setCurrentIndex(idx)
            self.edit_cond_season.blockSignals(False)

        # Dias
        if hasattr(self, 'edit_cond_days'):
            cur_d = self.edit_cond_days.currentData()
            cur_d_txt = self.edit_cond_days.currentText()
            self.edit_cond_days.blockSignals(True)
            self.edit_cond_days.clear()
            for key in [
                "Lunes a Sábado", "Domingos", "Martes", "Cualquiera", "Cualquier día",
                "Días de festival", "Cualquier día de mal tiempo", "Días festivos o cita médica",
                "Días ordinarios de casada", "Días severos", "Días designados"
            ]:
                trans = DAYS_MAP.get(key, {})
                label = trans.get(lang, trans.get("en", key))
                self.edit_cond_days.addItem(label, key)
            if cur_d:
                idx = self.edit_cond_days.findData(cur_d)
                if idx >= 0:
                    self.edit_cond_days.setCurrentIndex(idx)
                elif cur_d_txt:
                    self.edit_cond_days.setEditText(cur_d_txt)
            self.edit_cond_days.blockSignals(False)

        # Zona / Ubicación
        if hasattr(self, 'edit_cond_loc'):
            cur_l = self.edit_cond_loc.currentData()
            cur_l_txt = self.edit_cond_loc.currentText()
            self.edit_cond_loc.blockSignals(True)
            self.edit_cond_loc.clear()
            for key in [
                "Granja del Jugador", "Gallinero de la Granja", "Establo de la Granja",
                "Pueblo Sur", "Pueblo Norte", "Plaza Rosa", "Playa Mineral",
                "Colina Madre", "Interior", "Zona de Festival", "Mineral Town", "Mostrador",
                "Habitaciones", "Tienda", "Iglesia", "Clínica", "Biblioteca", "Supermercado", "Herrería"
            ]:
                trans = BADGE_MAP.get(key, {})
                label = trans.get(lang, trans.get("en", key))
                self.edit_cond_loc.addItem(label, key)
            if cur_l:
                idx = self.edit_cond_loc.findData(cur_l)
                if idx >= 0:
                    self.edit_cond_loc.setCurrentIndex(idx)
                elif cur_l_txt:
                    self.edit_cond_loc.setEditText(cur_l_txt)
            self.edit_cond_loc.blockSignals(False)

        # Mapa de Rutinas
        if hasattr(self, 'edit_cond_map'):
            cur_m = self.edit_cond_map.currentData()
            self.edit_cond_map.blockSignals(True)
            self.edit_cond_map.clear()
            for mid in sorted(CANONICAL_MAP_INFO.keys()):
                self.edit_cond_map.addItem(get_map_display_name(mid, include_season=False, lang=lang), mid)
            if cur_m is not None:
                idx = self.edit_cond_map.findData(cur_m)
                if idx >= 0:
                    self.edit_cond_map.setCurrentIndex(idx)
            self.edit_cond_map.blockSignals(False)

    def _populate_inspector_controls(self, lang: str):
        """Puebla o re-traduce los combos de dirección y velocidad en el inspector flotante."""
        dir_keys = [
            (DIR_DOWN, "rut_dir_down"),
            (DIR_UP, "rut_dir_up"),
            (DIR_LEFT, "rut_dir_left"),
            (DIR_RIGHT, "rut_dir_right"),
            (DIR_FACE, "rut_dir_face"),
        ]
        speed_keys = [
            (1.0, "rut_speed_normal"),
            (0.5, "rut_speed_slow"),
            (1.5, "rut_speed_light"),
            (2.0, "rut_speed_rush"),
        ]
        if hasattr(self, 'combo_dir'):
            cur_dir = self.combo_dir.currentData()
            self.combo_dir.blockSignals(True)
            self.combo_dir.clear()
            for dval, dkey in dir_keys:
                self.combo_dir.addItem(tr(dkey, lang), dval)
            if cur_dir is not None:
                idx = self.combo_dir.findData(cur_dir)
                if idx >= 0:
                    self.combo_dir.setCurrentIndex(idx)
            self.combo_dir.blockSignals(False)

        if hasattr(self, 'combo_speed'):
            cur_spd = self.combo_speed.currentData()
            self.combo_speed.blockSignals(True)
            self.combo_speed.clear()
            for sval, skey in speed_keys:
                self.combo_speed.addItem(tr(skey, lang), sval)
            if cur_spd is not None:
                idx = self.combo_speed.findData(cur_spd)
                if idx >= 0:
                    self.combo_speed.setCurrentIndex(idx)
            self.combo_speed.blockSignals(False)

        if hasattr(self, 'combo_seg_map'):
            cur_m = self.combo_seg_map.currentData()
            self.combo_seg_map.blockSignals(True)
            self.combo_seg_map.clear()
            for mid in sorted(CANONICAL_MAP_INFO.keys()):
                self.combo_seg_map.addItem(get_map_display_name(mid, include_season=False, lang=lang), mid)
            if cur_m is not None:
                idx = self.combo_seg_map.findData(cur_m)
                if idx >= 0:
                    self.combo_seg_map.setCurrentIndex(idx)
            self.combo_seg_map.blockSignals(False)

    def refresh_translations(self):
        self.retranslate_ui(active_lang())

    def retranslate_ui(self, lang: str):
        """Actualiza todos los textos e interfaces del editor al cambiar el idioma."""
        self.lang = lang
        self.setWindowTitle(tr("rut_window_title", lang))

        # Grupo seleccion
        if hasattr(self, "mode_group"):
            self.mode_group.setTitle(tr("rut_grp_mode", lang))
        if hasattr(self, "sel_group"):
            self.sel_group.setTitle(tr("rut_grp_filter", lang))
        if hasattr(self, "lbl_npc_row"):
            self.lbl_npc_row.setText(tr("col_npc", lang) + ":")
        if hasattr(self, "lbl_sched_row"):
            self.lbl_sched_row.setText(tr("rt_schedule", lang))
        if hasattr(self, "lbl_map_row"):
            self.lbl_map_row.setText(tr("col_map", lang) + ":")
        if hasattr(self, "btn_add_npc"):
            self.btn_add_npc.setToolTip(tr("rut_add_npc_tip", lang))
        if hasattr(self, "btn_add_schedule"):
            self.btn_add_schedule.setToolTip(tr("rut_add_sched_tip", lang))

        # Modos
        if hasattr(self, "rb_by_npc"):
            self.rb_by_npc.setText(tr("rt_view_by_npc", lang))
        if hasattr(self, "rb_by_map"):
            self.rb_by_map.setText(tr("rt_view_by_map", lang))

        # Tarjeta condiciones
        if hasattr(self, "cond_group"):
            self.cond_group.setTitle(tr("rt_cond_group", lang))
        if hasattr(self, "btn_toggle_cond_edit"):
            self.btn_toggle_cond_edit.setText(tr("cond_toggle_edit", lang))

        # Formulario de condiciones
        if hasattr(self, "lbl_edit_weather"):
            self.lbl_edit_weather.setText(tr("cond_edit_weather", lang) + ":")
        if hasattr(self, "lbl_edit_season"):
            self.lbl_edit_season.setText(tr("cond_edit_season", lang) + ":")
        if hasattr(self, "lbl_edit_days"):
            self.lbl_edit_days.setText(tr("cond_edit_days", lang) + ":")
        if hasattr(self, "lbl_edit_time"):
            self.lbl_edit_time.setText(tr("cond_edit_time", lang) + ":")
        if hasattr(self, "lbl_edit_loc"):
            self.lbl_edit_loc.setText(tr("cond_edit_location", lang) + ":")
        if hasattr(self, "lbl_edit_map"):
            self.lbl_edit_map.setText(tr("cond_edit_map", lang) + ":")
        if hasattr(self, "btn_apply_map_to_sched"):
            self.btn_apply_map_to_sched.setText(tr("cond_apply_map", lang))
        if hasattr(self, "btn_save_cond"):
            self.btn_save_cond.setText(tr("cond_save_btn", lang))

        # Re-poblar controles de condiciones con nombres localizados
        self._populate_condition_controls(lang)

        # Re-poblar inspector flotante
        self._populate_inspector_controls(lang)
        if hasattr(self, "floating_inspector") and self.floating_inspector:
            self.floating_inspector.setWindowTitle(tr("rut_inspector_title", lang))
        if hasattr(self, "lbl_insp_title"):
            self.lbl_insp_title.setText(tr("rt_node_inspector", lang))
        if hasattr(self, "btn_close_insp"):
            self.btn_close_insp.setToolTip(tr("tab_close", lang))
        if hasattr(self, "lbl_map_tag"):
            self.lbl_map_tag.setText(tr("rt_map_label", lang))
        if hasattr(self, "click_target_box"):
            self.click_target_box.setTitle(tr("rt_click_assign_title", lang))
        if hasattr(self, "rb_target_b"):
            self.rb_target_b.setText(tr("rt_target_b", lang))
        if hasattr(self, "rb_target_a"):
            self.rb_target_a.setText(tr("rt_target_a", lang))
        if hasattr(self, "rb_target_inflection"):
            self.rb_target_inflection.setText(tr("rt_target_inflection", lang))
            self.rb_target_inflection.setToolTip(tr("rt_target_inflection_tip", lang))
        if hasattr(self, "pts_box"):
            self.pts_box.setTitle(tr("rt_coords_group", lang))
        if hasattr(self, "inflection_box"):
            self.inflection_box.setTitle(tr("rut_grp_inflection", lang))
        if hasattr(self, "lbl_infl_pt"):
            self.lbl_infl_pt.setText(tr("rut_point", lang))
        if hasattr(self, "btn_add_inflection"):
            self.btn_add_inflection.setText(tr("rut_btn_add", lang))
            self.btn_add_inflection.setToolTip(tr("rut_btn_add_tip", lang))
        if hasattr(self, "btn_del_inflection"):
            self.btn_del_inflection.setText(tr("rut_btn_remove", lang))
            self.btn_del_inflection.setToolTip(tr("rut_btn_remove_tip", lang))
        if hasattr(self, "btn_snap_node"):
            self.btn_snap_node.setText(tr("rut_btn_snap_node", lang))
            self.btn_snap_node.setToolTip(tr("rut_btn_snap_node_tip", lang))
        if hasattr(self, "time_box"):
            self.time_box.setTitle(tr("rt_time_wait_facing", lang))
        if hasattr(self, "lbl_hour_tag"):
            self.lbl_hour_tag.setText(tr("lbl_hour", lang))
        if hasattr(self, "lbl_wait_tag"):
            self.lbl_wait_tag.setText(tr("lbl_wait", lang))
        if hasattr(self, "lbl_facing_tag"):
            self.lbl_facing_tag.setText(tr("lbl_facing", lang))
        if hasattr(self, "lbl_speed_tag"):
            self.lbl_speed_tag.setText(tr("col_speed", lang) + ":")
        if hasattr(self, "btn_snap_tiles"):
            self.btn_snap_tiles.setText(tr("btn_snap_tiles", lang))
            self.btn_snap_tiles.setToolTip(tr("rt_snap_tiles_tip", lang))
        if hasattr(self, "btn_stand_still"):
            self.btn_stand_still.setText(tr("btn_stand_still", lang))
            self.btn_stand_still.setToolTip(tr("rt_stand_still_tip", lang))
        if hasattr(self, "btn_recalc_path"):
            self.btn_recalc_path.setText(tr("btn_recalc_path", lang))
        if hasattr(self, "btn_toggle_loop"):
            self.btn_toggle_loop.setText(tr("btn_toggle_loop", lang))
            self.btn_toggle_loop.setToolTip(tr("rt_toggle_loop_tip", lang))

        # Toolbars y pestañas de la derecha
        if hasattr(self, "route_toolbar"):
            self.route_toolbar.setWindowTitle(tr("rt_toolbar_title", lang))
        if hasattr(self, "act_open_in_map_editor"):
            self.act_open_in_map_editor.setText(tr("rt_open_in_map_editor", lang))
            self.act_open_in_map_editor.setToolTip(tr("rt_open_in_map_editor_tip", lang))
        if hasattr(self, "act_rc_zoom_fit"):
            self.act_rc_zoom_fit.setText(tr("rt_zoom_fit", lang))
        if hasattr(self, "act_rc_vectors"):
            self.act_rc_vectors.setText(tr("rt_vectors", lang))
        if hasattr(self, "act_rc_labels"):
            self.act_rc_labels.setText(tr("rt_labels", lang))
        if hasattr(self, "act_rc_walkable"):
            self.act_rc_walkable.setText(tr("rt_walkable_mesh", lang))
        if hasattr(self, "act_rc_inspector"):
            self.act_rc_inspector.setText(tr("rt_inspector_panel", lang))
            self.act_rc_inspector.setToolTip(tr("rt_inspector_panel_tip", lang))
        if hasattr(self, "map_toolbar"):
            self.map_toolbar.setWindowTitle(tr("rut_macro_toolbar", lang))
        if hasattr(self, "act_connect"):
            self.act_connect.setText(tr("rt_connect_warps", lang))
        if hasattr(self, "act_save_topo"):
            self.act_save_topo.setText(tr("rt_save_topo", lang))
        if hasattr(self, "act_reload_topo"):
            self.act_reload_topo.setText(tr("rt_reload_topo", lang))
        if hasattr(self, "status_bar") and not self.current_segments:
            self.status_bar.showMessage(tr("rut_status_help", lang))

        # Botones inferiores y acciones
        if hasattr(self, "btn_inject_rom"):
            self.btn_inject_rom.setText(tr("btn_inject_routine", lang))
        if hasattr(self, "btn_export_json"):
            self.btn_export_json.setText(tr("btn_export_json", lang))
        if hasattr(self, "btn_add_step"):
            self.btn_add_step.setText(tr("rt_add_step", lang))
        if hasattr(self, "btn_del_step"):
            self.btn_del_step.setText(tr("rt_del_step", lang))
        if hasattr(self, "btn_edit_step"):
            self.btn_edit_step.setText(tr("rt_edit_step_map", lang))

        # Pestañas de la derecha
        if hasattr(self, "right_tabs"):
            self.right_tabs.setTabText(0, tr("rt_tab_routes", lang))
            self.right_tabs.setTabText(1, tr("rt_tab_macro", lang))

        # Grupo tabla y cabeceras
        if hasattr(self, "tbl_group"):
            self.tbl_group.setTitle(tr("rt_table_group", lang))
        if hasattr(self, "table_segments"):
            self.table_segments.setHorizontalHeaderLabels([
                tr("col_milestone", lang), tr("col_map", lang), tr("col_npc", lang),
                tr("col_pt_a", lang), tr("col_pt_b", lang), tr("col_distance", lang),
                tr("col_speed", lang), tr("col_wait", lang), tr("col_hour", lang)
            ])

        # Actualizar canvas
        if hasattr(self, "route_canvas") and self.route_canvas:
            self.route_canvas.update()

        # Re-traducir items del combo de horarios para el NPC activo
        if self.current_npc and hasattr(self, "combo_schedule"):
            curr_idx = self.combo_schedule.currentIndex()
            self.combo_schedule.blockSignals(True)
            self.combo_schedule.clear()
            for idx, sched in enumerate(self.current_npc.schedules):
                if sched:
                    raw_cond = getattr(sched, "condition_info", None) or get_npc_schedule_condition(self.current_npc.npc_id, idx, sched)
                    cond = ScheduleCondition.from_data(raw_cond)
                    icon = getattr(cond, "icon", "") or ""
                    badge = cond.get_localized_badge(self.lang)
                    w_label = tr("rt_waypoints_count", self.lang)
                    label = f"#{idx}: {icon} {cond.get_localized_name(self.lang)} [{badge}] ({len(sched.waypoints)} {w_label})"
                    self.combo_schedule.addItem(label, idx)
                else:
                    self.combo_schedule.addItem(tr('rt_sched_null', self.lang).format(idx=idx), idx)
            if 0 <= curr_idx < self.combo_schedule.count():
                self.combo_schedule.setCurrentIndex(curr_idx)
            self.combo_schedule.blockSignals(False)

        # Actualizar banner de condicion
        if self.current_schedule:
            raw_cond = getattr(self.current_schedule, "condition_info", None) or get_npc_schedule_condition(
                self.current_npc.npc_id if self.current_npc else 0,
                self.combo_schedule.currentIndex(),
                self.current_schedule
            )
            cond = ScheduleCondition.from_data(raw_cond)
            self._update_condition_banner(cond)
        else:
            self._update_condition_banner(None)

        # Refrescar tramos
        if self.current_mode == "BY_NPC":
            self._refresh_npc_segments()
        else:
            self._refresh_map_segments()

    def _on_filter_map_changed(self, index: int):
        if self.current_mode == "BY_MAP":
            self._refresh_map_segments()

    def _refresh_npc_segments(self):
        """Genera los tramos A  B para el NPC y horario actualmente seleccionados."""
        self.current_segments.clear()
        if not self.current_schedule:
            self._populate_table_with_segments([])
            self.macro_view.set_active_orchestrated_segments([])
            self.route_canvas.set_route_segments([])
            return

        wps = self.current_schedule.waypoints
        segments = []

        for i in range(len(wps)):
            curr_wp = wps[i]
            prev_wp = wps[i - 1] if i > 0 else curr_wp

            curr_mid = curr_wp.map_id & 0xFF
            ax, ay = curr_wp.spawn_x, curr_wp.spawn_y
            bx, by = curr_wp.dest_x, curr_wp.dest_y

            # Distancia ortogonal Manhattan real sobre path_nodes
            if curr_wp.path_nodes and len(curr_wp.path_nodes) > 1:
                dist = sum(
                    abs(curr_wp.path_nodes[k][0] - curr_wp.path_nodes[k - 1][0]) +
                    abs(curr_wp.path_nodes[k][1] - curr_wp.path_nodes[k - 1][1])
                    for k in range(1, len(curr_wp.path_nodes))
                )
            else:
                dist = abs(bx - ax) + abs(by - ay)

            delay_m = max(0, curr_wp.time_val - prev_wp.time_val) if i > 0 else 0
            speed_val = 1.0

            map_name = curr_wp.get_map_name(self.lang)
            is_loop = len(curr_wp.path_nodes) > 1 and curr_wp.path_nodes[0] == curr_wp.path_nodes[-1]

            seg = {
                "id": f"npc_{self.current_npc.npc_id}_s{self.current_schedule.schedule_id}_w{i}",
                "npc_id": self.current_npc.npc_id,
                "npc_name": self.current_npc.name,
                "map_id": curr_wp.map_id,
                "base_map_id": curr_mid,
                "map_name": map_name,
                "ax": ax, "ay": ay,
                "bx": bx, "by": by,
                "dist": dist,
                "speed_val": speed_val,
                "speed_str": f"{speed_val:.1f}x",
                "delay_str": f"{delay_m}m",
                "delay_val": delay_m,
                "time_str": curr_wp.time_to_str(),
                "time_val": curr_wp.time_val,
                "dir": curr_wp.spawn_dir,
                "path_nodes": list(curr_wp.path_nodes),
                "is_loop": is_loop,
                "wp_ref": curr_wp,
                "prev_wp_ref": prev_wp
            }
            segments.append(seg)

        self.current_segments = segments
        self._populate_table_with_segments(segments)
        self.macro_view.set_active_orchestrated_segments(segments)

        # Actualizar vista general del mapa y trazar líneas de movimiento
        if segments:
            # Buscar el primer tramo ACTIVO (con coordenadas reales distintas de 0,0 o no despawn)
            active_seg = next((s for s in segments if s.get("ax", 0) > 0 or s.get("ay", 0) > 0 or s.get("bx", 0) > 0 or s.get("by", 0) > 0), segments[0])
            first_map = active_seg["map_id"]
            self.route_canvas.load_map_view(first_map)
            self.lbl_canvas_map_name.setText(active_seg['map_name'])
            self.route_canvas.set_route_segments(segments, highlight_id=active_seg["id"])
            if active_seg.get("ax") or active_seg.get("ay"):
                self.route_canvas.center_on_point(active_seg["ax"], active_seg["ay"])
        else:
            self.route_canvas.set_route_segments([])

    def _refresh_map_segments(self):
        """Extrae y genera los tramos de TODOS los NPCs que pasan por el mapa seleccionado."""
        self.current_segments.clear()
        target_map_id = self.combo_filter_map.currentData()
        if target_map_id is None:
            return

        target_base = target_map_id & 0xFF
        segments = []

        for nid, npc in self.all_npcs.items():
            for sid, sched in enumerate(npc.schedules):
                if not sched:
                    continue
                wps = sched.waypoints
                for wid in range(len(wps)):
                    curr_wp = wps[wid]
                    curr_base = curr_wp.map_id & 0xFF

                    if curr_base == target_base:
                        prev_wp = wps[wid - 1] if wid > 0 else curr_wp
                        ax = curr_wp.spawn_x
                        ay = curr_wp.spawn_y
                        bx = curr_wp.dest_x
                        by = curr_wp.dest_y

                        if curr_wp.path_nodes and len(curr_wp.path_nodes) > 1:
                            dist = sum(
                                abs(curr_wp.path_nodes[k][0] - curr_wp.path_nodes[k - 1][0]) +
                                abs(curr_wp.path_nodes[k][1] - curr_wp.path_nodes[k - 1][1])
                                for k in range(1, len(curr_wp.path_nodes))
                            )
                        else:
                            dist = abs(bx - ax) + abs(by - ay)

                        delay_m = max(0, curr_wp.time_val - prev_wp.time_val) if wid > 0 else 0
                        map_name = curr_wp.get_map_name(self.lang)
                        is_loop = len(curr_wp.path_nodes) > 1 and curr_wp.path_nodes[0] == curr_wp.path_nodes[-1]

                        seg = {
                            "id": f"map_{target_base}_npc_{nid}_s{sid}_w{wid}",
                            "npc_id": nid,
                            "npc_name": npc.name,
                            "map_id": curr_wp.map_id,
                            "base_map_id": target_base,
                            "map_name": map_name,
                            "ax": ax, "ay": ay,
                            "bx": bx, "by": by,
                            "dist": dist,
                            "speed_val": 1.0,
                            "speed_str": "1.0x",
                            "delay_str": f"{delay_m}m",
                            "delay_val": delay_m,
                            "time_str": curr_wp.time_to_str(),
                            "time_val": curr_wp.time_val,
                            "dir": curr_wp.spawn_dir,
                            "path_nodes": list(curr_wp.path_nodes),
                            "is_loop": is_loop,
                            "wp_ref": curr_wp,
                            "prev_wp_ref": prev_wp
                        }
                        segments.append(seg)

        self.current_segments = segments
        self._populate_table_with_segments(segments)
        self.macro_view.set_active_orchestrated_segments(segments)

        # Actualizar lienzo con el mapa seleccionado
        self.route_canvas.load_map_view(target_map_id)
        self.lbl_canvas_map_name.setText(get_map_display_name(target_map_id, lang=self.lang))
        self.route_canvas.set_route_segments(segments)

    def _populate_table_with_segments(self, segments: List[dict]):
        self.table_segments.blockSignals(True)
        self.table_segments.setRowCount(len(segments))

        for row, s in enumerate(segments):
            is_loop = s.get("is_loop", False)
            loop_badge = f" [{tr('rut_loop', self.lang)}]" if is_loop else ""
            item_lbl = QTableWidgetItem(f"#{row+1}{loop_badge}")
            item_map = QTableWidgetItem(s.get("map_name", f"Mapa {s.get('map_id', 0)}"))
            item_map.setToolTip(item_map.text())
            item_npc = QTableWidgetItem(s["npc_name"])
            item_pt_a = QTableWidgetItem(f"({s['ax']}, {s['ay']})")
            if is_loop:
                num_legs = max(1, len(s.get("path_nodes", [])) - 1)
                item_pt_b = QTableWidgetItem(f"({s['bx']}, {s['by']})")
                item_pt_b.setToolTip(tr("rut_loop_tip", self.lang).format(n=num_legs))
                item_pt_b.setForeground(QColor(color("accent")))
            else:
                item_pt_b = QTableWidgetItem(f"({s['bx']}, {s['by']})")
            item_dist = QTableWidgetItem(f"{s['dist']} px")
            item_spd = QTableWidgetItem(s["speed_str"])
            item_delay = QTableWidgetItem(s["delay_str"])
            item_time = QTableWidgetItem(s["time_str"])

            item_map.setForeground(QColor(color("accent")))
            font_bold = item_lbl.font()
            font_bold.setBold(True)
            item_lbl.setFont(font_bold)
            item_map.setFont(font_bold)

            for it in (item_lbl, item_map, item_npc, item_pt_a, item_pt_b, item_dist, item_spd, item_delay, item_time):
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.table_segments.setItem(row, 0, item_lbl)
            self.table_segments.setItem(row, 1, item_map)
            self.table_segments.setItem(row, 2, item_npc)
            self.table_segments.setItem(row, 3, item_pt_a)
            self.table_segments.setItem(row, 4, item_pt_b)
            self.table_segments.setItem(row, 5, item_dist)
            self.table_segments.setItem(row, 6, item_spd)
            self.table_segments.setItem(row, 7, item_delay)
            self.table_segments.setItem(row, 8, item_time)

        self.table_segments.blockSignals(False)

        if len(segments) > 0:
            self.table_segments.selectRow(0)

    def _build_floating_inspector_ui(self):
        """Construye los controles interactivos dentro de la tarjeta flotante sobre el mapa."""
        lang = self.lang
        insp_layout = QVBoxLayout(self.floating_inspector)
        insp_layout.setContentsMargins(12, 10, 12, 10)
        insp_layout.setSpacing(6)
        subgroup_qss = (
            "QGroupBox {{ font-size: 10px; color: {muted}; border: 1px solid {border}; "
            "border-radius: 4px; margin-top: 6px; padding-top: 6px; }} "
            "QGroupBox::title {{ subcontrol-origin: margin; left: 8px; }}"
        )

        # 1. Cabecera con título, badge de hito y botón de cierre
        header_layout = QHBoxLayout()
        self.lbl_insp_title = QLabel(tr("rt_node_inspector", lang))
        style(self.lbl_insp_title, "QLabel {{ font-weight: bold; color: {accent}; font-size: 12px; }}")
        self.lbl_insp_badge = QLabel(f"{tr('col_milestone', lang)} #1")
        style(
            self.lbl_insp_badge,
            "QLabel {{ background-color: {surface_alt}; color: {accent}; border-radius: 3px; padding: 2px 6px; font-size: 10px; font-weight: bold; }}",
        )
        self.btn_close_insp = QPushButton("×")
        self.btn_close_insp.setToolTip(tr("tab_close", lang))
        self.btn_close_insp.setFixedSize(20, 20)
        self.btn_close_insp.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close_insp.setProperty("variant", "ghost")
        self.btn_close_insp.clicked.connect(lambda: self.act_rc_inspector.setChecked(False))

        header_layout.addWidget(self.lbl_insp_title)
        header_layout.addWidget(self.lbl_insp_badge)
        header_layout.addStretch()
        header_layout.addWidget(self.btn_close_insp)
        insp_layout.addLayout(header_layout)

        # 1.1 Selector de Mapa del Hito
        row_map = QHBoxLayout()
        self.lbl_map_tag = QLabel(tr("rt_map_label", lang))
        style(self.lbl_map_tag, "QLabel {{ color: {accent}; font-weight: bold; font-size: 11px; }}")
        self.combo_seg_map = QComboBox()
        style(self.combo_seg_map, "QComboBox {{ font-size: 11px; padding: 2px; }}")
        self.combo_seg_map.currentIndexChanged.connect(self._on_segment_map_changed)
        row_map.addWidget(self.lbl_map_tag)
        row_map.addWidget(self.combo_seg_map, 1)
        insp_layout.addLayout(row_map)

        # 2. Selector de asignación de clics en el lienzo
        self.click_target_box = QGroupBox(tr("rt_click_assign_title", lang))
        style(self.click_target_box, subgroup_qss)
        click_tgt_lay = QHBoxLayout(self.click_target_box)
        click_tgt_lay.setContentsMargins(8, 4, 8, 4)
        self.rb_target_b = QRadioButton(tr("rt_target_b", lang))
        self.rb_target_a = QRadioButton(tr("rt_target_a", lang))
        self.rb_target_inflection = QRadioButton(tr("rt_target_inflection", lang))
        self.rb_target_inflection.setToolTip(tr("rt_target_inflection_tip", lang))
        self.rb_target_b.setChecked(True)
        click_tgt_lay.addWidget(self.rb_target_b)
        click_tgt_lay.addWidget(self.rb_target_a)
        click_tgt_lay.addWidget(self.rb_target_inflection)
        insp_layout.addWidget(self.click_target_box)

        # 3. Coordenadas de Inicio (A) y Fin (B)
        self.pts_box = QGroupBox(tr("rt_coords_group", lang))
        style(self.pts_box, subgroup_qss)
        pts_lay = QVBoxLayout(self.pts_box)
        pts_lay.setContentsMargins(8, 6, 8, 6)
        pts_lay.setSpacing(4)

        row_a = QHBoxLayout()
        lbl_a_tag = QLabel("A:")
        style(lbl_a_tag, "QLabel {{ color: {success}; font-weight: bold; font-size: 11px; }}")
        self.spin_ax = QSpinBox()
        self.spin_ax.setRange(0, 4096)
        self.spin_ax.setSingleStep(8)
        self.spin_ax.setPrefix("X: ")
        self.spin_ay = QSpinBox()
        self.spin_ay.setRange(0, 4096)
        self.spin_ay.setSingleStep(8)
        self.spin_ay.setPrefix("Y: ")
        row_a.addWidget(lbl_a_tag)
        row_a.addWidget(self.spin_ax, 1)
        row_a.addWidget(self.spin_ay, 1)
        pts_lay.addLayout(row_a)

        row_b = QHBoxLayout()
        lbl_b_tag = QLabel("B:")
        style(lbl_b_tag, "QLabel {{ color: {warning}; font-weight: bold; font-size: 11px; }}")
        self.spin_bx = QSpinBox()
        self.spin_bx.setRange(0, 4096)
        self.spin_bx.setSingleStep(8)
        self.spin_bx.setPrefix("X: ")
        self.spin_by = QSpinBox()
        self.spin_by.setRange(0, 4096)
        self.spin_by.setSingleStep(8)
        self.spin_by.setPrefix("Y: ")
        row_b.addWidget(lbl_b_tag)
        row_b.addWidget(self.spin_bx, 1)
        row_b.addWidget(self.spin_by, 1)
        pts_lay.addLayout(row_b)

        self.lbl_auto_status = QLabel(tr("rut_auto_adjust", lang))
        style(self.lbl_auto_status, "QLabel {{ color: {success}; font-size: 10px; font-weight: bold; padding-top: 2px; }}")
        pts_lay.addWidget(self.lbl_auto_status)
        insp_layout.addWidget(self.pts_box)

        # 3.1 Puntos de Inflexión Intermedios (Giro en Calles AWSD)
        self.inflection_box = QGroupBox(tr("rut_grp_inflection", lang))
        style(self.inflection_box, subgroup_qss)
        infl_lay = QVBoxLayout(self.inflection_box)
        infl_lay.setContentsMargins(8, 6, 8, 6)
        infl_lay.setSpacing(4)

        row_infl_sel = QHBoxLayout()
        self.lbl_infl_pt = QLabel(tr("rut_point", lang))
        row_infl_sel.addWidget(self.lbl_infl_pt)
        self.combo_inflection_nodes = QComboBox()
        self.combo_inflection_nodes.currentIndexChanged.connect(self._on_inflection_combo_changed)
        row_infl_sel.addWidget(self.combo_inflection_nodes, 1)
        infl_lay.addLayout(row_infl_sel)

        row_infl_coord = QHBoxLayout()
        self.spin_node_x = QSpinBox()
        self.spin_node_x.setRange(0, 4096)
        self.spin_node_x.setSingleStep(8)
        self.spin_node_x.setPrefix("X: ")
        self.spin_node_x.valueChanged.connect(self._on_inflection_spin_changed)

        self.spin_node_y = QSpinBox()
        self.spin_node_y.setRange(0, 4096)
        self.spin_node_y.setSingleStep(8)
        self.spin_node_y.setPrefix("Y: ")
        self.spin_node_y.valueChanged.connect(self._on_inflection_spin_changed)

        row_infl_coord.addWidget(self.spin_node_x, 1)
        row_infl_coord.addWidget(self.spin_node_y, 1)
        infl_lay.addLayout(row_infl_coord)

        row_infl_btns = QHBoxLayout()
        self.btn_add_inflection = QPushButton(tr("rut_btn_add", lang))
        self.btn_add_inflection.setToolTip(tr("rut_btn_add_tip", lang))
        self.btn_add_inflection.clicked.connect(self._on_add_inflection_clicked)

        self.btn_del_inflection = QPushButton(tr("rut_btn_remove", lang))
        self.btn_del_inflection.setToolTip(tr("rut_btn_remove_tip", lang))
        self.btn_del_inflection.clicked.connect(self._on_del_inflection_clicked)

        self.btn_snap_node = QPushButton(tr("rut_btn_snap_node", lang))
        self.btn_snap_node.setToolTip(tr("rut_btn_snap_node_tip", lang))
        self.btn_snap_node.clicked.connect(self._on_snap_node_clicked)

        row_infl_btns.addWidget(self.btn_add_inflection)
        row_infl_btns.addWidget(self.btn_del_inflection)
        row_infl_btns.addWidget(self.btn_snap_node)
        infl_lay.addLayout(row_infl_btns)

        insp_layout.addWidget(self.inflection_box)

        # 4. Dinámica y Tiempo
        self.time_box = QGroupBox(tr("rt_time_wait_facing", lang))
        style(self.time_box, subgroup_qss)
        time_lay = QVBoxLayout(self.time_box)
        time_lay.setContentsMargins(8, 6, 8, 6)
        time_lay.setSpacing(4)

        row_t = QHBoxLayout()
        self.lbl_hour_tag = QLabel(tr("lbl_hour", lang))
        row_t.addWidget(self.lbl_hour_tag)
        self.spin_hour = QSpinBox()
        self.spin_hour.setRange(0, 23)
        self.spin_hour.setSuffix("h")
        self.spin_minute = QSpinBox()
        self.spin_minute.setRange(0, 59)
        self.spin_minute.setSingleStep(10)
        self.spin_minute.setSuffix("m")
        row_t.addWidget(self.spin_hour)
        row_t.addWidget(self.spin_minute)
        self.lbl_wait_tag = QLabel(tr("lbl_wait", lang))
        row_t.addWidget(self.lbl_wait_tag)
        self.spin_delay = QSpinBox()
        self.spin_delay.setRange(0, 720)
        self.spin_delay.setSingleStep(5)
        self.spin_delay.setSuffix(" min")
        row_t.addWidget(self.spin_delay)
        time_lay.addLayout(row_t)

        row_v = QHBoxLayout()
        self.lbl_facing_tag = QLabel(tr("lbl_facing", lang))
        row_v.addWidget(self.lbl_facing_tag)
        self.combo_dir = QComboBox()
        row_v.addWidget(self.combo_dir, 1)

        self.lbl_speed_tag = QLabel(tr("col_speed", lang) + ":")
        row_v.addWidget(self.lbl_speed_tag)
        self.combo_speed = QComboBox()
        row_v.addWidget(self.combo_speed, 1)
        time_lay.addLayout(row_v)
        insp_layout.addWidget(self.time_box)

        # Poblar opciones multilingües del inspector
        self._populate_inspector_controls(lang)

        # 5. Botones de acción rápida
        insp_btn_lay = QHBoxLayout()
        self.btn_snap_tiles = QPushButton(tr("btn_snap_tiles", lang))
        self.btn_snap_tiles.setToolTip(tr("rt_snap_tiles_tip", lang))
        self.btn_snap_tiles.clicked.connect(self._on_snap_to_walkable_clicked)

        self.btn_stand_still = QPushButton(tr("btn_stand_still", lang))
        self.btn_stand_still.setToolTip(tr("rt_stand_still_tip", lang))
        self.btn_stand_still.clicked.connect(self._on_stand_still_clicked)

        self.btn_recalc_path = QPushButton(tr("btn_recalc_path", lang))
        self.btn_recalc_path.setProperty("variant", "secondary")
        self.btn_recalc_path.clicked.connect(self._on_recalc_a_star_clicked)

        self.btn_toggle_loop = QPushButton(tr("btn_toggle_loop", lang))
        self.btn_toggle_loop.setToolTip(tr("rt_toggle_loop_tip", lang))
        self.btn_toggle_loop.clicked.connect(self._on_toggle_loop_clicked)

        insp_btn_lay.addWidget(self.btn_snap_tiles)
        insp_btn_lay.addWidget(self.btn_stand_still)
        insp_btn_lay.addWidget(self.btn_recalc_path)
        insp_btn_lay.addWidget(self.btn_toggle_loop)
        insp_layout.addLayout(insp_btn_lay)

        # Conectar señales para auto-ajuste de malla en tiempo real
        self.spin_ax.valueChanged.connect(self._on_auto_path_change)
        self.spin_ay.valueChanged.connect(self._on_auto_path_change)
        self.spin_bx.valueChanged.connect(self._on_auto_path_change)
        self.spin_by.valueChanged.connect(self._on_auto_path_change)
        self.spin_hour.valueChanged.connect(self._on_auto_path_change)
        self.spin_minute.valueChanged.connect(self._on_auto_path_change)
        self.spin_delay.valueChanged.connect(self._on_auto_path_change)
        self.combo_dir.currentIndexChanged.connect(self._on_auto_path_change)
        self.combo_speed.currentIndexChanged.connect(self._on_auto_path_change)

    def _toggle_floating_inspector(self, checked: bool):
        if hasattr(self, "floating_inspector") and self.floating_inspector:
            self.floating_inspector.setVisible(checked)
            if checked and not getattr(self.floating_inspector, "_user_moved", False):
                self._reposition_floating_inspector()

    def _reposition_floating_inspector(self):
        if not hasattr(self, "floating_inspector") or not self.floating_inspector:
            return
        if getattr(self.floating_inspector, "_user_moved", False):
            return
        if self.route_canvas and self.route_canvas.isVisible():
            canvas_rect = self.route_canvas.geometry()
            global_pt = self.route_canvas.mapToGlobal(QPoint(max(10, canvas_rect.width() - self.floating_inspector.width() - 30), 40))
            self.floating_inspector.move(global_pt)

    def _on_edit_step_clicked(self):
        """Cambia a la pestaña de mapa y asegura que el inspector flotante esté visible sin bloquear su posición."""
        self.right_tabs.setCurrentIndex(0)
        self.act_rc_inspector.setChecked(True)
        self.floating_inspector.show()
        self.floating_inspector.raise_()
        self.floating_inspector.activateWindow()
        if not getattr(self.floating_inspector, "_user_moved", False):
            self._reposition_floating_inspector()

    def closeEvent(self, event):
        if hasattr(self, "floating_inspector") and self.floating_inspector:
            self.floating_inspector.close()
        super().closeEvent(event)

    def _on_open_in_map_editor_clicked(self):
        """Abre el mapa activo en ventana dedicada del Editor de Mapas de FOMT Studio."""
        target_map_id = 0
        rows = self.table_segments.selectionModel().selectedRows()
        if rows and len(self.current_segments) > 0:
            row = rows[0].row()
            if row < len(self.current_segments):
                target_map_id = self.current_segments[row].get("map_id", 0)
        elif self.combo_filter_map.currentData() is not None:
            target_map_id = self.combo_filter_map.currentData()

        base_id, _ = unpack_fomt_map_id(target_map_id)
        header_id = get_map_header_id_for_event_map(base_id)
        if header_id is None:
            header_id = base_id

        # Intentar invocar el método open_map_editor de la ventana principal de FOMT Studio
        main_app = None
        for candidate in [self.parent(), self.window(), getattr(self.window(), 'orig_parent', None)]:
            if candidate and hasattr(candidate, "open_map_editor"):
                main_app = candidate
                break

        if main_app:
            main_app.open_map_editor(header_id)
            return

        QMessageBox.information(
            self,
            tr("tab_map_editor", self.lang),
            f"{tr('rt_map_label', self.lang)} {get_map_display_name(base_id, lang=self.lang)} (Header ID: {header_id}).",
        )

    def _on_segment_selected(self):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row >= len(self.current_segments):
            return

        seg = self.current_segments[row]

        # Actualizar formulario del inspector bloqueando señales para evitar recálculos redundantes
        self._updating_ui = True
        try:
            self.spin_ax.setValue(seg["ax"])
            self.spin_ay.setValue(seg["ay"])
            self.spin_bx.setValue(seg["bx"])
            self.spin_by.setValue(seg["by"])
            self.spin_delay.setValue(seg["delay_val"])
            self.spin_hour.setValue(seg["time_val"] // 60)
            self.spin_minute.setValue(seg["time_val"] % 60)

            idx_dir = self.combo_dir.findData(seg["dir"])
            if idx_dir >= 0:
                self.combo_dir.setCurrentIndex(idx_dir)

            if hasattr(self, "combo_seg_map"):
                idx_map = self.combo_seg_map.findData(seg["base_map_id"])
                if idx_map >= 0:
                    self.combo_seg_map.setCurrentIndex(idx_map)

            speed_val = seg.get("speed_val", 1.0)
            idx_spd = self.combo_speed.findData(speed_val)
            if idx_spd >= 0:
                self.combo_speed.setCurrentIndex(idx_spd)

            is_loop = seg.get("is_loop", False) or (len(seg.get("path_nodes", [])) > 1 and seg["path_nodes"][0] == seg["path_nodes"][-1])
            loop_badge = f"  [{tr('canvas_loop_tag', self.lang)}]" if is_loop else ""
            self.lbl_insp_badge.setText(f"{tr('col_milestone', self.lang)} #{row + 1}{loop_badge} ({seg['time_str']})")
            if is_loop:
                num_legs = max(1, len(seg.get("path_nodes", [])) - 1)
                self.lbl_auto_status.setText(tr("rut_loop_active", self.lang).format(n=num_legs))
                style(self.lbl_auto_status, "QLabel {{ color: {accent}; font-size: 10px; font-weight: bold; padding-top: 2px; }}")
                self.btn_toggle_loop.setText(tr("rut_open_loop", self.lang))
                self.spin_bx.setEnabled(False)
                self.spin_by.setEnabled(False)
                self.spin_bx.setToolTip(tr("rut_b_locked_tip", self.lang))
                self.spin_by.setToolTip(tr("rut_b_locked_tip", self.lang))
                self.rb_target_b.setEnabled(False)
                self.rb_target_b.setToolTip(tr("rut_b_locked_rb_tip", self.lang))
                if self.rb_target_b.isChecked():
                    self.rb_target_inflection.setChecked(True)
            else:
                self.lbl_auto_status.setText(tr("rut_auto_adjust", self.lang))
                style(self.lbl_auto_status, "QLabel {{ color: {success}; font-size: 10px; font-weight: bold; padding-top: 2px; }}")
                self.btn_toggle_loop.setText(tr("btn_toggle_loop", self.lang))
                self.spin_bx.setEnabled(True)
                self.spin_by.setEnabled(True)
                self.spin_bx.setToolTip("")
                self.spin_by.setToolTip("")
                self.rb_target_b.setEnabled(True)
                self.rb_target_b.setToolTip("")
        finally:
            self._updating_ui = False

        # Resaltar en el Macromapa el tramo específico
        self.macro_view.set_active_orchestrated_segments(self.current_segments, highlight_id=seg["id"])

        # Actualizar mapa en el RouteMapCanvas y enfocar el tramo
        self.route_canvas.load_map_view(seg["map_id"])
        self.lbl_canvas_map_name.setText(seg['map_name'])
        self.route_canvas.set_route_segments(self.current_segments, highlight_id=seg["id"])

        # Centrar suavemente la cámara sobre las coordenadas del tramo seleccionado
        if seg.get("ax") or seg.get("ay"):
            self.route_canvas.center_on_point(seg["ax"], seg["ay"])
        elif seg.get("bx") or seg.get("by"):
            self.route_canvas.center_on_point(seg["bx"], seg["by"])

        # Sincronizar el selector de mapa del filtro si estamos en modo por mapa
        if self.current_mode == "BY_MAP":
            idx_m = self.combo_filter_map.findData(seg["base_map_id"])
            if idx_m >= 0 and self.combo_filter_map.currentIndex() != idx_m:
                self.combo_filter_map.blockSignals(True)
                self.combo_filter_map.setCurrentIndex(idx_m)
                self.combo_filter_map.blockSignals(False)

        # Asegurar posicionamiento del inspector flotante
        if self.act_rc_inspector.isChecked():
            self.floating_inspector.show()
            self._reposition_floating_inspector()

        # Poblar controles de puntos de inflexión
        self._populate_inflection_combo(seg["wp_ref"])

    def _on_segment_map_changed(self, index: int):
        """Permite al usuario reasignar el mapa canónico del hito seleccionado."""
        if self._updating_ui:
            return
        new_mid = self.combo_seg_map.currentData()
        if new_mid is None:
            return
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_schedule:
            return
        row = rows[0].row()
        if row >= len(self.current_schedule.waypoints):
            return
        wp = self.current_schedule.waypoints[row]
        wp.map_id = new_mid
        wp.is_edited = True
        self._refresh_npc_segments()
        self.table_segments.selectRow(row)

    def _on_macro_map_selected(self, map_id: int):
        """Responde a clics sobre nodos del Macromapa para sincronizar el visor y filtro."""
        base_id, _ = unpack_fomt_map_id(map_id)
        self.route_canvas.load_map_view(base_id)
        self.lbl_canvas_map_name.setText(f" {get_map_display_name(base_id, lang=self.lang)}")

        if self.current_mode == "BY_MAP":
            idx = self.combo_filter_map.findData(base_id)
            if idx >= 0:
                self.combo_filter_map.setCurrentIndex(idx)
        else:
            # En modo Por Aldeano, si este NPC tiene algún tramo en este mapa, seleccionarlo
            for r, s in enumerate(self.current_segments):
                if (s.get("base_map_id", 0) & 0xFF) == base_id:
                    self.table_segments.selectRow(r)
                    break

    def _on_recalc_a_star_clicked(self):
        """Fuerza un recálculo A* completo desde Inicio (A) hasta Destino (B)."""
        self._on_auto_path_change(force_recalc=True)

    def _populate_inflection_combo(self, wp: RoutineWaypoint, active_node_idx: Optional[int] = None):
        """Puebla el selector de puntos de inflexión intermedios."""
        if not hasattr(self, "combo_inflection_nodes"):
            return
        self.combo_inflection_nodes.blockSignals(True)
        self.combo_inflection_nodes.clear()

        mid_nodes = []
        if wp and wp.path_nodes and len(wp.path_nodes) > 2:
            mid_nodes = [(idx, pt) for idx, pt in enumerate(wp.path_nodes) if 0 < idx < len(wp.path_nodes) - 1]

        if mid_nodes:
            sel_idx = 0
            for list_i, (node_idx, (nx, ny)) in enumerate(mid_nodes):
                self.combo_inflection_nodes.addItem(
                    tr("rut_point_item", self.lang).format(n=node_idx, x=nx, y=ny),
                    node_idx,
                )
                if active_node_idx is not None and node_idx == active_node_idx:
                    sel_idx = list_i
            self.combo_inflection_nodes.setCurrentIndex(sel_idx)
            cur_node_idx = self.combo_inflection_nodes.currentData()
            cur_pt = wp.path_nodes[cur_node_idx]
            self.spin_node_x.blockSignals(True)
            self.spin_node_y.blockSignals(True)
            self.spin_node_x.setValue(cur_pt[0])
            self.spin_node_y.setValue(cur_pt[1])
            self.spin_node_x.setEnabled(True)
            self.spin_node_y.setEnabled(True)
            self.btn_del_inflection.setEnabled(True)
            self.btn_snap_node.setEnabled(True)
            self.spin_node_x.blockSignals(False)
            self.spin_node_y.blockSignals(False)
        else:
            self.combo_inflection_nodes.addItem(tr("rut_no_points", self.lang), -1)
            self.spin_node_x.setEnabled(False)
            self.spin_node_y.setEnabled(False)
            self.btn_del_inflection.setEnabled(False)
            self.btn_snap_node.setEnabled(False)

        self.combo_inflection_nodes.blockSignals(False)

    def _on_inflection_combo_changed(self, index: int):
        node_idx = self.combo_inflection_nodes.currentData()
        if node_idx is None or node_idx <= 0:
            return
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        wp = self.current_segments[row]["wp_ref"]
        if 0 < node_idx < len(wp.path_nodes) - 1:
            nx, ny = wp.path_nodes[node_idx]
            self.spin_node_x.blockSignals(True)
            self.spin_node_y.blockSignals(True)
            self.spin_node_x.setValue(nx)
            self.spin_node_y.setValue(ny)
            self.spin_node_x.blockSignals(False)
            self.spin_node_y.blockSignals(False)
            self.route_canvas.active_node_idx = node_idx
            self.route_canvas.overlay_item.update()

    def _on_inflection_spin_changed(self):
        if getattr(self, "_updating_ui", False):
            return
        node_idx = self.combo_inflection_nodes.currentData()
        if node_idx is None or node_idx <= 0:
            return
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if 0 < node_idx < len(wp.path_nodes) - 1:
            nx = self.spin_node_x.value()
            ny = self.spin_node_y.value()
            wp.path_nodes[node_idx] = (nx, ny)
            wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
            if is_loop and (not wp.path_nodes or wp.path_nodes[0] != wp.path_nodes[-1]):
                wp.path_nodes.append(wp.path_nodes[0])
            wp.is_edited = True
            wp.raw_bytes = None
            seg["path_nodes"] = list(wp.path_nodes)
            if is_loop:
                seg["is_loop"] = True
                wp.dest_x, wp.dest_y = wp.path_nodes[0]
                seg["bx"], seg["by"] = wp.path_nodes[0]
            self._on_auto_path_change(force_recalc=False)

    def _on_canvas_node_selected(self, node_idx: int, x: int, y: int):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if node_idx == 0 or (is_loop and node_idx == len(wp.path_nodes) - 1):
            self.rb_target_a.setChecked(True)
        elif node_idx == len(wp.path_nodes) - 1:
            self.rb_target_b.setChecked(True)
        else:
            self.rb_target_inflection.setChecked(True)
            self._populate_inflection_combo(wp, active_node_idx=node_idx)

    def _on_canvas_node_moved(self, node_idx: int, x: int, y: int):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if 0 <= node_idx < len(wp.path_nodes):
            wp.is_edited = True
            wp.raw_bytes = None
            if is_loop and (node_idx == 0 or node_idx == len(wp.path_nodes) - 1):
                wp.path_nodes[0] = (x, y)
                wp.path_nodes[-1] = (x, y)
                self.spin_ax.blockSignals(True)
                self.spin_ay.blockSignals(True)
                self.spin_bx.blockSignals(True)
                self.spin_by.blockSignals(True)
                self.spin_ax.setValue(x)
                self.spin_ay.setValue(y)
                self.spin_bx.setValue(x)
                self.spin_by.setValue(y)
                self.spin_ax.blockSignals(False)
                self.spin_ay.blockSignals(False)
                self.spin_bx.blockSignals(False)
                self.spin_by.blockSignals(False)
                wp.spawn_x, wp.spawn_y = x, y
                wp.dest_x, wp.dest_y = x, y
                seg["ax"], seg["ay"] = x, y
                seg["bx"], seg["by"] = x, y
            elif node_idx == 0:
                wp.path_nodes[0] = (x, y)
                self.spin_ax.blockSignals(True)
                self.spin_ay.blockSignals(True)
                self.spin_ax.setValue(x)
                self.spin_ay.setValue(y)
                self.spin_ax.blockSignals(False)
                self.spin_ay.blockSignals(False)
                wp.spawn_x, wp.spawn_y = x, y
                seg["ax"], seg["ay"] = x, y
            elif node_idx == len(wp.path_nodes) - 1:
                wp.path_nodes[-1] = (x, y)
                self.spin_bx.blockSignals(True)
                self.spin_by.blockSignals(True)
                self.spin_bx.setValue(x)
                self.spin_by.setValue(y)
                self.spin_bx.blockSignals(False)
                self.spin_by.blockSignals(False)
                wp.dest_x, wp.dest_y = x, y
                seg["bx"], seg["by"] = x, y
            else:
                wp.path_nodes[node_idx] = (x, y)
                self.spin_node_x.blockSignals(True)
                self.spin_node_y.blockSignals(True)
                self.spin_node_x.setValue(x)
                self.spin_node_y.setValue(y)
                self.spin_node_x.blockSignals(False)
                self.spin_node_y.blockSignals(False)

    def _on_canvas_node_drag_finished(self, node_idx: int, x: int, y: int):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
        if is_loop:
            if not wp.path_nodes or len(wp.path_nodes) < 2:
                wp.path_nodes = [(x, y), (x, y)]
            elif wp.path_nodes[0] != wp.path_nodes[-1]:
                wp.path_nodes.append(wp.path_nodes[0])
            wp.dest_x, wp.dest_y = wp.path_nodes[0]
            wp.spawn_x, wp.spawn_y = wp.path_nodes[0]
            seg["ax"], seg["ay"] = wp.path_nodes[0]
            seg["bx"], seg["by"] = wp.path_nodes[0]
            seg["is_loop"] = True

        wp.is_edited = True
        wp.raw_bytes = None
        seg["path_nodes"] = list(wp.path_nodes)
        self._populate_inflection_combo(wp, node_idx if (0 < node_idx < len(wp.path_nodes) - 1) else None)
        self._on_auto_path_change(force_recalc=False)

    def _on_canvas_node_inserted(self, insert_idx: int, x: int, y: int):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if hasattr(self.route_canvas, "pathfinder") and self.route_canvas.pathfinder:
            grid = self.route_canvas.pathfinder.get_map_grid(seg["map_id"])
            if grid:
                tx, ty = self.route_canvas.pathfinder.snap_to_walkable(grid, x, y)
                x, y = tx * 8 + 4, ty * 8 + 4

        if is_loop:
            if insert_idx <= 0:
                insert_idx = 1
            if insert_idx >= len(wp.path_nodes):
                insert_idx = max(1, len(wp.path_nodes) - 1)

        wp.path_nodes.insert(insert_idx, (x, y))
        wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
        if is_loop and (not wp.path_nodes or wp.path_nodes[0] != wp.path_nodes[-1]):
            wp.path_nodes.append(wp.path_nodes[0])

        wp.is_edited = True
        wp.raw_bytes = None
        seg["path_nodes"] = list(wp.path_nodes)
        if is_loop:
            seg["is_loop"] = True
            wp.dest_x, wp.dest_y = wp.path_nodes[0]
            seg["bx"], seg["by"] = wp.path_nodes[0]

        self._populate_inflection_combo(wp, insert_idx)
        self._on_auto_path_change(force_recalc=False)
        self.status_bar.showMessage(
            tr("rut_st_point_inserted", self.lang).format(n=insert_idx, x=x, y=y), 3000
        )

    def _on_canvas_node_deleted(self, node_idx: int):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if 0 < node_idx < len(wp.path_nodes) - 1:
            del wp.path_nodes[node_idx]
            wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
            if is_loop and (not wp.path_nodes or wp.path_nodes[0] != wp.path_nodes[-1]):
                if len(wp.path_nodes) >= 1:
                    wp.path_nodes.append(wp.path_nodes[0])
            wp.is_edited = True
            wp.raw_bytes = None
            seg["path_nodes"] = list(wp.path_nodes)
            if is_loop:
                seg["is_loop"] = True
                wp.dest_x, wp.dest_y = wp.path_nodes[0]
                seg["bx"], seg["by"] = wp.path_nodes[0]

            self._populate_inflection_combo(wp)
            self._on_auto_path_change(force_recalc=False)
            self.status_bar.showMessage(tr("rut_st_point_removed", self.lang).format(n=node_idx), 3000)

    def _on_add_inflection_clicked(self):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]

        if len(wp.path_nodes) >= 2:
            p0 = wp.path_nodes[0]
            p1 = wp.path_nodes[1]
            mx = (p0[0] + p1[0]) // 2
            my = (p0[1] + p1[1]) // 2
            self._on_canvas_node_inserted(1, mx, my)
        else:
            self._on_canvas_node_inserted(1, wp.spawn_x + 16, wp.spawn_y + 16)

    def _on_del_inflection_clicked(self):
        node_idx = self.combo_inflection_nodes.currentData()
        if node_idx is not None and node_idx > 0:
            self._on_canvas_node_deleted(node_idx)

    def _on_snap_node_clicked(self):
        node_idx = self.combo_inflection_nodes.currentData()
        if node_idx is None or node_idx <= 0:
            return
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if 0 < node_idx < len(wp.path_nodes) - 1:
            nx, ny = wp.path_nodes[node_idx]
            if hasattr(self.route_canvas, "pathfinder") and self.route_canvas.pathfinder:
                grid = self.route_canvas.pathfinder.get_map_grid(seg["map_id"])
                if grid:
                    tx, ty = self.route_canvas.pathfinder.snap_to_walkable(grid, nx, ny)
                    snapped_x, snapped_y = tx * 8 + 4, ty * 8 + 4
                    wp.path_nodes[node_idx] = (snapped_x, snapped_y)
                    wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
                    if is_loop and (not wp.path_nodes or wp.path_nodes[0] != wp.path_nodes[-1]):
                        wp.path_nodes.append(wp.path_nodes[0])
                    wp.is_edited = True
                    wp.raw_bytes = None
                    seg["path_nodes"] = list(wp.path_nodes)
                    if is_loop:
                        seg["is_loop"] = True
                        wp.dest_x, wp.dest_y = wp.path_nodes[0]
                        seg["bx"], seg["by"] = wp.path_nodes[0]
                    self._populate_inflection_combo(wp, node_idx)
                    self._on_auto_path_change(force_recalc=False)
                    self.status_bar.showMessage(
                        tr("rut_st_point_snapped", self.lang).format(n=node_idx, x=snapped_x, y=snapped_y), 3000
                    )

    def _on_toggle_loop_clicked(self):
        """Alterna el tramo actual entre recorrido lineal A  B o circuito cerrado en bucle (B = A)."""
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row >= len(self.current_segments):
            return

        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if not is_loop:
            ax, ay = wp.spawn_x, wp.spawn_y
            bx, by = wp.dest_x, wp.dest_y
            if (ax, ay) == (bx, by) or len(wp.path_nodes) <= 1:
                # Circuito rectangular básico de 24x24 px sobre tiles caminables
                nodes = [(ax, ay), (ax + 24, ay), (ax + 24, ay + 24), (ax, ay + 24), (ax, ay)]
            else:
                # Volver de B hacia A para cerrar el circuito
                return_nodes = self.route_canvas.get_orthogonal_nodes(wp.map_id, bx, by, ax, ay)
                nodes = list(wp.path_nodes) + (return_nodes[1:] if return_nodes else [(ax, ay)])
            wp.dest_x = ax
            wp.dest_y = ay
            wp.path_nodes = ensure_orthogonal_path(nodes)
            if wp.path_nodes[0] != wp.path_nodes[-1]:
                wp.path_nodes.append(wp.path_nodes[0])
            wp.is_edited = True
            wp.raw_bytes = None
            seg["is_loop"] = True
            self.spin_bx.setValue(ax)
            self.spin_by.setValue(ay)
            self.spin_bx.setEnabled(False)
            self.spin_by.setEnabled(False)
            self.rb_target_b.setEnabled(False)
            if self.rb_target_b.isChecked():
                self.rb_target_inflection.setChecked(True)
            self.status_bar.showMessage(tr("rut_st_to_loop", self.lang), 3000)
        else:
            # Abrir bucle: separar B eliminando el último nodo de retorno
            if len(wp.path_nodes) >= 2:
                prev_node = wp.path_nodes[-2]
                wp.dest_x = prev_node[0]
                wp.dest_y = prev_node[1]
                wp.path_nodes = wp.path_nodes[:-1]
                wp.is_edited = True
                wp.raw_bytes = None
                seg["is_loop"] = False
                self.spin_bx.setValue(prev_node[0])
                self.spin_by.setValue(prev_node[1])
                self.spin_bx.setEnabled(True)
                self.spin_by.setEnabled(True)
                self.rb_target_b.setEnabled(True)
                self.status_bar.showMessage(tr("rut_st_loop_opened", self.lang), 3000)

        if self.current_mode == "BY_NPC":
            self._refresh_npc_segments()
        else:
            self._refresh_map_segments()
        self.table_segments.selectRow(row)

    def _on_stand_still_clicked(self):
        """Configura el tramo como estático (NPC quieto sin desplazamiento, num_points = 0)."""
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row >= len(self.current_segments):
            return

        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        ax, ay = wp.spawn_x, wp.spawn_y

        wp.dest_x = ax
        wp.dest_y = ay
        wp.path_nodes = [(ax, ay)]
        wp.is_edited = True
        wp.raw_bytes = None
        if hasattr(wp, 'node_delays'): wp.node_delays.clear()
        if hasattr(wp, 'node_speeds'): wp.node_speeds.clear()
        if hasattr(wp, 'node_facings'): wp.node_facings.clear()

        self._updating_ui = True
        self.spin_bx.setValue(ax)
        self.spin_by.setValue(ay)
        self.spin_bx.setEnabled(True)
        self.spin_by.setEnabled(True)
        self.rb_target_b.setEnabled(True)
        self._updating_ui = False

        seg["bx"] = ax
        seg["by"] = ay
        seg["path_nodes"] = list(wp.path_nodes)
        seg["is_loop"] = False
        seg["dist"] = 0

        self._populate_inflection_combo(wp)
        self._on_auto_path_change(force_recalc=False)
        self.status_bar.showMessage(tr("rut_st_stand_still", self.lang), 3500)

    def _on_canvas_point_clicked(self, x: int, y: int):
        """Asigna la coordenada del clic a Inicio (A), Destino (B) o Inflexión (C) y auto-ajusta la malla de caminata."""
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row >= len(self.current_segments):
            return

        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        # Ajustar automáticamente al tile caminable más cercano en la matriz de colisión
        if hasattr(self.route_canvas, "pathfinder") and self.route_canvas.pathfinder:
            grid = self.route_canvas.pathfinder.get_map_grid(seg["map_id"])
            if grid:
                tx, ty = self.route_canvas.pathfinder.snap_to_walkable(grid, x, y)
                x, y = tx * 8 + 4, ty * 8 + 4

        if is_loop:
            if self.rb_target_a.isChecked() or self.rb_target_b.isChecked():
                # Trasladar el circuito completo al nuevo punto de origen
                old_ax, old_ay = wp.spawn_x, wp.spawn_y
                dx = x - old_ax
                dy = y - old_ay
                self._updating_ui = True
                self.spin_ax.setValue(x)
                self.spin_ay.setValue(y)
                self.spin_bx.setValue(x)
                self.spin_by.setValue(y)
                self._updating_ui = False
                wp.path_nodes = [(nx + dx, ny + dy) for nx, ny in wp.path_nodes]
                wp.path_nodes[0] = (x, y)
                wp.path_nodes[-1] = (x, y)
                wp.spawn_x, wp.spawn_y = x, y
                wp.dest_x, wp.dest_y = x, y
                wp.is_edited = True
                wp.raw_bytes = None
                seg["ax"], seg["ay"] = x, y
                seg["bx"], seg["by"] = x, y
                seg["path_nodes"] = list(wp.path_nodes)
                seg["is_loop"] = True
                self._populate_inflection_combo(wp)
                self._on_auto_path_change(force_recalc=False)
                self.status_bar.showMessage(tr("rut_st_loop_moved", self.lang).format(x=x, y=y), 3500)
                return
            else:
                # Inflexión (C) en bucle: insertar antes del cierre del bucle
                insert_idx = max(1, len(wp.path_nodes) - 1)
                wp.path_nodes.insert(insert_idx, (x, y))
                wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
                if wp.path_nodes[0] != wp.path_nodes[-1]:
                    wp.path_nodes.append(wp.path_nodes[0])
                wp.dest_x, wp.dest_y = wp.path_nodes[0]
                wp.is_edited = True
                wp.raw_bytes = None
                seg["path_nodes"] = list(wp.path_nodes)
                seg["is_loop"] = True
                self._populate_inflection_combo(wp, insert_idx)
                self._on_auto_path_change(force_recalc=False)
                self.status_bar.showMessage(tr("rut_st_loop_point_added", self.lang).format(x=x, y=y), 3500)
                return

        # Ruta lineal normal (no bucle)
        if self.rb_target_a.isChecked():
            target_name = tr("rt_target_a", self.lang)
            self.spin_ax.setValue(x)
            self.spin_ay.setValue(y)
        elif self.rb_target_b.isChecked():
            target_name = tr("rt_target_b", self.lang)
            self.spin_bx.setValue(x)
            self.spin_by.setValue(y)
        else:
            # Inflexión (C)
            target_name = tr("rt_target_inflection", self.lang)
            if len(wp.path_nodes) >= 2:
                insert_idx = len(wp.path_nodes) - 1
                wp.path_nodes.insert(insert_idx, (x, y))
            else:
                wp.path_nodes.append((x, y))
                insert_idx = len(wp.path_nodes) - 1
            wp.path_nodes = ensure_orthogonal_path(wp.path_nodes)
            wp.is_edited = True
            wp.raw_bytes = None
            seg["path_nodes"] = list(wp.path_nodes)
            self._populate_inflection_combo(wp, insert_idx)
            self._on_auto_path_change(force_recalc=False)

        self.status_bar.showMessage(
            tr("rut_st_walkable_set", self.lang).format(x=x, y=y, target=target_name), 3500
        )

    def _on_auto_path_change(self, force_recalc: bool = False):
        """
        Sincroniza en tiempo real los nodos de la ruta ortogonal AWSD,
        preservando puntos de inflexión manuales y manteniendo invariantes los circuitos en bucle.
        """
        if getattr(self, "_updating_ui", False):
            return

        rows = self.table_segments.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        if row >= len(self.current_segments):
            return

        seg = self.current_segments[row]
        wp = seg["wp_ref"]

        ax = self.spin_ax.value()
        ay = self.spin_ay.value()
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if is_loop:
            # En rutas en bucle, B siempre equivale a A
            bx, by = ax, ay
            self.spin_bx.blockSignals(True)
            self.spin_by.blockSignals(True)
            self.spin_bx.setValue(ax)
            self.spin_by.setValue(ay)
            self.spin_bx.blockSignals(False)
            self.spin_by.blockSignals(False)

            if len(wp.path_nodes) > 2:
                dx = ax - wp.path_nodes[0][0]
                dy = ay - wp.path_nodes[0][1]
                if dx != 0 or dy != 0:
                    nodes = [(nx + dx, ny + dy) for nx, ny in wp.path_nodes]
                    nodes[0] = (ax, ay)
                    nodes[-1] = (ax, ay)
                else:
                    existing_mid = wp.path_nodes[1:-1]
                    candidate = [(ax, ay)] + existing_mid + [(ax, ay)]
                    nodes = ensure_orthogonal_path(candidate)
                    if nodes[0] != nodes[-1]:
                        nodes.append(nodes[0])
            else:
                nodes = [(ax, ay), (ax + 24, ay), (ax + 24, ay + 24), (ax, ay + 24), (ax, ay)]
        else:
            bx = self.spin_bx.value()
            by = self.spin_by.value()

            # Recalcular ruta ortogonal AWSD respetando puntos de inflexión manuales
            if force_recalc or not wp.path_nodes or len(wp.path_nodes) <= 2:
                if (ax, ay) != (bx, by):
                    nodes = self.route_canvas.get_orthogonal_nodes(wp.map_id, ax, ay, bx, by)
                else:
                    nodes = [(ax, ay)]
            else:
                # Preservar los puntos de inflexión intermedios ya existentes
                existing_mid = wp.path_nodes[1:-1]
                candidate_nodes = [(ax, ay)] + existing_mid + [(bx, by)]
                nodes = ensure_orthogonal_path(candidate_nodes)

        wp.spawn_x = ax
        wp.spawn_y = ay
        wp.dest_x = bx
        wp.dest_y = by
        wp.path_nodes = nodes
        wp.is_edited = True
        wp.raw_bytes = None
        wp.spawn_dir = self.combo_dir.currentData()
        wp.time_val = self.spin_hour.value() * 60 + self.spin_minute.value()

        # Comprobar nuevamente condición de bucle
        is_loop = is_loop or (len(nodes) > 1 and nodes[0] == nodes[-1])

        # Distancia Manhattan real sobre nodos
        if len(nodes) > 1:
            dist = sum(
                abs(nodes[k][0] - nodes[k - 1][0]) + abs(nodes[k][1] - nodes[k - 1][1])
                for k in range(1, len(nodes))
            )
        else:
            dist = abs(bx - ax) + abs(by - ay)

        delay_val = self.spin_delay.value()
        speed_val = self.combo_speed.currentData() or 1.0

        # Actualizar estructura del segmento en memoria
        seg["ax"] = ax
        seg["ay"] = ay
        seg["bx"] = bx
        seg["by"] = by
        seg["dist"] = dist
        seg["time_val"] = wp.time_val
        seg["time_str"] = wp.time_to_str()
        seg["delay_val"] = delay_val
        seg["delay_str"] = f"{delay_val}m"
        seg["speed_val"] = speed_val
        seg["speed_str"] = f"{speed_val:.1f}x"
        seg["dir"] = wp.spawn_dir
        seg["path_nodes"] = list(nodes)
        seg["is_loop"] = is_loop

        # Actualizar fila de la tabla sin perder selección
        self.table_segments.blockSignals(True)
        it_lbl = self.table_segments.item(row, 0)
        if it_lbl:
            loop_badge = f" [{tr('rut_loop', self.lang)}]" if is_loop else ""
            it_lbl.setText(f"#{row+1}{loop_badge}")
        it_a = self.table_segments.item(row, 3)
        if it_a: it_a.setText(f"({ax}, {ay})")
        it_b = self.table_segments.item(row, 4)
        if it_b:
            if is_loop:
                num_legs = max(1, len(nodes) - 1)
                it_b.setText(f"({bx}, {by})")
                it_b.setToolTip(tr("rut_loop_tip", self.lang).format(n=num_legs))
                it_b.setForeground(QColor(color("accent")))
            else:
                it_b.setText(f"({bx}, {by})")
                it_b.setForeground(QColor(color("text")))
        it_dist = self.table_segments.item(row, 5)
        if it_dist: it_dist.setText(f"{dist} px")
        it_spd = self.table_segments.item(row, 6)
        if it_spd: it_spd.setText(f"{speed_val:.1f}x")
        it_delay = self.table_segments.item(row, 7)
        if it_delay: it_delay.setText(f"{delay_val}m")
        it_time = self.table_segments.item(row, 8)
        if it_time: it_time.setText(wp.time_to_str())
        self.table_segments.blockSignals(False)

        # Actualizar visualización en tiempo real en el lienzo
        self.route_canvas.set_route_segments(self.current_segments, highlight_id=seg["id"])
        self.macro_view.set_active_orchestrated_segments(self.current_segments, highlight_id=seg["id"])

        if is_loop:
            num_legs = max(1, len(nodes) - 1)
            self.lbl_auto_status.setText(tr("rut_loop_active", self.lang).format(n=num_legs))
            style(self.lbl_auto_status, "QLabel {{ color: {accent}; font-size: 10px; font-weight: bold; padding-top: 2px; }}")
            self.btn_toggle_loop.setText(tr("rut_open_loop", self.lang))
        else:
            self.lbl_auto_status.setText(tr("rut_nodes_synced", self.lang).format(n=len(nodes)))
            style(self.lbl_auto_status, "QLabel {{ color: {success}; font-size: 10px; font-weight: bold; padding-top: 2px; }}")
            self.btn_toggle_loop.setText(tr("rut_close_loop", self.lang))

    def _on_snap_to_walkable_clicked(self):
        """Ajusta las coordenadas A y B directamente a los tiles transitables de la ROM."""
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_segments:
            return
        row = rows[0].row()
        seg = self.current_segments[row]
        wp = seg["wp_ref"]
        is_loop = seg.get("is_loop", False) or (len(wp.path_nodes) > 1 and wp.path_nodes[0] == wp.path_nodes[-1])

        if hasattr(self.route_canvas, "pathfinder") and self.route_canvas.pathfinder:
            grid = self.route_canvas.pathfinder.get_map_grid(seg["map_id"])
            if grid:
                if is_loop:
                    tax, tay = self.route_canvas.pathfinder.snap_to_walkable(grid, self.spin_ax.value(), self.spin_ay.value())
                    new_ax, new_ay = tax * 8 + 4, tay * 8 + 4
                    dx = new_ax - wp.spawn_x
                    dy = new_ay - wp.spawn_y
                    wp.path_nodes = [(nx + dx, ny + dy) for nx, ny in wp.path_nodes]
                    wp.path_nodes[0] = (new_ax, new_ay)
                    wp.path_nodes[-1] = (new_ax, new_ay)
                    wp.spawn_x, wp.spawn_y = new_ax, new_ay
                    wp.dest_x, wp.dest_y = new_ax, new_ay
                    wp.is_edited = True
                    wp.raw_bytes = None
                    self._updating_ui = True
                    self.spin_ax.setValue(new_ax)
                    self.spin_ay.setValue(new_ay)
                    self.spin_bx.setValue(new_ax)
                    self.spin_by.setValue(new_ay)
                    self._updating_ui = False
                    seg["ax"], seg["ay"] = new_ax, new_ay
                    seg["bx"], seg["by"] = new_ax, new_ay
                    seg["path_nodes"] = list(wp.path_nodes)
                    seg["is_loop"] = True
                    self._populate_inflection_combo(wp)
                    self._on_auto_path_change(force_recalc=False)
                    self.status_bar.showMessage(tr("rut_st_loop_snapped", self.lang), 3000)
                    return

                tax, tay = self.route_canvas.pathfinder.snap_to_walkable(grid, self.spin_ax.value(), self.spin_ay.value())
                tbx, tby = self.route_canvas.pathfinder.snap_to_walkable(grid, self.spin_bx.value(), self.spin_by.value())
                self.spin_ax.setValue(tax * 8 + 4)
                self.spin_ay.setValue(tay * 8 + 4)
                self.spin_bx.setValue(tbx * 8 + 4)
                self.spin_by.setValue(tby * 8 + 4)
                self.status_bar.showMessage(tr("rut_st_ab_snapped", self.lang), 3000)

    def _on_apply_segment_vars(self):
        """Compatibilidad: invoca el auto-ajuste de ruta en tiempo real."""
        self._on_auto_path_change()

    def _on_calc_route_clicked(self):
        """Compatibilidad: invoca el recálculo A* ortogonal."""
        self._on_auto_path_change()

    def _on_add_waypoint(self):
        if not self.current_schedule:
            QMessageBox.warning(self, tr("rt_notice", self.lang), tr("rt_select_schedule_prompt", self.lang))
            return

        last_wp = self.current_schedule.waypoints[-1] if self.current_schedule.waypoints else None
        next_time = (last_wp.time_val + 60) if last_wp else 360
        
        # Si el último hito es un despawn (mapa 0x34 o coords 0,0), usar el mapa actualmente en pantalla
        if last_wp and (last_wp.map_id & 0xFF) != 0x34 and (last_wp.spawn_x > 0 or last_wp.spawn_y > 0):
            next_map = last_wp.map_id & 0xFF
            next_x = last_wp.spawn_x + 16
            next_y = last_wp.spawn_y + 16
        else:
            next_map = self.route_canvas.current_map_id if self.route_canvas.current_map_id is not None else 0x02
            next_x = 160
            next_y = 160

        new_wp = RoutineWaypoint(
            time_val=min(1439, next_time),
            spawn_dir=DIR_DOWN,
            spawn_x=next_x,
            spawn_y=next_y,
            map_id=next_map
        )
        self.current_schedule.waypoints.append(new_wp)
        self._refresh_npc_segments()
        self.table_segments.selectRow(len(self.current_schedule.waypoints) - 1)

    def _on_delete_waypoint(self):
        rows = self.table_segments.selectionModel().selectedRows()
        if not rows or not self.current_schedule:
            return
        row = rows[0].row()
        del self.current_schedule.waypoints[row]
        self._refresh_npc_segments()

    def _on_inject_rom_clicked(self):
        if not self.current_npc:
            return

        reply = QMessageBox.question(
            self, tr("rut_confirm_inject_title", self.lang),
            tr("rut_confirm_inject", self.lang).format(name=self.current_npc.name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        ok, msg = RoutineCodec.reinject_npc_to_project(self.project, self.current_npc.npc_id, self.current_npc)
        if ok:
            QMessageBox.information(self, tr("rt_success", self.lang), msg)
        else:
            QMessageBox.critical(self, tr("rt_error", self.lang), msg)

    def _on_export_json(self):
        if not self.current_npc:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("rut_dlg_export", self.lang).format(name=self.current_npc.name),
            f"{self.current_npc.name}_schedules.json", tr("rut_filter_json", self.lang)
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.current_npc.to_dict(), f, indent=2, ensure_ascii=False)
            QMessageBox.information(
                self, tr("rut_saved_title", self.lang), tr("rut_exported_to", self.lang).format(path=path)
            )

    def _on_toggle_connect_mode(self, checked: bool):
        self.macro_view.set_connect_mode(checked)
        if checked:
            self.status_bar.showMessage(tr("rut_st_connect_mode", self.lang))
        else:
            self.status_bar.showMessage(tr("rut_st_nav_mode", self.lang))

    def _on_connection_created_signal(self, cid, f_m, f_w, t_m, t_w):
        self.act_connect.setChecked(False)
        self.macro_view.set_connect_mode(False)
        self.status_bar.showMessage(tr("rut_st_connected", self.lang).format(id=cid))

    def _on_save_topology(self):
        self.world_graph.save_to_json(self.default_graph_path)
        QMessageBox.information(
            self, tr("rut_topo_saved_title", self.lang),
            tr("rut_topo_saved_msg", self.lang).format(
                path=self.default_graph_path,
                nodes=len(self.world_graph.nodes),
                conns=len(self.world_graph.connections),
            ),
        )

    def _on_reload_topology(self):
        self.world_graph = WorldGraph.load_from_json(self.default_graph_path)
        self.macro_view.world_graph = self.world_graph
        self.macro_view.rebuild_scene()
        self._populate_filter_maps()
        if self.current_mode == "BY_NPC":
            self._refresh_npc_segments()
        else:
            self._refresh_map_segments()
        self.status_bar.showMessage(tr("rut_st_topo_reloaded", self.lang))
