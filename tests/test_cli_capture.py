"""Capture the same plain text that the CLI sends to the terminal."""

import pytest

from agent_state_mapper.cli import CLI


def test_capture_preserves_alignment_unicode_and_terminal_output(monkeypatch):
    terminal = []

    def render(message, *, end="\n", **kwargs):
        terminal.append(message + end)

    monkeypatch.setattr("questionary.print", render)
    cli = CLI()
    cli.print_info("before")
    with cli.capture_output() as report:
        cli.print_info("Café\n東京")
        cli.print_key_value_colored("Check", "PASSED", "green", width=10)
        cli.print_warn("Review")
        cli.print_info("")
    cli.print_status("after")

    expected = "Café\n東京\nCheck     PASSED\nReview\n\n"
    assert report.getvalue() == expected
    assert "".join(terminal) == "before\n" + expected + "after\n"


def test_nested_capture_restores_outer_buffer_after_exception(monkeypatch):
    monkeypatch.setattr("questionary.print", lambda *args, **kwargs: None)
    cli = CLI()
    with cli.capture_output() as outer:
        cli.print_info("first")
        with pytest.raises(ValueError, match="interrupted"):
            with cli.capture_output() as inner:
                cli.print_info("private")
                raise ValueError("interrupted")
        cli.print_info("last")
    assert inner.getvalue() == "private\n"
    assert outer.getvalue() == "first\nlast\n"


def test_failed_capture_does_not_collect_later_output(monkeypatch):
    monkeypatch.setattr("questionary.print", lambda *args, **kwargs: None)
    cli = CLI()
    with pytest.raises(RuntimeError):
        with cli.capture_output() as failed:
            cli.print_info("partial")
            raise RuntimeError
    cli.print_info("outside")
    with cli.capture_output() as empty:
        pass
    assert failed.getvalue() == "partial\n"
    assert empty.getvalue() == ""
