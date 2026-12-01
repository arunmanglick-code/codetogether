"""Root conftest — patches blocked DLLs before any langgraph import."""
import importlib
import sys

# ormsgpack's Rust .pyd is blocked by Windows Application Control.
# Inject a pure-Python shim so langgraph's serializer can load.
if "ormsgpack" not in sys.modules:
    try:
        importlib.import_module("ormsgpack")
    except ImportError:
        import _ormsgpack_shim

        sys.modules["ormsgpack"] = _ormsgpack_shim
        sys.modules["ormsgpack.ormsgpack"] = _ormsgpack_shim
