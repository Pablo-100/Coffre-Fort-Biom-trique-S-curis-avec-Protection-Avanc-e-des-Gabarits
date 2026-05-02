"""
Module d'acquisition d'empreinte V2 via ESP32 et liaison SÃ©rie.
GÃ¨re la communication avec le module AS608/GT511C3 connectÃ© au COM3.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Callable, Any

import serial
import serial.tools.list_ports


logger = logging.getLogger(__name__)


class FingerprintScannerV2:
    """Scanner d'empreinte communiquant via port SÃ©rie avec un ESP32."""

    def __init__(self, port: str = "COM3", baudrate: int = 115200):
        self.port = port
        self.baudrate = baudrate
        self.conn: serial.Serial | None = None
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.on_message_callback: Callable[[dict[str, Any]], None] | None = None

    def connect(self) -> bool:
        """Tente d'ouvrir la connexion sÃ©rie vers le lecteur."""
        try:
            self.conn = serial.Serial(self.port, self.baudrate, timeout=1)
            logger.info(f"ConnectÃ© au scanner V2 sur {self.port} Ã  {self.baudrate} bauds.")
            return True
        except serial.SerialException as e:
            logger.error(f"Erreur de connexion au scanner V2 : {e}")
            return False

    def disconnect(self) -> None:
        """Ferme la connexion proprement."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        if self.conn and self.conn.is_open:
            self.conn.close()
            logger.info("Scanner V2 dÃ©connectÃ©.")

    def start_listening(self, callback: Callable[[dict[str, Any]], None]) -> None:
        """DÃ©marre un thread pour Ã©couter le scanner en arriÃ¨re-plan."""
        if not self.conn or not self.conn.is_open:
            if not self.connect():
                return

        self.on_message_callback = callback
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._listen_worker, daemon=True)
        self._thread.start()

    def _listen_worker(self) -> None:
        """Thread worker qui lit les donnÃ©es en boucle."""
        while not self._stop_event.is_set():
            try:
                if self.conn and self.conn.is_open and self.conn.in_waiting > 0:
                    line = self.conn.readline().decode("utf-8", errors="ignore").strip()
                    if line:
                        self._process_line(line)
            except Exception as e:
                logger.error(f"Erreur de lecture sÃ©rie : {e}")
                time.sleep(1)
            time.sleep(0.05)

    def _process_line(self, line: str) -> None:
        """Traite les messages texte de l'ESP32 et dÃ©clenche les callbacks."""
        logger.debug(f"ESP32: {line}")
        msg = {"raw": line, "type": "info"}

        # Extraction basique: l'ESP32 renvoie probablement ID ou Image.
        # Adaptez cette logique selon le code que vous avez flashÃ© dans l'ESP32 !
        line_lower = line.lower()
        if "id" in line_lower and "match" in line_lower:
            msg["type"] = "match"
            # ex: "Match found with ID 5" -> extract 5
            try:
                parts = line.split()
                matched_id = int([p for p in parts if p.isdigit()][-1])
                msg["id"] = matched_id
            except (ValueError, IndexError):
                pass
        elif "did not find" in line_lower or "failed" in line_lower:
            msg["type"] = "error"
        elif "enrolled" in line_lower or "template" in line_lower:
            msg["type"] = "enrolled"
        
        if self.on_message_callback:
            self.on_message_callback(msg)

    def send_command(self, cmd: str) -> None:
        """Envoie une commande Ã  l'ESP32."""
        if self.conn and self.conn.is_open:
            self.conn.write(f"{cmd}\n".encode("utf-8"))

    @staticmethod
    def list_available_ports() -> list[str]:
        """Affiche les ports sÃ©rie disponibles (ex: COM3, COM4)."""
        ports = serial.tools.list_ports.comports()
        return [p.device for p in ports]
