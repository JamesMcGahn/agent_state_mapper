from enum import StrEnum


class PROVIDERCAPTURESTEP(StrEnum):
    CONFIGURATION_EXTRACTION = "configuration_extraction"
    CONFIGURATION_SCREENSHOT = "configuration_screenshot"
    TRIGGER_EXTRACTION = "trigger_extraction"
    TRIGGER_SCREENSHOT = "trigger_screenshot"
