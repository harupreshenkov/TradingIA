import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from PIL import Image, ImageTk

from src.market_context import MarketContext
from src.observations import IdeaHistory
from src.ui import VisualReaderApp


class CalibrationUITests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = object.__new__(VisualReaderApp)
        self.app.root = self.root
        self.app.market_context = MarketContext()
        self.app.manual_calibration = None
        self.app.manual_region = None
        self.app.market_var = tk.StringVar(master=self.root)
        self.app.scanner_context_var = tk.StringVar(master=self.root)
        self.app.ocr_var = tk.StringVar(master=self.root)
        self.app._session_lock = threading.Lock()
        self.app._canonical_session = None
        self.app._analysis_generation = 1
        self.app._ocr_enabled = False
        self.app._ocr_region = None
        self.app._ocr_session = None

    def tearDown(self):
        if hasattr(self.app, 'preview_image'):
            self.app.preview_image = None
        self.root.destroy()

    def calibrate_from_dialog(self):
        with patch('src.ui.simpledialog.askstring', return_value='0,3;0.5,2;1,1'), \
             patch('src.ui.simpledialog.askfloat', return_value=.001), \
             patch('src.ui.messagebox.showinfo'):
            self.app._calibrate_axis()
        self.assertEqual(self.app.manual_calibration['status'], 'experimental')
        self.assertEqual(self.app.manual_calibration['coordinate_space'], 'normalized')

    def test_dialog_calibrates_and_context_change_invalidates(self):
        self.calibrate_from_dialog()
        with patch.object(self.app, '_discard_analysis_frames'), \
             patch.object(self.app, '_discard_pending_frames'), \
             patch.object(self.app, '_reset_analysis'):
            self.app._configure_market()
            dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
            entries = [w for w in dialog.winfo_children() if isinstance(w, ttk.Entry)]
            entries[0].delete(0, 'end')
            entries[0].insert(0, 'SYNTHETIC')
            next(w for w in dialog.winfo_children() if isinstance(w, ttk.Button)).invoke()
        self.assertIsNone(self.app.manual_calibration)
        self.assertEqual(self.app.market_context.instrument, 'SYNTHETIC')
        self.assertIn('no disponible', self.app.market_var.get())

    def test_selecting_new_chart_region_invalidates_calibration(self):
        self.calibrate_from_dialog()
        self.app.preview_image = ImageTk.PhotoImage(Image.new('RGB', (200, 100)), master=self.root)
        with tempfile.TemporaryDirectory() as directory:
            with patch('src.ui.ROI_FILE', Path(directory) / 'region.json'), patch.object(self.app, '_reset_analysis'):
                self.app._select_region()
                dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
                self.root.update()
                canvas = next(w for w in dialog.winfo_children() if isinstance(w, tk.Canvas))
                canvas.event_generate('<ButtonPress-1>', x=10, y=10)
                canvas.event_generate('<B1-Motion>', x=150, y=80)
                canvas.event_generate('<ButtonRelease-1>', x=150, y=80)
            self.assertIsNotNone(self.app.manual_region)
            self.assertIsNone(self.app.manual_calibration)
            self.assertIn('región', self.app.market_var.get())

    def test_unchanged_context_retains_calibration(self):
        self.calibrate_from_dialog()
        original = self.app.manual_calibration
        self.app._configure_market()
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        next(w for w in dialog.winfo_children() if isinstance(w, ttk.Button)).invoke()
        self.assertIs(self.app.manual_calibration, original)
        self.assertIn('experimental', self.app.market_var.get())

    def test_detected_region_or_resolution_change_invalidates(self):
        for name in ('trend_var', 'momentum_var', 'volatility_var', 'candles_var',
                     'scenario_var', 'analysis_meta_var', 'patterns_var', 'tracking_var'):
            setattr(self.app, name, tk.StringVar(master=self.root))
        self.app.ideas = IdeaHistory()
        for reason in ('Cambio de resolución o zoom posible', 'Región modificada',
                       'Cambio de pestaña o instrumento posible'):
            with self.subTest(reason=reason):
                self.calibrate_from_dialog()
                result = {'trend':'desconocida', 'momentum':'desconocido', 'volatility':'desconocida',
                          'candles':[], 'quality':'baja', 'recognized':False, 'patterns':[],
                          'reason':'sin datos', 'tracking':{'status':'indeterminado', 'reason':reason}}
                self.app._render_analysis(result)
                self.assertIsNone(self.app.manual_calibration)
                self.assertIn(reason, self.app.market_var.get())


if __name__ == '__main__':
    unittest.main()
