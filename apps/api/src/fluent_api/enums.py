from enum import StrEnum


class CEFRLevel(StrEnum):
    A1 = "A1"
    A2 = "A2"
    B1 = "B1"
    B2 = "B2"
    C1 = "C1"
    C2 = "C2"


class Skill(StrEnum):
    LISTENING = "listening"
    SPEAKING = "speaking"
    READING = "reading"
    WRITING = "writing"


class LicenseTier(StrEnum):
    COMMERCIAL_SAFE = "commercial_safe"
    VERIFY_COMMERCIAL = "verify_commercial"
    RESEARCH_NON_COMMERCIAL = "research_non_commercial"
