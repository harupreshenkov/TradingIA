import io
import json
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from src.lab_store import LabStore
from src.observation_lab import ObservationLab, iso
from tools import review_lab_evidence


class ObservationLabTests(unittest.TestCase):
    def test_windows_no_future_immutable_and_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'lab.sqlite3'
            store = LabStore(path)
            session = store.start_session(instrument='SYNTH')
            other = store.start_session(instrument='OTHER')
            data = io.BytesIO()
            Image.new('RGB',(100,80),'white').save(data,'JPEG')
            now = 1767225600.0
            with patch('src.lab_store.utcnow', return_value=iso(now)):
                oid = store.record(session, {'patterns':[]}, {'status':'x','candles':[]})
                store.record_interpretation(session, oid, {'state':'ESPERAR','version':'v1'})
            lab = ObservationLab(path, Path(directory)/'private')
            run = lab.start(session,now,15,5,3,(.2,.25,.8,.75))
            self.assertEqual(lab.db.execute('SELECT count(*) FROM observation_windows WHERE run_id=?',(run,)).fetchone()[0],3)
            lab.tick(run,now,(data.getvalue(),now,session))
            lab.tick(run,now+3,(data.getvalue(),now+3,session))
            lab.tick(run,now+5,(data.getvalue(),now+6,session))
            lab.tick(run,now+8,(data.getvalue(),now+8,other))
            lab.stop(run,now+9)
            decisions = lab.db.execute('SELECT d.state,d.reason FROM window_decisions d JOIN observation_windows w ON w.id=d.window_id WHERE w.run_id=? ORDER BY w.ordinal',(run,)).fetchall()
            self.assertEqual([x[0] for x in decisions],['ESPERAR','AUSENCIA','AUSENCIA'])
            self.assertEqual(decisions[2][1],'experimento detenido')
            rows = lab.db.execute('SELECT phase,file,reason,verification FROM window_evidence ORDER BY recorded').fetchall()
            self.assertEqual(len(rows),6)
            self.assertTrue(all(row[3]=='no_verificado' for row in rows))
            saved = [row[1] for row in rows if row[1]]
            self.assertEqual(len(saved),2)
            with patch.object(review_lab_evidence, 'ROOT', Path(directory)/'private'), patch('sys.argv', ['review', '--db', str(path), 'pendientes']), contextlib.redirect_stdout(io.StringIO()) as output:
                review_lab_evidence.main()
            self.assertNotIn('ESPERAR',output.getvalue())
            evidence_id = lab.db.execute('SELECT id FROM window_evidence WHERE file IS NOT NULL LIMIT 1').fetchone()[0]
            with patch('sys.argv', ['review','--db',str(path),'anotar','--evidencia',evidence_id,'--estado','ambiguo','--revisor','R1']), contextlib.redirect_stdout(io.StringIO()):
                review_lab_evidence.main()
            self.assertEqual(lab.db.execute('SELECT status FROM evidence_reviews WHERE evidence_id=?',(evidence_id,)).fetchone()[0], 'ambiguo')
            self.assertEqual(lab.db.execute('SELECT verification FROM window_evidence WHERE id=?',(evidence_id,)).fetchone()[0], 'no_verificado')
            with Image.open(Path(directory)/'private'/saved[0]) as crop:
                self.assertEqual(crop.size,(60,40))
            with self.assertRaises(sqlite3.IntegrityError):
                lab.db.execute("UPDATE window_decisions SET state='ALZA'")
            lab.db.rollback()
            self.assertFalse(lab.tick(run,now+20,None))
            self.assertEqual(lab.db.execute('SELECT state FROM observation_runs WHERE id=?',(run,)).fetchone()[0],'detenido')
            lab.close(); store.close()

    def test_missing_frames_and_normal_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'lab.sqlite3'
            store=LabStore(path); session=store.start_session(instrument='SYNTH')
            lab=ObservationLab(path,Path(directory)/'private')
            run=lab.start(session,100,10,5,3,(0,0,.5,.5))
            for now in (100,103,105,108,113): lab.tick(run,now,None)
            self.assertEqual(lab.db.execute("SELECT count(*) FROM window_decisions WHERE state='AUSENCIA'").fetchone()[0],2)
            self.assertEqual(lab.db.execute('SELECT count(*) FROM window_evidence WHERE file IS NULL').fetchone()[0],4)
            self.assertEqual(lab.db.execute('SELECT state FROM observation_runs WHERE id=?',(run,)).fetchone()[0],'finalizado')
            lab.close(); store.close()

    def test_direction_and_insufficient_preserved_and_future_interpretation_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'lab.sqlite3'
            store=LabStore(path); session=store.start_session(instrument='SYNTH')
            lab=ObservationLab(path,Path(directory)/'private')
            data=io.BytesIO(); Image.new('RGB',(50,50)).save(data,'JPEG')
            run=lab.start(session,200,20,5,2,(0,0,.5,.5))
            for now,state in [(200,'ALZA'),(205,'BAJA'),(210,'DATOS INSUFICIENTES')]:
                with patch('src.lab_store.utcnow', return_value=iso(now)):
                    oid=store.record(session,{'patterns':[]},{'status':'x','candles':[]})
                    store.record_interpretation(session,oid,{'state':state,'version':'v1'})
                lab.tick(run,now,(data.getvalue(),now,session))
            with patch('src.lab_store.utcnow', return_value=iso(216)):
                oid=store.record(session,{'patterns':[]},{'status':'x','candles':[]})
                store.record_interpretation(session,oid,{'state':'ALZA','version':'v1'})
            lab.tick(run,215,(data.getvalue(),215,session))
            rows=lab.db.execute('SELECT d.state FROM window_decisions d JOIN observation_windows w ON w.id=d.window_id WHERE w.run_id=? ORDER BY w.ordinal',(run,)).fetchall()
            self.assertEqual([r[0] for r in rows],['ALZA','BAJA','DATOS INSUFICIENTES','DATOS INSUFICIENTES'])
            lab.stop(run,216); lab.close(); store.close()

if __name__ == '__main__': unittest.main()
