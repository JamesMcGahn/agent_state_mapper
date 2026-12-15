#TODOS

## State Mapping Analysis

- [x] Create the external TOML configuration loader.
- [x] Define the common and provider-specific configuration files.
- [x] Query distinct provider types from each node and populate the aliases.
- [x] Implement the provider resolver using those aliases.
- [x] Validate provider identification against known base states.
- [x] Add existing V10 mapping translation and customer overrides.
- [x] Implement exact state + AUX combination mappings.
- [x] Add keyword-based AUX inference.
- [x] Implement provider base states mapping
- [x] Implement observed unmatched states
- [x] Generate the Excel report with mapping sources and review flags.

## Database Connector Refactor

- [x] Define the small `DBConnect` abstract interface: `connect(settings)`, `disconnect()`, `fetch_all()`, and `fetch_one()`.
- [x] Define a shared `DBSettings` dataclass for resolved connection details; keep platform-specific `Node`, namespace, and `DB_NAME` choices outside the connector interface.
- [x] Agree on fetch return shapes, behavior when disconnected, and connection error handling for both implementations.
- [x] Adapt `SQLConnectionManager` to inherit `DBConnect`, keeping fetch implementations and cursor cleanup in the concrete connector.
- [x] Build `DBSettings` in the calling service from the selected node and database role; keep connector construction and injection in `App`.
- [x] Update service, query worker, and DAL dependencies to use the shared interface where appropriate.
- [x] Verify existing SQL Server workflows still work before adding the MariaDB implementation.

## Platform Configuration: Nodes and Namespaces

- [x] Keep existing-platform nodes and V11 namespaces as separate configuration models and collections.
- [x] Confirm whether each V11 namespace has its own database or shares a database with other namespaces and requires a query filter.
- [x] Decide whether namespaces contain connection details or reference a separate database configuration based on that relationship.
- [x] Make the nodes section optional so V11-only use does not require existing-platform configuration; likewise allow existing-platform-only use.
- [x] Separate parsing and validation for nodes and namespaces; distinguish absent optional configuration from malformed entries.
- [x] Generate an app settings template in the config folder with empty sections or commented examples instead of populated default nodes.
- [x] Validate required platform configuration when a workflow is selected; require both platforms for a comparison.

## Optional Credentials and CLI Prompts

- [x] Allow credentials to be omitted from app settings without rejecting an otherwise valid connection configuration.
- [x] Resolve credentials after the user selects a node or namespace: use saved values and prompt only for missing values.
- [x] Support shared credentials for existing-platform nodes and separately scoped credentials for MariaDB connections.
- [x] Hide password input and avoid exposing credentials in logs or dataclass representations.
- [x] Keep prompted credentials in memory for the session, scoped to the appropriate connection;
- [x] Keep file loading and CLI prompts outside connectors; pass complete resolved `DBSettings` to `connect()`.
- [x] Check saved, partially configured, and entirely missing credentials, plus prompt cancellation and failed authentication behavior.

## MariaDB Connector and V11 Data Access

- [x] Select the MariaDB driver and confirm required connection options, including port and TLS settings.
- [x] Implement the MariaDB connector against `DBConnect`, with its own connection state, fetch methods, and cursor cleanup.
- [ ] Add V11 services and DAL queries for the namespace schema, using the driver's parameter syntax.
- [ ] Keep platform-specific SQL in separate DALs; do not assume existing SQL Server queries can run against MariaDB.
- [ ] Verify both connectors can operate independently and disconnecting one does not affect the other.
- [ ] Check parameter passing, empty results, query failures, cursor cleanup, and connection failures.

## Cross-Version Configuration Comparison

- [ ] Define which configuration fields to compare and how existing-platform tenants/providers map to V11 namespaces/providers.
- [ ] Define a common configuration model and translate each platform's query results into it.
- [ ] Build a workflow that selects both platform targets and retrieves their configurations through the appropriate services.
- [ ] Implement comparison logic over the common model, including missing entries and changed values.
- [ ] Decide how to present comparison results and verify them with known matching and differing configurations.

Phase 1 — CSV validator

- [x] Add main menu option.
- [ ] Define shared CSV column headers.
- [ ] Create validation models and severity enum.
- [ ] Implement file and structural validation.
- [ ] Implement field validation.
- [ ] Implement duplicate detection.
- [ ] Implement conflicting mapping detection.
- [ ] Implement case-difference warnings.
- [ ] Implement instance-level row counts.
- [ ] Implement CLI validation report.
- [ ] Add permanent import reminder.
