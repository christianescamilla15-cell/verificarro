"""Doble de los servicios externos para el E2E: Claude (ANTHROPIC_BASE_URL) y el sidecar de REPUVE.

Responde 503 a todo y anota cada llamada. En modo lectura la lista debe quedar VACÍA: si una pantalla de
sólo lectura dispara OCR, REPUVE o el análisis de fotos, el escenario no es de lectura.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Doble:
    def __init__(self) -> None:
        self.llamadas: list[str] = []
        doble = self

        class Manejador(BaseHTTPRequestHandler):
            def _responder(self) -> None:
                doble.llamadas.append(f"{self.command} {self.path}")
                cuerpo = json.dumps({"error": "doble del E2E: servicio externo no disponible"}).encode()
                self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            do_GET = do_POST = do_PUT = _responder  # noqa: N815

            def log_message(self, *args) -> None:  # silencio en la salida de pytest
                pass

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self._servidor.server_address[1]}"
        self._hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)

    def __enter__(self) -> "Doble":
        self._hilo.start()
        return self

    def __exit__(self, *exc) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()
