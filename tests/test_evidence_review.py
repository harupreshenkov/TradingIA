import io
import hashlib
import gc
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
from tools.lab_summary import summarize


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
            report=summarize(review.db,run)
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
