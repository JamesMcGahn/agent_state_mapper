from datetime import datetime

import pytest

from agent_state_mapper.models.tenant import Tenant
from agent_state_mapper.services.file import BinaryFileService, FileUtil


def test_output_directory_uses_supplied_capture_time(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(FileUtil, "get_app_directory", lambda: tmp_path)
    service = BinaryFileService(cli)
    tenant = Tenant(1, "North")
    captured_at = datetime(2025, 3, 4, 5, 6, 7, 123)
    expected = (
        tmp_path / "reports" / "North" / "provider_capture_20250304-050607-000123"
    )

    directory = service.get_output_directory(tenant, captured_at, "provider_capture")
    assert directory == expected
    assert (
        service.get_output_directory(tenant, captured_at, "provider_capture")
        == directory
    )


@pytest.mark.parametrize("as_string", [True, False])
def test_write_preserves_binary_data_and_filename(cli, tmp_path, as_string):
    target = tmp_path / "North" / "東京" / "report.bin"
    data = bytes(range(256))
    saved = BinaryFileService(cli).write(data, str(target) if as_string else target)
    assert saved == target
    assert saved.read_bytes() == data
    cli.print_status.assert_called_once()
    assert str(target) in cli.print_status.call_args.args[0]
    cli.print_error.assert_not_called()


def test_write_failure_reports_path_and_propagates(cli, tmp_path):
    blocked = tmp_path / "reports"
    blocked.write_bytes(b"existing file")
    target = blocked / "configuration.png"
    with pytest.raises(OSError):
        BinaryFileService(cli).write(b"data", target)
    assert blocked.read_bytes() == b"existing file"
    cli.print_error.assert_called_once()
    assert str(target) in cli.print_error.call_args.args[0]
    cli.print_status.assert_not_called()


def test_unexpected_write_error_is_not_swallowed(cli, tmp_path, monkeypatch):
    target = tmp_path / "test.bin"

    def fail(path, data):
        raise RuntimeError("write interrupted")

    monkeypatch.setattr(type(target), "write_bytes", fail)
    with pytest.raises(RuntimeError, match="write interrupted"):
        BinaryFileService(cli).write(b"data", target)
    cli.print_error.assert_called_once()
    cli.print_status.assert_not_called()


@pytest.mark.parametrize("print_error", [True, False])
@pytest.mark.parametrize("error_type", [PermissionError, RuntimeError])
def test_print_error_controls_reporting_without_swallowing_write_failure(
    cli, tmp_path, monkeypatch, print_error, error_type
):
    target = tmp_path / "capture.png"
    failure = error_type("write failed")

    def fail(path, data):
        raise failure

    monkeypatch.setattr(type(target), "write_bytes", fail)
    with pytest.raises(error_type) as raised:
        BinaryFileService(cli).write(b"image", target, print_error=print_error)

    assert raised.value is failure
    cli.print_status.assert_not_called()
    if print_error:
        cli.print_error.assert_called_once()
        assert str(target) in cli.print_error.call_args.args[0]
    else:
        cli.print_error.assert_not_called()


def test_suppressing_errors_keeps_success_message(cli, tmp_path):
    target = tmp_path / "configuration.png"
    saved = BinaryFileService(cli).write(b"image", target, print_error=False)
    assert saved.read_bytes() == b"image"
    cli.print_status.assert_called_once()
    cli.print_error.assert_not_called()


def test_generated_paths_share_sanitized_tenant_folder(cli, tmp_path, monkeypatch):
    monkeypatch.setattr(FileUtil, "get_app_directory", lambda: tmp_path)
    service = BinaryFileService(cli)
    tenant = Tenant(1, "North/West:1")
    folder = tmp_path / "reports" / "North_West_1"

    assert service.get_output_path(tenant=tenant, file_name="summary").parent == folder
    assert (
        service.get_output_directory(
            tenant, datetime(2025, 3, 4), "provider_capture"
        ).parent
        == folder
    )
    assert tenant.name == "North/West:1"
