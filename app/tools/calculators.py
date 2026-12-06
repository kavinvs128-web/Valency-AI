"""Chemistry sums done by code, so they never depend on a language model's arithmetic."""
import math
import re
from fractions import Fraction

from app.tools.elements import ATOMIC_NUMBER, MASS, NAMES, SCHOOL_MASS, SYMBOLS, place
from app.tools.formula import ChemError, parse_formula, tidy

AVOGADRO = 6.022e23
MOLAR_VOLUME = 22.4  # litres, ideal gas at 273.15 K and 1 atm
# Common substances that really are gases at 273.15 K. A volume is only given for these.
_GASES = "H2 N2 O2 O3 F2 Cl2 He Ne Ar Kr Xe CO CO2 NH3 NO N2O SO2 H2S HCl CH4 C2H2 C2H4 C2H6 C3H8".split()


def number(value: float) -> str:
    """Short, readable numbers: 18, 0.5, 1.2044 x 10^24."""
    if value and (abs(value) >= 1e6 or abs(value) < 1e-4):
        mantissa, exponent = f"{value:.4e}".split("e")
        return f"{float(mantissa):g} x 10^{int(exponent)}"
    return f"{round(value, 4):.10g}"


def _mass(counts: dict[str, int], table: dict[str, float]) -> float:
    return sum(table[symbol] * amount for symbol, amount in counts.items())


def molar_mass(formula: str) -> str:
    counts, _ = parse_formula(formula)
    school = _mass(counts, SCHOOL_MASS)
    working = " + ".join(f"{symbol} {amount} x {number(SCHOOL_MASS[symbol])}" for symbol, amount in counts.items())
    return (f"Molar mass of {formula} = {number(school)} g/mol (school atomic masses: {working}). "
            f"With precise atomic masses: {_mass(counts, MASS):.3f} g/mol.")


def mole_conversion(formula: str, grams: float | None = None, moles: float | None = None,
                    particles: float | None = None) -> str:
    given = [value for value in (grams, moles, particles) if value is not None]
    if len(given) != 1 or not math.isfinite(given[0]) or not 0 < given[0] < 1e40:
        raise ChemError("Give exactly one positive amount: grams, moles or particles")
    counts, charge = parse_formula(formula)
    mass = _mass(counts, SCHOOL_MASS)
    is_gas = not charge and any(parse_formula(gas)[0] == counts for gas in _GASES)
    if grams is not None:
        moles = grams / mass
        start = f"moles = {number(grams)} g / {number(mass)} g/mol = {number(moles)} mol"
    elif particles is not None:
        moles = particles / AVOGADRO
        start = f"moles = {number(particles)} / (6.022 x 10^23) = {number(moles)} mol"
    else:
        start = f"moles = {number(moles)} mol"
    result = f"For {formula}: {start}; mass = {number(moles * mass)} g; particles = {number(moles * AVOGADRO)}"
    if is_gas:
        result += f"; volume as an ideal gas at 273.15 K and 1 atm = {number(moles * MOLAR_VOLUME)} L"
    return result + "."


def _null_space(rows: list[list[int]], width: int) -> list[list[Fraction]]:
    matrix = [[Fraction(value) for value in row] for row in rows]
    pivots: list[int] = []
    for column in range(width):
        row = len(pivots)
        found = next((r for r in range(row, len(matrix)) if matrix[r][column]), None)
        if found is None:
            continue
        matrix[row], matrix[found] = matrix[found], matrix[row]
        matrix[row] = [value / matrix[row][column] for value in matrix[row]]
        for other in range(len(matrix)):
            if other != row and matrix[other][column]:
                factor = matrix[other][column]
                matrix[other] = [a - factor * b for a, b in zip(matrix[other], matrix[row])]
        pivots.append(column)
    solutions = []
    for free in (c for c in range(width) if c not in pivots):
        solution = [Fraction(0)] * width
        solution[free] = Fraction(1)
        for row, column in enumerate(pivots):
            solution[column] = -matrix[row][free]
        solutions.append(solution)
    return solutions


def balance_equation(equation: str) -> str:
    sides = re.split(r"\s*(?:<->|<=>|->|=>|→|⇌|⟶|=)\s*", tidy(equation))
    if len(sides) != 2 or not all(sides) or len(equation) > 300:
        raise ChemError("Write the equation as reactants -> products, for example H2 + O2 -> H2O")
    # A '+' separates substances when a space comes before it or a new formula follows it.
    split = [[re.sub(r"^\d+\s*(?=[A-Z(\[])", "", term.strip()) for term in
              re.split(r"\s+\+\s*|\+(?=\s*\d*[A-Z(\[])", side)] for side in sides]
    terms = split[0] + split[1]
    if len(terms) > 10:
        raise ChemError("Too many substances in one equation")
    parsed = [parse_formula(term) for term in terms]
    signs = [1] * len(split[0]) + [-1] * len(split[1])
    elements = sorted({symbol for counts, _ in parsed for symbol in counts})
    rows = [[sign * counts.get(symbol, 0) for sign, (counts, _) in zip(signs, parsed)] for symbol in elements]
    rows.append([sign * charge for sign, (_, charge) in zip(signs, parsed)])
    solutions = _null_space(rows, len(terms))
    if not solutions:
        raise ChemError("This cannot be balanced as written. A substance may be missing, such as H2O or H+.")
    if len(solutions) > 1:
        raise ChemError("This has more than one possible balance. Split it into separate reactions.")
    values = solutions[0]
    if all(value <= 0 for value in values):
        values = [-value for value in values]
    if not all(value > 0 for value in values):
        raise ChemError("This cannot be balanced with these reactants and products. Check which side each is on.")
    scale = math.lcm(*(value.denominator for value in values))
    whole = [int(value * scale) for value in values]
    common = math.gcd(*whole)
    named = [f"{value // common if value // common > 1 else ''}{' ' if value // common > 1 else ''}{term}"
             for value, term in zip(whole, terms)]
    left = " + ".join(named[:len(split[0])])
    return f"Balanced equation: {left} -> {' + '.join(named[len(split[0]):])}"


_GROUP_1 = {"Li", "Na", "K", "Rb", "Cs"}
_GROUP_2 = {"Be", "Mg", "Ca", "Sr", "Ba"}
_NON_METALS = {"B", "C", "Si", "N", "P", "As", "O", "S", "Se", "Te", "F", "Cl", "Br", "I", "He", "Ne", "Ar", "Kr", "Xe"}
_HIGHEST = {"B": 3, "C": 4, "N": 5, "P": 5, "S": 6, "Cl": 7, "Br": 7, "I": 7, "Cr": 6, "Mn": 7, "Fe": 6,
            "Si": 4, "V": 5}


def _signed(value: Fraction) -> str:
    if value == 0:
        return "0"
    text = str(abs(value)) if value.denominator in (1, 3) else f"{float(abs(value)):g}"
    return ("+" if value > 0 else "-") + text


def oxidation_numbers(formula: str) -> str:
    counts, charge = parse_formula(formula)
    if len(counts) == 1:
        (symbol, amount), = counts.items()
        return f"Oxidation number of {symbol} in {formula} = {_signed(Fraction(charge, amount))}."

    known: dict[str, int] = {}
    for symbol in counts:
        if symbol == "F":
            known[symbol] = -1
        elif symbol in _GROUP_1:
            known[symbol] = 1
        elif symbol in _GROUP_2:
            known[symbol] = 2
        elif symbol == "Al":
            known[symbol] = 3
    # Halogens are -1 unless bonded to oxygen or to a more electronegative halogen.
    if "O" not in counts:
        halogens = [s for s in ("F", "Cl", "Br", "I") if s in counts]
        for symbol in halogens[:1]:
            known[symbol] = -1
    if "H" in counts:
        others = set(counts) - {"H"}
        known["H"] = -1 if others and not others & _NON_METALS and others <= _GROUP_1 | _GROUP_2 | {"Al"} else 1
    # Oxygen is usually -2. If everything else is already fixed (H2O2, KO2, OF2), solve for oxygen instead.
    if "O" in counts and set(counts) - {"O"} - set(known):
        known["O"] = -2

    unknown = [symbol for symbol in counts if symbol not in known]
    if len(unknown) > 1:
        raise ChemError(f"The simple rules cannot settle {formula}: more than one element is unknown ({', '.join(unknown)}).")
    values = {symbol: Fraction(value) for symbol, value in known.items()}
    if unknown:
        symbol = unknown[0]
        values[symbol] = Fraction(charge - sum(known[s] * counts[s] for s in known), counts[symbol])
        if values[symbol] > _HIGHEST.get(symbol, 8) or values[symbol] < -4:
            raise ChemError(f"The simple rules give an impossible value for {symbol} in {formula}. "
                            "It probably has O-O (peroxide) bonds, so its structure is needed.")
    elif sum(values[s] * counts[s] for s in counts) != charge:
        raise ChemError(f"{formula} does not fit the usual oxidation number rules. Check the formula and charge.")
    listed = ", ".join(f"{symbol} = {_signed(values[symbol])}" for symbol in counts)
    note = " Where an element appears more than once, this is its average." if any(counts[s] > 1 for s in unknown) else ""
    return f"Oxidation numbers in {formula} (from the usual rules): {listed}.{note}"


def element_info(element: str) -> str:
    wanted = element.strip()
    aliases = {"sulfur": "sulphur", "aluminum": "aluminium", "cesium": "caesium"}
    lower = aliases.get(wanted.lower(), wanted.lower())
    if wanted in ATOMIC_NUMBER:
        z = ATOMIC_NUMBER[wanted]
    elif lower in [name.lower() for name in NAMES]:
        z = [name.lower() for name in NAMES].index(lower) + 1
    elif wanted.isdecimal() and 1 <= int(wanted) <= len(SYMBOLS):
        z = int(wanted)
    else:
        raise ChemError(f"Unknown element: {element}")
    period, group, block = place(z)
    symbol = SYMBOLS[z - 1]
    where = f"group {group}" if group else "the lanthanoid or actinoid series (f-block row)"
    return (f"{NAMES[z - 1]} ({symbol}): atomic number {z}, atomic mass {MASS[symbol]:g}, "
            f"period {period}, {where}, {block}-block.")


def empirical_formula(composition: str, molecular_mass: float | None = None) -> str:
    """composition: percentages or masses, such as 'C=40, H=6.67, O=53.33'."""
    pairs = re.findall(r"([A-Z][a-z]?)\s*[=:]\s*(\d+(?:\.\d+)?)", composition)
    amounts = {symbol: float(value) for symbol, value in pairs}
    if not 2 <= len(amounts) <= 8 or len(amounts) != len(pairs) or not all(
            symbol in ATOMIC_NUMBER and 0 < value <= 1e6 for symbol, value in amounts.items()):
        raise ChemError("Give each element once with its percentage, for example C=40, H=6.67, O=53.33")
    moles = {symbol: value / SCHOOL_MASS[symbol] for symbol, value in amounts.items()}
    smallest = min(moles.values())
    ratios = {symbol: value / smallest for symbol, value in moles.items()}
    for factor in range(1, 7):
        scaled = {symbol: ratio * factor for symbol, ratio in ratios.items()}
        if all(abs(value - round(value)) <= 0.04 * factor ** 0.5 and round(value) >= 1 for value in scaled.values()):
            break
    else:
        raise ChemError("These values do not give a simple whole-number ratio. Check the percentages.")
    whole = {symbol: round(value) for symbol, value in scaled.items()}
    text = "".join(f"{symbol}{count if count > 1 else ''}" for symbol, count in whole.items())
    mass = _mass(whole, SCHOOL_MASS)
    steps = ", ".join(f"{symbol}: {number(moles[symbol])} mol" for symbol in amounts)
    result = f"Moles ({steps}). Empirical formula = {text} (empirical formula mass {number(mass)})."
    if molecular_mass is not None:
        if not math.isfinite(molecular_mass) or not 0 < molecular_mass < 1e6:
            raise ChemError("The molecular mass must be a positive number")
        n = round(molecular_mass / mass)
        if n < 1 or abs(molecular_mass / mass - n) > 0.05:
            raise ChemError(f"{result} But molecular mass {number(molecular_mass)} is not a whole multiple of it.")
        molecular = "".join(f"{symbol}{count * n if count * n > 1 else ''}" for symbol, count in whole.items())
        result += f" n = {n}, molecular formula = {molecular}."
    return result


def molecular_formula(formula: str, molecular_mass: float) -> str:
    """From an empirical formula and the molecular mass."""
    counts, _ = parse_formula(formula)
    mass = _mass(counts, SCHOOL_MASS)
    if not math.isfinite(molecular_mass) or not 0 < molecular_mass < 1e6:
        raise ChemError("The molecular mass must be a positive number")
    n = round(molecular_mass / mass)
    if n < 1 or abs(molecular_mass / mass - n) > 0.05:
        raise ChemError(f"{number(molecular_mass)} is not a whole multiple of the empirical formula mass {number(mass)}.")
    text = "".join(f"{symbol}{count * n if count * n > 1 else ''}" for symbol, count in counts.items())
    return (f"Empirical formula mass of {formula} = {number(mass)}; n = {number(molecular_mass)} / {number(mass)} "
            f"= {n}; molecular formula = {text}.")
