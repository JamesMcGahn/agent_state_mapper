from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderInstanceSelectors:
    provider_modal_frame: str
    provider_instance_dropdown_arrow: str
    provider_instance_dropdown_items: str
    instances_button: str
    configuration_button: str
    configuration_items: str
    configuration_header: str
    configuration_field_button: str
