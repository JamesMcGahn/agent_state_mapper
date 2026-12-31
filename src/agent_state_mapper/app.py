from __future__ import annotations

from .services.config import AppConfig, ConfigService, StateConfig
from .cli import CLI


from requests import Session
from .services.network import NetworkClient, NetworkThrottle
from .enums.menus import V10_RUN_MENU, MAIN_RUN_MENU
import sys
from .prompts import Prompts
from .services.tenant import TenantService, TenantQueryWorker, TenantDAL
from .services.tenant.v11 import V11TenantQueryWorker, V11TenantService, V11TenantDAL
from .services.tenant_cleanup_audit import (
    TenantCleanUpAuditService,
    TenantCleanupAuditQueryWorker,
    TenantCleanupAuditDAL,
    TenantCleanupAuditSheetService,
)
from .services.ide_audit import (
    TenantIDEAuditService,
    TenantIDEAuditQueryWorker,
    TenantIDEAuditDAL,
    TenantIDEAuditSheetService,
)
from .services.elk import ELKAPI, ELKService
from .services.provider import (
    ProviderService,
    ProviderQueryWorker,
    ProviderDAL,
    ProviderResolver,
)

from .services.state_mapping import (
    StateMappingAnalyzer,
    StateMappingSheetService,
    CSVValidationService,
    RuleStateCoverageService,
    CSVValidationReportService,
    TypoMatcher,
    TypoReferenceBuilder,
    CSVTypoDetectionService,
)
from .db import SQLConnectionManager, MariaDBConnectionManager
from .services.file import TomlFileService, CSVFileService, TextFileService
from .workflows.v10 import (
    V10_Runner,
    V10TenantSelectionFlow,
    TenantACDMappingFlow,
    TenantIDEAuditFlow,
    TenantCleanUpAuditFlow,
    ValidateCSVStateMappingFlow,
)

from .workflows.v11 import V11_Runner, V11TenantSelectionFlow
from .services.file import JSONFileService, BinaryFileService
from .services.lifecycle import (
    StartupCoordinator,
    EnvironmentService,
    PlaywrightInstaller,
)

from .services.browser import BrowserSessionFactory
from .services.auth.session import SessionRegistry
from .services.profiles import (
    ProfileRegistry,
    ProfileSerializer,
    ProfileBuilder,
    ProfileConfig,
    ProfileService,
)
from .services.intra.v10 import IntraAuthService as V10AuthService
from .services.navigation.v10 import ProviderNavigator as V10ProviderNavigator
from .services.provider_capture.v10 import (
    ProviderCaptureService as V10ProviderCaptureService,
    ProviderConfigExtractor as V10ProviderConfigExtractor,
    ProviderScreenshotService as V10ProviderScreenshotService,
    ProviderTriggerExtractor as V10ProviderTriggerExtractor,
)
from .services.intra.v11.intra_auth_service import (
    IntraAuthService as V11AuthService,
)
from .services.intra.v11.intra_token_api import IntraTokenApi
from .services.intra.v11.intra_token_manager import IntraTokenManager
from .services.intra.v11.intra_token_service import IntraTokenService
from .services.auth.browser_auth_service import BrowserAuthService
from .services.image import ImageStitchingService
from .services.provider_capture import (
    ProviderCaptureReportBuilder,
    ProviderConfigurationMerger,
)
from .services.tenant_capture import TenantCaptureReportBuilder


from .enums import INTRAVERSION


class App:

    def __init__(
        self,
    ):
        self.cli = CLI()
        self._toml_file_service = TomlFileService(self.cli)
        self._app_config = AppConfig(self.cli)
        self._state_config = StateConfig(self.cli)
        self._config_service = ConfigService(
            self.cli,
            toml_file_service=self._toml_file_service,
            app_config=self._app_config,
            state_config=self._state_config,
        )

        self._environment_service = EnvironmentService(self.cli)
        self._playwright_installer = PlaywrightInstaller(self.cli)

        self._http_session = Session()
        self._network_throttle = NetworkThrottle(self.cli)
        self._network_client = NetworkClient(self._http_session)
        self.prompts = Prompts(self.cli)
        self._json_file_service = JSONFileService(self.cli)
        self._binary_file_service = BinaryFileService(self.cli)
        self._csv_file_service = CSVFileService(self.cli)
        self._text_file_service = TextFileService(self.cli)
        self._sql_conn_manager = SQLConnectionManager(self.cli)
        self._mariadb_conn_manager = MariaDBConnectionManager(self.cli)
        self._image_stitching_service = ImageStitchingService()
        # -----SERVICES-----
        self._session_registry = SessionRegistry()
        self._browser_session_factory = BrowserSessionFactory(
            self.cli, session_registry=self._session_registry
        )

        # -----BROWSER PROFILES-----
        self._profile_config = ProfileConfig(self.cli)
        self._profile_builder = ProfileBuilder(self.cli)
        self._profile_serializer = ProfileSerializer(self.cli)
        self._profile_registry = ProfileRegistry(self.cli)

        self._profile_service = ProfileService(
            cli=self.cli,
            profile_config=self._profile_config,
            profile_registry=self._profile_registry,
            profile_serializer=self._profile_serializer,
            profile_builder=self._profile_builder,
            json_file_service=self._json_file_service,
        )

        # -----TENANT-------
        self._tenant_dal = TenantDAL()
        self._tenant_query_worker = TenantQueryWorker(
            cli=self.cli, dal=self._tenant_dal
        )
        self._tenant_service = TenantService(
            cli=self.cli, db=self._sql_conn_manager, worker=self._tenant_query_worker
        )

        self._v11_tenant_dal = V11TenantDAL()
        self._v11_tenant_query_worker = V11TenantQueryWorker(
            cli=self.cli, dal=self._v11_tenant_dal
        )
        self._v11_tenant_service = V11TenantService(
            cli=self.cli,
            db=self._mariadb_conn_manager,
            worker=self._v11_tenant_query_worker,
        )

        # -----TENANT CLEANUP-------
        self._tenant_cleanup_dal = TenantCleanupAuditDAL()
        self._tenant_cleanup_query_worker = TenantCleanupAuditQueryWorker(
            cli=self.cli, dal=self._tenant_cleanup_dal
        )
        self._tenant_cua_service = TenantCleanUpAuditService(
            cli=self.cli,
            db=self._sql_conn_manager,
            worker=self._tenant_cleanup_query_worker,
        )
        self._tenant_cua_sheet_service = TenantCleanupAuditSheetService(cli=self.cli)

        # -----TENANT IDE-------
        self._tenant_idea_dal = TenantIDEAuditDAL()
        self._tenant_idea_query_worker = TenantIDEAuditQueryWorker(
            cli=self.cli, dal=self._tenant_idea_dal
        )
        self._tenant_idea_service = TenantIDEAuditService(
            cli=self.cli,
            db=self._sql_conn_manager,
            worker=self._tenant_idea_query_worker,
        )
        self._tenant_idea_sheet_service = TenantIDEAuditSheetService(cli=self.cli)
        # -----TENANT PROVIDERS-------
        self._provider_dal = ProviderDAL()
        self._provider_query = ProviderQueryWorker(cli=self.cli, dal=self._provider_dal)
        self._provider_service = ProviderService(
            cli=self.cli, db=self._sql_conn_manager, worker=self._provider_query
        )
        self._provider_resolver = ProviderResolver(
            cli=self.cli,
            prompts=self.prompts,
            get_configs=self._config_service.get_state_config,
        )
        # -----ELK-------
        self._elk_api = ELKAPI(
            cli=self.cli,
            network_client=self._network_client,
            network_throttle=self._network_throttle,
        )
        self._elk_service = ELKService(cli=self.cli, elk_api=self._elk_api)

        # -----STATE MAPPING-------
        self._state_mapping_analyzer = StateMappingAnalyzer(
            self.cli, get_configs=self._config_service.get_state_config
        )
        self._state_mapping_sheet_service = StateMappingSheetService(self.cli)
        self._csv_validation_service = CSVValidationService(self.cli)
        self._rule_state_coverage_service = RuleStateCoverageService(self.cli)
        self._csv_validation_report_service = CSVValidationReportService(self.cli)
        self._typo_matcher = TypoMatcher()
        self._typo_reference_builder = TypoReferenceBuilder(self._provider_resolver)
        self._csv_typo_detection_service = CSVTypoDetectionService(
            self.cli, self._typo_reference_builder, self._typo_matcher
        )

        self._start_up_coordinator = StartupCoordinator(
            cli=self.cli,
            environment_service=self._environment_service,
            local_checks=[
                self._profile_service,
                self._playwright_installer,
            ],
        )

        # -----TOKEN MANAGEMENT-----
        self._token_api = IntraTokenApi(
            network_client=self._network_client,
            network_throttle=self._network_throttle,
        )

        self._token_manager = IntraTokenManager(
            session_registry=self._session_registry,
            token_api=self._token_api,
        )

        self._token_service = IntraTokenService(
            token_manager=self._token_manager,
        )

        # -----AUTHENTICATION-----
        self._v10_auth_service = V10AuthService(
            cli=self.cli,
            session_registry=self._session_registry,
            profile_registry=self._profile_registry,
            provider=INTRAVERSION.V10,
            get_login_timeout=self._config_service.get_login_timeout,
        )
        self._v11_auth_service = V11AuthService(
            cli=self.cli,
            session_registry=self._session_registry,
            profile_registry=self._profile_registry,
            provider=INTRAVERSION.V11,
            get_login_timeout=self._config_service.get_login_timeout,
            token_manager=self._token_manager,
            token_service=self._token_service,
        )

        self._browser_auth_service = BrowserAuthService(
            providers={
                INTRAVERSION.V10: self._v10_auth_service,
                INTRAVERSION.V11: self._v11_auth_service,
            }
        )

        # -----PROVIDER CAPTURE-----
        self._v10_provider_navigator = V10ProviderNavigator(
            self.cli, self._profile_registry
        )
        self._v10_provider_config_extractor = V10ProviderConfigExtractor(
            self.cli, self._profile_registry
        )
        self._v10_provider_trigger_extractor = V10ProviderTriggerExtractor(
            self.cli, self._profile_registry
        )
        self._v10_provider_screenshot_service = V10ProviderScreenshotService(
            self.cli, self._profile_registry, self._image_stitching_service
        )

        self._v10_provider_capture_service = V10ProviderCaptureService(
            cli=self.cli,
            provider_navigator=self._v10_provider_navigator,
            config_extractor=self._v10_provider_config_extractor,
            trigger_extractor=self._v10_provider_trigger_extractor,
            screenshot_service=self._v10_provider_screenshot_service,
            binary_file_service=self._binary_file_service,
        )
        self._provider_config_merger = ProviderConfigurationMerger()
        self._provider_capture_report_builder = ProviderCaptureReportBuilder(
            self._provider_service, self._provider_config_merger
        )
        self._tenant_capture_report_builder = TenantCaptureReportBuilder(
            self._provider_capture_report_builder
        )
        # -----v10 FLOWS-------
        self._v10_tenant_selection_flow = V10TenantSelectionFlow(
            cli=self.cli,
            prompts=self.prompts,
            config_service=self._config_service,
            tenant_service=self._tenant_service,
        )
        self._tenant_cua_flow = TenantCleanUpAuditFlow(
            cli=self.cli,
            tenant_audit_service=self._tenant_cua_service,
            reports=self._tenant_cua_sheet_service,
        )
        self._tenant_idea_flow = TenantIDEAuditFlow(
            cli=self.cli,
            tenant_ide_audit_service=self._tenant_idea_service,
            reports=self._tenant_idea_sheet_service,
        )
        self._tenant_state_mapping_flow = TenantACDMappingFlow(
            cli=self.cli,
            prompts=self.prompts,
            provider_service=self._provider_service,
            elk_service=self._elk_service,
            provider_resolver=self._provider_resolver,
            state_mapping_analyzer=self._state_mapping_analyzer,
            reports=self._state_mapping_sheet_service,
            get_app_config=self._config_service.get_app_config,
        )

        self._validate_csv_state_mapping_flow = ValidateCSVStateMappingFlow(
            cli=self.cli,
            prompts=self.prompts,
            provider_service=self._provider_service,
            csv_file_service=self._csv_file_service,
            csv_validation_service=self._csv_validation_service,
            rule_state_coverage_service=self._rule_state_coverage_service,
            csv_validation_report_service=self._csv_validation_report_service,
            csv_typo_detection_service=self._csv_typo_detection_service,
            text_file_service=self._text_file_service,
        )

        # -----v11 FLOWS-------
        self._v11_tenant_selection_flow = V11TenantSelectionFlow(
            cli=self.cli,
            prompts=self.prompts,
            config_service=self._config_service,
            tenant_service=self._v11_tenant_service,
        )

    def run(self):
        self.start_up()
        while True:
            choice = self.prompts.welcome_main_menu()
            if choice == V10_RUN_MENU.QUIT:
                sys.exit(0)
            else:
                self.run_choice(choice)

    def run_choice(self, choice: MAIN_RUN_MENU):
        if choice == MAIN_RUN_MENU.BEFORE_MIGRATION:

            V10_Runner(
                cli=self.cli,
                prompts=self.prompts,
                config_service=self._config_service,
                tenant_selection_flow=self._v10_tenant_selection_flow,
                tenant_cua_flow=self._tenant_cua_flow,
                tenant_idea_flow=self._tenant_idea_flow,
                tenant_state_map_flow=self._tenant_state_mapping_flow,
                validate_csv_state_mapping_flow=self._validate_csv_state_mapping_flow,
            ).run()
        elif choice == MAIN_RUN_MENU.AFTER_MIGRATION:
            V11_Runner(
                cli=self.cli,
                prompts=self.prompts,
                config_service=self._config_service,
                tenant_selection_flow=self._v11_tenant_selection_flow,
            ).run()
        else:
            return

    def start_up(self):
        self._start_up_coordinator.run_app_start_checks()
        self.prompts.welcome_message()

    def shutdown(self) -> None:
        self._token_service.stop_all()
        self._http_session.close()
