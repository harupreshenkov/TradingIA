from collections import deque
import hashlib
import io
import queue
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from src.main import CaptureHTTPServer, FrameReceipt
from src.lab_store import LabStore
from src.observation_lab import iso
from src.market_context import MarketContext
from src.observation_lab import ObservationLab
from src.ui import VisualReaderApp


class FrameIdentityIntegration(unittest.TestCase):
    def test_newer_unanalysed_frame_does_not_hide_eligible_interpretation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lab.sqlite3'
            store = LabStore(path)
            session = store.start_session(instrument='SYN')
            image = io.BytesIO()
            Image.new('RGB', (60, 40), 'red').save(image, 'JPEG')
            frame = image.getvalue()
            due = 1000.0
            receipt = FrameReceipt(frame, 'demo', due - .2, 'frame-old', hashlib.sha256(frame).hexdigest())
            with patch('src.lab_store.utcnow', return_value=iso(due - .1)):
                observation = store.record(session, {}, {'status':'test','candles':[]},
                    frame_identity=(receipt.frame_id, receipt.sha256, receipt.received, 1, session))
                interpretation = store.record_interpretation(session, observation, {'state':'ESPERAR','version':'test'})
            lab = ObservationLab(path, Path(directory) / 'private')
            try:
                run = lab.start(session, due, 1, 5, 1, (0, 0, 1, 1), generation=1)
                newer = FrameReceipt(frame, 'demo', due + .05, 'frame-new', receipt.sha256)
                lab.tick(run, due + .1, (frame, newer.received, session, newer, 1),
                         (frame, receipt.received, session, receipt, 1, interpretation, due - .1))
                row = lab.db.execute("SELECT d.state, f.frame_id FROM window_decisions d JOIN window_evidence e ON e.window_id=d.window_id AND e.phase='inicial' JOIN evidence_frame_links f ON f.evidence_id=e.id").fetchone()
                self.assertEqual(row, ('ESPERAR', 'frame-old'))
            finally:
                lab.close()
                store.close()

    def test_history_chooses_latest_eligible_and_rejects_incompatible_frames(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lab.sqlite3'
            store = LabStore(path)
            session = store.start_session(instrument='SYN')
            other = store.start_session(instrument='OTHER')
            image = io.BytesIO()
            Image.new('RGB', (60, 40), 'red').save(image, 'JPEG')
            frame = image.getvalue()
            digest = hashlib.sha256(frame).hexdigest()
            due = 2000.0
            def entry(name, received, interpreted):
                receipt = FrameReceipt(frame, 'demo', received, name, digest)
                with patch('src.lab_store.utcnow', return_value=iso(interpreted)):
                    observation = store.record(session, {}, {'status':'test','candles':[]},
                        frame_identity=(name, digest, received, 1, session))
                    iid = store.record_interpretation(session, observation, {'state':'ALZA','version':'test'})
                return (frame, received, session, receipt, 1, iid, interpreted)
            older = entry('older', due-2, due-1.9)
            recent = entry('recent', due-.3, due-.2)
            future = entry('future', due+.01, due+.02)
            future_frame = entry('future-frame', due+.01, due-.1)
            stale_frame = entry('stale-frame', due-6, due-.1)
            lab = ObservationLab(path, Path(directory) / 'private')
            try:
                def run_with(history):
                    run = lab.start(session, due, 1, 5, 1, (0,0,1,1), generation=1)
                    lab.tick(run, due+.1, None, history)
                    return lab.db.execute("SELECT d.state, d.reason, f.frame_id FROM window_decisions d JOIN observation_windows w ON w.id=d.window_id LEFT JOIN window_evidence e ON e.window_id=w.id AND e.phase='inicial' LEFT JOIN evidence_frame_links f ON f.evidence_id=e.id WHERE w.run_id=?", (run,)).fetchone()
                self.assertEqual(run_with((older, recent, future))[::2], ('ALZA','recent'))
                self.assertEqual(run_with((older, future))[::2], ('ALZA','older'))
                corrupt = (b'other', recent[1], session, recent[3], 1, recent[5], recent[6])
                wrong_session = (frame, recent[1], other, recent[3], 1, recent[5], recent[6])
                wrong_generation = (frame, recent[1], session, recent[3], 2, recent[5], recent[6])
                late_analysis = (*recent[:6], due + .01)
                for value, expected_reason in (
                    (late_analysis, 'análisis disponible después del corte o con reloj incompatible'),
                    (corrupt, 'identidad o hash del frame incompatible'),
                    (wrong_session, 'sesión o generación del frame incompatible'),
                    (wrong_generation, 'sesión o generación del frame incompatible'),
                    (future, 'interpretación sin frame analizado disponible'),
                    (future_frame, 'frame futuro u obsoleto'),
                    (stale_frame, 'frame futuro u obsoleto'),
                ):
                    result = run_with((value,))
                    self.assertEqual(result[0], 'INDETERMINADO')
                    self.assertEqual(result[1], expected_reason)
                    self.assertIsNone(result[2])
                self.assertEqual(run_with(())[0], 'INDETERMINADO')
            finally:
                lab.close()
                store.close()

    def test_received_worker_and_lab_use_exact_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'lab.sqlite3'
            server = CaptureHTTPServer(('127.0.0.1',0))
            server.update_state(receiver_enabled=True)
            image = io.BytesIO(); Image.new('RGB',(60,40),'red').save(image,'JPEG'); first=image.getvalue()
            image = io.BytesIO(); Image.new('RGB',(60,40),'blue').save(image,'JPEG'); other=image.getvalue()
            app=object.__new__(VisualReaderApp)
            app._analysis_stop=threading.Event(); app._analysis_queue=queue.Queue(1); app._analysis_results=queue.Queue(1)
            app._session_lock=threading.Lock(); app._canonical_session=None; app._analysis_generation=1
            app.receiver_enabled=True; app.market_context=MarketContext('TEST','OTC','demo','1m',30)
            app.manual_region=None; app.server=server; app._analysed_snapshot=None
            app._analysed_history=deque(maxlen=8)
            analysis={'recognized':False,'all_candles':[],'quality':'baja','patterns':[],'image_size':(60,40),'region':None,'candles':[]}
            try:
                server.submit_frame(first,'demo'); server.submit_frame(first,'demo')
                receipt=server.frame_queue.get_nowait()
                self.assertEqual(server.snapshot()['frames_dropped_total'],1)
                server.submit_frame(first,'demo'); duplicate=server.frame_queue.get_nowait()
                self.assertNotEqual(receipt.frame_id,duplicate.frame_id)
                self.assertEqual(receipt.sha256,duplicate.sha256)
                with patch('src.ui.LAB_FILE',path), patch('src.ui.analyze_chart',return_value=analysis), patch('src.ui.interpret',return_value={'state':'ESPERAR','version':'test'}):
                    thread=threading.Thread(target=app._analysis_worker); thread.start()
                    try:
                        app._analysis_queue.put((receipt.data,1,receipt,None))
                        limit=time.monotonic()+5
                        while app._analysed_snapshot is None and time.monotonic()<limit: time.sleep(.01)
                        self.assertIsNotNone(app._analysed_snapshot)
                        session=app._canonical_session
                        server.submit_frame(other,'demo'); recent=server.frame_queue.get_nowait()
                        lab=ObservationLab(path,Path(directory)/'private')
                        start=time.time()+.03
                        run=lab.start(session,start,1,5,1,(0,0,1,1),generation=1)
                        lab.tick(run,start,(recent.data,recent.received,session,recent,1),app._analysed_snapshot)
                        row=lab.db.execute('''SELECT d.state,f.frame_id,f.sha256,o.frame_id,e.file FROM window_decisions d
                            JOIN interpretations i ON i.id=d.interpretation_id JOIN observation_frame_links o ON o.observation_id=i.observation_id
                            JOIN window_evidence e ON e.window_id=d.window_id AND e.phase='inicial'
                            JOIN evidence_frame_links f ON f.evidence_id=e.id''').fetchone()
                        self.assertEqual(row[:4],('ESPERAR',receipt.frame_id,hashlib.sha256(first).hexdigest(),receipt.frame_id))
                        with Image.open(Path(directory)/'private'/row[4]) as crop, Image.open(io.BytesIO(first)) as source:
                            self.assertEqual(crop.convert('RGB').tobytes(),source.convert('RGB').tobytes())
                        lab.tick(run,start+1,(recent.data,recent.received,session,recent,1),app._analysed_snapshot)
                        self.assertEqual(lab.db.execute("SELECT f.frame_id FROM evidence_frame_links f JOIN window_evidence e ON e.id=f.evidence_id WHERE e.phase='posterior'").fetchone()[0],recent.frame_id)
                        lab.stop(run,start+1); lab.close()
                        ids = []
                        for _ in range(10):
                            server.submit_frame(first, 'demo')
                            next_receipt = server.frame_queue.get_nowait()
                            ids.append(next_receipt.frame_id)
                            app._analysis_queue.put((next_receipt.data, 1, next_receipt, session))
                            limit = time.monotonic() + 5
                            while app._analysed_snapshot[3].frame_id != next_receipt.frame_id and time.monotonic() < limit:
                                time.sleep(.01)
                            self.assertEqual(app._analysed_snapshot[3].frame_id, next_receipt.frame_id)
                        self.assertEqual([item[3].frame_id for item in app._analysed_history], ids[-8:])
                    finally:
                        app._analysis_stop.set(); thread.join(5)
                        self.assertFalse(thread.is_alive())
            finally:
                server.server_close()


if __name__=='__main__': unittest.main()
