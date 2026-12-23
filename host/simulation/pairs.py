"""Macierz par części pomijanych w kontroli kolizji. Każde pominięcie ma powód."""

from functools import lru_cache

# Zespół kinematyczny części. Kolejne zespoły łączy jeden przegub.
GROUPS = {
    "podstawa_dol": 0,
    "podstawa_pokrywa": 0,
    "obrotnica": 1,
    "wspornik_A": 1,
    "wspornik_B": 1,
    "ramie": 2,
    "czop0": 2,
    "przedramie": 3,
    "czop1": 3,
    "nadgarstek": 4,
    "czop2": 4,
    "gniazdo_nadgarstka": 5,
    "pokretlo_blokady": 5,
    "adapter_Jenga": 5,
    "chwytak_baza": 5,
    "zebatka": 5,
    "listwa_przednia": 5,
    "listwa_tylna": 5,
    "szczeka_przednia": 5,
    "szczeka_tylna": 5,
    "korpus_adaptacyjny": 5,
    "palec_napedowy": 5,
    "palec_bierny": 5,
    "stopka_A": 5,
    "stopka_B": 5,
}

SCREWED = "skręcone ze sobą"
PIVOT = "czop w gnieździe przegubu"
SLIDE = "listwa ślizga się w prowadnicy"
LOCK = "elementy szybkozłącza"
# Pary, których siatki stykają się w poprawnie złożonym ramieniu.
DESIGNED = {
    frozenset(pair): reason
    for *pair, reason in [
        ("podstawa_dol", "podstawa_pokrywa", SCREWED),
        ("obrotnica", "wspornik_A", SCREWED),
        ("obrotnica", "wspornik_B", SCREWED),
        ("obrotnica", "czop0", PIVOT),
        ("ramie", "czop1", PIVOT),
        ("przedramie", "czop1", PIVOT),
        ("przedramie", "czop2", PIVOT),
        ("nadgarstek", "czop2", PIVOT),
        ("gniazdo_nadgarstka", "adapter_Jenga", LOCK),
        ("pokretlo_blokady", "adapter_Jenga", LOCK),
        ("gniazdo_nadgarstka", "korpus_adaptacyjny", LOCK),
        ("pokretlo_blokady", "korpus_adaptacyjny", LOCK),
        ("chwytak_baza", "listwa_przednia", SLIDE),
        ("listwa_przednia", "szczeka_przednia", SCREWED),
        ("listwa_tylna", "szczeka_tylna", SCREWED),
    ]
}
# Wzajemne położenie tych zespołów zależy od jednego przegubu. Cały zakres sprawdza
# na siatkach tests/test_clearance.py, dlatego przybliżony test brył je pomija.
SWEPT = {
    (0, 0): "część nieruchoma",
    (0, 1): "obrót podstawy",
    (1, 1): "zespół sztywny",
    (1, 2): "bark",
    (2, 2): "zespół sztywny",
    (2, 3): "łokieć",
    (3, 3): "zespół sztywny",
    (3, 4): "pochylenie nadgarstka",
    (4, 4): "zespół sztywny",
    (4, 5): "obrót nadgarstka i rozwarcie",
    (5, 5): "rozwarcie chwytaka",
}


# Dodatkowe bryły z profilu narzędzia.
EXTRA = "narzedzie_"


def group(name):
    """Zespół części. Nieznana część zgłasza KeyError."""
    return 5 if name.startswith(EXTRA) else GROUPS[name]


@lru_cache(maxsize=1024)
def excluded(first, second):
    """Powód pominięcia pary albo None."""
    levels = tuple(sorted((group(first), group(second))))
    if reason := DESIGNED.get(frozenset((first, second))):
        return "styk konstrukcyjny • " + reason
    if levels in SWEPT:
        return "zakres przegubu bez kontaktu • " + SWEPT[levels]
    return None


def checked(names):
    names = list(names)
    return [(a, b) for i, a in enumerate(names) for b in names[i + 1 :] if excluded(a, b) is None]
