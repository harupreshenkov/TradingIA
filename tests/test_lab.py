import tempfile
import unittest
from pathlib import Path
from src.lab_store import LabStore
from src.tracking import CandleTracker


def reading(offset=0):
    candles=[]
    for i in range(5):
        candles.append(dict(x=20*i+offset,width=5,direction='alcista' if i%2 else 'bajista',body_top=70-i*6,body_bottom=80-i*6,high=65-i*6,low=85-i*6,body_height=10))
    return dict(recognized=True,image_size=(200,100),region=(0,0,180,100),region_mode='manual',all_candles=candles,quality='baja',patterns=[])

class LabTests(unittest.TestCase):
    def test_translation_keeps_ids_and_marks_unknown_closure(self):
        tracker=CandleTracker(); first=tracker.update(reading(),'IQ')
        second=tracker.update(reading(4),'IQ')
        self.assertEqual(second['status'],'seguimiento posible')
        self.assertEqual([c['id'] for c in first['candles']], [c['id'] for c in second['candles']])
        self.assertEqual(second['candles'][-1]['closure'],'posiblemente en formación')
        self.assertEqual(tracker.update(reading(),'other')['status'],'indeterminado')

    def test_storage_and_manual_result(self):
        with tempfile.TemporaryDirectory() as d:
            lab=LabStore(Path(d)/'lab.sqlite3'); sid=lab.start_session()
            result=reading(); tracking=CandleTracker().update(result,'IQ')
            oid=lab.record(sid,result,tracking)
            hid=lab.create_hypothesis(sid,oid,{'state':'ALZA','version':'visual-demo-0.1'})
            lab.manual_result(hid,'indeterminado','demo')
            self.assertEqual(lab.counts(),(1,0))
            self.assertEqual(lab.db.execute('SELECT count(*) FROM evaluations').fetchone()[0],3)
            self.assertEqual(lab.db.execute('SELECT verified FROM observations').fetchone()[0],0)
            lab.close()

    def test_manual_tie_is_stored_separately_and_unknown_hypothesis_fails(self):
        with tempfile.TemporaryDirectory() as d:
            lab = LabStore(Path(d) / 'lab.sqlite3')
            sid = lab.start_session()
            data = reading()
            oid = lab.record(sid, data, CandleTracker().update(data, 'IQ'))
            hid = lab.create_hypothesis(sid, oid, {'state':'BAJA', 'version':'visual-demo-0.1'})
            lab.manual_result(hid, 'empate', 'resultado de prueba')
            self.assertEqual(lab.db.execute("SELECT outcome FROM evaluations WHERE kind='demo_manual'").fetchone()[0], 'empate')
            self.assertEqual(lab.db.execute("SELECT count(*) FROM evaluations WHERE kind='visual' AND outcome='PENDIENTE'").fetchone()[0], 2)
            with self.assertRaises(Exception):
                lab.manual_result('inexistente', 'empate', '')
            lab.close()

if __name__=='__main__': unittest.main()
