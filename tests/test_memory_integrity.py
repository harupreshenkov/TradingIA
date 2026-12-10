import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src.lab_store import LabStore


class MemoryIntegrityTests(unittest.TestCase):
    def test_restart_context_corrections_and_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lab.sqlite3'
            db = LabStore(path)
            first = db.start_session(source='demo', instrument='EUR/USD', timeframe='1m')
            second = db.start_session(source='demo', instrument='GBP/USD', timeframe='1m')
            observation = db.record(first, {'quality': 'baja', 'patterns': []}, {'status': 'indeterminado', 'candles': []}, instrument='EUR/USD', timeframe='1m')
            report = {'state': 'ALZA', 'version': 'visual-demo-0.1'}
            interpretation = db.record_interpretation(first, observation, report)
            hypothesis = db.create_hypothesis(first, observation, report, interpretation)
            with self.assertRaises(ValueError):
                db.create_hypothesis(second, observation, report)
            with self.assertRaises(ValueError):
                db.record(second, {'patterns': []}, {'status': 'x', 'candles': []}, instrument='EUR/USD')
            with self.assertRaises(ValueError):
                db.add_reference(second, 'EUR/USD', '2020-01-01T00:00:00+00:00', 1.2, 'ocr')
            with self.assertRaises(ValueError):
                db.correct(second, 'observation', observation, {'quality': 'alta'}, 'revisor', 'error')
            original = db.db.execute('SELECT data_json FROM observations WHERE id=?', (observation,)).fetchone()[0]
            correction = db.correct(first, 'observation', observation, {'quality': 'indeterminada'}, 'revisor', 'etiqueta incorrecta')
            start = datetime.fromisoformat(db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hypothesis,)).fetchone()[0])
            later = start + timedelta(seconds=30)
            a = db.add_reference(first, 'EUR/USD', start.isoformat(), 1.2, 'ocr')
            b = db.add_reference(first, 'EUR/USD', later.isoformat(), 1.3, 'ocr')
            self.assertEqual(db.evaluate_experiment(hypothesis, 'EUR/USD', 30, later + timedelta(seconds=1))['status'], 'INDETERMINADO')
            with self.assertRaises(ValueError):
                db.verify_reference(a, 'hypothesis', 'modelo', 'predicción propia', 1.2)
            with self.assertRaises(ValueError):
                db.verify_reference(a, 'revision_manual_independiente', 'revisor', 'fuente independiente', 9.0)
            db.close()
            db = LabStore(path)
            self.assertEqual(db.db.execute('SELECT data_json FROM observations WHERE id=?', (observation,)).fetchone()[0], original)
            self.assertEqual(json.loads(db.db.execute('SELECT corrected_json FROM corrections WHERE id=?', (correction,)).fetchone()[0]), {'quality': 'indeterminada'})
            self.assertEqual(db.db.execute('SELECT interpretation_id FROM hypothesis_interpretations WHERE hypothesis_id=?', (hypothesis,)).fetchone()[0], interpretation)
            self.assertEqual(db.db.execute('SELECT verification FROM experimental_references WHERE id=?', (a,)).fetchone()[0], 'no_verificado')
            self.assertEqual(db.db.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(db.db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            db.close()

    def test_legacy_verified_flags_without_evidence_are_not_trusted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'legacy.sqlite3'
            db = LabStore(path)
            sid = db.start_session(instrument='EUR/USD')
            obs = db.record(sid, {'patterns': []}, {'status': 'x', 'candles': []})
            hid = db.create_hypothesis(sid, obs, {'state': 'ALZA', 'version': 'v1'})
            start = datetime.fromisoformat(db.db.execute('SELECT created_at FROM hypotheses WHERE id=?', (hid,)).fetchone()[0])
            for offset in (0, 30):
                rid = db.add_reference(sid, 'EUR/USD', (start + timedelta(seconds=offset)).isoformat(), 1.2 + offset/1000, 'legacy')
                db.db.execute("UPDATE experimental_references SET verification='verificado' WHERE id=?", (rid,))
            db.db.commit()
            db.close()
            db = LabStore(path)
            self.assertEqual(db.evaluate_experiment(hid, 'EUR/USD', 30, start + timedelta(seconds=31))['status'], 'INDETERMINADO')
            self.assertEqual(db.db.execute("SELECT count(*) FROM experimental_references WHERE verification='verificado'").fetchone()[0], 2)
            db.close()


if __name__ == '__main__':
    unittest.main()
