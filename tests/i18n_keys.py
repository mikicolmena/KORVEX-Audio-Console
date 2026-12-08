"""Lista los textos traducibles del código: los literales de tr("…") y N_("…").
Lo usan tests/test_i18n.py y, a mano, para ver qué falta en el catálogo:

    python3 tests/i18n_keys.py
"""
import ast
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def translatable_strings() -> dict:
    """texto -> lista de "archivo:línea" donde aparece."""
    found: dict = {}
    for path in sorted((ROOT / "korvex").rglob("*.py")):
        if "locale" in path.parts: continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("tr", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, []).append(
                    f"{path.relative_to(ROOT)}:{node.lineno}")
    return found


if __name__ == "__main__":
    for text, where in translatable_strings().items():
        print(f"{where[0]}\t{text!r}")
