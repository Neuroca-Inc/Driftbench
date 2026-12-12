import json
import re
from pathlib import Path

from flatmeter.cli import main

ROOT = Path(__file__).resolve().parents[1]
BANNED = re.compile(r"\b(not|establish\w*)\b", re.IGNORECASE)


def test_read_prints_signals(lineage_zip, capsys):
    assert main(["read", str(lineage_zip)]) == 0
    out = capsys.readouterr().out
    assert "Signals for reasoning:" in out


def test_read_is_the_default_command(lineage_zip, capsys):
    assert main([str(lineage_zip)]) == 0
    assert "Signals for reasoning:" in capsys.readouterr().out


def test_json_output_parses(lineage_zip, previous_zip, capsys):
    assert main(["read", str(lineage_zip), "--previous", str(previous_zip), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["pin"]["changed"] == []
    assert len(payload["steps"]) == 5


def test_targets_flag_overrides_the_terminal_condition(lineage_zip, capsys):
    assert main(["read", str(lineage_zip), "--targets", "Coupling,load", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["targets"] == ["coupling", "load"]


def test_redteam_writes_and_reads_every_attack(lineage_zip, tmp_path, capsys):
    assert main(["redteam", str(lineage_zip), str(tmp_path / "gamed"), "--read"]) == 0
    out = capsys.readouterr().out
    assert out.count(".zip") == 6
    assert len(list((tmp_path / "gamed").glob("*.zip"))) == 6


def test_errors_exit_with_code_two(tmp_path, capsys):
    assert main(["read", str(tmp_path / "absent.zip")]) == 2
    assert "flatmeter:" in capsys.readouterr().err


def test_output_offers_signals_and_carries_no_verdict(lineage_zip, capsys):
    main(["read", str(lineage_zip)])
    out = capsys.readouterr().out.lower()
    assert "good flat" not in out and "bad flat" not in out and "verdict" not in out


def test_documents_follow_the_house_language():
    for name in ("README.md", "CHANGELOG.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not BANNED.findall(text), name
