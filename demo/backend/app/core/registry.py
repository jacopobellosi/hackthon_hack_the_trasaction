"""Auto-discovers every Check subclass defined in the app.checks package."""

from __future__ import annotations

import importlib
import inspect
import logging
import pkgutil
from functools import cache

import app.checks as checks_pkg
from app.core.check import Check

log = logging.getLogger(__name__)


@cache
def load_checks() -> tuple[Check, ...]:
    found: dict[str, Check] = {}
    for mod_info in pkgutil.iter_modules(checks_pkg.__path__):
        if mod_info.name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{checks_pkg.__name__}.{mod_info.name}")
        except Exception:  # a broken module must not take the whole app down
            log.exception("failed to import check module %s", mod_info.name)
            continue
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, Check) and obj is not Check and obj.__module__ == module.__name__:
                if not hasattr(obj, "meta"):
                    log.warning("check %s has no meta, ignored", obj.__name__)
                    continue
                if obj.meta.id in found:
                    raise RuntimeError(f"duplicate check id {obj.meta.id!r}")
                found[obj.meta.id] = obj()
    return tuple(found.values())
