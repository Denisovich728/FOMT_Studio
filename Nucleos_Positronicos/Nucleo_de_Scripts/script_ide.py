# ============================================================
# FOMT Studio - Suite de Ingeniería Inversa (v4.0.0)
# "The Greatest Show - Final Release"
# Desarrollado por: Denisovich728
# ============================================================
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit, QTextEdit, QLineEdit,
    QPushButton, QLabel, QSplitter, QListWidget, QListWidgetItem,
    QCompleter, QCheckBox, QApplication, QMessageBox
)
from PyQt6.QtGui import QSyntaxHighlighter, QTextCharFormat, QColor, QFont, QFontDatabase, QPainter, QTextFormat, QTextCursor
from PyQt6.QtCore import Qt, QRect, QSize, QStringListModel, QThread, pyqtSignal, QSortFilterProxyModel

from Consola_de_Comando.themes import active_theme_name, color, get_highlighter_colors, style
from Consola_de_Comando.i18n import t as _t, tr

from Nucleos_Positronicos.Nucleo_de_Scripts.SlipSpace_Script_Engine.compiler.lexer import Lexer
from Nucleos_Positronicos.Nucleo_de_Scripts.SlipSpace_Script_Engine.compiler.parser import Parser, ParseError
from Nucleos_Positronicos.Nucleo_de_Scripts.SlipSpace_Script_Engine.compiler.emitter import ConstScope

import re
import json
import os
import sys
from Banco_de_Datos.Utilidades.rutas import get_resource_path, get_data_path

class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.code_editor = editor

    def sizeHint(self):
        return QSize(self.code_editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.code_editor.line_number_area_paint_event(event)

class CodeMinimap(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        
        # Super small font for minimap effect
        font = QFont("Courier New", 2)
        self.setFont(font)
        
        style(
            self,
            "QPlainTextEdit {{ background-color: {surface}; border: none; border-left: 1px solid {border}; color: {muted}; }}",
        )
        self.setFixedWidth(120)
        self.setMouseTracking(True)
        
    def mousePressEvent(self, event):
        # Allow clicking minimap to scroll main editor (simplificado)
        pass

class CodeEditor(QPlainTextEdit):
    scriptClicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setMouseTracking(True)
        self.line_number_area = LineNumberArea(self)

        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)

        self.update_line_number_area_width(0)
        self._completer = None
        self._base_completer_model = None
        self.error_lines = {} # Line number -> Error message
        
        # Timer for background parsing (Smart Suggestions)
        from PyQt6.QtCore import QTimer
        self.parse_timer = QTimer()
        self.parse_timer.setSingleShot(True)
        self.parse_timer.timeout.connect(self.run_background_check)
        self.textChanged.connect(lambda: self.parse_timer.start(800))
        
    def closeEvent(self, event):
        if hasattr(self, 'parse_timer'):
            try:
                self.parse_timer.stop()
            except Exception:
                pass
        super().closeEvent(event)

    def run_background_check(self):
        """Analiza el código en segundo plano para detectar errores y patrones."""
        if not self.isVisible():
            return
        code = self.toPlainText()
        self.error_lines.clear()
        
        try:
            lex = Lexer(code)
            par = Parser(lex)
            # Solo intentamos parsear para ver si hay errores de sintaxis
            scope = ConstScope()
            par.parse_program(scope, allow_scripts=True)
        except ParseError as e:
            # Los errores de línea en el parser son 1-based
            self.error_lines[e.line - 1] = str(e)
        except Exception:
            pass
            
        try:
            self.viewport().update()
        except Exception:
            pass

    def setCompleter(self, completer):
        if self._completer:
            self._completer.activated.disconnect()
        self._completer = completer
        if not self._completer:
            self._base_completer_model = None
            return
        self._base_completer_model = self._completer.model()
        self._completer.setWidget(self)
        self._completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.activated.connect(self.insertCompletion)

    def completer(self):
        return self._completer

    def mouseMoveEvent(self, event):
        """Muestra un preview del mensaje al pasar el mouse sobre un ID de mensaje."""
        cursor = self.cursorForPosition(event.pos())
        cursor.select(QTextCursor.SelectionType.WordUnderCursor)
        word = cursor.selectedText()
        
        # Hyperlink detection for scripts
        modifiers = QApplication.keyboardModifiers()
        if modifiers == Qt.KeyboardModifier.ControlModifier:
            line = cursor.block().text()
            # Detectar si estamos sobre el argumento de Call, Jump o Execute_Script
            script_match = re.search(r'(?:Call|Jump|Execute_Script|Execute_Movement)\s*\(\s*"?([a-zA-Z0-9_]+)"?', line)
            if script_match:
                # Verificar si el cursor está dentro del rango del nombre del script
                start_idx = line.find(script_match.group(1))
                end_idx = start_idx + len(script_match.group(1))
                pos_in_line = cursor.positionInBlock()
                
                if start_idx <= pos_in_line <= end_idx:
                    self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                    from PyQt6.QtWidgets import QToolTip
                    QToolTip.showText(self.mapToGlobal(event.pos()), _t("ide_tip_follow", ref=script_match.group(1)), self)
                    return
        
        self.viewport().setCursor(Qt.CursorShape.IBeamCursor)

        if word.startswith("0x") or word.isdigit() or word.startswith("MESSAGE_"):
            # Buscar si el ID corresponde a un MESSAGE_X definido arriba
            msg_id = None
            if word.startswith("MESSAGE_"):
                msg_id = word.replace("MESSAGE_", "")
            else:
                # Ver si está dentro de una llamada a Talk/Print Message
                line = cursor.block().text()
                if "Message" in line or "Talk" in line or "Print" in line:
                    msg_id = word
            
            if msg_id:
                content = self.find_message_content(msg_id)
                if content:
                    from PyQt6.QtWidgets import QToolTip
                    QToolTip.showText(self.mapToGlobal(event.pos()), _t("ide_tip_msg_content", content=content), self)
                    return
        
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            modifiers = event.modifiers()
            if modifiers == Qt.KeyboardModifier.ControlModifier:
                cursor = self.cursorForPosition(event.pos())
                line = cursor.block().text()
                script_match = re.search(r'(?:Call|Jump|Execute_Script|Execute_Movement)\s*\(\s*"?([a-zA-Z0-9_]+)"?', line)
                if script_match:
                    start_idx = line.find(script_match.group(1))
                    end_idx = start_idx + len(script_match.group(1))
                    pos_in_line = cursor.positionInBlock()
                    
                    if start_idx <= pos_in_line <= end_idx:
                        ref = script_match.group(1)
                        # Convert Hex to Dec if it's a hex string
                        if ref.startswith("0x"):
                            try: 
                                dec_val = int(ref, 16)
                                ref = str(dec_val)
                            except: pass
                        self.scriptClicked.emit(ref)
                        return
        
        super().mousePressEvent(event)

    def find_message_content(self, msg_id):
        """Busca la definición de MESSAGE_X en el texto del editor."""
        text = self.toPlainText()
        # Limpiar prefijo 0x si existe para normalizar
        search_id = msg_id.replace("0x", "").lstrip("0")
        if not search_id: search_id = "0"
        
        import re
        # Buscar const MESSAGE_X = "..."
        # Soportamos tanto decimal como hex en la definición
        pattern = re.compile(rf'const\s+MESSAGE_(?:0x)?0*{search_id}\b\s*=\s*"(.*?)(?<!\\)"', re.IGNORECASE | re.DOTALL)
        match = pattern.search(text)
        if match:
            return match.group(1).replace("\\n", "<br>").replace("\\BRK", "<hr>").replace("\\WAIT_CLICK", " [CLICK]")
        return None

    def insertCompletion(self, completion):
        if self._completer.widget() is not self:
            return
        tc = self.textCursor()
        prefix = self._completer.completionPrefix()
        tc.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(prefix))
        
        # Lógica de Snippets (Plantillas)
        snippets = {
            "if": "if () {\n    \n}",
            "for": "for (var i = 0; i < 10; ++i) {\n    \n}",
            "switch": "switch () {\n    case 0:\n        break;\n}",
            "script": "script ID Name {\n    \n}"
        }
        
        # Obtener el tipo de sugerencia y los argumentos desde el modelo
        index = self._completer.completionModel().index(self._completer.popup().currentIndex().row(), 0)
        item_type = index.data(Qt.ItemDataRole.UserRole)
        args_hint = index.data(Qt.ItemDataRole.UserRole + 1) or ""
        
        if completion in snippets:
            tc.insertText(snippets[completion])
            if completion in ("if", "switch"):
                tc.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, len(snippets[completion]) - 4)
        elif item_type == "cmd": 
            # Es un comando de la librería, añadimos estructura de función con pistas de argumentos
            full_text = f"{completion}({args_hint})"
            tc.insertText(full_text)
            
            # Seleccionar los argumentos para que el usuario pueda escribir encima inmediatamente
            if args_hint:
                # El cursor está al final del texto insertado. 
                # Retrocedemos la longitud de args_hint + 1 (el paréntesis de cierre)
                tc.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.MoveAnchor, 1)
                tc.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(args_hint))
        elif item_type in ("item", "food", "tool", "npc", "candidate", "anim", "npc_routine", "map", "season", "weather", "facing"):
            # Insertar con comillas automáticamente si no las tiene ya
            current_text = tc.block().text()
            cursor_pos = tc.positionInBlock()
            
            # Ver si ya hay una comilla antes o después para evitar duplicados
            has_quote_before = cursor_pos > 0 and current_text[cursor_pos-1] == '"'
            # (El prefijo ya fue borrado, así que miramos justo antes)
            

            inserted_text = f'"{completion}"'
            if has_quote_before:
                inserted_text = f'{completion}"' # Solo cerrar si ya se abrió manual
            
            tc.insertText(inserted_text)
        else:
            # Palabra clave, ID de retrato o texto normal
            tc.insertText(completion)
            
        self.setTextCursor(tc)

    def textUnderCursor(self):
        tc = self.textCursor()
        pos = tc.position()
        tc.movePosition(QTextCursor.MoveOperation.StartOfWord, QTextCursor.MoveMode.KeepAnchor)
        word = tc.selectedText()
        
        full_tc = self.textCursor()
        full_tc.movePosition(QTextCursor.MoveOperation.StartOfLine, QTextCursor.MoveMode.KeepAnchor)
        line = full_tc.selectedText()
        
        match = re.search(r'([\\a-zA-Z0-9_]+)$', line)
        if match:
            return match.group(1)
            
        return word

    def focusInEvent(self, e):
        if self._completer:
            self._completer.setWidget(self)
        super().focusInEvent(e)

    def keyPressEvent(self, event):
        # Trigger Smart Suggestions on Enter if line is empty or just started
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            super().keyPressEvent(event)
            smart = self.get_smart_suggestions()
            if smart and self._completer:
                # Actualizar el completer con las sugerencias inteligentes si no hay texto
                from PyQt6.QtCore import QStringListModel
                model = QStringListModel(smart)
                self._completer.setModel(model)
                self._completer.setCompletionPrefix("")
                cr = self.cursorRect()
                self._completer.complete(cr)
            
            # Auto-identación básica tras el enter original
            cursor = self.textCursor()
            line = cursor.block().previous().text()
            indent = ""
            for char in line:
                if char.isspace(): indent += char
                else: break
            
            # Si la línea anterior termina en '{', añadir un nivel más
            if line.strip().endswith("{"):
                indent += "    "
            
            self.insertPlainText(indent)
            return

        if self._completer and self._completer.popup().isVisible():
            if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Tab, Qt.Key.Key_Escape, Qt.Key.Key_Backtab):
                event.ignore()
                return

        # Atajo manual: Ctrl + Espacio para autocompletado
        isManualTrigger = (event.modifiers() & Qt.KeyboardModifier.ControlModifier) and event.key() == Qt.Key.Key_Space
        
        if not isManualTrigger:
            super().keyPressEvent(event)

        if not self._completer:
            return

        if not isinstance(self._completer.model(), QSortFilterProxyModel):
            if getattr(self, "_base_completer_model", None) is not None:
                self._completer.setModel(self._base_completer_model)

        completionPrefix = self.textUnderCursor()
        
        if not isManualTrigger and (not event.text() or len(completionPrefix) < 1):
            self._completer.popup().hide()
            return

        # Actualizar contexto según la línea
        line_text = self.textCursor().block().text()
        self.update_completer_context(line_text)

        # Detección de contexto y filtrado dinámico
        tc = self.textCursor()
        # Capturamos la línea hasta la posición del cursor
        tc.movePosition(QTextCursor.MoveOperation.StartOfLine, QTextCursor.MoveMode.KeepAnchor)
        line_text = tc.selectedText()
        
        self.update_completer_context(line_text)

        # No disparar si se presionan modificadores solos
        ctrlOrShift = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        if not isManualTrigger and ctrlOrShift and not event.text():
            return

        # Detección de contexto
        tc = self.textCursor()
        tc.movePosition(QTextCursor.MoveOperation.StartOfLine, QTextCursor.MoveMode.KeepAnchor)
        line_text = tc.selectedText()
        
        completionPrefix = self.textUnderCursor()

        # Si no hay prefijo o se presionó una tecla de borrado, ocultar y salir
        isCaseTrigger = bool(re.search(r'^\s*case\s*"?\s*$', line_text))
        if not isManualTrigger and not isCaseTrigger and (not completionPrefix or event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)):
            self._completer.popup().hide()
            return

        # Actualizar el prefijo y disparar
        if completionPrefix != self._completer.completionPrefix():
            self._completer.setCompletionPrefix(completionPrefix)
            self._completer.popup().setCurrentIndex(self._completer.completionModel().index(0, 0))

        cr = self.cursorRect()
        cr.setWidth(self._completer.popup().sizeHintForColumn(0)
                    + self._completer.popup().verticalScrollBar().sizeHint().width())
        self._completer.complete(cr)

    def get_smart_suggestions(self) -> list:
        """Predice el siguiente comando basado en el contexto de las últimas líneas."""
        cursor = self.textCursor()
        current_line = cursor.block().text().strip()
        
        # Retroceder una línea para ver qué hizo el usuario
        prev_block = cursor.block().previous()
        prev_line = prev_block.text().strip() if prev_block.isValid() else ""
        
        suggestions = []
        
        # Patrón 1: Si movió una entidad, probablemente quiera cambiar su orientación o animación
        if "SetEntityPosition" in prev_line or "EntityMoveTo" in prev_line:
            # Extraer el nombre de la entidad (primer argumento)
            match = re.search(r'\(([^,]+)', prev_line)
            entity = match.group(1).strip() if match else "Player"
            suggestions.append(f"SetEntityFacing({entity}, 0); // Orientar")
            suggestions.append(f"SetEntityAnim({entity}, \"Idle\"); // Animar")
            
        # Patrón 2: Si mostró un mensaje, quizás quiera un delay o una opción
        if "TalkMessage" in prev_line or "Print_Message" in prev_line:
            suggestions.append("Make_Delay(60); // Esperar 1s")
            suggestions.append("Show_Option_Window(0x01, \"Si\", \"No\");")

        # Patrón 3: Si está dentro de un script y no ha puesto nada, sugerir cabecera común
        if "script" in current_line and "{" in current_line:
            suggestions.append("    Fade_Out(1, 0x00, 0x00, 0x00);")
            
        return suggestions

    def get_enclosing_switch_expr(self) -> str:
        """Busca hacia atrás desde la línea actual la expresión del switch que contiene este bloque."""
        cursor = self.textCursor()
        block = cursor.block()
        brace_depth = 0

        current_text = cursor.block().text()[:cursor.positionInBlock()]
        for ch in reversed(current_text):
            if ch == '}':
                brace_depth += 1
            elif ch == '{':
                brace_depth -= 1

        prev_block = block.previous()
        while prev_block.isValid():
            text = prev_block.text()
            for ch in reversed(text):
                if ch == '}':
                    brace_depth += 1
                elif ch == '{':
                    if brace_depth > 0:
                        brace_depth -= 1
                    else:
                        sw = self._extract_switch_expr(text)
                        if sw:
                            return sw
                        p2 = prev_block.previous()
                        if p2.isValid():
                            sw2 = self._extract_switch_expr(p2.text())
                            if sw2:
                                return sw2
                        return ""
            prev_block = prev_block.previous()
        return ""

    @staticmethod
    def _extract_switch_expr(text: str) -> str:
        m = re.search(r'switch\s*\(', text)
        if not m:
            return ""
        start = m.end()
        paren_depth = 1
        for i in range(start, len(text)):
            if text[i] == '(':
                paren_depth += 1
            elif text[i] == ')':
                paren_depth -= 1
                if paren_depth == 0:
                    return text[start:i].strip()
        return text[start:].strip()

    def update_completer_context(self, line_text):
        """Ajusta el filtro del completer según lo que se esté escribiendo."""
        if not self._completer:
            return

        if not isinstance(self._completer.model(), QSortFilterProxyModel):
            if getattr(self, "_base_completer_model", None) is not None:
                self._completer.setModel(self._base_completer_model)
            else:
                return

        proxy = self._completer.model()
        if not isinstance(proxy, QSortFilterProxyModel):
            return

        # Reset filter
        filter_type = None

        # Detección de case dentro de un switch
        if re.search(r'^\s*case\s*"?\s*[^:]*$', line_text):
            sw_expr = self.get_enclosing_switch_expr()
            if "GetEntityLocation" in sw_expr or "Get_Entity_Location" in sw_expr:
                filter_type = "map"
            elif "Season" in sw_expr or "season" in sw_expr:
                filter_type = "season"
            elif "Weather" in sw_expr or "weather" in sw_expr:
                filter_type = "weather"
            elif "Facing" in sw_expr or "facing" in sw_expr:
                filter_type = "facing"
            elif any(w in sw_expr for w in ("Item", "Food", "Tool", "HasItem")):
                filter_type = "item|food|tool"
            else:
                filter_type = "map|item|food|tool"
        # Give_Item( ...
        elif re.search(r'Give_Item\(\s*[^,)]*$', line_text):
            filter_type = "item"
        # Funciones de entidades y personajes que toman un NPC ID como primer argumento
        elif re.search(r'(Set_Name_Window|Give_Friendship_Points|Free_Event_Entity|SetEntityPosition|GetEntityX|GetEntityY|SetEntityFacing|GetEntityFacing|Despawn_Entity|Is_NPC_Birthday|Chek_Friendship_Points|Has_NPC_Talked_Today|Has_NPC_Talked_Today_2|Kill_NPC|Execute_Movement|Hide_Entity|GetEntityLocation|Wait_For_Animation|Has_Met_NPC|Has_Spoken_To_NPC_Today|Routine_State_Override|Set_Vector_X|Set_Vector_Y|Show_Emote|Force_Entity_Move_To|Player_Hold_Entity|Initialize_Animal_Stats|Force_Entity_Seat_State|Warp_Entity_To_Map)\(\s*[^,)]*$', line_text):
            filter_type = "npc"
        # SetEntityAnim(entity, anim)
        elif re.search(r'SetEntityAnim\(\s*[^,)]*$', line_text):
            filter_type = "npc"
        elif re.search(r'SetEntityAnim\(\s*[^,)]+\s*,\s*[^,)]*$', line_text):
            filter_type = "anim"
        # Warp_Player(Farm, ...
        elif re.search(r'Warp_Player\(\s*[^,)]*$', line_text):
            filter_type = "map"
        # Set_Hearth_Anim( ...
        elif re.search(r'(Set_Hearth_Anim|Give_Love_Points|Chek_Love_Points)\(\s*[^,)]*$', line_text):
            filter_type = "candidate"
        # Give_Food( ...
        elif re.search(r'Give_Food\(\s*[^,)]*$', line_text):
            filter_type = "food"
        # Routine_State_Override(NPC, Routine_Name)
        # El segundo argumento es la rutina (sugiere NPCs con _Routine)
        elif re.search(r'Routine_State_Override\(\s*[^,)]+\s*,\s*[^,)]*$', line_text):
            filter_type = "npc_routine"

        # Give_Tool, Give_Tool_TBox, Give_Tool_Inventory, Give_Tool_In_Inventory, Animation_Tool_Give, Take_Tool
        # En FOMT, las semillas y otros variados se usan como herramientas, así que mostramos ambos.
        elif re.search(r'(Give_Tool(?:_TBox|_Inventory|_In_Inventory)?|An?imation_Tool_Give|Take_Tool|Check_Equped_Tool|Check_Tool_Inventory_Space|Check_Tool_TBox_Space)\(\s*[^,)]*$', line_text):
            filter_type = "tool|item"
        # Set_Portrait( ...
        elif re.search(r'Set_Portrait\(\s*[^,)]*$', line_text):
            filter_type = "portrait"
        # Comparaciones con GetEntityLocation (que devuelve un Map ID)
        elif re.search(r'GetEntityLocation\(.*?\)\s*(==|!=|<=|>=|<|>)\s*[^,)]*$', line_text):
            filter_type = "map"
        
        if filter_type:
            # Filtramos el modelo para que solo muestre el tipo detectado
            # Usamos un rol personalizado (UserRole) para el filtrado por tipo
            proxy.setFilterRole(Qt.ItemDataRole.UserRole)
            proxy.setFilterRegularExpression(filter_type)
        else:
            # Modo general: Comandos y palabras clave
            # IMPORTANTE: Si no hay paréntesis abierto, mostramos comandos y KWs.
            # Si hay un paréntesis abierto pero no es uno de los especiales, quizá nada o todo.
            if "(" in line_text and not line_text.endswith("("):
                 # Estamos dentro de argumentos de una función genérica
                 proxy.setFilterFixedString("___NONE___") # Ocultar todo si no es especial? 
                 # O mejor dejamos que muestre todo por si acaso.
            else:
                # Mostrar comandos y keywords por defecto
                proxy.setFilterRole(Qt.ItemDataRole.UserRole)
                # Filtro complejo: "cmd|kw" (Regex)
                proxy.setFilterRegularExpression("cmd|kw")

    def line_number_area_width(self):
        digits = 1
        max_v = max(1, self.blockCount())
        while max_v >= 10:
            max_v //= 10
            digits += 1
        space = 3 + self.fontMetrics().horizontalAdvance('9') * digits
        return space

    def update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())

        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height()))

    def highlight_current_line(self):
        selection = QTextEdit.ExtraSelection()
        line_color = QColor(color("surface_alt"))
        selection.format.setBackground(line_color)
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])

    def line_number_area_paint_event(self, event):
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor(color("surface")))

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())

        muted_color = QColor(color("muted"))
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                painter.setPen(muted_color)
                painter.drawText(0, top, self.line_number_area.width() - 2, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, number)

            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1

class FoMTHighlighter(QSyntaxHighlighter):
    def __init__(self, editor):
        super().__init__(editor.document())
        self.editor = editor
        self.highlighting_rules = []
        
        # Formato de Error (Subrayado ondulado rojo)
        self.error_format = QTextCharFormat()
        self.error_format.setUnderlineColor(QColor("#F44336"))
        self.error_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)

    def update_colors(self, theme_name):
        colors = get_highlighter_colors(theme_name)
        self.highlighting_rules = []
        
        command_format = QTextCharFormat()
        command_format.setForeground(QColor(colors["command"]))
        command_format.setFontWeight(QFont.Weight.Bold)
        commands = [
            "Call", "Jump", "Exit", "End", "Branch", "Option", 
            "Message", "TalkMessage", "FacePlayer", "SetEntity", 
            "PlaySound", "GiveItem", "HasItem", "IncVar", "DecVar",
            "ChangePortrait"
        ]
        for cmd in commands:
            pattern = re.compile(rf"\b{cmd}\b")
            self.highlighting_rules.append((pattern, command_format))
            
        var_format = QTextCharFormat()
        var_format.setForeground(QColor(colors["variable"]))
        var_pattern = re.compile(r"\bvar_\d+\b|\bunk_\w+\b|\bflag_\d+\b")
        self.highlighting_rules.append((var_pattern, var_format))
        
        string_format = QTextCharFormat()
        string_format.setForeground(QColor(colors["string"]))
        string_pattern = re.compile(r"\".*?\"")
        self.highlighting_rules.append((string_pattern, string_format))
        
        num_format = QTextCharFormat()
        num_format.setForeground(QColor(colors["number"]))
        num_pattern = re.compile(r"\b0x[A-Fa-f0-9]+\b|\b\d+\b")
        self.highlighting_rules.append((num_pattern, num_format))
        
        comment_format = QTextCharFormat()
        comment_format.setForeground(QColor(colors["comment"]))
        comment_format.setFontItalic(True)
        comment_pattern = re.compile(r"//[^\n]*")
        self.highlighting_rules.append((comment_pattern, comment_format))
        
        self.rehighlight()

    def highlightBlock(self, text):
        # 1. Aplicar reglas de resaltado estándar
        for pattern, fmt in self.highlighting_rules:
            for match in pattern.finditer(text):
                start, end = match.span()
                self.setFormat(start, end - start, fmt)
        
        # 2. Resaltar líneas con errores de sintaxis detectados por el parser en segundo plano
        block_num = self.currentBlock().blockNumber()
        if block_num in self.editor.error_lines:
            self.setFormat(0, len(text), self.error_format)


class ScriptIDEWidget(QWidget):
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.current_event_id = None
        self.last_offset = None
        self.mode = "script" # Modo por defecto
        self.lang = getattr(parent, 'current_lang', 'es') if parent else 'es'
        self.setup_ui()
        self._load_intellisense()
        
        # Propagar señal del editor
        self.editor.scriptClicked.connect(self.on_script_clicked)

    def on_script_clicked(self, script_ref):
        # Intentar determinar si es un ID o un nombre
        main_window = self.window()
        if hasattr(main_window, 'open_script_by_ref'):
            main_window.open_script_by_ref(script_ref)
        
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        # --- TOOLBAR SUPERIOR ---
        toolbar = QHBoxLayout()
        self.lbl_title = QLabel(f"<h3>{_t('ide_title')}</h3>")
        
        self.btn_new_event = QPushButton("+ " + _t("menu_new"))
        self.btn_new_event.setProperty("variant", "secondary")
        self.btn_new_event.clicked.connect(self.on_new_event_clicked)

        self.btn_flags = QPushButton(_t("ide_btn_flags"))
        self.btn_flags.setProperty("variant", "secondary")
        self.btn_flags.clicked.connect(self._open_memory_extend_dialog)

        self.btn_compile = QPushButton(_t('btn_compile_script'))
        self.btn_compile.setProperty("variant", "primary")
        self.btn_compile.clicked.connect(self.on_compile_clicked)

        self.btn_ai = QPushButton(_t("ide_btn_copilot"))
        self.btn_ai.setProperty("variant", "secondary")
        self.btn_ai.clicked.connect(self.on_ai_analyze)
        
        # Visibilidad inicial según configuración persistente
        main_win = self.window()
        is_active = getattr(main_win, 'ai_copilot_active', False)
        self.btn_ai.setVisible(is_active)
        
        toolbar.addWidget(self.lbl_title)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_new_event)
        toolbar.addWidget(self.btn_flags)
        toolbar.addWidget(self.btn_ai)
        toolbar.addWidget(self.btn_compile)
        layout.addLayout(toolbar)
        
        # --- BÚSQUEDA ---
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(_t("ide_search_placeholder"))
        self.search_input.returnPressed.connect(self.on_global_search)
        
        self.btn_search = QPushButton(_t("ide_btn_search"))
        self.btn_search.setMinimumWidth(80)
        self.btn_search.clicked.connect(self.on_global_search)
        
        self.check_only_messages = QCheckBox(_t("ide_chk_only_msgs"))
        self.btn_clear_search = QPushButton(_t("ide_btn_clear"))
        self.btn_clear_search.setMinimumWidth(80)
        self.btn_clear_search.clicked.connect(self.on_clear_search)
        self.btn_clear_search.setEnabled(False)
        
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.btn_search)
        search_layout.addWidget(self.btn_clear_search)
        search_layout.addWidget(self.check_only_messages)
        layout.addLayout(search_layout)
        
        # --- ÁREA CENTRAL: EDITOR + MINIMAPA ---
        self.editor_splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Contenedor para el editor principal (Editor + Números de línea)
        self.editor = CodeEditor()
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(11)
        self.editor.setFont(font)
        self.highlighter = FoMTHighlighter(self.editor)
        self.highlighter.update_colors(active_theme_name())
        
        # Minimapa
        self.minimap = CodeMinimap(self)
        self.editor.textChanged.connect(lambda: self.minimap.setPlainText(self.editor.toPlainText()))
        self.editor.verticalScrollBar().valueChanged.connect(self.sync_minimap_scroll)
        
        self.editor_splitter.addWidget(self.editor)
        self.editor_splitter.addWidget(self.minimap)
        self.editor_splitter.setStretchFactor(0, 1)
        self.editor_splitter.setStretchFactor(1, 0)
        self.editor_splitter.setSizes([1000, 150]) # Proporción inicial
        
        layout.addWidget(self.editor_splitter)
        
        # --- CONSOLA DE SALIDA ---
        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumHeight(120)
        style(
            self.console,
            "QTextEdit {{ background-color: {surface}; color: {text}; font-family: Consolas; border-top: 2px solid {border}; }}",
        )
        layout.addWidget(self.console)
        self.editor.highlight_current_line()

    def on_theme_changed(self, theme_name):
        if hasattr(self, "highlighter") and self.highlighter:
            self.highlighter.update_colors(theme_name)
        if hasattr(self, "editor") and self.editor:
            self.editor.highlight_current_line()
            self.editor.line_number_area.update()

    def refresh_translations(self):
        main_win = self.window()
        self.lang = getattr(main_win, "current_lang", self.lang)
        self.lbl_title.setText(f"<h3>{_t('ide_title')}</h3>")
        self.btn_new_event.setText("+ " + _t("menu_new"))
        self.btn_flags.setText(_t("ide_btn_flags"))
        self.btn_compile.setText(_t("btn_compile_script"))
        self.btn_ai.setText(_t("ide_btn_copilot"))
        self.search_input.setPlaceholderText(_t("ide_search_placeholder"))
        self.btn_search.setText(_t("ide_btn_search"))
        self.check_only_messages.setText(_t("ide_chk_only_msgs"))
        self.btn_clear_search.setText(_t("ide_btn_clear"))

    def sync_minimap_scroll(self, value):
        max_val = self.editor.verticalScrollBar().maximum()
        if max_val > 0:
            ratio = value / max_val
            mini_max = self.minimap.verticalScrollBar().maximum()
            self.minimap.verticalScrollBar().setValue(int(ratio * mini_max))

    def update_ai_status(self, is_active):
        self.btn_ai.setVisible(is_active)

    def on_ai_analyze(self):
        """Analiza el código y propone mejoras con explicación y aprobación."""
        code = self.editor.toPlainText()
        accent_hex = color("accent")
        success_hex = color("success")
        self.console.append(f"<b style='color:{accent_hex};'>[AI]</b> {_t('ide_copilot_analyzing')}")
        
        # Simulación de propuesta inteligente
        if "Execute_Movement" in code and "Wait_For_Animation" not in code:
            explanation = _t("ide_copilot_proposal").replace("\n", "<br>")
            
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle(_t("ide_copilot_title"))
            msg_box.setText(explanation)
            msg_box.setIcon(QMessageBox.Icon.Information)
            btn_accept = msg_box.addButton(_t("ide_copilot_accept"), QMessageBox.ButtonRole.AcceptRole)
            msg_box.addButton(_t("ide_copilot_ignore"), QMessageBox.ButtonRole.RejectRole)
            
            msg_box.exec()
            
            if msg_box.clickedButton() == btn_accept:
                # Aplicar mejora (Simulado con regex simple)
                new_code = re.sub(r'(Execute_Movement\s*\(\s*"([^"]+)"\s*,\s*[^;]+;)', 
                                  r'\1\n    Wait_For_Animation("\2");', code)
                self.editor.setPlainText(new_code)
                self.console.append(f"<b style='color:{success_hex};'>[AI]</b> {_t('ide_copilot_applied')}")
        else:
            self.console.append(f"<b style='color:{accent_hex};'>[AI]</b> {_t('ide_copilot_ok')}")

    def _load_intellisense(self):
        """Carga y configura el motor de autocompletado inteligente."""
        # Cargar diccionario de conocimientos
        knowledge_path = get_resource_path("fomt_knowledge.json")
        knowledge_data = {}
        if os.path.exists(knowledge_path):
            try:
                with open(knowledge_path, "r", encoding="utf-8") as f:
                    knowledge_data = json.load(f)
            except Exception as e:
                print(f"Error cargando diccionario: {e}")

        # Configurar Intellisense
        from PyQt6.QtGui import QStandardItemModel, QStandardItem
        self.completer_model = QStandardItemModel(self)
        
        # 1. Cargar Opcodes Dinámicos desde lib_*.csv
        mode = "mfomt" if self.project.is_mfomt else "fomt"
        lib_name = "MFomt_Lib.csv" if self.project.is_mfomt else "Fomt_Lib.csv"
        lib_path = get_data_path(mode, lib_name)
        
        if os.path.exists(lib_path):
            import csv
            try:
                from Banco_de_Datos.opcode_docs import get_opcode_full_tooltip
            except Exception:
                get_opcode_full_tooltip = None
            try:
                with open(lib_path, "r", encoding="utf-8") as f:
                    reader = csv.reader(f)
                    for i, row in enumerate(reader):
                        if i == 0 or len(row) < 4: continue
                        kind, h_id, d_id, name = row[0:4]
                        if name:
                            q_item = QStandardItem(name)
                            args = row[4] if len(row) > 4 else ""
                            if get_opcode_full_tooltip:
                                tip = get_opcode_full_tooltip(name, kind, h_id, args, lang=self.lang)
                            else:
                                args_display = f"({args})" if args else "()"
                                tip = _t("ide_tip_cmd", kind=kind.upper(), id=h_id, name=name, args=args_display)
                            q_item.setToolTip(tip)
                            # Marcar como comando y guardar argumentos
                            q_item.setData("cmd", Qt.ItemDataRole.UserRole) 
                            q_item.setData(args, Qt.ItemDataRole.UserRole + 1)
                            # También guardar el nombre en el rol de edición para el filtrado
                            q_item.setData(name, Qt.ItemDataRole.EditRole)
                            self.completer_model.appendRow(q_item)
            except Exception as e:
                print(f"Error cargando librería de comandos: {e}")

        # 3. Palabras clave y estructuras
        keywords = [
            "if", "else", "for", "while", "do", "switch", "case", "default", "var", "const", "script", "exit",
            "\\r", "\\n", "\\BRK", "\\WAIT_CLICK", "True", "False"
        ]
        for kw in keywords:
            q_item = QStandardItem(kw)
            q_item.setData("kw", Qt.ItemDataRole.UserRole)
            q_item.setData(kw, Qt.ItemDataRole.EditRole)
            self.completer_model.appendRow(q_item)
            
        # [ELIMINADO TEMPORALMENTE] IDs de retratos (User requested removal until mapping is done)
        # if "ids" in knowledge_data and "portraits" in knowledge_data["ids"]:
        #     ...
        
        # 4. Añadir nombres de ítems al autocompletado
        if self.project.item_parser:
            try:
                items = self.project.item_parser.scan_foods()
                for itm in items:
                    if itm.category == "Artículo":
                        tag = "item"
                    elif itm.category == "Consumible/Comida":
                        tag = "food"
                    elif itm.category == "Herramienta":
                        tag = "tool"
                    else:
                        continue
                        
                    # Limpiar nombre igual que en el compilador para consistencia
                    name = itm.name_str.replace('\n', ' ').strip('\x00').strip()
                    if not name: name = f"Unknown_{itm.index}"
                    
                    if name and name != "Desconocido":
                        # Mostrar el ID real (el que usa el juego en scripts) en el texto de la lista
                        real_id = getattr(itm, 'real_id', itm.index)
                        display_text = f"{name} (0x{real_id:02X})"
                        
                        q_item = QStandardItem(display_text)
                        q_item.setData(tag, Qt.ItemDataRole.UserRole)
                        q_item.setData(name, Qt.ItemDataRole.EditRole) # Insertamos solo el nombre
                        
                        q_item.setToolTip(_t("ide_tip_item", dec=real_id, hex=f"{real_id:04X}", index=itm.index, category=itm.category))
                        self.completer_model.appendRow(q_item)
            except: pass

        # 5. Añadir nombres de personajes (NPCs y Candidatas)
        if self.project.npc_parser:
            try:
                npcs = self.project.npc_parser.scan_npcs()
                for npc in npcs:
                    name = npc.name_str.strip('\x00')
                    if name:
                        completion_text = name # Sin comillas en el modelo
                        
                        # Item general de NPC (ID 1-based y hex)
                        real_id = npc.index + 1
                        q_item = QStandardItem(completion_text)
                        q_item.setData("npc", Qt.ItemDataRole.UserRole)
                        q_item.setData(completion_text, Qt.ItemDataRole.EditRole)
                        q_item.setToolTip(_t("ide_tip_npc", dec=real_id, hex=f"{real_id:02X}", role=npc.get_translated_role()))
                        self.completer_model.appendRow(q_item)
                        
                        # Item de rutina para Routine_State_Override
                        routine_text = f"{name}_Routine"
                        routine_item = QStandardItem(routine_text)
                        routine_item.setData("npc_routine", Qt.ItemDataRole.UserRole)
                        routine_item.setData(routine_text, Qt.ItemDataRole.EditRole)
                        routine_item.setToolTip(_t("ide_tip_routine", name=name))
                        self.completer_model.appendRow(routine_item)
                        
                        # Si es candidata, añadir otro item oculto o duplicado para el filtro de candidatas
                        if npc.is_candidate:
                            cand_item = QStandardItem(completion_text)
                            cand_item.setData("candidate", Qt.ItemDataRole.UserRole)
                            cand_item.setData(completion_text, Qt.ItemDataRole.EditRole)
                            cand_item.setToolTip(_t("ide_tip_candidate", dec=real_id, hex=f"{real_id:02X}"))
                            self.completer_model.appendRow(cand_item)
            except: pass
            
        # 6. Añadir retratos (Portraits) desde el mapeo externo
        if self.project.super_lib and self.project.super_lib.portrait_map:
            for name, val in self.project.super_lib.portrait_map.items():
                q_item = QStandardItem(name)
                q_item.setData("portrait", Qt.ItemDataRole.UserRole)
                q_item.setData(name, Qt.ItemDataRole.EditRole)
                q_item.setToolTip(_t("ide_tip_portrait", hex=f"{val:02X}", dec=val))
                self.completer_model.appendRow(q_item)
                
        # 7. Añadir nombres de mapas
        if self.project.super_lib and self.project.super_lib.map_map:
            for name, val in self.project.super_lib.map_map.items():
                q_item = QStandardItem(name)
                q_item.setData("map", Qt.ItemDataRole.UserRole)
                q_item.setData(name, Qt.ItemDataRole.EditRole)
                q_item.setToolTip(_t("ide_tip_map", hex=f"{val:02X}", dec=val))
                self.completer_model.appendRow(q_item)

        # 8. Añadir nombres de animaciones
        if self.project.super_lib and self.project.super_lib.anim_map:
            for name, val in self.project.super_lib.anim_map.items():
                q_item = QStandardItem(name)
                q_item.setData("anim", Qt.ItemDataRole.UserRole)
                q_item.setData(name, Qt.ItemDataRole.EditRole)
                q_item.setToolTip(_t("ide_tip_anim", hex=f"{val:03X}", dec=val))
                self.completer_model.appendRow(q_item)

        # 9. Temporadas, Clima y Orientaciones (para switches y condiciones)
        for s in ("Spring", "Summer", "Autumn", "Winter"):
            q_item = QStandardItem(s)
            q_item.setData("season", Qt.ItemDataRole.UserRole)
            q_item.setData(s, Qt.ItemDataRole.EditRole)
            q_item.setToolTip(f"Season: {s}")
            self.completer_model.appendRow(q_item)

        for w in ("Sunny", "Rainy", "Snowy", "Typhoon", "Blizzard"):
            q_item = QStandardItem(w)
            q_item.setData("weather", Qt.ItemDataRole.UserRole)
            q_item.setData(w, Qt.ItemDataRole.EditRole)
            q_item.setToolTip(f"Weather: {w}")
            self.completer_model.appendRow(q_item)

        for f in ("Up", "Down", "Left", "Right"):
            q_item = QStandardItem(f)
            q_item.setData("facing", Qt.ItemDataRole.UserRole)
            q_item.setData(f, Qt.ItemDataRole.EditRole)
            q_item.setToolTip(f"Facing: {f}")
            self.completer_model.appendRow(q_item)
        
        self.proxy_model = QSortFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.completer_model)
        self.proxy_model.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        
        completer = QCompleter(self.proxy_model, self)
        completer.setCompletionRole(Qt.ItemDataRole.EditRole)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains) # Búsqueda flexible
        completer.setWrapAround(False)
        self.editor.setCompleter(completer)
        
        self.editor.setPlainText(_t("ide_initial_comment"))

    def closeEvent(self, event):
        if hasattr(self, 'editor') and hasattr(self.editor, 'parse_timer'):
            try:
                self.editor.parse_timer.stop()
            except Exception:
                pass
        super().closeEvent(event)
        
    def load_event(self, event_id):
        self.current_event_id = event_id
        if not getattr(self.project, 'event_parser', None):
            self.project.step_2_scan_events()
        try:
            code, stmts = self.project.event_parser.decompile_to_ui(event_id)
            self.editor.setPlainText(code)
        except Exception as e:
            self.editor.setPlainText(f"// [Error {event_id}]: {e}")

    def on_new_event_clicked(self):
        if not self.project or not getattr(self.project, 'memory', None):
            return
        new_eid, _stub_off, msg = self.project.memory.create_new_event("New Event")
        if new_eid is None:
            QMessageBox.warning(self, _t("menu_new"), msg)
            return
        main_win = self.window()
        if hasattr(main_win, 'append_new_event_to_tree'):
            main_win.append_new_event_to_tree(new_eid)
        self.load_event(new_eid)
        QMessageBox.information(self, _t("msg_success"), msg)

    def _open_memory_extend_dialog(self):
        if not self.project:
            return
        from Nucleos_Positronicos.Nucleo_de_Scripts.memory_extend_engine import MemoryExtendDialog
        dlg = MemoryExtendDialog(self, self.project)
        dlg.exec()

    def load_rom_script(self, offset):
        """Carga y descompila un script desde un offset arbitrario (usado por Mapas y NPCs)."""
        clean_off = offset & 0x01FFFFFF
        self.current_event_id = None
        self.last_offset = clean_off
        if not getattr(self.project, 'event_parser', None):
            self.project.step_2_scan_events()
        try:
            code, stmts = self.project.event_parser.decompile_from_offset(clean_off, hint="RomScript")
            self.editor.setPlainText(code)
        except Exception as e:
            self.editor.setPlainText(f"// [Error 0x{clean_off:06X}]: {e}")
        
    def on_compile_clicked(self):
        if self.mode == "bulk_items":
            self.compile_bulk_items()
            return

        if self.current_event_id is None and self.last_offset is None:
            return
        
        code = self.editor.toPlainText()
        
        # Obtenemos info del evento actual o del script por offset
        if self.current_event_id is not None:
            hint, old_offset = self.project.event_parser.get_event_name_and_offset(self.current_event_id)
        else:
            old_offset = self.last_offset
            hint = f"MapScript_0x{old_offset:06X}"
        
        # Tamaño original (SI existe el evento en la ROM)
        old_size = 0
        if old_offset:
            key = self.current_event_id if self.current_event_id is not None else old_offset
            old_size = self.project.event_parser.get_last_scanned_size(key)

        # Compilación real usando el motor SlipSpace_Engine
        try:
            new_data = self.project.event_parser.compile_text_to_bytecode(code, old_size=old_size)
        except Exception as e:
            QMessageBox.critical(self, _t("ide_err_compile_title"), _t("ide_err_compile_msg", err=str(e)))
            return
            
        # Llamamos al MemoryManager inteligente
        matched_event_id = self.current_event_id
        if matched_event_id is None and old_offset and hasattr(self.project, 'super_lib') and self.project.super_lib:
            import struct
            table_base = self.project.super_lib.table_offset
            limit = getattr(self.project.super_lib, 'event_limit', 1328)
            for eid in range(1, limit + 1):
                loc_rom = table_base + ((eid - 1) * 4)
                ptr_data = self.project.read_rom(loc_rom, 4)
                if ptr_data and len(ptr_data) == 4:
                    ptr_val = struct.unpack('<I', ptr_data)[0]
                    if (ptr_val & 0x01FFFFFF) == old_offset:
                        matched_event_id = eid
                        self.current_event_id = eid
                        break

        if matched_event_id is not None:
            new_offset = self.project.memory.re_point_master_event(
                matched_event_id, old_offset, old_size, new_data
            )
            # FIX: Mantener el tamaño máximo si se escribe in-place para no perder el padding FF
            if new_offset == old_offset:
                self.project.event_parser.scanned_sizes[matched_event_id] = max(old_size, len(new_data))
            else:
                self.project.event_parser.scanned_sizes[matched_event_id] = len(new_data)
            mode_prefix = f"Event #{matched_event_id}"
        else:
            # MapScripts o scripts por offset
            if old_offset:
                self.project.event_parser.scanned_sizes[old_offset] = max(old_size, len(new_data))
            map_id = 0 # Fallback
            if hasattr(self.project, 'map_parser') and self.project.map_parser and self.project.map_parser.maps:
                for m in self.project.map_parser.maps:
                    if hasattr(m, 'p_obj1') and (m.p_obj1 & 0x01FFFFFF) == old_offset:
                        map_id = m.map_id
                        break
            
            new_offset = self.project.memory.re_point_map_script(
                map_id, old_offset, old_size, new_data
            )
            
            # FIX: Actualizar el tamaño escaneado para el nuevo offset si hubo repunteo
            if new_offset == old_offset:
                self.project.event_parser.scanned_sizes[old_offset] = max(old_size, len(new_data))
            else:
                self.project.event_parser.scanned_sizes[new_offset] = len(new_data)
                
            mode_prefix = f"Script 0x{old_offset:06X}"
        
        status_msg = _t("ide_mode_inplace") if new_offset == old_offset else _t("ide_mode_repoint")
        status_msg = f"[{mode_prefix}] {status_msg}"
        
        QMessageBox.information(
            self,
            _t("ide_compile_ok_title"),
            _t(
                "ide_compile_ok_msg",
                mode=status_msg,
                offset=f"{new_offset:08X}",
                old_size=old_size,
                new_size=len(new_data),
            ),
        )

    def compile_bulk_items(self):
        """Parser masivo para Ítems, Comidas y Herramientas por separado."""
        text = self.editor.toPlainText()
        lines = text.split("\n")
        
        # Mapeo de modo a filtro de categoría
        cat_map = {
            "bulk_tools": "Herramienta",
            "bulk_foods": "Consumible/Comida",
            "bulk_misc": "Artículo"
        }
        target_category = cat_map.get(self.mode)
        
        # Obtener solo los items de esta categoría
        cat_items = [itm for itm in self.project.item_parser.items if itm.category == target_category]
        
        current_item = None
        changes_count = 0
        
        for line in lines:
            line = line.strip()
            # Detectar cabecera de ítem: // --- ITEM 0xXX ---
            if line.startswith("// --- ITEM"):
                import re
                match = re.search(r'ITEM 0x([A-Fa-f0-9]+)', line)
                if match:
                    idx = int(match.group(1), 16)
                    # Buscar el item con ese índice LOCAL dentro de la categoría
                    current_item = next((it for it in cat_items if it.index == idx), None)
                continue
            
            if not current_item: continue
            
            # Repunteo independiente de Nombre y Descripción
            if line.startswith("NAME:"):
                new_name = line.replace("NAME:", "").strip()
                if new_name != current_item.name_str:
                    current_item.save_name_in_place(new_name)
                    changes_count += 1
            elif line.startswith("DESC:"):
                new_desc = line.replace("DESC:", "").strip()
                if new_desc != current_item.desc_str:
                    current_item.save_desc_in_place(new_desc)
                    changes_count += 1

        QMessageBox.information(
            self,
            _t("ide_bulk_saved_title"),
            _t("ide_bulk_saved_msg", count=changes_count, category=target_category),
        )
        
        # Refrescar el ItemEditor si está abierto
        main_win = self.window()
        if hasattr(main_win, 'item_editor') and main_win.item_editor:
            main_win.item_editor.load_data()

    def on_debug_toggle_clicked(self):
        # Lógica para alternar el modo debug (Calendario -> Script 0x080E)
        success, state = self.project.memory.toggle_debug_mode()
        
        if success:
            state_txt = _t("app_state_enabled" if state else "app_state_disabled")
            QMessageBox.information(self, _t('btn_debug_mode'), _t('ide_debug_ok', state=state_txt))
        else:
            QMessageBox.warning(self, _t('btn_debug_mode'), _t('ide_debug_fail'))

    def on_global_search(self):
        """Busca una cadena de texto en todos los eventos de la ROM usando hilos."""
        query = self.search_input.text().strip()
        if not query: return
        
        only_messages = self.check_only_messages.isChecked()
        count = self.project.event_parser.get_event_count()
        event_ids = list(range(1, count + 1))
        
        from PyQt6.QtWidgets import QProgressDialog
        self.search_progress = QProgressDialog(_t("ide_search_progress"), _t("btn_cancel"), 0, len(event_ids), self)
        self.search_progress.setWindowModality(Qt.WindowModality.WindowModal)
        
        self.worker = SearchWorker(query, self.project, event_ids, only_messages)
        self.worker.progress.connect(self.search_progress.setValue)
        self.worker.finished.connect(self.on_search_finished)
        self.search_progress.canceled.connect(self.worker.stop)
        
        self.worker.start()

    def on_search_finished(self, results):
        self.search_progress.close()
        if results:
            self.btn_clear_search.setEnabled(True)
            # Llamar al padre (App) para filtrar el árbol izquierdo
            main_window = self.window()
            if hasattr(main_window, 'filter_events'):
                main_window.filter_events(results)
            
            QMessageBox.information(
                self,
                _t("ide_search_title"),
                _t("ide_search_found", query=self.search_input.text(), count=len(results)),
            )
        else:
            QMessageBox.warning(self, _t("ide_search_none_title"), _t("ide_search_none_msg"))

    def on_clear_search(self):
        """Limpia el filtro de búsqueda y restaura la lista de eventos completa."""
        self.search_input.clear()
        self.btn_clear_search.setEnabled(False)
        main_window = self.window()
        if hasattr(main_window, 'clear_event_filter'):
            main_window.clear_event_filter()

class SearchWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(list)
    
    def __init__(self, query, project, event_ids, only_messages=False):
        super().__init__()
        self.query = query.lower()
        self.project = project
        self.event_ids = event_ids
        self.only_messages = only_messages
        self._is_running = True
        
    def stop(self):
        self._is_running = False
        
    def run(self):
        results = []
        # Búsqueda por fragmentos (Case Insensitive)
        pattern_str = re.escape(self.query)
        search_pattern = re.compile(pattern_str, re.IGNORECASE)
        # Regex para extraer el contenido de los mensajes (soporta comillas escapadas \")
        msg_pattern = re.compile(r'const\s+MESSAGE_\d+\s*=\s*"(.*?)(?<!\\)"', re.DOTALL)
        
        for i, eid in enumerate(self.event_ids):
            if not self._is_running: break
            if i % 10 == 0: self.progress.emit(i)
            
            try:
                code, _ = self.project.event_parser.decompile_to_ui(eid)
                
                if self.only_messages:
                    # Extraemos todos los textos de los bloques const MESSAGE
                    messages_text = []
                    for match in msg_pattern.finditer(code):
                        messages_text.append(match.group(1))
                    
                    combined_messages = "\n".join(messages_text)
                    if search_pattern.search(combined_messages):
                        results.append(eid)
                else:
                    # Búsqueda en todo el código (incluye comandos, nombres decorados, etc.)
                    if search_pattern.search(code):
                        results.append(eid)
            except: continue
            
        self.finished.emit(results)
