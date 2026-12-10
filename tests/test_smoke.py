import importlib


def test_app_packages_import() -> None:
    for name in ("app", "app.shared", "app.modules"):
        assert importlib.import_module(name) is not None
