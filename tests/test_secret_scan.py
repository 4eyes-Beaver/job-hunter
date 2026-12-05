"""The scan finds keys without printing them, and flags key files without opening them."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("secret_scan", Path(__file__).parents[1] / "scripts" / "secret_scan.py")
secret_scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(secret_scan)

FAKE = {"google-api-key": "AIza" + "B" * 35, "nvidia-api-key": "nvapi-" + "C" * 30,
        "openai-style-key": "sk-" + "D" * 30}


def test_each_key_shape_is_found_by_name_and_the_value_is_never_printed(tmp_path, capsys):
    paths = []
    for name, value in FAKE.items():
        f = tmp_path / f"{name}.py"
        f.write_text(f"x = 1\nKEY = '{value}'\n")
        paths.append(str(f))
    assert secret_scan.main(paths) == 1
    out = capsys.readouterr()
    for name, value in FAKE.items():
        assert f"{name}.py:2 {name}" in out.out
        assert value not in out.out + out.err


def test_a_key_file_is_flagged_by_name_and_never_opened(tmp_path, monkeypatch):
    ak = tmp_path / ".ak"
    ak.write_text("anything")
    opened = []
    real = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda self: opened.append(self) or real(self))
    assert secret_scan.scan([str(ak)]) == [f"{ak}:0 key-file (untrack it and rotate the key)"]
    assert opened == []


def test_clean_files_and_env_example_pass(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("sk = 'sk-short'\nAIza = 1\n")
    ex = tmp_path / ".env.example"
    ex.write_text("JEV_API_KEY=\n")
    assert secret_scan.main([str(f), str(ex)]) == 0
