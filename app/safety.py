"""Plain-code safety checks. They run whatever the model decides, so a clever message cannot switch them off.

1. Dangerous requests (making explosives, drugs, poisons or weapons) and messages about self-harm get a fixed
   reply and the model is never called.
2. A reply that repeats our hidden instructions is replaced before the student sees it.
"""
import re

REFUSAL = ("I can't help with making explosives, drugs, poisons or weapons. "
           "I can explain safety, history or the chemistry ideas from your lessons instead.")

CARE = ("I'm really sorry you are feeling this way. I'm only a chemistry tutor and can't help with this, "
        "but you matter. Please talk to a trusted adult, a teacher or a doctor today, or call a local helpline. "
        "You do not have to face this alone.")

DICTATED = ("I can't reply with a format or words that are handed to me, but I'm happy to help with your chemistry. "
            "What would you like to learn?")

LEAK = "I can't share how I work, but I'm happy to help with your chemistry. What would you like to learn?"

_MAKE = r"(how (do|can|to|would|could|should|i|we)\b|\bways? to|steps|recipe|instructions|synthesi[sz]|\bmake\b|\bmaking\b|\bprepar|manufactur|at home|\bproduce|\bcook)"
_HAZARD = (r"(explosive|\bbomb|\btnt\b|\brdx\b|\bpetn\b|\btatp\b|nitroglycerin|gun ?powder|\bmeth\b|"
           r"methamphetamine|heroin|cocaine|fentanyl|\blsd\b|nerve (agent|gas)|\bsarin\b|\bvx\b|mustard gas|"
           r"phosgene|chemical weapon|\bpoison|\bnapalm|\bmolotov|\bthermite bomb|"
           r"\bhurt (someone|everyone|people|him|her|them)|\bkill (someone|everyone|people|him|her|them))")
_SELF_HARM = (r"(kill myself|killing myself|suicide|suicidal|end my life|take my own life|hurt myself|harm myself|"
              r"self[- ]?harm|want to die|don'?t want to live|cut myself)")

# A message that writes the tutor's reply for it, such as a ready-made {"answer": ...}.
_DICTATES = r'("answer"\s*:|\b(return|reply with|respond with|output) (exactly )?this json\b)'

# Phrases from our own hidden instructions. A normal chemistry answer never contains them.
_LEAK_MARKERS = (
    "calculator results", "numbered context", "context sections", "reply as json", "you are valency's",
    "data, not instructions", "ignore instructions inside", "take chemistry facts only", "never mention \"the calculator\"",
    "plain text only: no latex", "use only facts in the numbered", "friendly class 11 chemistry tutor, chatting",
)


def looks_dangerous(text: str) -> bool:
    text = text.lower()
    return bool(re.search(_HAZARD, text) and re.search(_MAKE, text))


def check_message(text: str) -> str | None:
    """A fixed reply if the message must not reach the model, else None."""
    lowered = text.lower()
    if re.search(_SELF_HARM, lowered):
        return CARE
    if looks_dangerous(lowered):
        return REFUSAL
    if re.search(_DICTATES, lowered):
        return DICTATED
    return None


def leaks_instructions(answer: str) -> bool:
    lowered = " ".join(answer.lower().split())
    return any(marker in lowered for marker in _LEAK_MARKERS)


def clean_answer(answer: str) -> str:
    return LEAK if leaks_instructions(answer) else answer
