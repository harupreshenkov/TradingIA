import io
import http.client
import queue
import threading
import time
import unittest
from urllib.parse import quote
from unittest.mock import patch

from PIL import Image

from src.main import CaptureHTTPServer, EXTENSION_ID, EXTENSION_ORIGIN
from src.observations import IdeaHistory
from src.ui import (
    AVAILABLE_FRAME_RATES_FPS,
    DEFAULT_FRAME_RATE_FPS,
    FRAME_INTERVALS_MS,
    VisualReaderApp,
)


class FakeVar:
    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeWidget:
    def __init__(self, width=800, height=500):
        self.width = width
        self.height = height
        self.options = {}

    def configure(self, **kwargs):
        self.options.update(kwargs)

    def itemconfigure(self, *_args, **kwargs):
        self.options.update(kwargs)

    def winfo_width(self):
        return self.width

    def winfo_height(self):
        return self.height


class FakeRoot:
    def __init__(self):
        self.scheduled = []

    def after(self, delay_ms, callback):
        self.scheduled.append((delay_ms, callback))


class FakePhotoImage:
    def __init__(self, image):
        self.image = image.copy()
        self.created_on_thread = threading.get_ident()


def jpeg_fixture(color):
    image = Image.new("RGB", (640, 360), color)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


class PreviewUpdateTests(unittest.TestCase):
    def setUp(self):
        self.server = CaptureHTTPServer(("127.0.0.1", 0))
        self.server.update_state(receiver_enabled=True)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.addCleanup(self._stop_server)

        self.app = object.__new__(VisualReaderApp)
        self.app.root = FakeRoot()
        self.app.server = self.server
        self.app.preview_image = None
        self.app._ocr_enabled = False
        self.app._session_lock = threading.Lock()
        self.app._canonical_session = None
        self.app._ocr_region = None
        self.app._ocr_results = queue.Queue(maxsize=1)
        self.app.ocr_var = FakeVar()
        self.app.frame_count = 0
        self.app._last_status = ""
        self.app._closing = False
        self.app.receiver_enabled = True
        self.app.ideas = IdeaHistory()
        self.app._prepared = queue.Queue(maxsize=1)
        self.app._view_settings = ((800, 500), None, 0)
        self.app._decode_ms = self.app._latency_ms = self.app._preview_drops = 0
        self.app.overlay_var = FakeVar(False)
        self.app._analysis_queue = queue.Queue(maxsize=1)
        self.app._analysis_results = queue.Queue(maxsize=1)
        self.app._ui_tasks = queue.Queue()
        self.app._analysis_stop = threading.Event()
        self.app._last_analysis_submitted_at = None
        self.app._latest_analysis = None
        self.app._latest_frame_at = None
        self.app._analysis_generation = 0
        self.app.manual_calibration = None
        self.app._fps_last_count = 0
        self.app._fps_last_at = time.monotonic()
        self.app._display_fps_last_count = 0
        self.app._receive_fps = 0.0
        self.app._display_fps = 0.0
        self.app._last_render_processing_ms = 0.0
        self.app.preview = FakeWidget()
        self.app.status_var = FakeVar()
        self.app.tab_var = FakeVar()
        self.app.fps_var = FakeVar()
        self.app.last_frame_var = FakeVar()
        self.app.trend_var = FakeVar()
        self.app.candles_var = FakeVar()
        self.app.momentum_var = FakeVar()
        self.app.volatility_var = FakeVar()
        self.app.scenario_var = FakeVar()
        self.app.analysis_meta_var = FakeVar()
        self.app.patterns_var = FakeVar()
        self.app.colors = {"green": "green", "orange": "orange", "red": "red"}
        self.app.status_dot = FakeWidget()
        self.app.dot_id = 1

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2)

    def post_frame(self, frame, title):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=2
        )
        connection.request("POST", "/frame", frame, {
            "Origin": EXTENSION_ORIGIN,
            "X-Extension-Id": EXTENSION_ID,
            "Content-Type": "image/jpeg",
            "X-Tab-Title": quote(title),
        })
        response = connection.getresponse()
        status = response.status
        response.read()
        connection.close()
        return status

    def test_first_jpeg_updates_preview_metadata_and_keeps_tk_work_on_ui_thread(self):
        first = jpeg_fixture((28, 90, 160))
        response_status = []
        sender_thread = threading.Thread(
            target=lambda: response_status.append(self.post_frame(first, "IQ Option · EUR/USD"))
        )
        sender_thread.start()
        sender_thread.join(timeout=2)
        self.assertFalse(sender_thread.is_alive())
        self.assertEqual(response_status, [200])

        ui_thread = threading.get_ident()
        with patch("src.ui.ImageTk.PhotoImage", side_effect=FakePhotoImage):
            self.app._prepare_one(self.server.frame_queue.get_nowait(), self.app._view_settings)
            self.app._poll_receiver()

        self.assertTrue(self.server.frame_queue.empty())
        self.assertIsInstance(self.app.preview_image, FakePhotoImage)
        self.assertEqual(self.app.preview_image.created_on_thread, ui_thread)
        self.assertIs(self.app.preview.options["image"], self.app.preview_image)
        self.assertEqual(self.app.preview.options["text"], "")
        self.assertEqual(self.app.tab_var.get(), "Pestaña: IQ Option · EUR/USD")
        self.assertIn("Última imagen:", self.app.last_frame_var.get())
        self.assertIn("#1", self.app.last_frame_var.get())
        self.assertIn("recibiendo imágenes", self.app.status_var.get())
        self.assertEqual(self.app.root.scheduled[-1][0], 25)

        second = jpeg_fixture((160, 75, 28))
        self.assertEqual(self.post_frame(second, "IQ Option · GBP/USD"), 200)
        with patch("src.ui.ImageTk.PhotoImage", side_effect=FakePhotoImage):
            self.app._prepare_one(self.server.frame_queue.get_nowait(), self.app._view_settings)
            self.app._poll_receiver()

        self.assertEqual(self.app.frame_count, 2)
        self.assertEqual(self.app.tab_var.get(), "Pestaña: IQ Option · GBP/USD")
        self.assertIn("#2", self.app.last_frame_var.get())
        self.assertEqual(len(self.app.root.scheduled), 2)

    def test_decode_error_is_reported_and_does_not_stop_periodic_polling(self):
        self.server.submit_frame(b"not-a-jpeg", "IQ Option")

        with self.assertLogs("iqai.ui", level="ERROR"):
            self.app._prepare_one(self.server.frame_queue.get_nowait(), self.app._view_settings)
            self.app._poll_receiver()

        self.assertEqual(self.app.server.snapshot()["capture_state"], "error")
        self.assertIn("No se pudo mostrar la imagen", self.app.status_var.get())
        self.assertEqual(len(self.app.root.scheduled), 1)
        self.assertEqual(self.app.root.scheduled[0][0], 25)

    def test_stopping_clears_preview_and_tab_title(self):
        self.app.preview_image = object()
        self.app.preview.configure(image=self.app.preview_image, text="")
        self.app.start_button = FakeWidget()
        self.app.stop_button = FakeWidget()
        self.app.status_dot.itemconfigure = lambda *_args, **_kwargs: None
        self.app._reset_analysis("ESPERAR: captura detenida.")

        self.app.stop_receiver()

        self.assertIsNone(self.app.preview_image)
        self.assertEqual(self.app.preview.options["image"], "")
        self.assertIn("Captura detenida", self.app.preview.options["text"])
        self.assertEqual(self.app.tab_var.get(), "Pestaña: —")
        self.assertEqual(self.app.start_button.options["state"], "normal")
        self.assertEqual(self.app.stop_button.options["state"], "disabled")

    def test_visual_analysis_submission_is_limited_to_one_per_second(self):
        first = jpeg_fixture((20, 30, 40))
        second = jpeg_fixture((120, 130, 140))

        self.app._schedule_analysis(first)
        self.app._schedule_analysis(second)
        self.assertEqual(self.app._analysis_queue.qsize(), 1)
        self.assertEqual(self.app._analysis_queue.get_nowait(), (first, 0))

        self.app._last_analysis_submitted_at = time.monotonic() - 1.01
        self.app._schedule_analysis(second)
        self.assertEqual(self.app._analysis_queue.get_nowait(), (second, 0))

    def test_frequency_selector_values_map_to_server_intervals(self):
        self.assertEqual(AVAILABLE_FRAME_RATES_FPS, (1, 2, 3, 5, 10))
        self.assertEqual(DEFAULT_FRAME_RATE_FPS, 5)
        self.assertEqual(FRAME_INTERVALS_MS, {1: 1000, 2: 500, 3: 333, 5: 200, 10: 100})

        for fps, expected_interval in FRAME_INTERVALS_MS.items():
            self.app.frequency_var = FakeVar(str(fps))
            self.app.resolution_var = FakeVar("1280")
            self.app._apply_capture_config()
            self.assertEqual(self.server.snapshot()["frame_interval_ms"], expected_interval)
            self.assertEqual(self.server.snapshot()["max_frame_width"], 1280)

    def test_effective_fps_label_uses_accepted_frames_and_reports_drops(self):
        self.app._fps_last_at = 100.0
        self.app._fps_last_count = 20
        self.app._display_fps_last_count = 0
        self.app._receive_fps = 0.0
        self.app._display_fps = 0.0
        self.app._last_render_processing_ms = 0.0
        self.app.frame_count = 10
        self.app._update_effective_fps({
            "frames_received_total": 30,
            "frames_dropped_total": 4,
            "last_receive_processing_ms": 1.2,
            "last_jpeg_at": time.time() - 0.05,
        }, 102.0)

        self.assertIn("Recibidos 5.0 FPS", self.app.fps_var.get())
        self.assertIn("Mostrados 5.0 FPS", self.app.fps_var.get())
        self.assertIn("descartados 4", self.app.fps_var.get())
        self.assertIn("1.2/0.0 ms", self.app.fps_var.get())
        self.assertIn("edad ", self.app.fps_var.get())
        self.assertTrue(self.app.fps_var.get().endswith(" ms"))
        self.assertEqual(self.app._fps_last_count, 30)
        self.assertEqual(self.app._fps_last_at, 102.0)


if __name__ == "__main__":
    unittest.main()
