import http.client
import io
import json
import hashlib
import base64
from pathlib import Path
import threading
import time
import unittest

from PIL import Image

from src.main import (
    CaptureHTTPServer,
    EXTENSION_ID,
    EXTENSION_ORIGIN,
)


class ReceiverHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = CaptureHTTPServer(("127.0.0.1", 0))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.receiver_origin = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, body=b"", headers=None):
        request_headers = {
            "Origin": EXTENSION_ORIGIN,
            "X-Extension-Id": EXTENSION_ID,
            "Connection": "close",
        }
        request_headers.update(headers or {})
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        result = response.status, response.getheaders(), response.read()
        connection.close()
        return result

    def test_control_reports_receiver_state(self):
        headers = {"Content-Type": "application/json"}
        status, _, body = self.request("POST", "/control", b"{}", headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {
            "enabled": False, "stop": False,
            "frame_interval_ms": 200, "max_width": 1280,
        })

        self.server.update_state(receiver_enabled=True, stop_requested=True)
        _, _, body = self.request("POST", "/control", b"{}", headers)
        self.assertEqual(json.loads(body), {
            "enabled": True, "stop": True,
            "frame_interval_ms": 200, "max_width": 1280,
        })

    def test_capture_config_is_returned_and_restricted_to_supported_values(self):
        for interval in (1000, 500, 333, 200, 100):
            self.server.update_capture_config(interval, 640)
            status, _, body = self.request("POST", "/control", b"{}", {
                "Content-Type": "application/json",
            })
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["frame_interval_ms"], interval)
            self.assertEqual(json.loads(body)["max_width"], 640)

        self.server.update_capture_config(200, 4000)
        state = self.server.snapshot()
        self.assertEqual(state["frame_interval_ms"], 200)
        self.assertEqual(state["max_frame_width"], 1280)

    def test_frame_is_queued_with_decoded_tab_title(self):
        self.server.update_state(receiver_enabled=True)
        jpeg_buffer = io.BytesIO()
        Image.new("RGB", (2, 2), "red").save(jpeg_buffer, format="JPEG")
        frame_bytes = jpeg_buffer.getvalue()
        status, response_headers, body = self.request(
            "POST", "/frame", frame_bytes,
            {"Content-Length": str(len(frame_bytes)), "Content-Type": "image/jpeg",
             "X-Tab-Title": "IQ%20Option"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(dict(response_headers)["Access-Control-Allow-Origin"], EXTENSION_ORIGIN)
        self.assertNotEqual(dict(response_headers)["Access-Control-Allow-Origin"], "*")
        self.assertEqual(json.loads(body), {"accepted": True, "format": "image/jpeg"})
        frame, title, _timestamp = self.server.frame_queue.get_nowait()
        with Image.open(io.BytesIO(frame)) as decoded:
            self.assertEqual(decoded.size, (2, 2))
        self.assertEqual(title, "IQ Option")
        self.assertEqual(self.server.snapshot()["capture_state"], "active")

    def test_receiver_accepts_five_jpeg_frames_per_second_without_http_errors(self):
        self.server.update_state(receiver_enabled=True)
        self.server.update_capture_config(200, 1280)
        jpeg_buffer = io.BytesIO()
        Image.new("RGB", (32, 18), "blue").save(jpeg_buffer, format="JPEG")
        frame = jpeg_buffer.getvalue()
        start = time.monotonic()
        statuses = []

        for _ in range(10):
            statuses.append(self.request("POST", "/frame", frame, {
                "Content-Length": str(len(frame)), "Content-Type": "image/jpeg",
            })[0])
            time.sleep(0.2)

        elapsed = time.monotonic() - start
        state = self.server.snapshot()
        effective_fps = state["frames_received_total"] / elapsed
        self.assertEqual(statuses, [200] * 10)
        self.assertEqual(state["frames_received_total"], 10)
        self.assertGreaterEqual(effective_fps, 4.0, f"effective FPS was {effective_fps:.2f}")
        self.assertEqual(state["frames_dropped_total"], 9)
        newest_frame, _, _ = self.server.frame_queue.get_nowait()
        self.assertEqual(newest_frame, frame)

    def test_capture_session_control_frames_and_stop(self):
        self.server.update_state(receiver_enabled=True)
        jpeg = io.BytesIO()
        Image.new("RGB", (64, 36), "green").save(jpeg, format="JPEG")
        status, _, body = self.request("POST", "/control", b"{}", {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["enabled"])
        event = json.dumps({"type": "started"}).encode()
        self.assertEqual(self.request("POST", "/event", event, {"Content-Type": "application/json"})[0], 200)
        for _ in range(4):
            self.assertEqual(self.request("POST", "/frame", jpeg.getvalue(), {
                "Content-Type": "image/jpeg", "X-Tab-Title": "IQ%20Option"})[0], 200)
        self.assertEqual(self.server.snapshot()["frames_received_total"], 4)
        self.assertEqual(self.server.frame_queue.get_nowait()[1], "IQ Option")
        self.server.update_state(receiver_enabled=False, stop_requested=True)
        status, _, body = self.request("POST", "/control", b"{}", {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["stop"])
        self.assertEqual(self.request("POST", "/frame", jpeg.getvalue(), {"Content-Type": "image/jpeg"})[0], 409)

    def test_invalid_jpeg_is_rejected_with_explanation(self):
        self.server.update_state(receiver_enabled=True)
        status, _, body = self.request(
            "POST", "/frame", b"not a jpeg",
            {"Content-Length": "10", "Content-Type": "image/jpeg"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "El cuerpo no contiene un JPEG válido.")

    def test_receiver_accepts_frames_again_after_capture_is_restarted(self):
        self.server.update_state(receiver_enabled=True, stop_requested=True)
        jpeg_buffer = io.BytesIO()
        Image.new("RGB", (3, 3), "green").save(jpeg_buffer, format="JPEG")
        frame = jpeg_buffer.getvalue()
        status, _, _ = self.request("POST", "/frame", frame, {
            "Content-Length": str(len(frame)), "Content-Type": "image/jpeg",
        })
        self.assertEqual(status, 409)

        self.server.update_state(stop_requested=False)
        status, _, _ = self.request("POST", "/frame", frame, {
            "Content-Length": str(len(frame)), "Content-Type": "image/jpeg",
        })
        self.assertEqual(status, 200)
        self.assertEqual(self.server.snapshot()["capture_state"], "active")

    def test_options_preflight_is_narrow_and_echoes_allowed_origin(self):
        status, headers, _ = self.request(
            "OPTIONS", "/frame", headers={
                "Origin": EXTENSION_ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-extension-id,x-tab-title",
            },
        )
        self.assertEqual(status, 204)
        response_headers = dict(headers)
        self.assertEqual(response_headers["Access-Control-Allow-Origin"], EXTENSION_ORIGIN)
        self.assertNotEqual(response_headers["Access-Control-Allow-Origin"], "*")
        self.assertIn("X-Extension-Id", response_headers["Access-Control-Allow-Headers"])

    def test_options_rejects_external_origin_and_unlisted_headers(self):
        status, _, _ = self.request(
            "OPTIONS", "/frame", headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-extension-id",
            },
        )
        self.assertEqual(status, 403)
        status, _, _ = self.request(
            "OPTIONS", "/frame", headers={
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-extension-id,x-other",
            },
        )
        self.assertEqual(status, 403)

    def test_stopped_receiver_rejects_late_frames(self):
        status, _, body = self.request(
            "POST", "/frame", b"jpeg",
            {"Content-Length": "4", "Content-Type": "image/jpeg"},
        )
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "El receptor está detenido.")
        self.assertTrue(self.server.frame_queue.empty())

    def test_tab_close_event_updates_receiver_state(self):
        body = json.dumps({"type": "tab_closed"}).encode("utf-8")
        status, _, _ = self.request(
            "POST", "/event", body,
            {"Content-Length": str(len(body)), "Content-Type": "application/json",
             "X-Tab-Title": "IQ%20Option"},
        )
        self.assertEqual(status, 200)
        state = self.server.snapshot()
        self.assertEqual(state["capture_state"], "tab_closed")
        self.assertEqual(state["capture_title"], "IQ Option")

    def test_capture_error_event_is_visible_in_receiver_state(self):
        body = json.dumps({"type": "error", "detail": "receptor no disponible"}).encode("utf-8")
        status, _, _ = self.request("POST", "/event", body, {
            "Content-Length": str(len(body)), "Content-Type": "application/json",
        })
        self.assertEqual(status, 200)
        state = self.server.snapshot()
        self.assertEqual(state["capture_state"], "error")
        self.assertEqual(state["capture_error"], "receptor no disponible")

    def test_non_extension_origin_is_rejected(self):
        status, headers, body = self.request(
            "POST", "/control", b"{}", {
                "Origin": "https://example.com",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"], "Origin no autorizado para este receptor.")
        self.assertNotIn("Access-Control-Allow-Origin", dict(headers))

    def test_wrong_extension_id_is_rejected(self):
        status, _, _ = self.request(
            "POST", "/control", b"{}", {
                "Content-Type": "application/json",
                "X-Extension-Id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            },
        )
        self.assertEqual(status, 403)

    def test_receiver_origin_is_not_allowed_as_extension_origin(self):
        status, _, body = self.request(
            "POST", "/control", b"{}", {
                "Origin": self.receiver_origin,
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(body)["error"], "Origin no autorizado para este receptor.")

    def test_manifest_key_matches_receiver_extension_id(self):
        manifest = json.loads(Path("extension/manifest.json").read_text(encoding="utf-8"))
        digest = hashlib.sha256(base64.b64decode(manifest["key"])).digest()[:16]
        manifest_id = "".join(chr(ord("a") + nibble) for byte in digest
                              for nibble in (byte >> 4, byte & 0x0F))
        self.assertEqual(manifest_id, EXTENSION_ID)


if __name__ == "__main__":
    unittest.main()
