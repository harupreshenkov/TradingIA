import io
import hashlib
import json
import logging
import queue
import threading
import time
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import ttk
from urllib.parse import unquote
from uuid import uuid4
from dataclasses import dataclass

from PIL import Image


HOST = "127.0.0.1"
PORT = 8765
EXTENSION_ID = "gehcbkngejonjeebhbghaghmeibbeppa"
EXTENSION_ORIGIN = f"chrome-extension://{EXTENSION_ID}"
MAX_FRAME_BYTES = 3 * 1024 * 1024
FRAME_STALE_SECONDS = 5
DEFAULT_FRAME_INTERVAL_MS = 200
DEFAULT_FRAME_WIDTH = 1280
ALLOWED_REQUEST_HEADERS = {"content-type", "x-extension-id", "x-tab-title"}
ALLOWED_FRAME_INTERVALS_MS = {100, 200, 333, 500, 1000}
ALLOWED_FRAME_WIDTHS = {640, 960, 1280}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("iqai.receiver")


@dataclass(frozen=True)
class FrameReceipt:
    data: bytes
    title: str
    received: float
    frame_id: str
    sha256: str

    # Preserve the existing three-item receiver interface.
    def __iter__(self):
        return iter((self.data, self.title, self.received))

    def __getitem__(self, index):
        return (self.data, self.title, self.received)[index]


class CaptureHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address):
        self.frame_queue = queue.Queue(maxsize=1)
        self.state_lock = threading.Lock()
        self.receiver_enabled = False
        self.stop_requested = False
        self.capture_state = "idle"
        self.capture_title = ""
        self.capture_error = ""
        self.last_frame_at = None
        self.last_jpeg_at = None
        self.last_control_at = None
        self.frame_interval_ms = DEFAULT_FRAME_INTERVAL_MS
        self.max_frame_width = DEFAULT_FRAME_WIDTH
        self.frames_received_total = 0
        self.frames_dropped_total = 0
        self.last_receive_processing_ms = 0.0
        self.sender_timing = {}
        super().__init__(address, CaptureRequestHandler)

    def update_state(self, **values):
        with self.state_lock:
            for key, value in values.items():
                setattr(self, key, value)

    def snapshot(self):
        with self.state_lock:
            return {
                "receiver_enabled": self.receiver_enabled,
                "stop_requested": self.stop_requested,
                "capture_state": self.capture_state,
                "capture_title": self.capture_title,
                "capture_error": self.capture_error,
                "last_frame_at": self.last_frame_at,
                "last_jpeg_at": self.last_jpeg_at,
                "last_control_at": self.last_control_at,
                "frame_interval_ms": self.frame_interval_ms,
                "max_frame_width": self.max_frame_width,
                "frames_received_total": self.frames_received_total,
                "frames_dropped_total": self.frames_dropped_total,
                "last_receive_processing_ms": self.last_receive_processing_ms,
                "sender_timing": self.sender_timing,
            }

    def update_capture_config(self, frame_interval_ms, max_frame_width):
        if frame_interval_ms not in ALLOWED_FRAME_INTERVALS_MS:
            frame_interval_ms = DEFAULT_FRAME_INTERVAL_MS
        if max_frame_width not in ALLOWED_FRAME_WIDTHS:
            max_frame_width = DEFAULT_FRAME_WIDTH
        self.update_state(
            frame_interval_ms=frame_interval_ms,
            max_frame_width=max_frame_width,
        )

    def submit_frame(self, frame, title, processing_ms=0.0):
        captured_at = time.time()
        receipt = FrameReceipt(frame, title, captured_at, uuid4().hex, hashlib.sha256(frame).hexdigest())
        dropped = False
        with self.state_lock:
            if not self.receiver_enabled or self.stop_requested:
                return False
            try:
                self.frame_queue.put_nowait(receipt)
            except queue.Full:
                try:
                    self.frame_queue.get_nowait()
                    dropped = True
                except queue.Empty:
                    pass
                self.frame_queue.put_nowait(receipt)

            self.frames_received_total += 1
            if dropped:
                self.frames_dropped_total += 1
            self.capture_state = "active"
            self.capture_title = title
            self.capture_error = ""
            self.last_frame_at = captured_at
            self.last_jpeg_at = captured_at
            self.last_receive_processing_ms = processing_ms
            dropped_total = self.frames_dropped_total

        if dropped and (dropped_total == 1 or dropped_total % 25 == 0):
            logger.warning(
                "frame descartado por saturación count=%s queue=maxsize:1",
                dropped_total,
            )
        return True


class CaptureRequestHandler(BaseHTTPRequestHandler):
    server: CaptureHTTPServer
    protocol_version = "HTTP/1.1"
    timeout = 5
    disable_nagle_algorithm = True

    def log_message(self, _format, *_args):
        pass

    def _origin(self):
        return self.headers.get("Origin", "")[:200]

    def _origin_allowed(self):
        return self._origin() == EXTENSION_ORIGIN

    def _extension_id_matches(self):
        return self.headers.get("X-Extension-Id", "") == EXTENSION_ID

    def _log_rejection(self, reason):
        logger.warning(
            "rechazo method=%s path=%s origin=%r extension_id=%s reason=%s content_type=%s length=%s",
            self.command, self.path, self._origin(),
            "match" if self._extension_id_matches() else "mismatch",
            reason, self.headers.get("Content-Type", "")[:80],
            self.headers.get("Content-Length", "")[:20],
        )

    def _cors(self):
        origin = self._origin()
        if origin == EXTENSION_ORIGIN:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, X-Tab-Title, X-Extension-Id",
            )

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        if status >= 400:
            self.send_header("Connection", "close")
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status, reason):
        self._log_rejection(reason)
        if self._origin_allowed():
            self.server.update_state(
                capture_state="error", capture_error=reason,
                last_frame_at=None,
            )
        self._send_json(status, {"error": reason})

    def _discard_small_rejected_body(self):
        # Closing a Windows TCP socket with an unread request body can reset it
        # before the client receives the 403. Never drain unbounded input.
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < size <= 8192:
            self.rfile.read(size)

    def do_OPTIONS(self):
        requested_method = self.headers.get("Access-Control-Request-Method", "").upper()
        requested_headers = {
            name.strip().lower()
            for name in self.headers.get("Access-Control-Request-Headers", "").split(",")
            if name.strip()
        }
        if not self._origin_allowed():
            self._send_error_json(403, "Origin no autorizado para este receptor.")
            return
        if requested_method not in {"GET", "POST"}:
            self._send_error_json(403, "Método de preflight no autorizado.")
            return
        if not requested_headers.issubset(ALLOWED_REQUEST_HEADERS):
            self._send_error_json(403, "Encabezados de preflight no autorizados.")
            return
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()
        logger.info(
            "preflight aceptado method=%s path=%s origin=%r headers=%s",
            requested_method, self.path, self._origin(), ",".join(sorted(requested_headers)),
        )

    def do_GET(self):
        if self.path != "/control":
            self._send_json(404, {"error": "not found"})
            return
        if not self._origin_allowed() or not self._extension_id_matches():
            self._send_error_json(403, "Origen o ID de extensión no autorizado.")
            return
        state = self.server.snapshot()
        self._send_json(200, {
            "enabled": state["receiver_enabled"],
            "stop": state["stop_requested"],
            "frame_interval_ms": state["frame_interval_ms"],
            "max_width": state["max_frame_width"],
        })
        logger.info("control aceptado method=GET path=%s origin=%r", self.path, self._origin())

    def do_POST(self):
        request_started = time.perf_counter()
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
            self._send_error_json(400, "Se requiere una longitud de cuerpo explícita.")
            return
        if not self._origin_allowed():
            self._discard_small_rejected_body()
            self._send_error_json(403, "Origin no autorizado para este receptor.")
            return
        if not self._extension_id_matches():
            self._discard_small_rejected_body()
            self._send_error_json(403, "ID de extensión no autorizado.")
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if size <= 0 or size > MAX_FRAME_BYTES:
            self._send_error_json(413, "Tamaño de solicitud inválido o superior al límite.")
            return

        payload = self.rfile.read(size)
        title = unquote(self.headers.get("X-Tab-Title", "Pestaña de Chrome"))[:300]
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if self.path == "/control":
            if content_type != "application/json":
                self._send_error_json(415, "/control requiere Content-Type application/json.")
                return
            try:
                sample = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_error_json(400, "Cuerpo JSON de control inválido.")
                return
            if isinstance(sample, dict):
                allowed_sample = ("encode_ms", "post_ms", "media_time", "presented_frames",
                    "new_video_fps", "callback_interval_ms", "video_frames", "callback_stalled",
                    "recovery_count", "current_time", "ready_state", "paused", "tracks", "track_settings")
                self.server.update_state(sender_timing={k: sample[k] for k in allowed_sample if k in sample},
                                         last_control_at=time.time())
            state = self.server.snapshot()
            self._send_json(200, {
                "enabled": state["receiver_enabled"],
                "stop": state["stop_requested"],
                "frame_interval_ms": state["frame_interval_ms"],
                "max_width": state["max_frame_width"],
            })
            logger.info("control aceptado method=POST path=%s origin=%r", self.path, self._origin())
            return

        if self.path == "/frame":
            control = self.server.snapshot()
            if not control["receiver_enabled"] or control["stop_requested"]:
                self._send_error_json(409, "El receptor está detenido.")
                return
            if content_type != "image/jpeg":
                self._send_error_json(415, "/frame requiere Content-Type image/jpeg.")
                return
            try:
                with Image.open(io.BytesIO(payload)) as candidate:
                    if candidate.format != "JPEG":
                        raise ValueError("formato distinto de JPEG")
                    candidate.verify()
            except (OSError, ValueError):
                self._send_error_json(400, "El cuerpo no contiene un JPEG válido.")
                return
            processing_ms = (time.perf_counter() - request_started) * 1000
            if not self.server.submit_frame(payload, title, processing_ms):
                self._send_error_json(409, "El receptor está detenido.")
                return
            self._send_json(200, {"accepted": True, "format": "image/jpeg"})
            logger.debug(
                "frame aceptado method=POST path=%s origin=%r bytes=%s",
                self.path, self._origin(), len(payload),
            )
            return

        if self.path == "/event":
            if content_type != "application/json":
                self._send_error_json(415, "/event requiere Content-Type application/json.")
                return
            try:
                event = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_error_json(400, "Cuerpo JSON de evento inválido.")
                return
            kind = event.get("type", "error")
            detail = str(event.get("detail", ""))[:500]
            state = {
                "started": "active",
                "stopped": "stopped",
                "tab_closed": "tab_closed",
                "error": "error",
            }.get(kind, "error")
            self.server.update_state(
                capture_state=state,
                capture_title=title,
                capture_error=detail if state == "error" else "",
                last_frame_at=time.time() if state == "active" else None,
            )
            self._send_json(200, {"accepted": True})
            logger.info(
                "evento aceptado method=POST path=%s origin=%r type=%s",
                self.path, self._origin(), state,
            )
            return

        self._send_error_json(404, "Ruta no encontrada.")


def main():
    try:
        from .ui import VisualReaderApp
    except ImportError:
        from ui import VisualReaderApp
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    try:
        VisualReaderApp(root)
    except OSError:
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
