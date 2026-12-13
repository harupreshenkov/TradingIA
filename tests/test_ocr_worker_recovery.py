import io
import queue
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from src.market_context import MarketContext
from src.ui import VisualReaderApp


class OCRWorkerRecoveryTests(unittest.TestCase):
    def make_app(self):
        app = object.__new__(VisualReaderApp)
        app._analysis_stop = threading.Event()
        app._ocr_queue = queue.Queue(maxsize=1)
        app._ocr_results = queue.Queue(maxsize=1)
        app._session_lock = threading.Lock()
        app._canonical_session = 'session'
        app._analysis_generation = 1
        app._ocr_enabled = True
        return app

    def frame(self, marker):
        image = Image.new('RGB', (400, 160), (20, 20, 20))
        ImageDraw.Draw(image).rectangle((20, 50, 300, 100), fill='white')
        image.putpixel((1, 1), (marker, 0, 0))
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        return buffer.getvalue()

    def test_worker_recovers_and_persists_unverified_reading(self):
        app = self.make_app()
        context = MarketContext(instrument='SYNTHETIC')
        outputs = iter([RuntimeError('synthetic engine error'),
                        ([([], '1.O345', '0.99')], None),
                        ([([], '1.2345', '0.95')], None)])
        def engine(_):
            result = next(outputs)
            if isinstance(result, Exception):
                raise result
            return result
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.sqlite3'
            with patch('src.ui.LAB_FILE', path), patch('rapidocr_onnxruntime.RapidOCR', return_value=engine):
                worker = threading.Thread(target=app._continuous_ocr_worker)
                worker.start()
                try:
                    for image, expected in ((b'not an image', 'indeterminado'),
                                            (self.frame(30), 'indeterminado'),
                                            (self.frame(60), 'indeterminado'),
                                            (self.frame(90), 'observado_no_verificado')):
                        app._ocr_queue.put((image, time.time(), (0, 0, 1, 1, 2.5), context, 'session', 1))
                        reading = app._ocr_results.get(timeout=10)
                        self.assertEqual(reading['state'], expected)
                        self.assertTrue(worker.is_alive())
                    with closing(sqlite3.connect(path)) as db:
                        rows = db.execute('SELECT status,price FROM price_readings ORDER BY rowid').fetchall()
                    self.assertEqual(rows, [('indeterminado', None)] * 3 + [('observado_no_verificado', 1.2345)])
                finally:
                    app._analysis_stop.set()
                    worker.join(10)
                    self.assertFalse(worker.is_alive())

    def test_late_ocr_result_is_rejected_after_generation_change(self):
        app = self.make_app()
        context = MarketContext(instrument='SYNTHETIC')
        entered, release = threading.Event(), threading.Event()
        def engine(_):
            entered.set()
            self.assertTrue(release.wait(10))
            return ([([], '1.2345', '0.95')], None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.sqlite3'
            with patch('src.ui.LAB_FILE', path), patch('rapidocr_onnxruntime.RapidOCR', return_value=engine):
                worker = threading.Thread(target=app._continuous_ocr_worker)
                worker.start()
                try:
                    app._ocr_queue.put((self.frame(30), time.time(), (0, 0, 1, 1, 2.5), context, 'session', 1))
                    self.assertTrue(entered.wait(10))
                    with app._session_lock:
                        app._analysis_generation = 2
                    release.set()
                    app._ocr_queue.put((self.frame(60), time.time(), (0, 0, 1, 1, 2.5), context, 'session', 2))
                    reading = app._ocr_results.get(timeout=10)
                    self.assertEqual(reading['_generation'], 2)
                    with closing(sqlite3.connect(path)) as db:
                        self.assertEqual(db.execute('SELECT status FROM price_readings').fetchall(), [('observado_no_verificado',)])
                finally:
                    release.set()
                    app._analysis_stop.set()
                    worker.join(10)
                    self.assertFalse(worker.is_alive())

    def test_worker_retries_initialization_on_a_later_frame(self):
        app = self.make_app()
        context = MarketContext(instrument='SYNTHETIC')
        engine = lambda _: ([([], '1.2345', '0.95')], None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.sqlite3'
            with patch('src.ui.LAB_FILE', path), patch('rapidocr_onnxruntime.RapidOCR', side_effect=[RuntimeError('initialization failed'), engine]):
                worker = threading.Thread(target=app._continuous_ocr_worker)
                worker.start()
                try:
                    for marker, expected in ((30, 'indeterminado'), (60, 'observado_no_verificado')):
                        app._ocr_queue.put((self.frame(marker), time.time(), (0, 0, 1, 1, 2.5), context, 'session', 1))
                        self.assertEqual(app._ocr_results.get(timeout=10)['state'], expected)
                        self.assertTrue(worker.is_alive())
                finally:
                    app._analysis_stop.set()
                    worker.join(10)
                    self.assertFalse(worker.is_alive())


if __name__ == '__main__':
    unittest.main()
