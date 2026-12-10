import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from src.lab_store import LabStore


class ExperimentTests(unittest.TestCase):
    def test_prospective_synthetic_trials_and_abstentions(self):
        with tempfile.TemporaryDirectory() as directory:
            db = LabStore(Path(directory) / 'lab.sqlite3')
            current = datetime(2026, 1, 1, tzinfo=timezone.utc)
            with patch('src.lab_store.utcnow', side_effect=lambda: current.isoformat()):
                session = db.start_session(instrument='SYNTH', timeframe='1m', source='fixture')
                def interpretation(state):
                    observation = db.record(session, {'quality':'baja','patterns':[]}, {'status':'indeterminado','candles':[]}, instrument='SYNTH', timeframe='1m')
                    return db.record_interpretation(session, observation, {'state':state,'version':'synthetic-1'})
                def reference(price):
                    rid = db.add_reference(session, 'SYNTH', current.isoformat(), price, 'manual_independiente')
                    db.verify_reference(rid, 'fixture_sintetico', 'test', 'secuencia sintética', price)
                    return rid
                initial = reference(1.0)
                trials = [db.register_trial(interpretation(state), initial if state in ('ALZA','BAJA') else None)
                          for state in ('ALZA','BAJA','ALZA','ALZA','ESPERAR','DATOS INSUFICIENTES')]
                with self.assertRaises(ValueError):
                    db.finish_trial(trials[0])
                current += timedelta(seconds=30)
                up, down, equal = reference(1.1), reference(.9), reference(1.0)
                values = [db.finish_trial(trials[0],up)['movement'], db.finish_trial(trials[1],down)['movement'],
                          db.finish_trial(trials[2],equal)['movement'], db.finish_trial(trials[3])['movement'],
                          db.finish_trial(trials[4])['movement'], db.finish_trial(trials[5])['movement']]
                self.assertEqual(values, ['ALZA','BAJA','EMPATE','INDETERMINADO','ESPERA','INDETERMINADO'])
                with self.assertRaises(ValueError):
                    db.finish_trial(trials[0],down)
                self.assertEqual(db.db.execute('SELECT count(*) FROM experiment_trials').fetchone()[0],6)
                self.assertEqual(db.db.execute('SELECT count(*) FROM experiment_outcomes').fetchone()[0],6)
            db.close()

    def test_rejects_future_or_unverified_initial_reference_and_stale_input(self):
        with tempfile.TemporaryDirectory() as directory:
            db = LabStore(Path(directory) / 'lab.sqlite3')
            current = datetime(2026,1,1,tzinfo=timezone.utc)
            with patch('src.lab_store.utcnow', side_effect=lambda: current.isoformat()):
                sid = db.start_session(instrument='X')
                obs = db.record(sid, {'patterns':[]}, {'status':'x','candles':[]})
                iid = db.record_interpretation(sid,obs,{'state':'ALZA','version':'v1'})
                rid = db.add_reference(sid,'X',current.isoformat(),1.0,'manual')
                with self.assertRaises(ValueError): db.register_trial(iid,rid)
                db.verify_reference(rid,'fixture_sintetico','test','sintético',1.0)
                db.db.execute('UPDATE experimental_references SET timestamp=? WHERE id=?', ((current+timedelta(seconds=1)).isoformat(),rid))
                db.db.commit()
                with self.assertRaises(ValueError): db.register_trial(iid,rid)
                current += timedelta(seconds=10)
                with self.assertRaises(ValueError): db.register_trial(iid,rid)
                self.assertEqual(db.db.execute('SELECT count(*) FROM experiment_trials').fetchone()[0],0)
            db.close()


if __name__ == '__main__':
    unittest.main()
