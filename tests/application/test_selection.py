from unittest.mock import Mock

import pytest

from agent_state_mapper.enums.menus import MAIN_RUN_MENU as Main
from agent_state_mapper.errors import TenantSelectionError
from agent_state_mapper.models.tenant import Tenant
from agent_state_mapper.prompts import Prompts


@pytest.fixture(params=["v10", "v11"])
def selection(offline, request):
    app = offline.app
    if request.param == "v10":
        app._config_service.load_v10_settings()
        return app._v10_tenant_selection_flow, "prompt_user_for_node_selection", "North"
    app._config_service.load_v11_settings()
    return (
        app._v11_tenant_selection_flow,
        "prompt_user_for_namespace_selection",
        "South",
    )


def test_missing_source_stops_before_connection(offline, selection, monkeypatch):
    flow, prompt, _ = selection
    monkeypatch.setattr(offline.app.prompts, prompt, lambda choices: None)
    with pytest.raises(TenantSelectionError, match="was not selected"):
        flow.run()
    offline.sql.assert_not_called()
    offline.maria.assert_not_called()


def test_empty_tenant_list_stops_before_tenant_prompt(offline, selection, monkeypatch):
    flow, _, name = selection
    select = Mock(return_value=name)
    monkeypatch.setattr(offline.app.cli, "select", select)
    monkeypatch.setattr(flow._tenant_service, "list_tenants", lambda source: [])
    with pytest.raises(TenantSelectionError, match="did not return any tenants"):
        flow.run()
    select.assert_called_once()


@pytest.mark.parametrize("prompt", ["text_input", "password_input"])
def test_cancel_credentials_closes_session_without_connecting(
    offline, selection, monkeypatch, prompt
):
    _, _, name = selection
    menu = Main.BEFORE_MIGRATION if name == "North" else Main.AFTER_MIGRATION
    monkeypatch.setattr(offline.app.cli, prompt, lambda question: None)
    offline.run(menu, name, exit_code=130)
    offline.sql.assert_not_called()
    offline.maria.assert_not_called()


def test_unknown_source_cannot_select_a_different_database(
    offline, selection, monkeypatch
):
    flow, _, _ = selection
    monkeypatch.setattr(offline.app.cli, "select", Mock(return_value="Unknown"))
    with pytest.raises(RuntimeError, match="not found: Unknown"):
        flow.run()
    offline.sql.assert_not_called()
    offline.maria.assert_not_called()


def test_tenant_choices_sort_by_name_but_resolve_by_id(cli):
    tenants = [Tenant(12, "West"), Tenant(31, "East")]
    cli.select.return_value = 31
    assert Prompts(cli).prompt_user_for_tenant_selection(tenants) is tenants[1]
    choices = cli.select.call_args.args[1]
    assert [(c.title, c.value) for c in choices] == [("East", 31), ("West", 12)]


@pytest.mark.parametrize(
    "answer, error", [(None, KeyboardInterrupt), (999, RuntimeError)]
)
def test_cancelled_or_unknown_tenant(cli, answer, error):
    cli.select.return_value = answer
    with pytest.raises(error):
        Prompts(cli).prompt_user_for_tenant_selection([Tenant(1, "East")])


def test_cancel_optional_prompts_does_not_confirm_or_request_a_number(cli):
    cli.select.return_value = None
    prompts = Prompts(cli)
    assert prompts.prompt_user_for_yes_no_question("Include provider?") is False
    assert prompts.prompt_user_to_change_elk_days(7) == 0
    cli.number_input.assert_not_called()
