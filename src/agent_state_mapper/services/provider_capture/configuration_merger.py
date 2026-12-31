from __future__ import annotations

from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ...models.provider_capture import ConfigurationField
    from ...models.provider import ProviderConfigurationField

from ...models.provider_capture import ProviderMergedConfigField

from collections import defaultdict


class ProviderConfigurationMerger:

    def _build_lookup[T](
        self,
        fields: list[T],
        get_name: Callable[[T], str | None],
    ) -> dict[str, list[T]]:
        lookup: defaultdict[str, list[T]] = defaultdict(list)
        for field in fields:
            field_name = get_name(field)
            if field_name is None or not field_name.strip():
                continue

            field_name = field_name.strip()
            lookup[field_name].append(field)
        return lookup

    def merge(
        self,
        ui_fields: list[ConfigurationField],
        db_fields: list[ProviderConfigurationField],
    ) -> list[ProviderMergedConfigField]:
        merged_fields: list[ProviderMergedConfigField] = []
        matched_names: set[str] = set()

        ui_lookup = self._build_lookup(ui_fields, lambda field: field.name)
        db_lookup = self._build_lookup(db_fields, lambda field: field.display_name)

        for ui_field in ui_fields:
            field_name = ui_field.name.strip()

            ui_list = ui_lookup.get(field_name, [])
            db_list = db_lookup.get(field_name, [])

            # Unique Match
            if len(db_list) == 1 and len(ui_list) == 1:
                merged_fields.append(
                    ProviderMergedConfigField(
                        ui_field=ui_field, db_field=db_list[0], is_ambiguous=False
                    )
                )
                matched_names.add(field_name)
            # Ambiguous
            elif ui_list and db_list:
                merged_fields.append(
                    ProviderMergedConfigField(
                        ui_field=ui_field, db_field=None, is_ambiguous=True
                    )
                )
            # UI Only
            else:
                merged_fields.append(
                    ProviderMergedConfigField(
                        ui_field=ui_field, db_field=None, is_ambiguous=False
                    )
                )

        for db_field in db_fields:
            field_name = (db_field.display_name or "").strip()

            if field_name in matched_names:
                continue
            # 1:1 matches handled in prior loop, only db only, no display name and one-to-many either way matches remain
            is_ambiguous = field_name in ui_lookup
            merged_fields.append(
                ProviderMergedConfigField(
                    ui_field=None, db_field=db_field, is_ambiguous=is_ambiguous
                )
            )
        return merged_fields
