import io, queue, sqlite3, tempfile, threading, time, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from src.market_context import MarketContext
from src.ui import VisualReaderApp

class RealOCRWorkerTest(unittest.TestCase):
    def test_real_worker_persists_rejection_for_blank_label(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'ocr.sqlite3'
            app = object.__new__(VisualReaderApp)
            app._analysis_stop = threading.Event()
            app._ocr_queue = queue.Queue(maxsize=1)
            app._ocr_results = queue.Queue(maxsize=1)
            app._session_lock = threading.Lock()
            app._canonical_session = 'synthetic-session'
            app._analysis_generation = 1
            app._ocr_enabled = True
            image = Image.new('RGB', (400,160), (20,20,20))
            ImageDraw.Draw(image).rectangle((20,50,300,100),fill='white')
            buf=io.BytesIO(); image.save(buf,format='JPEG'); frame=buf.getvalue()
            with patch('src.ui.LAB_FILE',path):
                worker=threading.Thread(target=app._continuous_ocr_worker)
                worker.start()
                try:
                    app._ocr_queue.put((frame,time.time(),(0,0,1,1,2.5),MarketContext(instrument='SYNTHETIC'),'synthetic-session',1))
                    result=app._ocr_results.get(timeout=60)
                    self.assertEqual(result['state'],'indeterminado')
                    self.assertNotIn('error del motor', result['reason'])
                    with closing(sqlite3.connect(path)) as db:
                        row=db.execute('SELECT session_id,instrument,status,price FROM price_readings').fetchone()
                    self.assertEqual(row,('synthetic-session','SYNTHETIC','indeterminado',None))
                finally:
                    app._analysis_stop.set(); worker.join(20)
                    self.assertFalse(worker.is_alive())
if __name__=='__main__': unittest.main()
