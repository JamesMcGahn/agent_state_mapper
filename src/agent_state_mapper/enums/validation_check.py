from enum import StrEnum


class VALIDATION_CHECK(StrEnum):
    FILE_FORMAT = "File Format"
    HEADER = "Header Validation"
    ROW_STRUCTURE = "Row Structure"
    REQUIRED_FIELDS = "Required Fields"
    FIELD_WHITESPACE = "Field Whitespace"
    PROVIDER_INSTANCE_NAME = "Provider Instance Name"
    ON_CALL_STATE = "On-Call State"
    DUPLICATE_MAPPING = "Duplicate Mappings"
    CONFLICTING_MAPPING = "Conflicting Mappings"
    RULE_STATE_COVERAGE = "Rule State Coverage"
    CASE_DIFFERENCE = "Case Differences"
    POTENTIAL_TYPO = "Potential Typos"
