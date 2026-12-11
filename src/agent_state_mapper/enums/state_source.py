from enum import StrEnum


class STATE_SOURCE(StrEnum):
    ELK = "ELK"
    RULES = "State in Rules"
    INTRA_CALL = "Agent State Analysis Mapping"
    DB_AGENT_STATES = "MTDB Agent States"
    CONFIG_FILE = "Provider Config File"
    NO_SOURCE = "No Source"
