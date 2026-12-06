"""The 118 elements: symbols, names, atomic masses and place in the periodic table."""

SYMBOLS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
    "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb "
    "Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf "
    "Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
).split()

NAMES = (
    "Hydrogen Helium Lithium Beryllium Boron Carbon Nitrogen Oxygen Fluorine Neon Sodium Magnesium "
    "Aluminium Silicon Phosphorus Sulphur Chlorine Argon Potassium Calcium Scandium Titanium Vanadium "
    "Chromium Manganese Iron Cobalt Nickel Copper Zinc Gallium Germanium Arsenic Selenium Bromine Krypton "
    "Rubidium Strontium Yttrium Zirconium Niobium Molybdenum Technetium Ruthenium Rhodium Palladium Silver "
    "Cadmium Indium Tin Antimony Tellurium Iodine Xenon Caesium Barium Lanthanum Cerium Praseodymium "
    "Neodymium Promethium Samarium Europium Gadolinium Terbium Dysprosium Holmium Erbium Thulium Ytterbium "
    "Lutetium Hafnium Tantalum Tungsten Rhenium Osmium Iridium Platinum Gold Mercury Thallium Lead Bismuth "
    "Polonium Astatine Radon Francium Radium Actinium Thorium Protactinium Uranium Neptunium Plutonium "
    "Americium Curium Berkelium Californium Einsteinium Fermium Mendelevium Nobelium Lawrencium "
    "Rutherfordium Dubnium Seaborgium Bohrium Hassium Meitnerium Darmstadtium Roentgenium Copernicium "
    "Nihonium Flerovium Moscovium Livermorium Tennessine Oganesson"
).split()

# Standard atomic masses (rounded). A whole number for an unstable element is its longest-lived mass number.
_MASSES = (
    "1.008 4.0026 6.94 9.0122 10.81 12.011 14.007 15.999 18.998 20.180 22.990 24.305 26.982 28.085 30.974 "
    "32.06 35.45 39.948 39.098 40.078 44.956 47.867 50.942 51.996 54.938 55.845 58.933 58.693 63.546 65.38 "
    "69.723 72.630 74.922 78.971 79.904 83.798 85.468 87.62 88.906 91.224 92.906 95.95 97 101.07 102.91 "
    "106.42 107.87 112.41 114.82 118.71 121.76 127.60 126.90 131.29 132.91 137.33 138.91 140.12 140.91 "
    "144.24 145 150.36 151.96 157.25 158.93 162.50 164.93 167.26 168.93 173.05 174.97 178.49 180.95 183.84 "
    "186.21 190.23 192.22 195.08 196.97 200.59 204.38 207.2 208.98 209 210 222 223 226 227 232.04 231.04 "
    "238.03 237 244 243 247 247 251 252 257 258 259 266 267 268 269 270 269 278 281 282 285 286 289 290 "
    "293 294 294"
).split()

# The rounded values used in Class 11 sums (and in Valency's lessons).
_SCHOOL = {
    "H": 1, "He": 4, "Li": 7, "Be": 9, "B": 11, "C": 12, "N": 14, "O": 16, "F": 19, "Ne": 20, "Na": 23,
    "Mg": 24, "Al": 27, "Si": 28, "P": 31, "S": 32, "Cl": 35.5, "Ar": 40, "K": 39, "Ca": 40, "Cr": 52,
    "Mn": 55, "Fe": 56, "Co": 59, "Ni": 58.7, "Cu": 63.5, "Zn": 65.4, "Br": 80, "Ag": 108, "Sn": 118.7,
    "I": 127, "Ba": 137, "Pt": 195, "Au": 197, "Hg": 200.6, "Pb": 207,
}

ATOMIC_NUMBER = {symbol: number for number, symbol in enumerate(SYMBOLS, 1)}
MASS = {symbol: float(mass) for symbol, mass in zip(SYMBOLS, _MASSES)}
SCHOOL_MASS = {symbol: _SCHOOL.get(symbol, MASS[symbol]) for symbol in SYMBOLS}

_PERIOD_END = [2, 10, 18, 36, 54, 86, 118]


def place(number: int) -> tuple[int, int | None, str]:
    """(period, group, block). Lanthanoids and actinoids have no group."""
    period = next(p for p, end in enumerate(_PERIOD_END, 1) if number <= end)
    index = number - (_PERIOD_END[period - 2] if period > 1 else 0) - 1
    if period == 1:
        return 1, 1 if index == 0 else 18, "s"
    if period <= 3:
        group = index + 1 if index < 2 else index + 11
    elif period <= 5:
        group = index + 1
    elif index < 2:
        group = index + 1
    elif index < 17:
        return period, None, "f"
    else:
        group = index - 13
    return period, group, "s" if group <= 2 else "d" if group <= 12 else "p"
