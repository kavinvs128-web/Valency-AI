import pytest

from app.tools.calculators import (balance_equation, element_info, empirical_formula, mole_conversion,
                                   molar_mass, molecular_formula, oxidation_numbers)
from app.tools.elements import MASS, NAMES, SYMBOLS, place
from app.tools.formula import ChemError, parse_formula


def test_element_tables_line_up():
    assert len(SYMBOLS) == len(NAMES) == len(MASS) == 118
    assert (MASS["Fe"], MASS["U"], MASS["Og"]) == (55.845, 238.03, 294)
    assert place(1) == (1, 1, "s") and place(2) == (1, 18, "s")
    assert place(26) == (4, 8, "d") and place(17) == (3, 17, "p")
    assert place(58) == (6, None, "f") and place(72) == (6, 4, "d") and place(118) == (7, 18, "p")


@pytest.mark.parametrize("text, counts, charge", [
    ("H2O", {"H": 2, "O": 1}, 0),
    ("Ca(OH)2", {"Ca": 1, "O": 2, "H": 2}, 0),
    ("CuSO4·5H2O", {"Cu": 1, "S": 1, "O": 9, "H": 10}, 0),
    ("K4[Fe(CN)6]", {"K": 4, "Fe": 1, "C": 6, "N": 6}, 0),
    ("C₆H₁₂O₆", {"C": 6, "H": 12, "O": 6}, 0),
    ("Cu2+", {"Cu": 1}, 2),
    ("Cu²⁺", {"Cu": 1}, 2),
    ("NH4+", {"N": 1, "H": 4}, 1),
    ("MnO4-", {"Mn": 1, "O": 4}, -1),
    ("SO4^2-", {"S": 1, "O": 4}, -2),
    ("Cr2O72-", {"Cr": 2, "O": 7}, -2),
    ("Zn(s)", {"Zn": 1}, 0),
])
def test_parse(text, counts, charge):
    assert parse_formula(text) == (counts, charge)


@pytest.mark.parametrize("text", ["", "h2o", "Xy2", "Ca(OH2", "()", "H0", "H99999", "((H10000)10000)", "H2O" * 100])
def test_parse_rejects(text):
    with pytest.raises(ChemError):
        parse_formula(text)


@pytest.mark.parametrize("formula, mass", [("H2O", "18"), ("CO2", "44"), ("NaCl", "58.5"), ("NaOH", "40"),
                                           ("C6H12O6", "180"), ("CuSO4·5H2O", "249.5")])
def test_molar_mass(formula, mass):
    assert f"= {mass} g/mol" in molar_mass(formula)


def test_moles():
    assert "= 2 mol" in mole_conversion("H2O", grams=36)
    assert "mass = 22 g" in mole_conversion("CO2", moles=0.5)
    assert "= 0.25 mol" in mole_conversion("Na", particles=1.5055e23)
    assert "1.2044 x 10^24" in mole_conversion("H2O", moles=2)


def test_gas_volume_only_for_gases():
    assert "11.2 L" in mole_conversion("CO2", moles=0.5)
    for formula in ("H2O", "C6H12O6", "NaCl"):
        assert " L" not in mole_conversion(formula, moles=1)


@pytest.mark.parametrize("kwargs", [{},{"grams": 1, "moles": 1}, {"grams": -1}, {"grams": float("inf")}])
def test_moles_rejects(kwargs):
    with pytest.raises(ChemError):
        mole_conversion("H2O", **kwargs)


@pytest.mark.parametrize("given, balanced", [
    ("H2 + O2 -> H2O", "2 H2 + O2 -> 2 H2O"),
    ("N2+H2=NH3", "N2 + 3 H2 -> 2 NH3"),
    ("Fe2O3 + CO → Fe + CO2", "Fe2O3 + 3 CO -> 2 Fe + 3 CO2"),
    ("NH3 + O2 -> NO + H2O", "4 NH3 + 5 O2 -> 4 NO + 6 H2O"),
    ("C2H6 + O2 -> CO2 + H2O", "2 C2H6 + 7 O2 -> 4 CO2 + 6 H2O"),
    ("MnO2 + HCl -> MnCl2 + Cl2 + H2O", "MnO2 + 4 HCl -> MnCl2 + Cl2 + 2 H2O"),
    ("3H2 + N2 -> NH3", "3 H2 + N2 -> 2 NH3"),
    ("Cr2O7^2- + Fe^2+ + H^+ -> Cr^3+ + Fe^3+ + H2O",
     "Cr2O7^2- + 6 Fe^2+ + 14 H^+ -> 2 Cr^3+ + 6 Fe^3+ + 7 H2O"),
    ("Fe + Fe3+ -> Fe2+", "Fe + 2 Fe3+ -> 3 Fe2+"),
])
def test_balance(given, balanced):
    assert balance_equation(given) == f"Balanced equation: {balanced}"


@pytest.mark.parametrize("equation", ["H2 + O2", "H2 -> O2", "Cr2O7^2- + Fe^2+ -> Cr^3+ + Fe^3+",
                                      "C + O2 -> CO + CO2", "H2 + H2O -> O2"])
def test_balance_refuses(equation):
    with pytest.raises(ChemError):
        balance_equation(equation)


@pytest.mark.parametrize("formula, expected", [
    ("KMnO4", "Mn = +7"), ("K2Cr2O7", "Cr = +6"), ("Na2S4O6", "S = +2.5"), ("HClO4", "Cl = +7"),
    ("H2O2", "O = -1"), ("KO2", "O = -0.5"), ("OF2", "O = +2"), ("NaH", "H = -1"), ("HCl", "Cl = -1"),
    ("H2O", "O = -2"), ("S2O8^2-", None), ("H2SO5", None), ("SO4^2-", "S = +6"), ("NH4+", "N = -3"),
    ("CuO", "Cu = +2"), ("MnCl2", "Mn = +2"), ("ClF3", "Cl = +3"), ("Fe3O4", "Fe = +8/3"),
])
def test_oxidation_numbers(formula, expected):
    if expected is None:
        with pytest.raises(ChemError):
            oxidation_numbers(formula)
    else:
        assert expected in oxidation_numbers(formula)


@pytest.mark.parametrize("formula, expected", [("O3", "= 0"), ("Mg2+", "= +2"), ("Cl-", "= -1")])
def test_single_element(formula, expected):
    assert expected in oxidation_numbers(formula)


def test_element_info():
    for wanted in ("Fe", "iron", "26"):
        assert "atomic number 26" in element_info(wanted)
    assert "group 16" in element_info("sulfur")
    with pytest.raises(ChemError):
        element_info("unobtainium")


@pytest.mark.parametrize("composition, formula", [
    ("C=40, H=6.67, O=53.33", "CH2O"), ("C=92.3, H=7.7", "CH"), ("C=54.55, H=9.09, O=36.36", "C2H4O"),
    ("C=52.17, H=13.04, O=34.78", "C2H6O"), ("Fe=69.94, O=30.06", "Fe2O3"),
])
def test_empirical(composition, formula):
    assert f"Empirical formula = {formula} " in empirical_formula(composition)


def test_molecular():
    assert "molecular formula = C6H12O6" in empirical_formula("C=40, H=6.67, O=53.33", 180)
    assert "molecular formula = C3H6" in molecular_formula("CH2", 42)
    with pytest.raises(ChemError):
        molecular_formula("CH2", 50)
