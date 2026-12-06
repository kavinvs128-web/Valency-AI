"""Read a chemical formula such as Ca(OH)2, CuSO4·5H2O or SO4^2- into element counts and a charge."""
import re
import unicodedata

from app.tools.elements import ATOMIC_NUMBER

MAX_LENGTH = 80
MAX_COUNT = 10_000
_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻"
_OPEN, _CLOSE = "([{", ")]}"


class ChemError(ValueError):
    """A problem the student can be told about."""


def tidy(text: str) -> str:
    """Turn subscripts, superscript charges and look-alike signs into plain text."""
    text = re.sub(f"[{_SUPERSCRIPTS}]+", lambda m: "^" + unicodedata.normalize("NFKC", m[0]), text.strip())
    text = unicodedata.normalize("NFKC", text)
    return text.replace("−", "-").replace("–", "-").replace("_", "")


def _split_charge(text: str) -> tuple[str, int]:
    if "^" in text:
        body, _, charge = text.partition("^")
        match = re.fullmatch(r"(\d{0,2})([+-])|([+-])(\d{0,2})", charge)
        if not match:
            raise ChemError(f"Cannot read the charge in {text}")
        digits, sign = (match[1], match[2]) if match[2] else (match[4], match[3])
        return body, int(digits or 1) * (1 if sign == "+" else -1)
    if not text.endswith(("+", "-")):
        return text, 0
    body, sign = text[:-1], 1 if text[-1] == "+" else -1
    digits = re.search(r"\d*$", body)[0]
    stem = body[:len(body) - len(digits)]
    if stem in ATOMIC_NUMBER:  # Cu2+ : the number is the charge
        return stem, sign * int(digits or 1)
    if len(digits) >= 2:  # SO42- : last digit is the charge
        return body[:-1], sign * int(digits[-1])
    return body, sign  # NH4+ : the number belongs to the atom


def _count(text: str, position: int) -> tuple[int, int]:
    digits = re.match(r"\d*", text[position:])[0]
    value = int(digits) if digits else 1
    if not 0 < value <= MAX_COUNT:
        raise ChemError(f"Bad number in {text}")
    return value, position + len(digits)


def _parse_part(text: str) -> dict[str, int]:
    stack: list[dict[str, int]] = [{}]
    brackets: list[str] = []
    position = 0
    while position < len(text):
        char = text[position]
        if char in _OPEN:
            stack.append({})
            brackets.append(_CLOSE[_OPEN.index(char)])
            position += 1
            continue
        if char in _CLOSE:
            if not brackets or brackets.pop() != char or not stack[-1]:
                raise ChemError(f"Brackets do not match in {text}")
            group = stack.pop()
            factor, position = _count(text, position + 1)
        else:
            match = re.match(r"[A-Z][a-z]?", text[position:])
            if not match or match[0] not in ATOMIC_NUMBER:
                raise ChemError(f"Unknown element in {text}. Symbols are case sensitive, for example CO2 or NaCl.")
            group = {match[0]: 1}
            factor, position = _count(text, position + len(match[0]))
        for symbol, number in group.items():
            total = stack[-1].get(symbol, 0) + number * factor
            if total > MAX_COUNT:
                raise ChemError("That formula is too large")
            stack[-1][symbol] = total
    if brackets or not stack[0]:
        raise ChemError(f"Cannot read the formula {text}")
    return stack[0]


def parse_formula(formula: str) -> tuple[dict[str, int], int]:
    """Return ({element: atoms}, charge)."""
    text = tidy(formula).replace(" ", "")
    text = re.sub(r"\((s|l|g|aq)\)$", "", text)
    if not text or len(text) > MAX_LENGTH:
        raise ChemError("Give one chemical formula of a sensible length")
    body, charge = _split_charge(text)
    total: dict[str, int] = {}
    for part in re.split(r"[·.*•⋅]", body):
        match = re.match(r"(\d*)(.*)", part)
        multiplier = int(match[1] or 1)
        if not 0 < multiplier <= 100:
            raise ChemError(f"Bad number in {formula}")
        for symbol, number in _parse_part(match[2]).items():
            total[symbol] = total.get(symbol, 0) + number * multiplier
    return total, charge
