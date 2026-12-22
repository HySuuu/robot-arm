"""Studio reference plate, all coordinates in robot mm. Colours are OpenCV BGR."""

RADIUS = 365  # 364.4997 mm rounded outwards at Z=7.5 mm
WIDTH, HEIGHT = 80 + RADIUS, 2 * RADIUS
LEFT, TOP = -80, RADIUS
SIDE = 24
INSET = 20
X0, X1 = LEFT + INSET, LEFT + WIDTH - INSET
Y0, Y1 = TOP - INSET, TOP - HEIGHT + INSET
MARKS = (
    ("żółty", (X0, Y0), (0, 235, 255), 24, 35),
    ("magenta", (X1, Y0), (200, 0, 230), 139, 165),
    ("cyjan", (X1, Y1), (235, 235, 0), 84, 96),
    ("pomarańczowy", (X0, Y1), (0, 130, 255), 11, 21),
)
