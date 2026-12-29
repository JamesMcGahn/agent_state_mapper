import pytest

from agent_state_mapper.enums import PROVIDERCAPTURESTEP as Step
from agent_state_mapper.models.provider_capture import ProviderCaptureState


@pytest.mark.parametrize("step", list(Step))
def test_step_transitions_replace_errors_and_clear_them_on_success(step):
    state = ProviderCaptureState()
    assert not state.is_completed(step)
    state.mark_completed(step)
    state.mark_completed(step)
    assert state.is_completed(step)

    state.mark_failed(step, "first")
    assert not state.is_completed(step)
    state.mark_failed(step, "latest")
    assert state.pending_errors == {step: "latest"}

    state.mark_completed(step)
    assert state.is_completed(step)
    assert state.pending_errors == {}


def test_completion_is_local_to_one_step_and_provider():
    first = ProviderCaptureState()
    second = ProviderCaptureState()
    first.mark_failed(Step.CONFIGURATION_EXTRACTION, "configuration")
    first.mark_failed(Step.TRIGGER_EXTRACTION, "triggers")
    first.mark_completed(Step.CONFIGURATION_EXTRACTION)

    assert first.pending_errors == {Step.TRIGGER_EXTRACTION: "triggers"}
    assert first.completed_steps == {Step.CONFIGURATION_EXTRACTION}
    assert not second.pending_errors
    assert not second.completed_steps
