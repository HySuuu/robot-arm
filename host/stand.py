"""Płyta podstawy RA-P02 i blat [mm]. Z = 0 to blat stołu, oś obrotu przechodzi przez środek płyty."""

import numpy as np

SIDE = 340
THICK = 7
HALF = SIDE / 2
# Gwinty M4 pod otwory obudowy, X do przodu, Y w lewo.
HOLES = (45, 55), (45, -55), (-45, -55), (-20, 55)
DENSITY = 0.00785  # g/mm³, stal
MASS_G = SIDE * SIDE * THICK * DENSITY
BOX = np.array([0, 0, THICK / 2]), np.eye(3), np.array([HALF, HALF, THICK / 2])
NAME = "plyta"


# Miejsca pracy na blacie, poza płytą.
MAT = 180, 150  # lewy górny róg maty 240 × 300 mm
MAT_CORNERS = np.array([[180, 150], [420, 150], [420, -150], [180, -150]], np.float32)
TOWER = 235, 115  # środek wieży
PICK_R = 275  # odległość podajnika i prostego przeniesienia od osi obrotu
