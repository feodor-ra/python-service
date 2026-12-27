"""Collect `<module>.test.py` files that live INSIDE a Python package.

Why: pytest derives a test module's import name from its path. For `orders/services/orders.test.py`
it registers the test as `orders.services.orders.test`, i.e. as a SUBMODULE of `orders.services.orders`,
which is a plain module and not a package — collection fails, or the test shadows the real module.

What: for every `*.test.py`, import the file under a unique dotted name (`orders.services.orders__test`)
through `importlib`, and give pytest the already-imported module object. The real module is never
touched. The plugin is loaded from the root `conftest.py` via `pytest_plugins = ["orders.pytest_plugin.dotted"]`,
so xdist workers load it too.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from _pytest.python import Module

SUFFIX = ".test.py"


def _module_name(path: Path, root: Path) -> str:
    """`<root>/orders/services/orders.test.py` -> `orders.services.orders__test`."""
    parts = list(path.relative_to(root).parts)
    stem = parts[-1][: -len(".py")]  # "orders.test"
    parts[-1] = stem.replace(".", "__")  # "orders__test": a dot would create a (non-existent) package
    return ".".join(parts)


def _import_isolated(path: Path, name: str) -> object:
    if name in sys.modules:  # already imported (re-collection): reuse, never re-execute
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import test module from {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


class IsolatedModule(Module):
    """A pytest Module whose import never shadows the sibling `<module>.py`."""

    def _getobj(self) -> object:
        return _import_isolated(self.path, _module_name(self.path, self.config.rootpath / "src"))


@pytest.hookimpl(tryfirst=True)
def pytest_pycollect_makemodule(module_path: Path, parent):  # ruff: ignore[unannotated-parameter, missing-return-annotation-for-public-function]
    """`firstresult` hook: without `tryfirst` the built-in implementation answers first."""
    if module_path.name.endswith(SUFFIX):
        return IsolatedModule.from_parent(parent, path=module_path)
    return None
