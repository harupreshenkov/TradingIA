from collections import deque
import io, queue, sqlite3, tempfile, threading, time, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from src.ui import VisualReaderApp
from src.market_context import MarketContext

class Server:
    def snapshot(self): return {'capture_title':'demo'}

class WorkerIntegration(unittest.TestCase):
    def test_shared_session_and_late_ocr(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'test.sqlite3'
            app=object.__new__(VisualReaderApp)
            app._analysis_stop=threading.Event(); app._analysis_queue=queue.Queue(1); app._analysis_results=queue.Queue(1)
            app._ocr_queue=queue.Queue(1); app._ocr_results=queue.Queue(1); app._session_lock=threading.Lock()
            app._canonical_session=None; app._analysis_generation=1; app.receiver_enabled=True; app._ocr_enabled=True
            app._analysed_history=deque(maxlen=8)
            app.market_context=MarketContext('EUR/USD','OTC','demo','1m',30); app.manual_region=None; app.server=Server()
            entered=threading.Event(); release=threading.Event(); calls=[]
            def ocr(image,engine):
                calls.append(1)
                if len(calls)==2: entered.set(); release.wait(5)
                return {'state':'observado_no_verificado','value':1.2,'confidence':.99,'reason':'synthetic'}
            def analysis(image,roi): return {'recognized':False,'all_candles':[],'quality':'baja','patterns':[],'image_size':(100,100),'region':None,'candles':[]}
            report={'state':'ALZA','version':'test','reason':'test','evidence':[]}
            buf=io.BytesIO(); Image.new('RGB',(100,100),'white').save(buf,'JPEG'); frame=buf.getvalue()
            def waitfor(predicate):
                end=time.monotonic()+8
                while time.monotonic()<end:
                    if predicate(): return
                    time.sleep(.02)
                self.fail('worker did not complete')
            with patch('src.ui.LAB_FILE',path), patch('src.ui.analyze_chart',analysis), patch('src.ui.interpret',return_value=report), patch('src.ui.read_dynamic',side_effect=ocr), patch('rapidocr_onnxruntime.RapidOCR',return_value=object()):
                a=threading.Thread(target=app._analysis_worker); o=threading.Thread(target=app._continuous_ocr_worker); a.start(); o.start()
                try:
                    app._analysis_queue.put((frame,1)); waitfor(lambda: app._canonical_session is not None)
                    first=app._canonical_session; old=app.market_context
                    app._ocr_queue.put((frame,time.time(),(0,0,1,1,1),old,first,1))
                    def count(sql):
                        with closing(sqlite3.connect(path)) as db:
                            try: return db.execute(sql).fetchone()[0]
                            except sqlite3.OperationalError: return 0
                    waitfor(lambda: count('SELECT count(*) FROM price_readings')==1 and count('SELECT count(*) FROM hypotheses')==1)
                    app._ocr_queue.put((frame+b'2',time.time(),(0,0,1,1,1),old,first,1)); self.assertTrue(entered.wait(5))
                    with app._session_lock:
                        app._canonical_session=None; app._analysis_generation=2
                        app.market_context=MarketContext('GBP/USD','convencional','demo','5m',30)
                    app._analysis_queue.put((frame,2)); waitfor(lambda: app._canonical_session not in (None,first))
                    second=app._canonical_session; release.set(); time.sleep(.4)
                    app._ocr_queue.put((frame+b'3',time.time(),(0,0,1,1,1),app.market_context,second,2))
                    waitfor(lambda: count('SELECT count(*) FROM price_readings')==2 and count('SELECT count(*) FROM hypotheses')==2)
                    with closing(sqlite3.connect(path)) as db:
                        self.assertEqual(db.execute('SELECT session_id,instrument FROM price_readings ORDER BY rowid').fetchall(),[(first,'EUR/USD'),(second,'GBP/USD')])
                        self.assertEqual(db.execute('SELECT session_id FROM hypotheses ORDER BY rowid').fetchall(),[(first,),(second,)])
                        self.assertEqual(db.execute('SELECT session_id FROM observations ORDER BY rowid').fetchall(),[(first,),(second,)])
                        self.assertEqual(db.execute('SELECT instrument,market,product,timeframe FROM sessions ORDER BY rowid').fetchall(), [('EUR/USD','OTC','demo','1m'),('GBP/USD','convencional','demo','5m')])
                finally:
                    release.set(); app._analysis_stop.set(); a.join(5); o.join(5)
                    self.assertFalse(a.is_alive()); self.assertFalse(o.is_alive())
if __name__=='__main__': unittest.main()
