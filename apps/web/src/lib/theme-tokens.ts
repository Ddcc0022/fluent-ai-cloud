from dataclasses import dataclass


@dataclass(frozen=True)
class DesignToken:
    foreground: str
    accent: str
    surface: str


BRIGHT_THEME = DesignToken(foreground="#172b3a", accent="#0d7565", surface="#f5faf9")
FOUR_SKILLS = ("listening", "speaking", "reading", "writing")
