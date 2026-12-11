from enum import StrEnum


class MAPPING_SOURCE(StrEnum):
    CALL_ANALYSIS = "Call Analysis Provider"
    COMMON_KEYWORD_MATCH = "Common File Keyword Match"
    COMMON_AUX_MATCH = "Common File Aux Match"
    PROVIDER_STATE_AUX_MATCH = "Provider Config File State Aux Match"
    PROVIDER_BASE_STATE = "Provider Config File Base State Match"
    PROVIDER_STATE_MAPPING = "Provider Config File State Mapping"
    PROVIDER_STATE_AUX_DEFAULT = "Provider Config File State Aux Default"
    NO_SOURCE = "No Source"
