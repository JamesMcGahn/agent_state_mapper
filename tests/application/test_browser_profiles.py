import json

import pytest

from agent_state_mapper.enums import INTRAVERSION as Version


def test_profile_changes_round_trip_without_affecting_other_version(offline):
    app = offline.app
    service = app._profile_service
    registry = app._profile_registry
    service.pre_check()
    original = registry.get_profile(Version.V11)
    path = app._profile_config.get_profile_path(Version.V10)
    profile = json.loads(path.read_text())
    profile["selectors"]["login"]["user_name_input"] = "#custom, #legacy"
    path.write_text(json.dumps(profile))
    service.load_profiles()
    assert (
        registry.get_profile(Version.V10).selectors.login.user_name_input
        == "#custom, #legacy"
    )
    assert registry.get_profile(Version.V11) == original
    service.save_profiles()
    assert json.loads(path.read_text()) == profile


@pytest.mark.parametrize(
    "problem", ["syntax", "encoding", "schema", "version", "type", "missing"]
)
def test_invalid_profile_is_preserved_and_default_restored(offline, problem):
    app = offline.app
    version = Version.V10
    service = app._profile_service
    original = app._profile_registry.get_profile(version)
    service.save_profile(version)
    path = app._profile_config.get_profile_path(version)
    data = json.loads(path.read_text())
    if problem == "schema":
        data["schema_version"] = -1
    elif problem == "version":
        data["version"] = Version.V11.value
    elif problem == "type":
        data["selectors"]["login"]["submit_button"] = 12
    elif problem == "missing":
        del data["selectors"]["login"]
    invalid = {"syntax": b"{", "encoding": b"\xff"}.get(
        problem, json.dumps(data).encode()
    )
    path.write_bytes(invalid)
    service.load_profile(version)
    (backup,) = path.parent.glob(f"problem_*_{path.name}")
    assert backup.read_bytes() == invalid
    assert app._profile_registry.get_profile(version) == original
    service.load_profile(version)
    assert json.loads(path.read_text())["version"] == version.value


def test_unknown_versions_do_not_select_a_default_profile(offline):
    app = offline.app
    with pytest.raises(ValueError):
        app._profile_config.get_profile_path(Version.UNKNOWN)
    with pytest.raises(NotImplementedError):
        app._profile_registry.get_profile(Version.UNKNOWN)
    with pytest.raises(TypeError):
        app._profile_registry.set_profile_to_default("V10")
