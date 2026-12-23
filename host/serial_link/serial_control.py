"""Obsługa połączenia i poleceń operatora w trybach kamery i odtwarzania."""

from __future__ import annotations

import logging

from host.serial_link import SerialLink


def _poll_serial_events(serial_link: SerialLink | None) -> None:
    if serial_link is None or not serial_link.connected:
        return
    for ev in serial_link.poll_responses():
        if ev.kind == "pos" and ev.status is not None:
            logging.info("POS %s FSR=%s", ev.status.angles, ev.status.fsr)
        if ev.kind == "error":
            logging.error("Arduino: %s", ev.raw)
            print(f"[SERIAL] Arduino odrzuciło ramkę: {ev.raw}")


def _maintain_serial(serial_link: SerialLink | None) -> None:
    """Odbiera odpowiedzi z Arduino, a po utracie portu próbuje połączyć się ponownie."""
    if serial_link is None:
        return
    if serial_link.pwm_fault:
        return
    if not serial_link.connected:
        if serial_link.ever_connected and not serial_link.lost_reported:
            print(f"[SERIAL] Utracono połączenie: {serial_link.last_error}.")
            if serial_link.awaiting_operator is True:
                print("[SERIAL] Połączenie zresetuje Uno i odetnie impulsy serw. Podeprzyj ramię i naciśnij s.")
            else:
                print("[SERIAL] Próbuję ponownie co 2 s...")
            logging.warning("Utracono port: %s", serial_link.last_error)
            serial_link.lost_reported = True
        if serial_link.try_reconnect():
            print(f"[SERIAL] Połączono ponownie z {serial_link.port_name}.")
            logging.info("Odzyskano port %s", serial_link.port_name)
            serial_link.lost_reported = False
        return
    _poll_serial_events(serial_link)


def _toggle_stop(serial_link: SerialLink | None, stopped: bool, *, dry_run: bool) -> bool:
    """Przełącza STOP (<S>) / wznów (<R>) i zwraca nowy stan."""
    if serial_link is not None:
        if serial_link.stopped:
            serial_link.send_resume()
        else:
            serial_link.send_stop()
        stopped = serial_link.stopped
    else:
        stopped = not stopped
        if dry_run:
            print("<S>" if stopped else "<R>")
    logging.info("Żądanie STOP: %s", stopped)
    return stopped


def _send_simple(serial_link: SerialLink | None, cmd: str, *, dry_run: bool) -> None:
    """Wysyła komendę <H> lub <P> (albo wypisuje ją w trybie --dry-run)."""
    if serial_link is not None and serial_link.connected:
        if cmd == "<H>":
            serial_link.send_home()
        else:
            serial_link.request_status()
    elif dry_run:
        print(cmd)
