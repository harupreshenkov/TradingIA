import importlib.util
import gc
import io
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock
from PIL import Image, ImageDraw

from src import evidence_collection
from src.evidence_collection import save_sample, sample_count

SCRIPT = Path(__file__).resolve().parents[1] / 'research' / 'benchmarks' / 'run_tesseract_real.py'
spec = importlib.util.spec_from_file_location('run_tesseract_real', SCRIPT)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


class EvidenceTests(unittest.TestCase):
    def tearDown(self):
        # Tcl objects involved in widget callback cycles must die on this thread.
        gc.collect()

    def test_tk_manual_selection_and_save(self):
        with tempfile.TemporaryDirectory() as temp:
            root = tk.Tk()
            root.withdraw()
            frame = Image.new('RGB', (200, 100), 'white')
            data = io.BytesIO()
            frame.save(data, format='JPEG')
            original_save = evidence_collection.save_sample
            try:
                with mock.patch.object(evidence_collection, 'save_sample', side_effect=lambda crop, status, price, received: original_save(crop, status, price, received, temp)), mock.patch.object(evidence_collection, 'sample_count', side_effect=lambda: sample_count(temp)), mock.patch.object(evidence_collection.messagebox, 'showinfo'):
                    evidence_collection.open_collector(root, data.getvalue(), None)
                    dialog = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                    root.update()
                    widgets = []
                    def collect(widget):
                        widgets.append(widget)
                        for child in widget.winfo_children(): collect(child)
                    collect(dialog)
                    canvas = next(w for w in widgets if isinstance(w, tk.Canvas))
                    canvas.event_generate('<ButtonPress-1>', x=10, y=10)
                    canvas.event_generate('<B1-Motion>', x=110, y=60)
                    canvas.event_generate('<ButtonRelease-1>', x=110, y=60)
                    entry = next(w for w in widgets if w.winfo_class() == 'TEntry')
                    entry.insert(0, '1.2345')
                    check = next(w for w in widgets if w.winfo_class() == 'TCheckbutton')
                    check.invoke()
                    button = next(w for w in widgets if w.winfo_class() == 'TButton' and w.cget('text') == 'Guardar muestra')
                    button.invoke()
                    rows, _ = adapter.load_labels(temp)
                    self.assertEqual(rows[0]['manual_price'], '1.2345')
                    with Image.open(rows[0]['_image']) as image:
                        self.assertEqual(image.size, (100, 50))
            finally:
                root.destroy()

    def test_crop_annotation_and_adapter(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            frame = Image.new('RGB', (200, 100), 'white')
            crop = frame.crop((20, 10, 130, 60))
            first = save_sample(crop, 'verified', '1.2345', 1700000000, root)
            second = save_sample(crop, 'ambiguous', '', None, root)
            rows, digest = adapter.load_labels(root)
            self.assertEqual(sample_count(root), 2)
            self.assertEqual([r['sample_id'] for r in rows], [first, second])
            self.assertEqual(rows[0]['manual_price'], '1.2345')
            self.assertEqual(rows[0]['time_source'], 'recepcion_local')
            self.assertEqual(rows[1]['time_source'], 'unknown')
            with Image.open(rows[0]['_image']) as saved:
                self.assertEqual(saved.size, (110, 50))
            self.assertEqual(len(digest), 64)
            self.assertEqual(len(list(root.rglob('*.png'))), 2)

    def test_invalid_annotations_never_save(self):
        with tempfile.TemporaryDirectory() as temp:
            for status, value in [('verified', '1.O234'), ('ambiguous', '1.2345'), ('unknown', '')]:
                with self.assertRaises(ValueError):
                    save_sample(Image.new('RGB', (20, 20)), status, value, None, temp)
            self.assertFalse(list(Path(temp).rglob('*.png')))

    def test_synthetic_evaluation_with_real_tesseract_if_installed(self):
        exe = SCRIPT.parent / 'tesseract-experimental' / 'tesseract.exe'
        if not exe.exists():
            self.skipTest('Tesseract experimental no instalado')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            image = Image.new('RGB', (320, 90), 'white')
            ImageDraw.Draw(image).text((20, 20), '1.2345', fill='black')
            save_sample(image, 'verified', '1.2345', None, root)
            result = adapter.evaluate(root, str(exe), root / 'result.json')
            self.assertEqual(result['verified'], 1)
            self.assertEqual(result['exact'] + result['incorrect_accepted'] + result['rejected_valid'], 1)
            with self.assertRaises(FileExistsError):
                adapter.evaluate(root, str(exe), root / 'result.json')


if __name__ == '__main__':
    unittest.main()
