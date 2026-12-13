import tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
from src.lab_store import LabStore
from src.price_ocr import interpret,read_dynamic
from PIL import Image

class IntegratedCycle(unittest.TestCase):
 def test_full_synthetic_cycle_and_missing_reference(self):
  with tempfile.TemporaryDirectory() as d:
   db=LabStore(Path(d)/'lab.sqlite3'); session=db.start_session(instrument='TEST')
   obs=db.record(session,{'quality':'baja','patterns':[]},{'status':'indeterminado','candles':[]})
   initial_time=datetime.now(timezone.utc)
   initial=db.add_reference(session,'TEST',initial_time.isoformat(),1.1,'synthetic')
   db.verify_reference(initial,'fixture_sintetico','test','secuencia sintetica conocida',1.1)
   hid=db.create_hypothesis(session,obs,{'state':'ALZA','version':'visual-demo-0.1'})
   t=datetime.fromisoformat(db.db.execute('SELECT created_at FROM hypotheses WHERE id=?',(hid,)).fetchone()[0])
   for seconds, text in [(30,'1.1100'),(60,'1.0900')]:
    reading=interpret([([],text,.99)]); self.assertEqual(reading['state'],'observado_no_verificado')
    rid=db.add_reference(session,'TEST',(t+timedelta(seconds=seconds)).isoformat(),reading['value'],'synthetic')
    db.verify_reference(rid,'fixture_sintetico','test','secuencia sintética conocida',reading['value'])
   self.assertEqual(db.evaluate_experiment(hid,'TEST',30,t+timedelta(seconds=31))['status'],'FAVORABLE')
   self.assertEqual(db.evaluate_experiment(hid,'TEST',60,t+timedelta(seconds=61))['status'],'DESFAVORABLE')
   self.assertEqual(db.evaluate_experiment(hid,'OTHER',30,t+timedelta(seconds=31))['status'],'INDETERMINADO')
   self.assertEqual(db.db.execute("SELECT COUNT(*) FROM evaluations WHERE kind='visual_provisional'").fetchone()[0],2)
   db.close()
 def test_dynamic_rejects_missing_and_multiple(self):
  image=Image.new('RGB',(200,100),'black')
  self.assertEqual(read_dynamic(image,lambda x: (None,None))['state'],'indeterminado')
if __name__=='__main__':unittest.main()
