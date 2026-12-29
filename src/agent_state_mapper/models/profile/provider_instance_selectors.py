from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderInstanceSelectors:
    provider_modal_frame: str
    provider_modal_title: str
    provider_modal_close_button: str
    provider_instance_dropdown_arrow: str
    provider_instance_dropdown_items: str
    instances_button: str
    configuration_button: str
    configuration_items: str
    configuration_header: str
    configuration_field_button: str
    configuration_container: str
    configuration_scroll_container: str
    configuration_value_container: str
    configuration_text_input: str
    configuration_checkbox: str
    configuration_dropdown: str
    configuration_password: str
    triggers_button: str
    triggers_container: str
    triggers_scroll_container: str
    trigger_items: str
    trigger_name: str
    trigger_checkbox: str
