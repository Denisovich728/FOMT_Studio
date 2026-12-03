"""Comprueba que Consola_de_Comando/i18n.json es coherente entre idiomas.

Verifica que:
  - todos los idiomas tienen exactamente las mismas claves;
  - ningun valor esta vacio ni tiene espacios sobrantes en los extremos;
  - cada traduccion usa los mismos huecos {nombre} que el espanol;
  - no hay emojis, caracteres invisibles ni mezcla de escrituras entre idiomas;
  - todas las claves literales pasadas a tr()/t()/_t() en la interfaz existen en i18n.json.

Uso:  python .github/scripts/check_i18n.py
Sale con codigo 1 si encuentra problemas.
"""
import ast
import glob
import json
import os
import re
import string
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
I18N = os.path.join(ROOT, "Consola_de_Comando", "i18n.json")
BASE = "es"

EMOJI_OR_INVIS_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0E\uFE0F\u200B-\u200F\u202A-\u202E]")
MIXED_SCRIPT_CHECKS = {
    "es": re.compile(r"[\u0400-\u04ff\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "en": re.compile(r"[\u0400-\u04ff\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "de": re.compile(r"[\u0400-\u04ff\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "pt": re.compile(r"[\u0400-\u04ff\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "ru": re.compile(r"[\u0900-\u097f\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "hi": re.compile(r"[\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff\u3000-\u303f]"),
    "zh": re.compile(r"[\u0400-\u04ff\u0900-\u097f\u3040-\u30ff]"),
    "jp": re.compile(r"[\u0400-\u04ff\u0900-\u097f]"),
}
JP_ALLOWED_EXTRA = set("—–·…Ññ¡¿áéíóúÁÉÍÓÚüÜäöÄÖßãõçÃÕÇ（）")


def placeholders(text):
    try:
        return sorted({f for _, f, _, _ in string.Formatter().parse(text) if f})
    except ValueError:
        return None  # llaves desbalanceadas


def check_code_references(valid_keys):
    """Comprueba que las llamadas literales a tr()/t()/_t() en UI existan en i18n.json."""
    problems = []
    scan_dirs = [
        os.path.join(ROOT, "Consola_de_Comando"),
        os.path.join(ROOT, "Nucleos_Positronicos"),
        os.path.join(ROOT, "Nucleo_Herramientas"),
    ]
    for base_dir in scan_dirs:
        if not os.path.isdir(base_dir):
            continue
        for py_path in sorted(glob.glob(os.path.join(base_dir, "**", "*.py"), recursive=True)):
            if "__pycache__" in py_path:
                continue
            try:
                src = open(py_path, encoding="utf-8", errors="ignore").read()
                tree = ast.parse(src, filename=py_path)
            except SyntaxError:
                continue
            rel = os.path.relpath(py_path, ROOT)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                    if fname in ("tr", "t", "_t") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        key = node.args[0].value
                        if key not in valid_keys:
                            problems.append(f"[codigo] {rel}:L{node.lineno} usa clave inexistente '{key}'")
    return problems


def main():
    with open(I18N, encoding="utf-8") as f:
        data = json.load(f)

    if BASE not in data:
        print(f"Falta el idioma base '{BASE}'.")
        return 1

    base = data[BASE]
    problems = []
    for lang, table in data.items():
        missing = sorted(set(base) - set(table))
        extra = sorted(set(table) - set(base))
        for key in missing:
            problems.append(f"[{lang}] falta la clave '{key}'")
        for key in extra:
            problems.append(f"[{lang}] clave '{key}' no existe en '{BASE}'")
        script_rx = MIXED_SCRIPT_CHECKS.get(lang)
        for key, value in table.items():
            if not isinstance(value, str) or not value.strip():
                problems.append(f"[{lang}] '{key}' esta vacia")
                continue
            if value != value.strip():
                problems.append(f"[{lang}] '{key}' tiene espacios iniciales o finales sobrantes")
            if EMOJI_OR_INVIS_RE.search(value):
                problems.append(f"[{lang}] '{key}' contiene emojis o caracteres invisibles")
            if script_rx and script_rx.search(value):
                problems.append(f"[{lang}] '{key}' mezcla escrituras de otro idioma")
            if lang == "jp":
                for ch in value:
                    if ch in JP_ALLOWED_EXTRA:
                        continue
                    try:
                        ch.encode("cp932")
                    except UnicodeEncodeError:
                        problems.append(f"[jp] '{key}' contiene caracter no japones '{ch}'")
                        break
            if key in base and lang != BASE:
                ph, ph_base = placeholders(value), placeholders(base[key])
                if ph is None:
                    problems.append(f"[{lang}] '{key}' tiene llaves desbalanceadas")
                elif ph != ph_base:
                    problems.append(f"[{lang}] '{key}' usa {ph}, se esperaba {ph_base}")

    problems.extend(check_code_references(set(base.keys())))

    counts = ", ".join(f"{lang}={len(t)}" for lang, t in data.items())
    if problems:
        print(f"i18n.json: {len(problems)} problemas ({counts})")
        for p in problems:
            print("  " + p)
        return 1
    print(f"i18n.json correcto ({counts})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
