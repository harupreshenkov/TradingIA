import io
import hashlib
import gc
import contextlib
import sqlite3
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from src.evidence_review import BlindReview, open_review
from src.lab_store import LabStore
from src.main import FrameReceipt
from src.observation_lab import ObservationLab, iso
from src.evidence_integrity import check_evidence
from tools.lab_summary import summarize
from tools import review_lab_evidence


class ReviewTests(unittest.TestCase):
    def tearDown(self):
        gc.collect()
    def make_lab(self, directory):
        path = Path(directory)/'lab.sqlite3'
        store = LabStore(path); session = store.start_session(instrument='SYNTH')
        data = io.BytesIO(); Image.new('RGB',(90,60),'white').save(data,'JPEG')
        receipt = FrameReceipt(data.getvalue(),'demo',100,'frame1',hashlib.sha256(data.getvalue()).hexdigest())
        lab = ObservationLab(path,Path(directory)/'private')
        with patch('src.lab_store.utcnow',return_value=iso(100)):
            obs = store.record(session,{'patterns':[]},{'status':'x','candles':[]},frame_identity=('frame1',receipt.sha256,100,1,session))
            iid = store.record_interpretation(session,obs,{'state':'ALZA','version':'test'})
        run = lab.start(session,100,5,5,2,(0,0,1,1),generation=1)
        lab.tick(run,100,(data.getvalue(),100,session,receipt,1),(data.getvalue(),100,session,receipt,1,iid,100))
        later = FrameReceipt(data.getvalue(),'demo',102,'frame2',receipt.sha256)
        lab.tick(run,102,(data.getvalue(),102,session,later,1))
        return path,store,lab,run

    def test_replaced_crop_is_rejected_before_first_review(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            review = BlindReview(path, Path(directory) / 'private')
            try:
                groups, _, _, _ = review.groups(run)
                replaced = next(iter(groups.values()))['path']
                Image.new('RGB', (90, 60), 'black').save(replaced, 'PNG')
                groups, _, _, _ = review.groups(run)
                self.assertNotIn(replaced, [item['path'] for item in groups.values()])
                self.assertEqual(review.db.execute("SELECT reason FROM evidence_integrity_events WHERE reason LIKE 'hash%' ").fetchone()[0], 'hash del PNG distinto del original')
            finally:
                review.close()
                lab.close()
                store.close()

    def test_original_hash_and_duplicate_links_survive_reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            rows = lab.db.execute('''SELECT h.evidence_id,h.sha256,f.frame_id,f.sha256,f.session_id
                FROM evidence_png_hashes h JOIN evidence_frame_links f ON f.evidence_id=h.evidence_id
                ORDER BY f.frame_id''').fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][1], rows[1][1])
            self.assertNotEqual(rows[0][2], rows[1][2])
            self.assertEqual(rows[0][4], rows[1][4])
            self.assertNotEqual(rows[0][1], rows[0][3])
            with self.assertRaises(sqlite3.IntegrityError):
                lab.db.execute('UPDATE evidence_png_hashes SET sha256=?', ('tampered',))
            lab.db.rollback()
            lab.close()
            store.close()
            for _ in range(2):
                lab = ObservationLab(path, Path(directory)/'private')
                self.assertEqual(lab.db.execute('SELECT count(*) FROM evidence_png_hashes').fetchone()[0], 2)
                for eid, *_ in rows:
                    data, reason = check_evidence(lab.db, Path(directory)/'private', eid)
                    self.assertIsNotNone(data)
                    self.assertIsNone(reason)
                lab.close()

    def test_pre_migration_frame_links_remain_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            original_links = lab.db.execute('SELECT * FROM evidence_frame_links ORDER BY evidence_id').fetchall()
            evidence_id = original_links[0][0]
            lab.db.execute('DROP TRIGGER protect_evidence_png_hash_delete')
            lab.db.execute('DROP TRIGGER protect_evidence_png_hash_update')
            lab.db.execute('DROP TABLE evidence_png_hashes')
            lab.db.commit()
            lab.close()
            store.close()
            for _ in range(2):
                lab = ObservationLab(path, Path(directory)/'private')
                self.assertEqual(lab.db.execute('SELECT * FROM evidence_frame_links ORDER BY evidence_id').fetchall(), original_links)
                self.assertEqual(lab.db.execute('SELECT count(*) FROM evidence_png_hashes').fetchone()[0], 0)
                self.assertTrue(check_evidence(lab.db, lab.root, evidence_id)[1].startswith('integridad desconocida'))
                lab.close()

    def test_integrity_rechecked_after_review_and_excluded_from_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            review = BlindReview(path, Path(directory)/'private')
            try:
                groups, _, _, _ = review.groups(run)
                digest, group = next(iter(groups.items()))
                self.assertEqual(review.annotate(run, digest, 'legible', '1.2345', 'R1'), 2)
                Image.new('RGB', (90, 60), 'black').save(group['path'], 'PNG')
                self.assertEqual(summarize(review.db, run, Path(directory)/'private')['pares_legibles_sin_validar'], 0)
                self.assertEqual(review.groups(run)[3], 1)
                self.assertEqual(review.db.execute('SELECT count(*) FROM evidence_reviews').fetchone()[0], 2)
            finally:
                review.close()
                lab.close()
                store.close()

    def test_missing_corrupt_and_historical_evidence_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            review = BlindReview(path, Path(directory)/'private')
            try:
                rows = review.db.execute('SELECT id,file FROM window_evidence ORDER BY id').fetchall()
                first, second = rows
                (Path(directory)/'private'/first[1]).write_bytes(b'not a PNG')
                (Path(directory)/'private'/second[1]).unlink()
                self.assertEqual(check_evidence(review.db, review.root, first[0], record=True)[1], 'archivo corrupto o inaccesible')
                self.assertEqual(check_evidence(review.db, review.root, second[0], record=True)[1], 'archivo ausente')
                self.assertEqual(review.groups(run)[3], 2)
                self.assertEqual(review.db.execute('SELECT count(*) FROM evidence_reviews').fetchone()[0], 0)
            finally:
                review.close()
                lab.close()
                store.close()

    def test_console_refuses_replaced_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path, store, lab, run = self.make_lab(directory)
            try:
                evidence_id, relative = lab.db.execute('SELECT id,file FROM window_evidence ORDER BY id LIMIT 1').fetchone()
                Image.new('RGB', (90, 60), 'black').save(Path(directory)/'private'/relative, 'PNG')
                args = ['review', '--db', str(path), 'anotar', '--evidencia', evidence_id,
                        '--estado', 'legible', '--precio', '1.2345', '--revisor', 'R1']
                with patch.object(review_lab_evidence, 'ROOT', Path(directory)/'private'), patch('sys.argv', args), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        review_lab_evidence.main()
                self.assertEqual(lab.db.execute('SELECT count(*) FROM evidence_reviews').fetchone()[0], 0)
                self.assertGreater(lab.db.execute('SELECT count(*) FROM evidence_integrity_events WHERE evidence_id=?', (evidence_id,)).fetchone()[0], 0)
            finally:
                lab.close()
                store.close()

    def test_duplicate_review_retains_each_evidence_and_no_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            path,store,lab,run = self.make_lab(directory)
            review=BlindReview(path,Path(directory)/'private')
            groups,total,done,missing=review.groups(run)
            self.assertEqual((len(groups),total,done,missing),(1,2,0,0))
            digest=next(iter(groups))
            with self.assertRaises(ValueError): review.annotate(run,digest,'ambiguo','1.2345','R1')
            self.assertEqual(review.annotate(run,digest,'legible','1.2345','R1'),2)
            self.assertEqual(review.db.execute('SELECT count(*) FROM evidence_reviews').fetchone()[0],2)
            self.assertEqual(review.db.execute("SELECT count(*) FROM window_evidence WHERE verification='no_verificado'").fetchone()[0],2)
            report=summarize(review.db,run,Path(directory)/'private')
            self.assertEqual(report['evidencias_revisadas'],2)
            self.assertEqual(report['pares_legibles_sin_validar'],1)
            self.assertEqual(report['casos_evaluables'],0)
            self.assertEqual(lab.progress(run),(1,1,1))
            review.close(); lab.close(); store.close()

    def test_private_status_and_separate_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            path,store,lab,run = self.make_lab(directory)
            review=BlindReview(path,Path(directory)/'private')
            digest=next(iter(review.groups(run)[0]))
            self.assertEqual(review.annotate(run,digest,'privada','','R1'),2)
            self.assertEqual(review.db.execute("SELECT count(*) FROM evidence_reviews WHERE status='privada'").fetchone()[0],2)
            review.close(); lab.close(); store.close()

    def test_gui_shows_crop_without_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            path,store,lab,run = self.make_lab(directory)
            root=tk.Tk(); root.withdraw()
            try:
                with patch('src.evidence_review.PRIVATE_ROOT',Path(directory)/'private'), patch('src.evidence_review.BlindReview',side_effect=lambda db: BlindReview(db,Path(directory)/'private')):
                    open_review(root,path)
                    root.update()
                    dialog=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                    labels=[]
                    def walk(w):
                        if w.winfo_class()=='TLabel': labels.append(w.cget('text'))
                        for child in w.winfo_children(): walk(child)
                    walk(dialog)
                    self.assertFalse(any('ALZA' in str(label) for label in labels))
                    dialog.tk.call(dialog.protocol('WM_DELETE_WINDOW'))
            finally:
                root.destroy()
            lab.close(); store.close()


if __name__ == '__main__': unittest.main()
