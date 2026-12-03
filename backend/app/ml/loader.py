"""Import a function from the models/ folder, or return None if it is not there."""
import importlib
import logging
import sys

from app.core.config import MODELS_DIR

log = logging.getLogger("spendwise.ml")


def load_function(module_path: str, func_name: str):
    if str(MODELS_DIR) not in sys.path:
        sys.path.insert(0, str(MODELS_DIR))
    try:
        fn = getattr(importlib.import_module(module_path), func_name)
        log.info("loaded %s.%s from %s", module_path, func_name, MODELS_DIR)
        return fn
    except Exception as exc:  # missing file, missing torch, missing weights, ...
        log.warning("could not load %s.%s (%s): using fallback", module_path, func_name, exc)
        return None
