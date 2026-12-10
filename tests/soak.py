"""Two sequential 60 s windows with the production Tk preview and analysis worker."""
import argparse
import http.client
import io
import json
import logging
import math
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from statistics import quantiles

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import ui
from src.main import EXTENSION_ID, EXTENSION_ORIGIN


def samples():
    frames = []
    for offset in range(8):
        image = Image.new("RGB", (1280, 720), "#18212b")
        draw = ImageDraw.Draw(image)
        for i in range(88):
            x = 60 + 12 * i
            y = 300 + int(110 * math.sin((i + offset) / 10))
            color = "#24ce79" if i % 3 else "#e75952"
            draw.line((x, y - 20, x, y + 20), fill=color, width=2)
            draw.rectangle((x - 3, y - 11, x + 3, y + 11), fill=color)
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=62)
        frames.append(buf.getvalue())
    return frames


def run(live):
    if not live:
        ui.PORT = 0
    root = tk.Tk()
    app = ui.VisualReaderApp(root)
    app.start_receiver()
    port = app.server.server_port
    stop = threading.Event()
    errors = []
    def producer():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        frames = samples()
        index = 0
        deadline = time.monotonic()
        try:
            while not stop.is_set():
                conn.request("POST", "/frame", frames[index % len(frames)], {
                    "Origin": EXTENSION_ORIGIN, "X-Extension-Id": EXTENSION_ID,
                    "Content-Type": "image/jpeg", "X-Tab-Title": "Fixture"})
                response = conn.getresponse()
                response.read()
                if response.status != 200:
                    raise RuntimeError(response.status)
                index += 1
                deadline += app.server.snapshot()["frame_interval_ms"] / 1000
                stop.wait(max(0, deadline - time.monotonic()))
        except Exception as exc:
            errors.append(str(exc))
        finally:
            conn.close()

    thread = None
    if not live:
        thread = threading.Thread(target=producer, daemon=True)
        thread.start()
    failures = []
    try:
        for rate in (5, 10):
            app.frequency_var.set(str(rate))
            app._apply_capture_config()
            wait = time.monotonic()
            while not app.frame_count or time.monotonic() - wait < 2:
                root.update()
                if errors or time.monotonic() - wait > 120:
                    raise RuntimeError(errors or "Sin frames")
                time.sleep(0.004)
            start = time.monotonic()
            cpu = time.process_time()
            baseline = app.server.snapshot()
            preview_drops = app._preview_drops
            count = last = app.frame_count
            last_render = start
            gaps, costs = [], []
            while time.monotonic() - start < 60:
                root.update()
                if app.frame_count != last:
                    now = time.monotonic()
                    gaps.append(1000 * (now - last_render))
                    costs.append(app._last_render_processing_ms)
                    last, last_render = app.frame_count, now
                time.sleep(0.004)
            duration = time.monotonic() - start
            state = app.server.snapshot()
            rx = state["frames_received_total"] - baseline["frames_received_total"]
            shown = app.frame_count - count
            dropped = state["frames_dropped_total"] - baseline["frames_dropped_total"]
            dropped += app._preview_drops - preview_drops
            print(json.dumps(dict(source="chrome" if live else "fixture", fps=rate,
                seconds=round(duration, 3), received=rx, displayed=shown, dropped=dropped,
                cpu_one_core_pct=round(100*(time.process_time()-cpu)/duration, 1),
                render_p95_ms=round(quantiles(costs,n=100)[94],1) if len(costs)>1 else None,
                max_gap_ms=round(max(gaps,default=0),1), sender_last=state["sender_timing"],
                recognized=(app._latest_analysis or {}).get("recognized"),
                candles=len((app._latest_analysis or {}).get("candles", [])), errors=errors)), flush=True)
            if rx < rate*duration*.90 or shown < rate*duration*.90 or errors:
                failures.append(rate)
        if failures:
            raise RuntimeError(f"Caudal insuficiente a {failures} FPS")
    finally:
        stop.set()
        if thread:
            thread.join(5)
        app.stop_receiver()
        if live:
            root.after(2000, root.quit)
            root.mainloop()
        app.on_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chrome", action="store_true")
    logging.getLogger("iqai.receiver").setLevel(logging.WARNING)
    run(parser.parse_args().chrome)
