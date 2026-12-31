from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...db import DBConnect

from datetime import datetime, time


class ProviderDAL:

    def fetch_acd_providers(
        self, db: DBConnect, tenant_id: int
    ) -> list[tuple[str, str, str, str]]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT DISTINCT 
            ucr.provider_instance_guid, 
            p.ui_display_name, 
            p.name,
            pr.name AS provider_type
        FROM USER_CROSS_REF ucr WITH (nolock)
        JOIN ka_user ku WITH (nolock)
            ON ku.ka_user_guid = ucr.user_id
        JOIN PROVIDER_INSTANCE p WITH (nolock)
            ON p.provider_instance_guid = ucr.provider_instance_guid
        JOIN PROVIDER pr (nolock)
            ON p.provider_guid = pr.provider_guid
        WHERE ku.archived = 0
            AND ucr.tenant_id = @tenant_id
            AND pr.provider_parent_guid = '5988A718-41A5-4154-A7D5-AB742810234C'
        ORDER BY p.ui_display_name
        """
        rows = db.fetch_all(QUERY, (tenant_id,))
        return [(str(row[0]), str(row[1]), str(row[2]), str(row[3])) for row in rows]

    def fetch_chat_providers(
        self, db: DBConnect, tenant_id: int
    ) -> list[tuple[str, str, str, str]]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT DISTINCT
            ucr.provider_instance_guid,
            p.ui_display_name,
            p.name,
            pr.name AS provider_type
        FROM USER_CROSS_REF ucr WITH (nolock)
        JOIN ka_user ku WITH (nolock)
            ON ku.ka_user_guid = ucr.user_id
        JOIN PROVIDER_INSTANCE p WITH (nolock)
            ON p.provider_instance_guid = ucr.provider_instance_guid
        JOIN PROVIDER pr (nolock)
            ON p.provider_guid = pr.provider_guid
        WHERE ku.archived = 0
            AND ucr.tenant_id = @tenant_id
            AND pr.provider_parent_guid = '3C806A13-5CD5-4BC9-A2AF-33FA8AFA66C5'
        ORDER BY p.ui_display_name
        """
        rows = db.fetch_all(QUERY, (tenant_id,))
        return [(str(row[0]), str(row[1]), str(row[2]), str(row[3])) for row in rows]

    def fetch_wfm_providers(
        self, db: DBConnect, tenant_id: int
    ) -> list[tuple[str, str, str, str]]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT DISTINCT
            ucr.provider_instance_guid,
            p.ui_display_name,
            p.name,
            pr.name AS provider_type
        FROM USER_CROSS_REF ucr WITH (nolock)
        JOIN ka_user ku WITH (nolock)
            ON ku.ka_user_guid = ucr.user_id
        JOIN PROVIDER_INSTANCE p WITH (nolock)
            ON p.provider_instance_guid = ucr.provider_instance_guid
        JOIN PROVIDER pr (nolock)
            ON p.provider_guid = pr.provider_guid
        WHERE ku.archived = 0
            AND ucr.tenant_id = @tenant_id
            AND pr.provider_parent_guid = 'BFDB0C94-7F7E-4BF2-8573-B1280898B5EE'
        ORDER BY p.ui_display_name
        """
        rows = db.fetch_all(QUERY, (tenant_id,))
        return [(str(row[0]), str(row[1]), str(row[2]), str(row[3])) for row in rows]

    def fetch_intra_providers(
        self, db: DBConnect, tenant_id: int
    ) -> list[tuple[str, str, str, str]]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT DISTINCT
			p.provider_instance_guid,
            p.ui_display_name,
            p.name,
            pr.name AS provider_type,
			pr.provider_parent_guid
        FROM PROVIDER_INSTANCE p WITH (nolock)
        JOIN PROVIDER pr (nolock)
            ON p.provider_guid = pr.provider_guid
        WHERE  p.tenant_id = @tenant_id
            AND pr.provider_parent_guid not in ('BFDB0C94-7F7E-4BF2-8573-B1280898B5EE','5988A718-41A5-4154-A7D5-AB742810234C','3C806A13-5CD5-4BC9-A2AF-33FA8AFA66C5')
			AND pr.name <> 'UMA'
        ORDER BY p.ui_display_name
        """
        rows = db.fetch_all(QUERY, (tenant_id,))
        return [(str(row[0]), row[1], str(row[2]), str(row[3])) for row in rows]

    def fetch_intra_call_provider(
        self, db: DBConnect, tenant_id: int
    ) -> None | tuple[str, str, str, str]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT
            p.provider_instance_guid,
            p.ui_display_name,
            p.name,
            pr.name AS provider_type
        FROM PROVIDER_INSTANCE p WITH (NOLOCK)
        JOIN PROVIDER pr WITH (NOLOCK)
            ON p.provider_guid = pr.provider_guid
        WHERE
            p.tenant_id = @tenant_id
            and pr.name = 'id_intra_call'
            
        ORDER BY
            p.ui_display_name;
        """
        row = db.fetch_one(QUERY, (tenant_id,))
        if row is not None:
            return (str(row[0]), str(row[1]), str(row[2]), str(row[3]))
        return None

    def fetch_intra_call_state_config(
        self, db: DBConnect, tenant_id: int, intra_call_id: str
    ) -> None | str:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT
            pcv.string_value
        FROM PROVIDER_INSTANCE_CONFIG_VALUE pcv WITH (NOLOCK)
        JOIN PROVIDER_CONFIG_PARAMETER pcp WITH (NOLOCK)
            ON pcv.provider_config_parameter_guid =
            pcp.provider_config_parameter_guid
        WHERE
            pcv.provider_instance_guid =?
            and pcp.name = 'id_intra_call_tenant_state_mapping_key_values'
            and pcv.tenant_id = @tenant_id
        """
        row = db.fetch_one(
            QUERY,
            (
                tenant_id,
                intra_call_id,
            ),
        )
        if row is not None:
            return str(row[0])
        return None

    def fetch_provider_config(self, db: DBConnect, tenant_id: int, guid: str) -> list[
        tuple[
            str,
            str | None,
            str | None,
            int | None,
            bool | None,
            str | None,
            float | None,
            datetime | None,
            time | None,
        ]
    ]:

        QUERY = """
        DECLARE @tenant_id INT = ?;

        SELECT
            pcp.name,
            lang.display_name,
            pcv.string_value,
            pcv.int_value,
            pcv.bool_value,
            pcv.guid_value,
            pcv.double_value,
            pcv.date_value,
            pcv.time_value
        FROM PROVIDER_INSTANCE_CONFIG_VALUE pcv WITH (NOLOCK)
        JOIN PROVIDER_CONFIG_PARAMETER pcp WITH (NOLOCK)
            ON pcv.provider_config_parameter_guid =
            pcp.provider_config_parameter_guid
        LEFT JOIN LANGUAGE_TEXT_IDENTIFIER lang WITH (NOLOCK)
			ON pcp.name = lang.name
        WHERE
            pcv.provider_instance_guid = ?
		AND
            pcv.tenant_id = @tenant_id
        ORDER BY pcp.display_order
        """
        rows = db.fetch_all(
            QUERY,
            (
                tenant_id,
                guid,
            ),
        )

        return [
            (
                str(row[0]),
                row[1],
                row[2],
                row[3],
                row[4],
                row[5],
                row[6],
                row[7],
                row[8],
            )
            for row in rows
        ]

    def fetch_acd_queues(
        self, db: DBConnect, tenant_id: int, guid: str
    ) -> list[tuple[str]]:
        QUERY = """
        DECLARE @tenant_id INT = ?;
        SET NOCOUNT ON
        SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED

        SELECT
            name,
            acd_queue_guid
        FROM acd_queue
        WHERE tenant_id = @tenant_id
        and provider_instance_guid =?
        """
        rows = db.fetch_all(
            QUERY,
            (
                tenant_id,
                guid,
            ),
        )
        return [(row[0],) for row in rows]

    def fetch_acd_provider_states(
        self, db: DBConnect, tenant_id: int, guid: str
    ) -> list[tuple[str]]:
        QUERY = """
        DECLARE @tenant_id INT = ?;
        SELECT DISTINCT name as state
        FROM AGENT_STATES WITH (NOLOCK)
        WHERE provider_instance_guid = ?
        AND tenant_id = @tenant_id
        """
        rows = db.fetch_all(
            QUERY,
            (
                tenant_id,
                guid,
            ),
        )
        return [(str(row[0]),) for row in rows]

    def fetch_state_rule_usage(
        self, db: DBConnect, tenant_id: int, guid: str
    ) -> list[tuple[str, str, str | None, int]]:
        QUERY = """
        DECLARE @tenantId INT = ? ;

        ;WITH rule_condition_split AS (
            -- Anchor member: first segment
            SELECT
                upedfi.ui_provider_external_data_field_instance_guid,
                upedfi.rule_guid,
                upedfi.provider_instance_guid,
                CAST(CASE WHEN CHARINDEX('|', r.rhs) > 0 THEN LEFT(r.rhs, CHARINDEX('|', r.rhs) - 1)
                    ELSE r.rhs END AS NVARCHAR(MAX)) AS providerState,
                CAST(SUBSTRING(r.rhs, CHARINDEX('|', r.rhs) + 1, DATALENGTH(r.rhs)) AS NVARCHAR(MAX)) AS remainder,
                CAST(CASE WHEN upv.value IS NOT NULL AND DATALENGTH(upv.value) > 0 THEN upv.value
                    ELSE NULL END AS NVARCHAR(MAX)) AS AuxCode
            FROM ui_provider_external_data_field_instance upedfi WITH (NOLOCK)
            CROSS APPLY (SELECT CAST(upedfi.rhs_value AS NVARCHAR(MAX)) AS rhs) r
            INNER JOIN ui_provider_external_data_field upedf WITH (NOLOCK)
                ON upedf.ui_provider_external_data_field_guid = upedfi.ui_provider_external_data_field_guid
            LEFT JOIN ui_param_value upv WITH (NOLOCK)
                ON upv.ui_provider_external_data_field_instance_guid = upedfi.ui_provider_external_data_field_instance_guid
            WHERE upedfi.tenant_id = @tenantId
            AND upedf.name = 'current_agent_state'

            UNION ALL

            -- Recursive member: handle pipe and last segment
            SELECT
                ui_provider_external_data_field_instance_guid,
                rule_guid,
                provider_instance_guid,
                CAST(CASE WHEN CHARINDEX('|', remainder) > 0 THEN LEFT(remainder, CHARINDEX('|', remainder) - 1)
                        ELSE remainder END AS NVARCHAR(MAX)),
                CAST(CASE WHEN CHARINDEX('|', remainder) > 0
                        THEN SUBSTRING(remainder, CHARINDEX('|', remainder) + 1, DATALENGTH(remainder))
                        ELSE N'' END AS NVARCHAR(MAX)),
                AuxCode
            FROM rule_condition_split
            WHERE remainder <> N''
        ),
        usage AS (
            -- One row per (instance, state, aux code, rule)
            SELECT DISTINCT
                pi.ui_display_name                AS acd_instance_name,
                t.provider_instance_guid,
                t.providerState,
                t.AuxCode,
                CAST(t.rule_guid AS NVARCHAR(36)) AS rule_guid
            FROM (
                -- RuleEvent 1
                SELECT DISTINCT
                    upei.rule_guid,
                    upei.provider_instance_guid,
                    CAST(CASE WHEN v.val LIKE '%|%' THEN LTRIM(RTRIM(LEFT(v.val, CHARINDEX('|', v.val) - 1)))
                            ELSE LTRIM(RTRIM(v.val)) END AS NVARCHAR(MAX)) AS providerState,
                    CAST(CASE WHEN v.val LIKE '%|%'
                            THEN NULLIF(LTRIM(RTRIM(RIGHT(v.val, CHARINDEX('|', REVERSE(v.val)) - 1))), N'')
                            ELSE NULL END AS NVARCHAR(MAX)) AS AuxCode
                FROM ui_param_field upf WITH (NOLOCK)
                INNER JOIN ui_param_field_value upfv WITH (NOLOCK)
                    ON upf.ui_param_field_guid = upfv.ui_param_field_guid
                CROSS APPLY (SELECT CAST(upfv.value AS NVARCHAR(MAX)) AS val) v
                INNER JOIN ui_provider_event_instance upei WITH (NOLOCK)
                    ON upei.ui_provider_event_instance_guid = upfv.ui_provider_event_instance_guid
                WHERE upei.tenant_id = @tenantId
                AND upf.name IN (
                    'agent_state_changed_to_list',
                    'time_in_off_call_state_selector',
                    'time_in_state_selector',
                    'number_of_times_in_off_call_state_selector',
                    'number_of_times_in_state_selector'
                )

                UNION

                -- RuleEvent 2
                SELECT DISTINCT
                    upei.rule_guid,
                    upei.provider_instance_guid,
                    CAST(upfv.value AS NVARCHAR(MAX)) AS providerState,
                    CAST(
                        CASE WHEN DATALENGTH(aux.value) > 0 THEN aux.value END
                        AS NVARCHAR(MAX)
                    ) AS AuxCode
                FROM ui_param_field upf WITH (NOLOCK)
                INNER JOIN ui_param_field_value upfv WITH (NOLOCK)
                    ON upf.ui_param_field_guid = upfv.ui_param_field_guid
                INNER JOIN ui_provider_event_instance upei WITH (NOLOCK)
                    ON upei.ui_provider_event_instance_guid = upfv.ui_provider_event_instance_guid
                LEFT JOIN (
                    SELECT pv.ui_provider_event_instance_guid, pv.value
                    FROM ui_param_value pv WITH (NOLOCK)
                    INNER JOIN ui_param p WITH (NOLOCK)
                        ON p.ui_param_guid = pv.ui_param_guid
                    WHERE p.name = 'id_aux_code'
                    AND pv.tenant_id = @tenantId
                ) AS aux
                    ON aux.ui_provider_event_instance_guid = upei.ui_provider_event_instance_guid
                WHERE upf.name = 'id_current_agent_state'
                AND upei.tenant_id = @tenantId

                UNION

                -- RuleCondition (from CTE)
                SELECT
                    rule_guid,
                    provider_instance_guid,
                    providerState,
                    AuxCode
                FROM rule_condition_split

                UNION

                -- RuleAction 1
                SELECT DISTINCT
                    upai.rule_guid,
                    upai.provider_instance_guid,
                    CAST(upv.value AS NVARCHAR(MAX)) AS providerState,
                    CAST(CASE WHEN upvaux.value IS NOT NULL AND DATALENGTH(upvaux.value) > 0 THEN upvaux.value
                            ELSE NULL END AS NVARCHAR(MAX)) AS AuxCode
                FROM ui_param up WITH (NOLOCK)
                INNER JOIN ui_param_value upv WITH (NOLOCK)
                    ON up.ui_param_guid = upv.ui_param_guid
                INNER JOIN ui_provider_action_instance upai WITH (NOLOCK)
                    ON upai.ui_provider_action_instance_guid = upv.ui_provider_action_instance_guid
                LEFT JOIN (
                    SELECT upvaux.ui_provider_action_instance_guid, upvaux.value
                    FROM ui_param_value upvaux WITH (NOLOCK)
                    INNER JOIN ui_param upaux WITH (NOLOCK)
                        ON upaux.ui_param_guid = upvaux.ui_param_guid
                    WHERE upaux.name = 'id_change_agent_state_from_aux'
                    AND upvaux.tenant_id = @tenantId
                ) AS upvaux ON upvaux.ui_provider_action_instance_guid = upai.ui_provider_action_instance_guid
                WHERE upai.tenant_id = @tenantId
                AND up.name = 'id_change_agent_state_from'
                AND upv.value IS NOT NULL
                AND DATALENGTH(upv.value) > 0

                UNION

                -- RuleAction 2
                SELECT DISTINCT
                    upai.rule_guid,
                    upai.provider_instance_guid,
                    CAST(upv.value AS NVARCHAR(MAX)) AS providerState,
                    CAST(CASE WHEN upvaux.value IS NOT NULL AND DATALENGTH(upvaux.value) > 0 THEN upvaux.value
                            ELSE NULL END AS NVARCHAR(MAX)) AS AuxCode
                FROM ui_param up WITH (NOLOCK)
                INNER JOIN ui_param_value upv WITH (NOLOCK)
                    ON up.ui_param_guid = upv.ui_param_guid
                INNER JOIN ui_provider_action_instance upai WITH (NOLOCK)
                    ON upai.ui_provider_action_instance_guid = upv.ui_provider_action_instance_guid
                LEFT JOIN (
                    SELECT upvaux.ui_provider_action_instance_guid, upvaux.value
                    FROM ui_param_value upvaux WITH (NOLOCK)
                    INNER JOIN ui_param upaux WITH (NOLOCK)
                        ON upaux.ui_param_guid = upvaux.ui_param_guid
                    WHERE upaux.name = 'id_change_agent_state_to_aux'
                    AND upvaux.tenant_id = @tenantId
                ) AS upvaux ON upvaux.ui_provider_action_instance_guid = upai.ui_provider_action_instance_guid
                WHERE upai.tenant_id = @tenantId
                    AND up.name = 'id_change_agent_state_to'
                    AND upv.value IS NOT NULL
                    AND DATALENGTH(upv.value) > 0

                UNION

                -- RuleAction 3 (before offer change)
                SELECT DISTINCT
                    upai.rule_guid,
                    TRY_CAST(t.acdProviderIntanceGuid AS UNIQUEIDENTIFIER) AS provider_instance_guid,
                    CAST(upfv.value AS NVARCHAR(MAX)) AS providerState,
                    CAST(CASE WHEN upfvaux.auxCode IS NOT NULL AND DATALENGTH(upfvaux.auxCode) > 0 THEN upfvaux.auxCode
                            ELSE NULL END AS NVARCHAR(MAX)) AS AuxCode
                FROM ui_param_field upf WITH (NOLOCK)
                INNER JOIN ui_param_field_value upfv WITH (NOLOCK)
                    ON upf.ui_param_field_guid = upfv.ui_param_field_guid
                INNER JOIN ui_provider_action_instance upai WITH (NOLOCK)
                    ON upai.ui_provider_action_instance_guid = upfv.ui_provider_action_instance_guid
                LEFT JOIN (
                    SELECT upfv.ui_provider_action_instance_guid, CAST(upfv.value AS NVARCHAR(MAX)) AS acdProviderIntanceGuid
                    FROM ui_param_field upf WITH (NOLOCK)
                    INNER JOIN ui_param_field_value upfv WITH (NOLOCK)
                        ON upf.ui_param_field_guid = upfv.ui_param_field_guid
                    WHERE upf.name = 'id_acd_provider_instance'
                    AND upfv.tenant_id = @tenantId
                ) AS t ON t.ui_provider_action_instance_guid = upai.ui_provider_action_instance_guid
                LEFT JOIN (
                    SELECT upfv.ui_provider_action_instance_guid, CAST(upfv.value AS NVARCHAR(MAX)) AS auxCode
                    FROM ui_param_field upf WITH (NOLOCK)
                    INNER JOIN ui_param_field_value upfv WITH (NOLOCK)
                        ON upf.ui_param_field_guid = upfv.ui_param_field_guid
                    WHERE upf.name = 'id_aux_code'
                    AND upfv.tenant_id = @tenantId
                ) AS upfvaux ON upfvaux.ui_provider_action_instance_guid = upai.ui_provider_action_instance_guid
                WHERE upai.tenant_id = @tenantId
                AND upf.name = 'id_before_offer_change_agent_state_to'
                AND upfv.value IS NOT NULL
                AND DATALENGTH(upfv.value) > 0
            ) AS t
            INNER JOIN provider_instance pi WITH (NOLOCK)
                ON pi.provider_instance_guid = t.provider_instance_guid
        )

        SELECT
            provider_instance_guid AS [Provider Instance GUID],
            providerState          AS [Provider State],
            AuxCode                AS [Aux Code],
            COUNT(*)               AS [Rule Count]
        FROM usage
        WHERE provider_instance_guid = ?
        GROUP BY acd_instance_name, provider_instance_guid, providerState, AuxCode
        OPTION (MAXRECURSION 0);
        """
        rows = db.fetch_all(
            QUERY,
            (
                tenant_id,
                guid,
            ),
        )
        return [(row[0], row[1], row[2], row[3]) for row in rows]
