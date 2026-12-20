import pytest

from agent_state_mapper.services.file import TextFileService


@pytest.mark.parametrize("as_string", [True, False])
def test_write_utf8_creates_directories_and_returns_path(cli, tmp_path, as_string):
    path = tmp_path / "North" / "reports" / "résumé.txt"
    text = "Café — 東京\n\nStatus    PASSED\n"
    saved = TextFileService(cli).write(text, str(path) if as_string else path)
    assert saved == path
    assert saved.read_text(encoding="utf-8") == text
    cli.print_status.assert_called_once()
    assert str(saved) in cli.print_status.call_args.args[0]
    cli.print_error.assert_not_called()


def test_unwritable_parent_logs_path_and_propagates_oserror(cli, tmp_path):
    blocked = tmp_path / "reports"
    blocked.write_bytes(b"existing file")
    target = blocked / "report.txt"
    with pytest.raises(OSError):
        TextFileService(cli).write("Validation result", target)
    assert blocked.read_bytes() == b"existing file"
    cli.print_error.assert_called_once()
    assert str(target) in cli.print_error.call_args.args[0]
    cli.print_status.assert_not_called()
