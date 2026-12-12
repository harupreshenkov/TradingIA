import gc
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from src.ui import VisualReaderApp
from src.floating_scanner import compact_view, COLORS


class FloatingScannerTests(unittest.TestCase):
    def test_compact_states_and_disconnect(self):
        for name in ('ALZA','BAJA','ESPERAR','DATOS INSUFICIENTES'):
            view = compact_view('Conectado · recibiendo imágenes',
                f'Hipótesis no validada: {name} · Explicación breve.\nCoordenadas 5,6',
                'EUR/USD · OTC · 30 s (contexto manual)', 'Lateral', 'Suave',
                'Patrones candidatos: doji (evidencia larga); otro (detalles)')
            self.assertEqual(view['state'],name)
            self.assertIn(name,COLORS)
            self.assertNotIn('Coordenadas',view['reason'])
            self.assertEqual(view['market'],'EUR/USD · 30 s')
            if name != 'DATOS INSUFICIENTES': self.assertEqual(view['pattern'],'doji')
        stale=compact_view('Conexión perdida','Hipótesis no validada: ALZA · previa',
                           'Instrumento desconocido · desconocido · 30 s (contexto manual)',
                           'alta','alta','Patrones candidatos: doji (detalles)')
        self.assertEqual(stale['state'],'DATOS INSUFICIENTES')
        self.assertEqual(stale['trend'],'—')
        self.assertEqual(stale['pattern'],'—')

    def test_shared_state_context_staleness_and_reopening(self):
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk(); root.withdraw()
            with patch('src.ui.PORT',0), patch('src.ui.LAB_FILE',Path(directory)/'lab.sqlite3'), patch('rapidocr_onnxruntime.RapidOCR',return_value=object()):
                app = VisualReaderApp(root)
                try:
                    app.start_receiver()
                    app._toggle_floating_scanner()
                    panel = app._floating_scanner
                    root.update()
                    self.assertIsNotNone(panel)
                    app.status_var.set('Conectado')
                    app._render_analysis({'recognized':False,'trend':'Ascendente','momentum':'Lento','volatility':'baja',
                        'candles':[{'direction':'alcista'}], 'quality':'media', 'reason':'prueba', 'patterns':[]})
                    self.assertEqual(app.trend_var.get(),'Ascendente')
                    app.scenario_var.set('Hipótesis no validada: ALZA · Movimiento reciente ascendente.\nDetalles extensos')
                    self.assertEqual(panel.state_label.cget('text'),'ALZA')
                    self.assertEqual(panel.detail_labels['trend'].cget('text'),'Ascendente')
                    self.assertNotIn('Detalles extensos',panel.reason_label.cget('text'))
                    app.status_var.set('Conexión perdida')
                    self.assertEqual(panel.state_label.cget('text'),'DATOS INSUFICIENTES')
                    self.assertEqual(panel.detail_labels['trend'].cget('text'),'—')
                    app.status_var.set('Conectado')
                    app.scenario_var.set('DATOS INSUFICIENTES · análisis obsoleto.')
                    self.assertEqual(panel.state_label.cget('text'),'DATOS INSUFICIENTES')
                    app._latest_analysis = {'_source_received_at':time.time()-20}
                    app.server.update_state(capture_state='active',last_frame_at=time.time())
                    app._poll_receiver_cycle()
                    self.assertIsNone(app._latest_analysis)
                    self.assertIn('obsoleto',app.scenario_var.get())
                    panel.on_top.set(True); panel._set_top(); root.update()
                    self.assertTrue(panel.window.attributes('-topmost'))
                    app._configure_market(); root.update()
                    dialogs = [w for w in root.winfo_children() if isinstance(w,tk.Toplevel) and w != panel.window]
                    dialog=dialogs[-1]
                    entries=[w for w in dialog.winfo_children() if w.winfo_class()=='TEntry']
                    entries[0].delete(0,'end'); entries[0].insert(0,'TEST')
                    entries[1].delete(0,'end'); entries[1].insert(0,'OTC')
                    entries[4].delete(0,'end'); entries[4].insert(0,'60')
                    next(w for w in dialog.winfo_children() if w.winfo_class()=='TButton').invoke()
                    self.assertIn('TEST · OTC · 60 s', app.scanner_context_var.get())
                    self.assertIn('DATOS INSUFICIENTES',app.scenario_var.get())
                    self.assertEqual(app.patterns_var.get(),'Patrones: sin datos recientes')
                    self.assertTrue(app.receiver_enabled)
                    app._toggle_floating_scanner(); self.assertIsNone(app._floating_scanner)
                    self.assertTrue(app.receiver_enabled)
                    app._toggle_floating_scanner(); self.assertIsNotNone(app._floating_scanner)
                    app.server.update_state(capture_state='disconnected',last_frame_at=time.time()-20,last_control_at=None)
                    app._poll_receiver_cycle()
                    self.assertIn('perdida',app.status_var.get())
                    self.assertIn('DATOS INSUFICIENTES',app.scenario_var.get())
                    self.assertEqual(app._floating_scanner.state_label.cget('text'),'DATOS INSUFICIENTES')
                    app.stop_receiver()
                    self.assertIn('detenido',app.status_var.get().lower())
                finally:
                    app.on_close()
                    app._analysis_thread.join(5)
                    for worker in threading.enumerate():
                        if worker.name in ('iqai-continuous-ocr', 'iqai-preview'):
                            worker.join(5)
            gc.collect()


if __name__=='__main__': unittest.main()
