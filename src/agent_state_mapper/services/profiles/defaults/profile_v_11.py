from ....enums import INTRAVERSION

from ....models.profile import (
    BrowserProfile,
    ExecutorSelectors,
    LoginSelectors,
    ProviderInstanceSelectors,
    ProviderSelectors,
)

v_11 = BrowserProfile(
    version=INTRAVERSION.V11,
    selectors=ExecutorSelectors(
        login=LoginSelectors(
            user_name_input="#inputUserName,#username",
            password_input="#inputPassword,#password",
            submit_button="#btnLogin, #button[name='login']",
            error_container="form .error-message",
            main_page_container="",
            logged_out_session="",
        ),
        providers=ProviderSelectors(
            page_path="",
            category_items="",
            category_header="",
            provider_cards="",
            provider_name="",
            provider_edit_button="",
            acd_category_title="",
            chat_category_title="",
            wfm_category_title="",
            switch_instance_alert_text="",
        ),
        provider_instance=ProviderInstanceSelectors(
            provider_modal_frame="",
            provider_instance_dropdown_arrow="",
            provider_instance_dropdown_items="",
            instances_button="",
            configuration_button="",
            configuration_items="",
            configuration_header="",
            configuration_field_button="",
        ),
    ),
)
