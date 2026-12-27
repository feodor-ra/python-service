"""A tiny pytest plugin: collect `<module>.test.py` files that live INSIDE a Python package.

Why: pytest derives a test module's name from its path. For `orders/services/orders.test.py` it
strips the dotted suffix and registers the test under `orders.services.orders` — shadowing the
real `orders.services.orders` module in `sys.modules`, so imports inside the test resolve to the
test itself (or fail). No `--import-mode` avoids this, because the name is built from the path.

What: for every `*.test.py`, import the file under a unique dotted name (`<package>.<module>__test`)
through `importlib`, and hand pytest the already-imported module object. The real module is never
touched; xdist workers load the plugin through `pytest_plugins` in the root conftest.

Enable it in the root `conftest.py`:

    pytest_plugins = ["orders.pytest_plugin"]
"""
