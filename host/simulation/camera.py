"""Wspólna konwencja kamery dla schematu, podglądu CPU i OpenGL.

Układ robota jest prawoskrętny, Z w górę. Azymut to kierunek od osi X, z którego patrzy kamera, liczony
przeciwnie do wskazówek zegara. Dodatnia elewacja oznacza widok z góry.
"""

import numpy as np

# Starsze funkcje rysujące podają azymut osi poziomej ekranu, czyli kierunek kamery powiększony o 90°.
SCREEN = 90.0
VIEWS = {
    "Perspektywa": (-58, 24, False),
    "Izometria": (-45, 35.26439, True),
    "Przód": (-90, 0, True),
    "Bok": (0, 0, True),
    "Góra": (-90, 90, True),
}
SPEED = 0.4  # stopnie na piksel


def basis(azimuth, elevation):
    """Wiersze: prawo ekranu, góra ekranu, kierunek do kamery."""
    a, e = np.radians([azimuth, elevation])
    back = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    right = np.array([-np.sin(a), np.cos(a), 0.0])
    return np.stack((right, np.cross(back, right), back))


def orbit(azimuth, elevation, dx, dy):
    """Obrót po przeciągnięciu myszą o dx i dy pikseli."""
    return azimuth - dx * SPEED, float(np.clip(elevation + dy * SPEED, -90, 90))
