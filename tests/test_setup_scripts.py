"""Phase 11: setup helpers."""

from enterprisemind.config import PROJECT_ROOT


def test_init_env_fills_keys_once():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "init_env", PROJECT_ROOT / "scripts" / "init_env.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    template = (PROJECT_ROOT / ".env.example").read_text("utf-8")
    out = mod.render(template, "s" * 64, "demo-pass-123")
    lines = out.splitlines()
    assert lines.count("EM_JWT_SECRET=" + "s" * 64) == 1
    assert sum(ln.startswith("EM_JWT_SECRET=") for ln in lines) == 1
    assert sum(ln.startswith("EM_DEMO_PASSWORD=") for ln in lines) == 1
