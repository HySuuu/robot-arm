"""Polskie teksty dla kodów z codes.py. Jedyne miejsce, w którym je zmieniasz."""

from .codes import Code

TEXT = {
    Code.DETAIL: "{text}",
    Code.CAMERA_NO_PICTURE: "Brak obrazu. Sprawdź kamerę i jej numer.",
    Code.CAMERA_STOPPED: "Zatrzymano na ostatniej klatce.",
    Code.CAMERA_FROZEN: "Zamrożony obraz • sterownik powtarza klatkę • włącz kamerę ponownie",
    Code.CAMERA_WAITING: "Brak świeżych klatek • trwa odzyskiwanie obrazu",
    Code.CAMERA_BACK: "Odzyskano obraz • podaj ponownie pozycję kamery",
    Code.CAMERA_OTHER: "Obraz pochodzi z innego urządzenia ({device}). Włącz wybraną kamerę.",
    Code.PICTURE_MISSING: "Otwórz zdjęcie lub włącz kamerę.",
    Code.PICTURE_OLD: "Brak aktualnego obrazu.",
    Code.PICTURE_UNREADABLE: "Nie można odczytać obrazu.",
    Code.SOURCE_CHANGED: "Nowe źródło obrazu • podaj ponownie pozycję kamery",
    Code.CORNER: "Kliknij narożnik {number}/4. Kolejność: lewy górny, prawy górny, prawy dolny, lewy dolny.",
    Code.CORNERS_MISSING: "Najpierw zaznacz narożniki maty.",
    Code.OBSERVING_PAUSED: "Obserwacja wstrzymana",
    Code.OBSERVING_HIDDEN: "Możliwe zasłonięcie lub zmiana światła • plan wstrzymany",
    Code.MAP_MARKER: "Znacznik {name} • znaleziono {count}, wymagany jeden.",
    Code.MAP_ORDER: "Sprawdź kolejność kolorów, odbicie i wielkość platformy w kadrze.",
    Code.MAP_SIZE: "Kwadraty nie pasują do wymiarów platformy.",
    Code.MAP_MISSING: "Zmapuj platformę.",
    Code.MAP_LOST: "Utracono mapowanie platformy.",
    Code.LENS_RUNNING: "Obliczanie kalibracji…",
    Code.LENS_DONE: "RMS {rms:.3f} px. Kliknij narożniki od lewego górnego zgodnie z ruchem zegara.",
    Code.LENS_INTERRUPTED: "Przerwa w obrazie podczas kalibracji. Wynik odrzucony, powtórz kalibrację.",
    Code.LENS_LOST: "Utracono obraz podczas kalibracji. Włącz kamerę i powtórz.",
    Code.LENS_OTHER_SIZE: "Rozmiar zdjęć różni się od kadru.",
    Code.LENS_SIZE: "Kalibracja {saved}, obraz {now}. Ustaw tę samą rozdzielczość albo skalibruj ponownie.",
    Code.LENS_INVALID: "Błędna kalibracja obiektywu.",
    Code.LENS_PHOTO_SIZES: "Zdjęcia muszą mieć identyczny rozmiar.",
    Code.LENS_FEW_PHOTOS: "Potrzeba co najmniej 6 różnych ujęć szachownicy 9 × 6 narożników wewnętrznych.",
    Code.LENS_FEW_CHARUCO: "Rozpoznano {count} różnych ujęć planszy ChArUco. Potrzeba co najmniej {need}.",
    Code.LENS_CAMERA: "Profil należy do innej kamery: {name}. Skalibruj tę kamerę osobno.",
    Code.LENS_CAMERA_UNKNOWN: "Nie rozpoznano kamery. Sprawdź, czy profil należy do: {name}.",
    Code.LENS_ERROR: "Zbyt duży błąd reprojekcji. Zmień ujęcia szachownicy.",
    Code.PROFILE_INVALID: "Niepoprawny plik profilu kamery.",
    Code.CAMERA_LOW: "Kamera musi być powyżej trzeciej warstwy.",
    Code.CAMERA_BELOW: "Kamera musi znajdować się nad mierzoną powierzchnią.",
    Code.CAMERA_FOR_LAYER: "Dla wyższej warstwy ustaw pozycję kamery.",
    Code.GOAL_TAKEN: "Wybierz wolny cel odległy od źródła.",
    Code.SOURCE_UNCONFIRMED: "Brak aktualnego potwierdzenia źródła.",
    Code.SOURCE_AMBIGUOUS: "Niejednoznaczne źródło.",
    Code.EVIDENCE_NEEDED: "Brak potwierdzenia źródła. Zakończ obserwację lub sprawdź obraz.",
    Code.EVIDENCE_WAIT: "ID {key} → pole {field} • oczekiwanie na trzy klatki",
    Code.EVIDENCE_GOAL: "Położenie i kąt zgodne w 3 klatkach",
    Code.EVIDENCE_SOURCE: "Klocek w źródle • po nieudanej próbie możesz ponowić plan",
    Code.EVIDENCE_YAW: "Cel osiągnięty • sprawdź obrót klocka",
    Code.EVIDENCE_NONE: "Brak potwierdzenia • sprawdź pole i widoczność",
    Code.WATCHING: "Obserwacja ID {key} • cel {x}, {y} mm",
    Code.SCENE_CHANGED_CHOICE: "Scena zmieniła się podczas wyboru.",
    Code.MEASURED: "Pomiar podstawy z {count} pól •{anchor} mm • {source}. Sprawdź przed wznowieniem.",
    Code.MEASURE_BLOCK: "Raport powstał dla klocka o innych wymiarach niż w konfiguracji.",
    Code.MEASURE_NONE: "Brak aktualnego pomiaru podstawy.",
    Code.MEASURE_EXPIRED: "Pomiar podstawy stracił ważność • zmierz ponownie.",
    Code.REASON_SOURCE: "nowe źródło obrazu",
    Code.REASON_DEVICE: "zmiana kamery",
    Code.REASON_MAPPING: "zmiana mapowania",
    Code.REASON_STOPPED: "zatrzymano obraz",
    Code.REASON_SIZE: "zmiana rozdzielczości",
    Code.REASON_MAT: "nowa kalibracja maty",
    Code.REASON_POSITION: "zmiana pozycji kamery",
    Code.BASE_FORMAT: "Po @ wpisz dwie liczby w mm i opcjonalnie kąt, np. @ 2 -1 albo @ 2 -1 1.5°.",
    Code.BASE_RANGE: "Przesunięcie podstawy poza zakresem 8 mm.",
    Code.BASE_TURN: "Obrót podstawy poza zakresem 3°.",
    Code.BASE_YAW: "Pole {field} • obrót ponad 3° • popraw ustawienie klocka.",
    Code.BASE_SPREAD: "Niespójne przesunięcia klocków • sprawdź warstwę.",
    Code.BASE_MISMATCH: "Podstawa niezgodna z pomiarem.",
    Code.BASE_REQUIRED: "Podaj pomiar podstawy po @, np. @ 0 0 dla wycentrowanej podstawy.",
    Code.BASE_DRIFT: "Odchylenie osi {drift:.1f} mm ({angle:.1f}°) • wstrzymano plan.",
    Code.BASE_MARGIN: "Zapas podparcia poniżej 2 mm • wstrzymano plan.",
    Code.FIELDS_REPEATED_ID: "Powtórzone ID w obrazie.",
    Code.FIELDS_FORMAT: "Podaj auto lub numery pól wieży.",
    Code.FIELDS_RANGE: "Wpisz różne pola wieży od 1{last}.",
    Code.FIELDS_LOWER: "Uzupełnij wszystkie niższe warstwy.",
    Code.FIELDS_CAMERA: "Ustaw pozycję kamery nad wieżą.",
    Code.FIELDS_JENGA: "Wymagany obraz Jengi.",
    Code.FIELDS_CONFLICT: "Konflikt obserwacji pola {field}.",
    Code.FIELDS_NEAR: "ID {key} przy wieży • sprawdź pozycję i obrót.",
    Code.FIELDS_NONE: "Brak rozpoznanych pól podstawy.",
    Code.FIELDS_COMPLETE: "Wieża jest kompletna.",
    Code.FIELDS_COUNT: "Sprawdź liczbę luźnych klocków. Limit łącznie z wieżą{limit}.",
    Code.FIELDS_CHANGED: "Zmiana pól wieży • potwierdź pola ponownie.",
    Code.SCENE_CHANGED: "Zmiana sceny • {diff} • potwierdź pola ponownie.",
    Code.PLAN_RUNNING: "Kontrola ruchu i kontaktów przed odtworzeniem…",
    Code.PLAN_PICKUP: "Sprawdzam ID {key} → pole {field} • symulacja offline",
    Code.PLAN_TOWER_MAP: "Wieża wymaga mapowania czterech kolorów.",
    Code.PLAN_NO_OBJECTS: "Brak obiektów.",
    Code.PLAN_TIME: "Przekroczono czas planowania • uprość scenę i ponów.",
    Code.PLAN_CANCELLED: "Anulowano",
    Code.PLAN_CAMERA_LOST: "Utracono obraz kamery. Plan odrzucony.",
    Code.PLAN_INTERRUPTED: "Przerwa w obrazie podczas planowania. Plan odrzucony.",
    Code.PLAN_NO_FRAME: "Brak aktualnej obserwacji. Plan odrzucony.",
    Code.PLAN_EVIDENCE: "Weryfikacja przerwana • powtórz po trzech stabilnych klatkach.",
    Code.PLAN_HIDDEN: "Plan odrzucony • {diff} • odsłoń klocki i zaplanuj ponownie.",
    Code.PLAN_MOVING: "Scena w ruchu. Zatrzymano po dwóch przeliczeniach.",
    Code.PLAN_AGAIN: "{diff} • przeliczanie {number}/2",
    Code.BUSY: "Poczekaj na koniec obliczeń.",
}


def doubt(x, y, reason, count):
    more = f" i {count - 1} w innych miejscach" if count > 1 else ""
    return f"Niepewny obrys przy X {x:.0f}, Y {y:.0f} mm{more} • {reason}. Rozsuń klocki lub popraw światło."


def observed(count, platform, lens, mode, doubts=()):
    return (
        ("4 kolory • " if platform else "")
        + f"Wykryto {count}    /    "
        + ("Pole 365 × 730 mm    /    " if platform else "Mata 240 × 300 mm    /    ")
        + ("Korekcja obiektywu" if lens else "Bez korekcji obiektywu")
        + (f"\n{mode}" if mode else "")
        + (f"\n{doubt(doubts[0].x, doubts[0].y, doubts[0].reason, len(doubts))}" if doubts else "")
    )


def void(reason=None):
    return "Pomiar podstawy nieważny" + (f" • {text(reason)}" if reason else "")


def shift(rows):
    worst = ", ".join(f"pole {field}: {mm:.1f} mm" for field, mm in rows)
    return f"Przesunięcie ponad 8 mm • {worst} • sprawdź wieżę."


def replayed(time, differences):
    result = "NIEZGODNY: " + ", ".join(differences) if differences else "wynik zgodny z raportem"
    return f"Odtworzono pomiar z {time[:19].replace('T', ' ')} • {result}"


BUILD = {
    Code.OBSERVED: observed,
    Code.DOUBT: doubt,
    Code.MEASURE_VOID: void,
    Code.BASE_SHIFT: shift,
    Code.MEASURE_REPLAYED: replayed,
}


def text(value):
    """Tekst komunikatu. Przyjmuje komunikat (code, data), sam kod albo None."""
    if value is None:
        return ""
    code, data = (value, {}) if isinstance(value, Code) else (value.code, value.data)
    build = BUILD.get(code)
    return build(**data) if build else TEXT[code].format(**data)
