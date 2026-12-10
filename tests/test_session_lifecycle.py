import io
import sqlite3
import tempfile
import time
import tkinter as tk
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from src.lab_store import LabStore
from src.ui import VisualReaderApp

class HistoricalMigrationTests(unittest.TestCase):
    def test_preserves_historical_rows_across_repeated_open(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'legacy.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.executescript('''CREATE TABLE sessions (id TEXT PRIMARY KEY, started_at TEXT NOT NULL, source TEXT, instrument TEXT, timeframe TEXT);
                CREATE TABLE observations (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), observed_at TEXT NOT NULL, instrument TEXT, timeframe TEXT, quality TEXT, tracking TEXT, data_json TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0);
                INSERT INTO sessions VALUES ('old','2020-01-01T00:00:00+00:00','legacy','EUR/USD','1m');
                INSERT INTO observations VALUES ('old-observation','old','2020-01-01T00:00:01+00:00','EUR/USD','1m','baja','unknown','{}',0);''')
                db.commit()
            for _ in range(3):
                store = LabStore(path)
                self.assertEqual(store.db.execute("SELECT id,source,instrument,timeframe,market,product FROM sessions WHERE id='old'").fetchone(), ('old','legacy','EUR/USD','1m',None,None))
                self.assertEqual(store.db.execute("SELECT session_id,data_json FROM observations WHERE id='old-observation'").fetchone(), ('old','{}'))
                self.assertEqual(store.db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                if _ == 0:
                    new = store.start_session(instrument='GBP/USD',market='OTC',product='demo',timeframe='5m')
                self.assertEqual(store.db.execute('SELECT market,product FROM sessions WHERE id=?',(new,)).fetchone(),('OTC','demo'))
                store.close()

class RealTkSessionTests(unittest.TestCase):
    def test_stop_and_restart_buttons_create_new_persistent_session(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'tk.sqlite3'
            root=tk.Tk(); root.withdraw()
            with patch('src.ui.PORT',0), patch('src.ui.LAB_FILE',path), patch('rapidocr_onnxruntime.RapidOCR',return_value=object()):
                app=VisualReaderApp(root)
                buffer=io.BytesIO(); Image.new('RGB',(100,100),'black').save(buffer,'JPEG'); frame=buffer.getvalue()
                def wait_until(predicate):
                    deadline=time.monotonic()+8
                    while time.monotonic()<deadline:
                        root.update()
                        if predicate(): return
                        time.sleep(.02)
                    self.fail('session worker timeout')
                try:
                    app.start_button.invoke(); self.assertTrue(app.receiver_enabled)
                    app.server.update_state(capture_state='active', last_frame_at=time.time())
                    app._analysis_queue.put((frame,app._analysis_generation))
                    wait_until(lambda: app._canonical_session is not None)
                    first=app._canonical_session
                    app.stop_button.invoke(); self.assertIsNone(app._canonical_session)
                    self.assertFalse(app.receiver_enabled)
                    self.assertTrue(app.server.snapshot()['stop_requested'])
                    app.start_button.invoke(); self.assertIsNone(app._canonical_session)
                    app.server.update_state(capture_state='active', last_frame_at=time.time())
                    app._analysis_queue.put((frame,app._analysis_generation))
                    wait_until(lambda: app._canonical_session not in (None,first))
                    second=app._canonical_session
                    with closing(sqlite3.connect(path)) as db:
                        ids={row[0] for row in db.execute('SELECT id FROM sessions')}
                    self.assertIn(first,ids); self.assertIn(second,ids)
                finally:
                    app._analysis_stop.set(); app._analysis_thread.join(5); time.sleep(.5); app.on_close()
if __name__=='__main__': unittest.main()
