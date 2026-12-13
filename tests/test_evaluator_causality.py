import unittest
import tempfile
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from src.lab_store import LabStore

class EvaluatorCausalityTests(unittest.TestCase):
    def setUp(self):
        self.db = LabStore(':memory:')
        self.session = self.db.start_session(instrument='SYN')
        self.obs = self.db.record(self.session, {}, {'status':'test', 'candles':[]})

    def tearDown(self):
        self.db.close()

    def test_abstention_is_never_favorable(self):
        hid = self.db.create_hypothesis(self.session, self.obs, {'state':'ESPERAR','version':'test'})
        start = datetime.fromisoformat(self.db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
        for seconds, price in ((0, 2.0), (30, 1.0)):
            rid = self.db.add_reference(self.session, 'SYN', (start+timedelta(seconds=seconds)).isoformat(), price, 'synthetic')
            self.db.verify_reference(rid, 'fixture_sintetico', 'test', 'fixture', price)
        result = self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=31))
        self.assertEqual(result['status'], 'ABSTENCION')

    def test_future_verification_not_available_at_cutoff(self):
        hid = self.db.create_hypothesis(self.session, self.obs, {'state':'ALZA','version':'test'})
        start = datetime.fromisoformat(self.db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
        with patch('src.lab_store.utcnow', return_value=(start+timedelta(days=1)).isoformat()):
            for seconds, price in ((0, 1.0), (30, 2.0)):
                rid = self.db.add_reference(self.session, 'SYN', (start+timedelta(seconds=seconds)).isoformat(), price, 'synthetic')
                self.db.verify_reference(rid, 'fixture_sintetico', 'test', 'fixture', price)
        result = self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=31))
        self.assertEqual(result['status'], 'INDETERMINADO')

    def test_directional_results_and_tie(self):
        for direction, initial, final, expected in (
            ('ALZA', 1, 2, 'FAVORABLE'), ('ALZA', 2, 1, 'DESFAVORABLE'),
            ('BAJA', 2, 1, 'FAVORABLE'), ('BAJA', 1, 2, 'DESFAVORABLE'),
            ('ALZA', 1, 1, 'EMPATE')):
            with self.subTest(direction=direction, expected=expected):
                t = datetime.now(timezone.utc)
                with patch('src.lab_store.utcnow', return_value=(t-timedelta(seconds=1)).isoformat()):
                    first = self.db.add_reference(self.session, 'SYN', t.isoformat(), initial, 'fixture')
                hid = self.db.create_hypothesis(self.session, self.obs, {'state':direction,'version':'test'})
                start = datetime.fromisoformat(self.db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
                with patch('src.lab_store.utcnow', return_value=(start+timedelta(seconds=30)).isoformat()):
                    last = self.db.add_reference(self.session, 'SYN', (start+timedelta(seconds=30)).isoformat(), final, 'fixture')
                with patch('src.lab_store.utcnow', return_value=(start+timedelta(seconds=31)).isoformat()):
                    for rid, value in ((first, initial), (last, final)):
                        self.db.verify_reference(rid, 'fixture_sintetico', 'test', 'fixture', value)
                self.assertEqual(self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=32))['status'], expected)
                self.assertEqual(self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=33))['status'], expected)

    def test_late_verification_can_be_used_after_cutoff(self):
        base = datetime.now(timezone.utc)
        with patch('src.lab_store.utcnow', return_value=(base-timedelta(seconds=1)).isoformat()):
            first = self.db.add_reference(self.session, 'SYN', base.isoformat(), 1, 'fixture')
        hid = self.db.create_hypothesis(self.session, self.obs, {'state':'ALZA','version':'test'})
        start = datetime.fromisoformat(self.db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
        with patch('src.lab_store.utcnow', return_value=(start+timedelta(seconds=30)).isoformat()):
            last = self.db.add_reference(self.session, 'SYN', (start+timedelta(seconds=30)).isoformat(), 2, 'fixture')
        with patch('src.lab_store.utcnow', return_value=(start+timedelta(seconds=40)).isoformat()):
            self.db.verify_reference(first, 'fixture_sintetico', 'test', 'fixture', 1)
            self.db.verify_reference(last, 'fixture_sintetico', 'test', 'fixture', 2)
        self.assertEqual(self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=31))['status'], 'INDETERMINADO')
        self.assertEqual(self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=41))['status'], 'FAVORABLE')

    def test_historical_database_migrates_without_inventing_availability(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = LabStore(path)
            sid = store.start_session(instrument='OLD')
            rid = store.add_reference(sid, 'OLD', datetime.now(timezone.utc).isoformat(), 1, 'legacy')
            store.db.execute('DROP TABLE reference_availability')
            store.db.commit()
            store.close()
            for _ in range(2):
                store = LabStore(path)
                self.assertEqual(store.db.execute('SELECT price FROM experimental_references WHERE id=?', (rid,)).fetchone(), (1.0,))
                self.assertIsNone(store.db.execute('SELECT available_at FROM reference_availability WHERE reference_id=?', (rid,)).fetchone())
                store.close()

    def test_insufficient_and_missing(self):
        for state, expected in (('DATOS INSUFICIENTES', 'INDETERMINADO'), ('ALZA','INDETERMINADO')):
            hid = self.db.create_hypothesis(self.session, self.obs, {'state':state,'version':'test'})
            start = datetime.fromisoformat(self.db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
            self.assertEqual(self.db.evaluate_experiment(hid, 'SYN', 30, start+timedelta(seconds=31))['status'], expected)

if __name__ == '__main__':
    unittest.main()
