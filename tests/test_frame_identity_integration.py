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

from src.main import CaptureHTTPServer
from src.market_context import MarketContext
from src.observation_lab import ObservationLab
from src.ui import VisualReaderApp


class FrameIdentityIntegration(unittest.TestCase):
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
                    finally:
                        app._analysis_stop.set(); thread.join(5)
                        self.assertFalse(thread.is_alive())
            finally:
                server.server_close()


if __name__=='__main__': unittest.main()
