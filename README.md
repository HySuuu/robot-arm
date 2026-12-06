# Ramię robota sterowane gestami dłoni

Projekt na zajęcia z programowania i produkcji: ramię robota sterowane w czasie rzeczywistym gestami dłoni odczytywanymi z kamery (Python + MediaPipe Hands -> Maker Uno + Motorino / PCA9685 + 6 serw). Ramię będzie również prezentowane podczas wydarzenia **TFNiS 2027**.

## Struktura repozytorium
- `docs/` – dokumentacja projektu, schematy i wytyczne
- `hardware/` – model OpenSCAD, pliki STL, parametry druku
- `tools/servo_setup/` – program serwisowy do ustawiania serw na 90° i testów
- `firmware/arm_controller/` – firmware sterujący ramieniem
- `host/` – aplikacja w Pythonie (wizja, mapowanie, komunikacja szeregowa, konfiguracja)
- `tests/` – testy `pytest`
- `models/` – katalog na model `hand_landmarker.task` (pobierany osobno, nie w repo)[cite: 22, 25]

## Środowisko (Python)
1. Zainstaluj Pythona 3.11 lub 3.12 i utwórz środowisko wirtualne:
   ```bash
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # Linux/macOS: source .venv/bin/activate
   pip install opencv-python mediapipe pyserial numpy pyyaml pytest