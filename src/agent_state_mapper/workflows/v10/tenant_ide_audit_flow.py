from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...cli import CLI
    from ...services.ide_audit import TenantIDEAuditService, TenantIDEAuditSheetService

from ...models.tenant import TenantSelection


class TenantIDEAuditFlow:

    def __init__(
        self,
        cli: CLI,
        tenant_ide_audit_service: TenantIDEAuditService,
        reports: TenantIDEAuditSheetService,
    ):
        self._cli = cli
        self._tenant_ide_audit_service = tenant_ide_audit_service
        self._reports = reports

    def run(self, tenant_selection: TenantSelection) -> None:
        audit_result = self._tenant_ide_audit_service.clean_up_audit(
            tenant_selection=tenant_selection
        )
        compare_output = self._reports.get_output_path(
            file_name=f"{tenant_selection.tenant.name}_ide_versions",
            tenant=tenant_selection.tenant,
        )
        self._reports.write_analyze(
            audit_result=audit_result, output_path=compare_output
        )
