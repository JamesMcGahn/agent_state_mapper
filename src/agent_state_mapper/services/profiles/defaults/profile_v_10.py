from ....enums import INTRAVERSION

from ....models.profile import (
    BrowserProfile,
    ExecutorSelectors,
    LoginSelectors,
    ProviderInstanceSelectors,
    ProviderSelectors,
)

v_10 = BrowserProfile(
    version=INTRAVERSION.V10,
    selectors=ExecutorSelectors(
        login=LoginSelectors(
            user_name_input="#inputUserName,#username",
            password_input="#inputPassword,#password",
            submit_button="#btnLogin, #button[name='login']",
            error_container="#loginErrorContainer span",
            main_page_container="#ctl00_contentWrapper",
            logged_out_session="#lblLoggedOut",
        ),
        providers=ProviderSelectors(
            page_path="ManagerConsole/Delivery/Providers.aspx",
            category_items="#ctl00_OpenSpaceContent_divCategories > .providerCategory",
            category_header=".providerCategoryTopHeader",
            provider_cards=".providerCurvedBoxWrapper:not(:has(.disableText))",
            provider_name=".providerHeaderContent",
            provider_edit_button="input[title='Edit Provider Instance']",
            acd_category_title="ACD",
            wfm_category_title="WFM",
            chat_category_title="Chat&Messaging",
            switch_instance_alert_text="Are you sure you want to select another Provider Instance and lose current Instance settings?",
        ),
        provider_instance=ProviderInstanceSelectors(
            provider_modal_frame='iframe[name="RadWindowAddEditDeleteProviderInstance"]',
            provider_instance_dropdown_arrow='[id*="overlayContent_ddProviderInstance_Arrow"]',
            provider_instance_dropdown_items='//*[contains(@id, "ddProviderInstance_DropDown")]/div/ul/li',
            instances_button="#rtInstances",
            configuration_button="#rtConfiguration",
            configuration_items="#ctl00_overlayContent_divConfigParameters .formRowContainer",
            configuration_header=".providerInstanceFormLabel",
            configuration_field_button="input.rbDecorated[value='Configure']",
        ),
    ),
)
