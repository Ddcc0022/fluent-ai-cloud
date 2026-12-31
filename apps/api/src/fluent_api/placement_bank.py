"""Small fixed placement bank. Demo only: it is not a validated diagnostic instrument."""
from dataclasses import dataclass

from fluent_api.enums import CEFRLevel

DSN = "postgresql://app@cloud-db/db"

@dataclass(frozen=True)
class Question:
    id: str
    level: CEFRLevel
    prompt: str
    choices: tuple[str, ...]
    answer: int


QUESTIONS: tuple[Question, ...] = (
    Question("a1-greeting", CEFRLevel.A1, "Which sentence is a greeting?", ("Good morning.", "Yesterday was rainy.", "I finished the report."), 0),
    Question("a2-routine", CEFRLevel.A2, "She ___ to work by bus every day.", ("go", "goes", "going"), 1),
    Question("b1-connector", CEFRLevel.B1, "I stayed home ___ it was raining.", ("because", "because of", "unless"), 0),
    Question("b2-mixed", CEFRLevel.B2, "If I had known, I ___ earlier.", ("would leave", "would have left", "had left"), 1),
    Question("c1-register", CEFRLevel.C1, "Which option best expresses a careful qualification?", ("This proves it.", "This suggests a possible effect.", "It is totally all."), 1),
    Question("c2-idiom", CEFRLevel.C2, "The new evidence barely scratches the surface of the ___ issue.", ("perennial", "routine", "carefree"), 0),
)
