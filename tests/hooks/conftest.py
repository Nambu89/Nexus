"""Loader para los hooks de `.claude/hooks/` (módulos sueltos, no paquete)."""
import importlib.util
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[2] / ".claude" / "hooks"


def load_hook(name: str):
    """Importa `.claude/hooks/<name>.py` como módulo y lo devuelve."""
    spec = importlib.util.spec_from_file_location(f"_hook_{name}", HOOKS_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
