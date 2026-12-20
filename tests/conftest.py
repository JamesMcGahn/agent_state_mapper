"""Shared fixtures for offline state mapping tests."""

from unittest.mock import Mock

import pytest

from agent_state_mapper.cli import CLI
from agent_state_mapper.enums import PROVIDER_CATEGORY
from agent_state_mapper.models.provider import Provider
from agent_state_mapper.services.file import CSVFileService
from agent_state_mapper.services.state_mapping import CSVValidationService


@pytest.fixture
def cli():
    return Mock(spec=CLI)


@pytest.fixture
def header():
    # Keep the external format independent of the application's enum.
    return "ProviderInstanceName,IntradiemState,ProviderState,AuxCode,IsOnCallState"


@pytest.fixture
def write_csv(tmp_path):
    def write(contents):
        path = tmp_path / "Reviewed mappings.CSV"
        path.write_bytes(contents if isinstance(contents, bytes) else contents.encode())
        return path

    return write


@pytest.fixture
def validate(cli, write_csv, header):
    reader = CSVFileService(cli)
    validator = CSVValidationService(cli)

    def run(*rows, first_line=header):
        contents = "\n".join((first_line, *rows)) + "\n"
        return validator.validate(reader.read(write_csv(contents)))

    return run


@pytest.fixture
def providers():
    return [
        Provider("East", "guid-1", "guid_1", PROVIDER_CATEGORY.ACD, "test"),
        Provider("West", "guid-2", "guid_2", PROVIDER_CATEGORY.ACD, "test"),
        Provider("Chat", "guid-3", "guid_3", PROVIDER_CATEGORY.CHAT, "test"),
    ]
