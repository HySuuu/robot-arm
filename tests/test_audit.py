import pytest

from tools import audit_r2


@pytest.fixture
def tree(tmp_path, monkeypatch):
    def write(files):
        for name, text in files.items():
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return list(audit_r2.audit())

    write_base = {"README.md": "", "docs/kompletacja.csv": "", "studio3/__init__.py": '__version__ = "1"\n'}
    for name, text in write_base.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    monkeypatch.setattr(audit_r2, "ROOT", tmp_path)
    return write


def test_project_scan_includes_studio3():
    assert {"studio3.window", "studio3.control", "host.studio"} <= audit_r2.modules().keys()


def test_accepts_deferred_dialog_and_version(tree):
    assert not tree(
        {
            "studio3/a.py": "from . import __version__\nfrom .b import B\n",
            "studio3/b.py": "B = 1\ndef show():\n    from .a import B\n",
        }
    )


@pytest.mark.parametrize(
    "files,issue",
    [
        ({"studio3/a.py": "from .missing import x\n"}, "studio3.a → brak studio3.missing"),
        ({"studio3/a.py": "def f():\n    from . import missing\n"}, "studio3.a → brak studio3.missing"),
        ({"studio3/a.py": "from .b import x\n", "studio3/b.py": "from .a import y\n"}, "cycle"),
        ({"studio3/a.py": "import tools.x\n", "tools/x.py": ""}, "studio3.a → tools.x"),
        (
            {"studio3/a.py": "from .test_b import x\n", "studio3/test_b.py": "x = 1\n"},
            "studio3.a → studio3.test_b",
        ),
        ({"host/a.py": "import studio3.b\n", "studio3/b.py": ""}, "host.a → studio3.b"),
        (
            {"host/a.py": "def f():\n    import host.b\n", "host/b.py": "def f():\n    import host.a\n"},
            "cycle",
        ),
    ],
)
def test_reports_issue(tree, files, issue):
    issues = tree(files)
    assert len(issues) == 1 and issue in issues[0]
