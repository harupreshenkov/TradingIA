import io
from collections import deque
import hashlib
import sqlite3
from datetime import datetime, timezone
import json
from pathlib import Path
import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from PIL import Image, ImageTk


logger = logging.getLogger("iqai.ui")
ANALYSIS_INTERVAL_SECONDS = 1.0
UI_POLL_INTERVAL_MS = 25
AVAILABLE_FRAME_RATES_FPS = (1, 2, 3, 5, 10)
DEFAULT_FRAME_RATE_FPS = 5
FRAME_INTERVALS_MS = {fps: round(1000 / fps) for fps in AVAILABLE_FRAME_RATES_FPS}
ROI_FILE = Path(__file__).resolve().parents[1] / "reader-region.json"
LAB_FILE = Path(__file__).resolve().parents[1] / "lab.sqlite3"

try:
    from .chart_analysis import analyze_chart, draw_analysis_overlay
    from .vision import valid_region
    from .observations import IdeaHistory, interpret
    from .tracking import CandleTracker
    from .lab_store import LabStore
    from .market_context import MarketContext
    from .calibration import calibrate
    from .price_ocr import read_label, read_dynamic
    from .main import (
        CaptureHTTPServer, DEFAULT_FRAME_INTERVAL_MS, DEFAULT_FRAME_WIDTH,
        FRAME_STALE_SECONDS, HOST, PORT,
    )
except ImportError:
    from chart_analysis import analyze_chart, draw_analysis_overlay
    from vision import valid_region
    from observations import IdeaHistory, interpret
    from tracking import CandleTracker
    from lab_store import LabStore
    from market_context import MarketContext
    from calibration import calibrate
    from price_ocr import read_label, read_dynamic
    from main import (
        CaptureHTTPServer, DEFAULT_FRAME_INTERVAL_MS, DEFAULT_FRAME_WIDTH,
        FRAME_STALE_SECONDS, HOST, PORT,
    )


class VisualReaderApp:
    """Tk front end for the local extension receiver."""

    def __init__(self, root):
        self.root = root
        self.root.title("IQ Option Visual Reader")
        self.root.geometry("1260x820")
        self.root.minsize(900, 620)
        self.preview_image = None
        self.receiver_enabled = False
        self._closing = False
        self.frame_count = 0
        self._last_status = ""
        self.frequency_var = tk.StringVar(value=str(DEFAULT_FRAME_RATE_FPS))
        self.resolution_var = tk.StringVar(value=str(DEFAULT_FRAME_WIDTH))
        self.overlay_var = tk.BooleanVar(value=True)
        self._analysis_queue = queue.Queue(maxsize=1)
        self._analysis_results = queue.Queue(maxsize=1)
        self._ui_tasks = queue.Queue()
        self._analysis_stop = threading.Event()
        self._analysis_thread = None
        self._last_analysis_submitted_at = None
        self._latest_analysis = None
        self._latest_frame_at = None
        self._analysis_generation = 0
        self.manual_region = None
        self.ideas = IdeaHistory()
        self.market_context = MarketContext()
        self.manual_calibration = None
        self._latest_frame_bytes = None
        self._lab_snapshot = None
        self._analysed_snapshot = None
        self._analysed_history = deque(maxlen=8)
        self._lab_stop = None
        self._lab_thread = None
        self._floating_scanner = None
        self._ocr_region = None
        self._ocr_enabled = False
        self._ocr_queue = queue.Queue(maxsize=1)
        self._ocr_results = queue.Queue(maxsize=1)
        self._ocr_last_schedule = 0.0
        self._ocr_accepted = self._ocr_rejected = 0
        self._ocr_session = None
        self._session_lock = threading.Lock()
        self._canonical_session = None
        try:
            saved = json.loads(ROI_FILE.read_text(encoding="utf-8"))
            if valid_region(saved):
                self.manual_region = tuple(saved)
        except (OSError, ValueError):
            pass

        try:
            self.server = CaptureHTTPServer((HOST, PORT))
        except OSError as exc:
            messagebox.showerror(
                "No se pudo iniciar el receptor local",
                f"No se pudo abrir http://{HOST}:{PORT}.\n\nDetalle: {exc}",
            )
            raise
        self.server_thread = threading.Thread(
            target=self.server.serve_forever, name="iqai-http-receiver", daemon=True
        )
        self.server_thread.start()
        initial_state = self.server.snapshot()
        self._fps_last_count = initial_state["frames_received_total"]
        self._fps_last_at = time.monotonic()
        self._display_fps_last_count = 0
        self._receive_fps = 0.0
        self._display_fps = 0.0
        self._last_render_processing_ms = 0.0
        self._prepared = queue.Queue(maxsize=1)
        self._view_settings = ((720, 420), None, 0)
        self._preview_drops = 0
        self._decode_ms = self._latency_ms = 0.0
        self._configure_style()
        self._build_ui()
        self._analysis_thread = threading.Thread(
            target=self._analysis_worker, name="iqai-chart-analysis", daemon=True
        )
        self._analysis_thread.start()
        threading.Thread(target=self._continuous_ocr_worker, name="iqai-continuous-ocr", daemon=True).start()
        threading.Thread(target=self._prepare_worker, daemon=True, name="iqai-preview").start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_after_id = self.root.after(UI_POLL_INTERVAL_MS, self._poll_receiver)

    def _configure_style(self):
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        self.colors = {
            "background": "#111820", "panel": "#1a2530", "panel_alt": "#202e3a",
            "text": "#e9f0f5", "muted": "#91a1af", "accent": "#38b2ac",
            "green": "#43c78c", "orange": "#efa64a", "red": "#ed6a5e",
        }
        self.root.configure(background=self.colors["background"])
        style.configure("TFrame", background=self.colors["background"])
        style.configure("TLabel", background=self.colors["background"],
                        foreground=self.colors["text"], font=("Segoe UI", 10))
        style.configure("Muted.TLabel", foreground=self.colors["muted"])
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        style.configure("Section.TLabel", background=self.colors["panel"],
                        font=("Segoe UI", 11, "bold"))
        style.configure("Value.TLabel", background=self.colors["panel"], font=("Segoe UI", 10))
        style.configure("Scenario.TLabel", background=self.colors["panel_alt"],
                        foreground=self.colors["text"], padding=10, font=("Segoe UI", 10, "bold"))
        style.configure("TLabelframe", background=self.colors["panel"],
                        bordercolor="#2c3a46", relief="flat")
        style.configure("TLabelframe.Label", background=self.colors["panel"],
                        foreground=self.colors["muted"], font=("Segoe UI", 9, "bold"))
        style.configure("TButton", padding=(12, 8), font=("Segoe UI", 9, "bold"))
        style.configure("Accent.TButton", background=self.colors["accent"], foreground="#071a1a")
        style.map("Accent.TButton", background=[("disabled", "#3a5557")])
        style.configure("TCombobox", padding=5)

    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)

        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="IQ Option Visual Reader", style="Title.TLabel").pack(side="left")
        ttk.Button(header, text="Abrir/cerrar scanner", command=self._toggle_floating_scanner).pack(side="left", padx=12)
        ttk.Label(header, text="Modo experimental / demo · Solo observación",
                  style="Muted.TLabel").pack(side="right")

        controls = ttk.LabelFrame(outer, text="CAPTURA", padding=10)
        controls.grid(row=1, column=0, sticky="ew", pady=(14, 10))
        ttk.Label(controls, text=f"Receptor local  http://{HOST}:{PORT}",
                  style="Muted.TLabel").pack(side="left", fill="x", expand=True, padx=(4, 14))
        self.start_button = ttk.Button(controls, text="Iniciar", style="Accent.TButton",
                                       command=self.start_receiver)
        self.start_button.pack(side="left", padx=4)
        ttk.Button(controls, text="Mercado…", command=self._configure_market).pack(side="left", padx=4)
        self.stop_button = ttk.Button(controls, text="Detener", command=self.stop_receiver,
                                      state="disabled")
        self.stop_button.pack(side="left", padx=4)
        ttk.Label(controls, text="Frecuencia", style="Muted.TLabel").pack(side="left", padx=(18, 5))
        self.frequency_box = ttk.Combobox(controls, textvariable=self.frequency_var,
                                          values=tuple(map(str, AVAILABLE_FRAME_RATES_FPS)),
                                          width=5, state="readonly")
        self.frequency_box.pack(side="left")
        ttk.Label(controls, text="fps", style="Muted.TLabel").pack(side="left", padx=(4, 8))
        ttk.Label(controls, text="Ancho", style="Muted.TLabel").pack(side="left", padx=(8, 5))
        self.resolution_box = ttk.Combobox(controls, textvariable=self.resolution_var,
                                           values=("640", "960", "1280"), width=7,
                                           state="readonly")
        self.resolution_box.pack(side="left")
        ttk.Label(controls, text="px", style="Muted.TLabel").pack(side="left", padx=(4, 8))
        self.frequency_box.bind("<<ComboboxSelected>>", self._apply_capture_config)
        self.resolution_box.bind("<<ComboboxSelected>>", self._apply_capture_config)

        status_frame = ttk.Frame(outer)
        status_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        self.status_dot = tk.Canvas(status_frame, width=12, height=12,
                                    highlightthickness=0, bg=self.colors["background"])
        self.status_dot.pack(side="left", padx=(2, 8))
        self.dot_id = self.status_dot.create_oval(1, 1, 11, 11, fill=self.colors["red"], outline="")
        self.status_var = tk.StringVar(value="Receptor detenido")
        ttk.Label(status_frame, textvariable=self.status_var).pack(side="left")
        self.lab_status_var = tk.StringVar(value='Laboratorio: detenido')
        ttk.Label(status_frame, textvariable=self.lab_status_var, style='Muted.TLabel').pack(side='left', padx=12)
        self.tab_var = tk.StringVar(value="Pestaña: —")
        ttk.Label(status_frame, textvariable=self.tab_var, style="Muted.TLabel").pack(side="right")
        metrics_frame = ttk.Frame(outer)
        metrics_frame.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        self.fps_var = tk.StringVar(value=(
            "Recibidos 0.0 FPS | Mostrados 0.0 FPS | descartados 0 | "
            "proc RX/UI 0/0 ms | edad --"
        ))
        ttk.Label(metrics_frame, textvariable=self.fps_var, style="Muted.TLabel").pack(
            side="left", fill="x", expand=True
        )
        ttk.Label(controls, text="Análisis: 1 FPS", style="Muted.TLabel").pack(
            side="left", padx=(12, 0))

        content = ttk.Frame(outer)
        content.grid(row=4, column=0, sticky="nsew")
        content.columnconfigure(0, weight=3, uniform="columns")
        content.columnconfigure(1, weight=2, uniform="columns")
        content.rowconfigure(0, weight=1)

        preview_frame = ttk.LabelFrame(content, text="VISTA DE LA PESTAÑA", padding=10)
        preview_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        preview_frame.columnconfigure(0, weight=1)
        preview_frame.rowconfigure(0, weight=1)
        self.preview = ttk.Label(preview_frame,
            text="Inicia el receptor y pulsa el icono de la extensión\nen la pestaña que quieres observar.",
            anchor="center", justify="center")
        self.preview.grid(row=0, column=0, sticky="nsew")
        preview_footer = ttk.Frame(preview_frame)
        preview_footer.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(preview_footer, text="Región…", command=self._select_region).pack(side="right")
        ttk.Button(preview_footer, text="Muestras demo…", command=self._collect_sample).pack(side="right")
        ttk.Button(preview_footer, text="Revisión ciega…", command=self._review_lab).pack(side="right")
        ttk.Button(preview_footer, text="Laboratorio…", command=self._start_observation_lab).pack(side="right")
        ttk.Button(preview_footer, text="Detener lab", command=self._stop_observation_lab).pack(side="right")
        ttk.Button(preview_footer, text="Historial", command=self._show_history).pack(side="right")
        ttk.Button(preview_footer, text="Calibrar eje", command=self._calibrate_axis).pack(side="right")
        ttk.Button(preview_footer, text="Regi?n OCR", command=self._read_price).pack(side="right")
        ttk.Button(preview_footer, text="Iniciar/detener OCR", command=self._toggle_ocr).pack(side="right")
        ttk.Button(preview_footer, text="Resultados demo", command=self._manual_demo_result).pack(side="right")
        self.last_frame_var = tk.StringVar(value="Última imagen: ninguna")
        ttk.Label(preview_footer, textvariable=self.last_frame_var,
                  style="Muted.TLabel").pack(side="left")
        ttk.Checkbutton(preview_footer, text="Marcar gráfico y velas",
                        variable=self.overlay_var).pack(side="right")

        analysis = ttk.LabelFrame(content, text="OBSERVACIONES VISUALES", padding=14)
        analysis.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        analysis.columnconfigure(0, weight=1)
        self.trend_var = tk.StringVar(value="Esperando una imagen…")
        self.candles_var = tk.StringVar(value="Aún no detectadas")
        self.momentum_var = tk.StringVar(value="—")
        self.volatility_var = tk.StringVar(value="—")
        self.scenario_var = tk.StringVar(value="ESPERAR: inicia la captura para analizar la imagen.")
        self.analysis_meta_var = tk.StringVar(value="Sin precios OCR ni probabilidades.")
        self.patterns_var = tk.StringVar(value="Patrones: esperando imagen")
        self.tracking_var = tk.StringVar(value="Seguimiento: esperando imagen")
        self.ocr_var = tk.StringVar(value="OCR detenido ? precio desconocido")
        self.market_var = tk.StringVar(value="Mercado: desconocido · Calibración: no disponible")
        self.scanner_context_var = tk.StringVar(value=self._scanner_context())
        fields = (
            ("Tendencia", self.trend_var),
            ("Velas visibles · antigua → reciente", self.candles_var),
            ("Momentum", self.momentum_var),
            ("Volatilidad visual", self.volatility_var),
        )
        row = 0
        for label, variable in fields:
            ttk.Label(analysis, text=label, style="Section.TLabel").grid(
                row=row, column=0, sticky="w")
            row += 1
            ttk.Label(analysis, textvariable=variable, style="Value.TLabel",
                      wraplength=350, justify="left").grid(
                row=row, column=0, sticky="w", pady=(3, 12))
            row += 1
        ttk.Label(analysis, textvariable=self.scenario_var, style="Scenario.TLabel",
                  wraplength=350, justify="left").grid(row=row, column=0, sticky="ew", pady=(2, 12))
        row += 1
        ttk.Label(analysis, textvariable=self.analysis_meta_var, style="Muted.TLabel",
                  wraplength=350, justify="left").grid(row=row, column=0, sticky="w")
        row += 1
        ttk.Label(analysis, textvariable=self.patterns_var, style="Value.TLabel",
                  wraplength=350, justify="left").grid(row=row, column=0, sticky="w", pady=(10, 0))
        row += 1
        ttk.Label(analysis, textvariable=self.tracking_var, style="Value.TLabel",
                  wraplength=350, justify="left").grid(row=row, column=0, sticky="w", pady=(6, 0))
        row += 1
        ttk.Label(analysis, textvariable=self.market_var, style="Value.TLabel",
                  wraplength=350, justify="left").grid(row=row, column=0, sticky="w", pady=(6, 0))

        row += 1
        ttk.Label(analysis, textvariable=self.ocr_var, style="Value.TLabel", wraplength=350).grid(row=row, column=0, sticky="w")
        footer = ttk.Frame(outer)
        footer.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(footer,
                  text="Heurística visual experimental. No es una señal de trading. No se envían órdenes.",
                  style="Muted.TLabel").pack(side="left")

    def _apply_capture_config(self, _event=None):
        try:
            rate_fps = int(self.frequency_var.get())
            interval_ms = FRAME_INTERVALS_MS[rate_fps]
            max_width = int(self.resolution_var.get())
        except (KeyError, ValueError, ZeroDivisionError):
            interval_ms, max_width = DEFAULT_FRAME_INTERVAL_MS, DEFAULT_FRAME_WIDTH
        self.server.update_capture_config(interval_ms, max_width)

    def _scanner_context(self):
        context = self.market_context
        return f"{context.instrument or 'Instrumento desconocido'} · {context.market} · {context.horizon_seconds} s (contexto manual)"

    def _toggle_floating_scanner(self):
        if self._floating_scanner is not None:
            self._close_floating_scanner()
            return
        try:
            from .floating_scanner import FloatingScanner
        except ImportError:
            from floating_scanner import FloatingScanner
        variables = {'status':self.status_var, 'last_frame':self.last_frame_var,
                     'tab':self.tab_var, 'context':self.scanner_context_var,
                     'scenario':self.scenario_var, 'trend':self.trend_var,
                     'momentum':self.momentum_var, 'candles':self.candles_var,
                     'patterns':self.patterns_var, 'quality':self.analysis_meta_var}
        self._floating_scanner = FloatingScanner(self.root, variables, self._close_floating_scanner)

    def _close_floating_scanner(self):
        panel, self._floating_scanner = self._floating_scanner, None
        if panel is not None:
            panel.close()

    def _configure_market(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Contexto de mercado · manual")
        fields = {}
        current = self.market_context
        for row, (key, label, value) in enumerate((
            ("instrument", "Instrumento", current.instrument),
            ("market", "Modalidad (OTC / convencional / desconocido)", current.market),
            ("product", "Producto", current.product),
            ("timeframe", "Temporalidad", current.timeframe),
            ("horizon_seconds", "Horizonte (30 o 60 s)", str(current.horizon_seconds)),
        )):
            ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=4)
            entry = ttk.Entry(dialog, width=28)
            entry.insert(0, value)
            entry.grid(row=row, column=1, padx=8, pady=4)
            fields[key] = entry
        def save():
            try:
                context = MarketContext(instrument=fields['instrument'].get().strip(),
                    market=fields['market'].get().strip(), product=fields['product'].get().strip(),
                    timeframe=fields['timeframe'].get().strip(),
                    horizon_seconds=int(fields['horizon_seconds'].get()))
            except ValueError as exc:
                messagebox.showerror("Contexto inválido", str(exc), parent=dialog)
                return
            if context != self.market_context:
                with self._session_lock:
                    self._canonical_session = None
                    self.market_context = context
                    self._analysis_generation += 1
                self._ocr_enabled = False
                self._ocr_region = None
                self._ocr_session = None
                self.ocr_var.set("OCR detenido ? selecciona regi?n nuevamente")
                self.manual_calibration = None
                self._latest_analysis = None
                self._discard_analysis_frames()
                self._discard_pending_frames()
                self._reset_analysis("DATOS INSUFICIENTES · contexto cambiado; esperando análisis.")
            self.scanner_context_var.set(self._scanner_context())
            calibration_status = 'experimental' if self.manual_calibration else 'no disponible'
            self.market_var.set(f"Mercado manual: {context.instrument or 'desconocido'} · {context.market} · "
                f"{context.timeframe or 'temporalidad desconocida'} · Calibración: {calibration_status}")
            dialog.destroy()
        ttk.Button(dialog, text="Guardar", command=save).grid(row=5, column=1, pady=8)

    def _calibrate_axis(self):
        text = simpledialog.askstring("Calibración manual", "Introduce tres o más pares y,precio separados por punto y coma. La y se mide sobre toda la imagen capturada: 0 arriba y 1 abajo. Usa eje lineal.", parent=self.root)
        if text is None:
            return
        try:
            labels = [tuple(float(x.strip()) for x in line.split(',')) for line in text.split(';')]
            if any(len(pair) != 2 or not 0 <= pair[0] <= 1 for pair in labels):
                raise ValueError("Usa pares y,precio separados por punto y coma.")
            tolerance = simpledialog.askfloat("Tolerancia", "Error máximo aceptado en unidades de precio:", parent=self.root, minvalue=1e-12)
            if tolerance is None:
                return
            result = calibrate(labels, tolerance, coordinate_space='normalized')
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Calibración", str(exc), parent=self.root)
            return
        self.manual_calibration = result if result['status'] == 'experimental' else None
        self.market_var.set("Calibración manual experimental · error máximo " + str(result['max_error']) if self.manual_calibration else "Calibración no disponible · " + result['reason'])
        messagebox.showinfo("Calibración", "Escala manual experimental. Se invalida al cambiar de contexto; confirma la escala antes de usarla." if self.manual_calibration else result['reason'], parent=self.root)

    def _read_price(self):
        if not self._latest_frame_bytes or not self.preview_image or not self._latest_frame_at or time.time()-self._latest_frame_at > FRAME_STALE_SECONDS:
            messagebox.showinfo("Precio", "Espera un frame reciente.", parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Selecciona solo la etiqueta de precio")
        photo = self.preview_image
        w, h = photo.width(), photo.height()
        canvas = tk.Canvas(dialog, width=w, height=h)
        canvas.pack()
        canvas.image = photo
        canvas.create_image(0, 0, image=photo, anchor="nw")
        rect = canvas.create_rectangle(0, 0, 0, 0, outline="cyan")
        anchor = []
        frame = self._latest_frame_bytes
        received = self._latest_frame_at
        generation = self._analysis_generation
        def begin(event):
            anchor[:] = [event.x, event.y]
        def drag(event):
            if anchor:
                canvas.coords(rect, *anchor, max(0,min(w,event.x)), max(0,min(h,event.y)))
        def finish(event):
            if not anchor: return
            drag(event)
            x1,y1,x2,y2 = canvas.coords(rect)
            x1,x2 = sorted((x1,x2)); y1,y2 = sorted((y1,y2))
            if x2-x1 < 5 or y2-y1 < 5 or (x2-x1)*(y2-y1) > w*h*.05:
                messagebox.showerror("Precio", "Selecciona únicamente una etiqueta pequeña de precio.", parent=dialog)
                return
            self._ocr_region = (x1/w, y1/h, x2/w, y2/h, w/h)
            self._ocr_enabled = False
            self.ocr_var.set("Regi?n OCR seleccionada ? pulsa Iniciar/detener OCR")
            dialog.destroy()
        canvas.bind("<ButtonPress-1>", begin)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", finish)

    def _toggle_ocr(self):
        if not self._ocr_region:
            messagebox.showinfo("OCR", "Selecciona primero Regi?n OCR.", parent=self.root)
            return
        self._ocr_enabled = not self._ocr_enabled
        self.ocr_var.set("OCR activo ? esperando imagen" if self._ocr_enabled else "OCR detenido")

    def _continuous_ocr_worker(self):
        engine = None
        db = None
        last_hash = None
        try:
            db = sqlite3.connect(LAB_FILE, timeout=3)
            db.execute("CREATE TABLE IF NOT EXISTS price_readings (id TEXT PRIMARY KEY, session_id TEXT, instrument TEXT, received_utc TEXT, clock_source TEXT, status TEXT, price REAL, confidence REAL, reason TEXT)")
            db.commit()
            while not self._analysis_stop.is_set():
                try:
                    frame, received, region, context, session, generation = self._ocr_queue.get(timeout=.2)
                except queue.Empty:
                    continue
                digest = hashlib.sha256(frame).hexdigest()
                result = {'state':'indeterminado', 'reason':'Frame duplicado'}
                processing_error = False
                if time.time() - received > FRAME_STALE_SECONDS:
                    result['reason'] = 'Frame obsoleto'
                elif (session, generation, digest) != last_hash:
                    try:
                        with Image.open(io.BytesIO(frame)) as source:
                            if abs(source.width/source.height - region[4]) > .03:
                                result['reason'] = 'Disposición incompatible; selecciona otra región'
                            else:
                                x1,y1,x2,y2,_ = region
                                crop = source.crop((round(x1*source.width),round(y1*source.height),round(x2*source.width),round(y2*source.height)))
                                if engine is None:
                                    from rapidocr_onnxruntime import RapidOCR
                                    engine = RapidOCR()
                                result = read_dynamic(crop, engine)
                        last_hash = (session, generation, digest)
                    except Exception:
                        logger.exception('No se pudo procesar la imagen OCR')
                        engine = None
                        processing_error = True
                        result = {'state':'indeterminado', 'reason':'Imagen ilegible o error del motor OCR; revisa el registro.'}
                if not processing_error and time.time() - received > FRAME_STALE_SECONDS:
                    result = {'state':'indeterminado','reason':'Resultado OCR obsoleto'}
                stamp = datetime.fromtimestamp(received, timezone.utc).isoformat()
                with self._session_lock:
                    if session != self._canonical_session or generation != self._analysis_generation or not self._ocr_enabled:
                        continue
                    db.execute("INSERT INTO price_readings VALUES (?,?,?,?,?,?,?,?,?)", (digest+str(received),session,context.instrument or None,stamp,'recepcion_utc_local',result['state'],result.get('value'),result.get('confidence'),result.get('reason')))
                    db.commit()
                    result['_session'] = session
                    result['_generation'] = generation
                    self._replace_latest(self._ocr_results, result)
        except Exception:
            logger.exception("Fall? OCR continuo")
            self._replace_latest(self._ocr_results, {'state':'error','reason':'Error de OCR o SQLite; revisa el registro.'})
        finally:
            if db: db.close()

    def _manual_demo_result(self):
        def load():
            try:
                store = LabStore(Path(__file__).resolve().parents[1] / "lab.sqlite3")
                try:
                    rows = store.db.execute("SELECT id, created_at, direction FROM hypotheses ORDER BY created_at DESC LIMIT 50").fetchall()
                finally:
                    store.close()
                self._ui_tasks.put(lambda: choose(rows))
            except Exception as exc:
                detail = str(exc)
                self._ui_tasks.put(lambda: messagebox.showerror("Memoria", detail, parent=self.root))
        def choose(rows):
            if not rows:
                messagebox.showinfo("Resultado demo", "No hay hipótesis guardadas.", parent=self.root)
                return
            dialog = tk.Toplevel(self.root)
            dialog.title("Hipótesis guardadas")
            listing = tk.Listbox(dialog, width=100, height=12)
            listing.pack(fill="both", expand=True)
            for identifier, created, direction in rows:
                listing.insert("end", f"{created} · {direction} · {identifier}")
            def selected():
                selection = listing.curselection()
                if selection:
                    identifier = rows[selection[0]][0]
                    dialog.destroy()
                    self._enter_demo_result(identifier)
            ttk.Button(dialog, text="Registrar resultado demo", command=selected).pack(pady=8)
        threading.Thread(target=load, daemon=True, name="iqai-list-hypotheses").start()

    def _enter_demo_result(self, hypothesis):
        if not hypothesis:
            return
        outcome = simpledialog.askstring("Resultado demo", "Resultado: favorable, desfavorable, empate o indeterminado", parent=self.root)
        if not outcome:
            return
        note = simpledialog.askstring("Resultado demo", "Nota (sin información personal):", parent=self.root) or ""
        def save():
            try:
                store = LabStore(Path(__file__).resolve().parents[1] / "lab.sqlite3")
                try:
                    store.manual_result(hypothesis.strip(), outcome.strip().lower(), note)
                finally:
                    store.close()
            except Exception:
                logger.exception("No se pudo guardar el resultado demo")
                self._ui_tasks.put(lambda: messagebox.showerror("Resultado demo", "No se pudo guardar. Revisa el registro.", parent=self.root))
            else:
                self._ui_tasks.put(lambda: messagebox.showinfo("Resultado demo", "Resultado manual guardado.", parent=self.root))
        threading.Thread(target=save, daemon=True, name="iqai-demo-result").start()

    def _collect_sample(self):
        try:
            from .evidence_collection import open_collector
        except ImportError:
            from evidence_collection import open_collector
        open_collector(self.root, self._latest_frame_bytes, self._latest_frame_at)

    def _start_observation_lab(self):
        if self._lab_thread and self._lab_thread.is_alive():
            messagebox.showinfo('Laboratorio', 'Ya existe una sesión experimental activa.', parent=self.root)
            return
        with self._session_lock:
            session = self._canonical_session
        if not session or not self.manual_region or not self.receiver_enabled:
            messagebox.showinfo('Laboratorio', 'Inicia la captura, espera el análisis y selecciona una región manual del gráfico.', parent=self.root)
            return
        if not messagebox.askyesno('Privacidad', '¿Confirmas que la región manual contiene solo gráfico y no incluye saldo, operaciones ni datos personales? Se guardarán recortes locales.', parent=self.root):
            return
        duration = simpledialog.askinteger('Laboratorio', 'Duración en segundos (1–600):', minvalue=1, maxvalue=600, parent=self.root)
        if duration is None: return
        interval = simpledialog.askinteger('Laboratorio', 'Intervalo en segundos (5–600):', minvalue=5, maxvalue=600, parent=self.root)
        if interval is None: return
        horizon = simpledialog.askinteger('Laboratorio', 'Horizonte en segundos (1–60):', initialvalue=30, minvalue=1, maxvalue=60, parent=self.root)
        if horizon is None: return
        region = tuple(self.manual_region)
        stop = self._lab_stop = threading.Event()
        self.lab_status_var.set('Laboratorio: iniciando…')
        def worker():
            try:
                try:
                    from .observation_lab import ObservationLab
                except ImportError:
                    from observation_lab import ObservationLab
                lab = ObservationLab(LAB_FILE)
                run = None
                try:
                    started, monotonic = time.time(), time.monotonic()
                    generation = self._analysis_generation
                    run = lab.start(session, started, duration, interval, horizon, region, generation=generation)
                    self._ui_tasks.put(lambda: messagebox.showinfo('Laboratorio', f'Experimento iniciado: {run}', parent=self.root))
                    previous = None
                    while not stop.is_set():
                        now = time.time()
                        if abs((now-started)-(time.monotonic()-monotonic)) > 2:
                            logger.warning('Laboratorio detenido por discontinuidad del reloj')
                            self._ui_tasks.put(lambda: self.lab_status_var.set('Laboratorio: detenido por reloj'))
                            break
                        with self._session_lock:
                            compatible = self._canonical_session == session and self._analysis_generation == generation
                            snapshot = self._lab_snapshot if compatible and self.receiver_enabled and self.manual_region == region else None
                            analysed = tuple(self._analysed_history) if compatible and self.receiver_enabled and self.manual_region == region else ()
                        active = lab.tick(run, now, snapshot, analysed)
                        progress = lab.progress(run)
                        if progress != previous:
                            total, decisions, outcomes = progress
                            text = f'Laboratorio: ventanas {decisions}/{total} · posteriores {outcomes}/{total}'
                            self._ui_tasks.put(lambda text=text: self.lab_status_var.set(text))
                            previous = progress
                        if not active:
                            self._ui_tasks.put(lambda: self.lab_status_var.set('Laboratorio: finalizado'))
                            return
                        stop.wait(.1)
                finally:
                    if run:
                        lab.stop(run, time.time())
                        if stop.is_set():
                            self._ui_tasks.put(lambda: self.lab_status_var.set('Laboratorio: detenido'))
                    lab.close()
            except Exception:
                logger.exception('Falló el laboratorio de observación')
                self._ui_tasks.put(lambda: self.lab_status_var.set('Laboratorio: error'))
                self._ui_tasks.put(lambda: messagebox.showerror('Laboratorio', 'Error del experimento; revisa el registro.', parent=self.root))
        self._lab_thread = threading.Thread(target=worker, daemon=True, name='iqai-observation-lab')
        self._lab_thread.start()

    def _stop_observation_lab(self):
        if self._lab_stop:
            self._lab_stop.set()

    def _review_lab(self):
        try:
            from .evidence_review import open_review
        except ImportError:
            from evidence_review import open_review
        open_review(self.root, LAB_FILE)

    def _select_region(self):
        if not self.preview_image:
            messagebox.showinfo("Región", "Espera a recibir una imagen.", parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Arrastra un rectángulo sobre el gráfico")
        # Keep this frame frozen in the selector while the live preview continues.
        photo = self.preview_image
        w, h = photo.width(), photo.height()
        canvas = tk.Canvas(dialog, width=w, height=h, highlightthickness=0)
        canvas.pack()
        canvas.image = photo
        canvas.create_image(0, 0, image=photo, anchor="nw")
        rect = canvas.create_rectangle(0, 0, 0, 0, outline="#4ba3ff", width=2)
        anchor = []
        def drag(event):
            if anchor:
                canvas.coords(rect, *anchor, max(0,min(w,event.x)), max(0,min(h,event.y)))
        def begin(event):
            anchor[:] = [event.x, event.y]
            drag(event)
        def save(box):
            try:
                tmp = ROI_FILE.with_suffix(".tmp")
                tmp.write_text(json.dumps(box), encoding="utf-8")
                tmp.replace(ROI_FILE)
            except OSError as exc:
                messagebox.showerror("Región", str(exc), parent=dialog)
                return
            if box != self.manual_region and self.manual_calibration is not None:
                self.manual_calibration = None
                self.market_var.set('Calibración no disponible · región del gráfico modificada.')
            self.manual_region = box
            self._analysis_generation += 1
            self._latest_analysis = None
            self._reset_analysis("Esperando una lectura con la nueva región.")
            dialog.destroy()
        def finish(event):
            drag(event)
            a,b,c,d = canvas.coords(rect)
            box = (min(a,c)/w,min(b,d)/h,max(a,c)/w,max(b,d)/h)
            if valid_region(box):
                save(box)
        canvas.bind("<ButtonPress-1>", begin)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", finish)
        ttk.Button(dialog, text="Usar región automática", command=lambda: save(None)).pack()

    def _clear_preview(self, text, clear_tab=False):
        self.preview_image = None
        self.preview.configure(image="", text=text)
        if clear_tab:
            self.tab_var.set("Pestaña: —")

    def _reset_analysis(self, message):
        self.ideas.current = None
        self.trend_var.set("Esperando una imagen…")
        self.candles_var.set("Aún no detectadas")
        self.momentum_var.set("—")
        self.volatility_var.set("—")
        self.scenario_var.set(message)
        self.analysis_meta_var.set("Sin precios OCR ni probabilidades.")
        self.patterns_var.set("Patrones: sin datos recientes")

    def _render_analysis(self, result):
        tracking_reason = result.get('tracking', {}).get('reason')
        if self.manual_calibration is not None and tracking_reason in (
                'Cambio de pestaña o instrumento posible', 'Cambio de resolución o zoom posible', 'Región modificada'):
            self.manual_calibration = None
            self.market_var.set('Calibración no disponible · ' + tracking_reason + '.')
        self.trend_var.set(result["trend"])
        self.momentum_var.set(result["momentum"])
        self.volatility_var.set(result["volatility"])
        if result["candles"]:
            arrows = ["↑" if c["direction"] == "alcista" else "↓" for c in result["candles"]]
            self.candles_var.set("   ".join(arrows))
        else:
            self.candles_var.set("No reconocidas con suficiente evidencia")
        report = interpret(result)
        self.ideas.observe(report)
        self.scenario_var.set(f"Hipótesis no validada: {report['state']} · {report['reason']}\n" + " ".join(report["evidence"]))
        self.analysis_meta_var.set(
            f"Lectura {result['quality']} · {result['reason']} Sin precios ni probabilidades."
        )
        candidates = [p for p in result.get("patterns", []) if p["estado"] == "candidato"]
        self.patterns_var.set("Patrones candidatos: " + ("; ".join(
            f"{p['id']} ({p['evidencia']})" for p in candidates[:3]) if candidates else "ninguno verificable"))
        if "tracking" in result:
            self.tracking_var.set(f"Seguimiento: {result['tracking']['status']} · {result['tracking']['reason']}\n"
                                  f"Observaciones: {result.get('observation_count', '—')} · indeterminados: {result.get('indeterminate_count', '—')}")

    def _show_history(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Hipótesis demo · sesión actual")
        output = tk.Text(dialog, width=80, height=24, wrap="word", background="#1a2530", foreground="#e9f0f5")
        output.pack(fill="both", expand=True)
        for item in reversed(self.ideas.items):
            output.insert("end", f"{item['timestamp']}  {item['state']}  {item['id'][:8]}\n"
                f"{item['reason']} {' '.join(item['evidence'])}\n"
                f"Factores contrarios: {', '.join(item['contrary']) or 'ninguno identificado'}.\n"
                f"Invalidación: {item['invalidation']} Calidad visual: {item['quality']}. "
                f"Motor: {item['version']}.\n\n")
        if not self.ideas.items:
            output.insert("end", "Todavía no hay observaciones.")
        output.configure(state="disabled")

    def _prepare_worker(self):
        while not self._analysis_stop.is_set():
            settings = self._view_settings
            try:
                item = self.server.frame_queue.get(timeout=0.05)
            except queue.Empty:
                continue
            self._prepare_one(item, settings)

    def _prepare_one(self, item, settings):
        frame, title, received = item
        size, analysis, generation = settings
        started = time.perf_counter()
        try:
            with Image.open(io.BytesIO(frame)) as source:
                source.load()
                decoded_ms = (time.perf_counter() - started) * 1000
                source.thumbnail(size, Image.Resampling.LANCZOS)
                view = draw_analysis_overlay(source, analysis) if analysis else source.copy()
            error = None
        except Exception as exc:
            view, decoded_ms, error = None, 0.0, str(exc)
        result = (view, frame, title, received, decoded_ms, generation, error, item if hasattr(item, 'frame_id') else None)
        if self._replace_latest(self._prepared, result):
            self._preview_drops += 1
            if self._preview_drops % 25 == 1:
                logger.warning("Vista saturada: %s imágenes sustituidas", self._preview_drops)

    def _render_frame(self, prepared):
        view, frame, title, received, self._decode_ms, generation, error, receipt = prepared
        if generation != self._analysis_generation:
            return
        if error:
            raise ValueError(error)
        render_started = time.perf_counter()
        with self._session_lock:
            session = self._canonical_session
        self._schedule_analysis(frame, receipt, session)
        self._latest_frame_at = received
        self._latest_frame_bytes = frame
        with self._session_lock:
            self._lab_snapshot = (frame, received, self._canonical_session, receipt, generation)
        if self._ocr_enabled and self._ocr_region and time.monotonic()-self._ocr_last_schedule >= 1:
            with self._session_lock:
                session = self._canonical_session
                context = self.market_context
            if session:
                self._ocr_last_schedule = time.monotonic()
                self._replace_latest(self._ocr_queue, (frame, received, self._ocr_region, context, session, generation))
        self.preview_image = ImageTk.PhotoImage(view)
        self.preview.configure(image=self.preview_image, text="")
        self.tab_var.set(f"Pestaña: {title or 'Chrome'}")
        self.frame_count += 1
        self.last_frame_var.set(
            f"Última imagen: {time.strftime('%H:%M:%S')} · #{self.frame_count}"
        )
        self._last_render_processing_ms = (time.perf_counter() - render_started) * 1000

        self._latency_ms = max(0, (time.time() - received) * 1000)

    def _replace_latest(self, target_queue, item):
        try:
            target_queue.put_nowait(item)
        except queue.Full:
            try:
                target_queue.get_nowait()
            except queue.Empty:
                target_queue.put_nowait(item)
                return False
            target_queue.put_nowait(item)
            return True
        return False

    def _schedule_analysis(self, frame_bytes, receipt=None, session=None):
        now = time.monotonic()
        if (self._last_analysis_submitted_at is not None and
                now - self._last_analysis_submitted_at < ANALYSIS_INTERVAL_SECONDS):
            return
        self._last_analysis_submitted_at = now
        self._replace_latest(
            self._analysis_queue, (frame_bytes, self._analysis_generation, receipt, session) if receipt else (frame_bytes, self._analysis_generation)
        )

    def _analysis_worker(self):
        tracker = CandleTracker()
        store = None
        session = None
        current_generation = None
        previous_idea = None
        try:
            store = LabStore(LAB_FILE)
        except Exception:
            logger.exception("No se pudo abrir la memoria experimental")
        while not self._analysis_stop.is_set():
            try:
                work = self._analysis_queue.get(timeout=0.1)
                frame_bytes, generation = work[:2]
                receipt, queued_session = work[2:] if len(work) == 4 else (None, None)
            except queue.Empty:
                continue
            if self._analysis_stop.is_set():
                break
            try:
                with Image.open(io.BytesIO(frame_bytes)) as source:
                    result = analyze_chart(source, self.manual_region)
                if generation != current_generation:
                    tracker = CandleTracker()
                    current_generation = generation
                    previous_idea = None
                    with self._session_lock:
                        context = self.market_context
                        session = self._canonical_session
                        if session is None and store and generation == self._analysis_generation and self.receiver_enabled:
                            session = store.start_session(source='pestaña Chrome', instrument=context.instrument or None,
                                                          timeframe=context.timeframe or None, market=context.market,
                                                          product=context.product or None)
                            self._canonical_session = session
                title = self.server.snapshot()["capture_title"]
                tracking = tracker.update(result, title)
                result["tracking"] = tracking
                result["market_context"] = context.to_dict()
                result["calibration"] = {"status": "indeterminado", "reason": "Eje y etiquetas no verificados."}
                with self._session_lock:
                    if store and session and session == self._canonical_session and (queued_session is None or queued_session == session) and generation == self._analysis_generation and self.receiver_enabled:
                        identity = (receipt.frame_id, receipt.sha256, receipt.received, generation, session) if receipt else None
                        observation = store.record(session, result, tracking, title,
                                                   timeframe=context.timeframe or None,
                                                   instrument=context.instrument or None, frame_identity=identity)
                        report = interpret(result)
                        interpretation = store.record_interpretation(session, observation, report)
                        if report["state"] in {"ALZA", "BAJA"} and report["state"] != previous_idea:
                            store.create_hypothesis(session, observation, report, interpretation)
                        previous_idea = report["state"]
                        store.expire_due()
                        result["observation_count"], result["indeterminate_count"] = store.counts()
                        if receipt:
                            if self._analysed_history:
                                previous = self._analysed_history[-1]
                                if (previous[2], previous[4]) != (session, generation):
                                    self._analysed_history.clear()
                            self._analysed_snapshot = (frame_bytes, receipt.received, session, receipt, generation, interpretation, time.time())
                            self._analysed_history.append(self._analysed_snapshot)
                result['_source_received_at'] = receipt.received if receipt else None
                self._replace_latest(self._analysis_results, (result, None, generation))
            except Exception as exc:
                logger.exception("Falló el análisis visual en segundo plano")
                self._replace_latest(self._analysis_results, (None, str(exc), generation))
        if store:
            store.close()

    def _apply_latest_analysis(self):
        latest = None
        try:
            while True:
                latest = self._analysis_results.get_nowait()
        except queue.Empty:
            pass
        if latest is None:
            return
        result, error, generation = latest
        if generation != self._analysis_generation or not self.receiver_enabled:
            return
        if error:
            self._latest_analysis = None
            self.trend_var.set("Análisis no disponible")
            self.candles_var.set("No detectadas")
            self.momentum_var.set("—")
            self.volatility_var.set("—")
            self.scenario_var.set(f"ESPERAR: no se pudo analizar la imagen ({error}).")
            self.patterns_var.set("Patrones: sin datos recientes")
            self.analysis_meta_var.set("Calidad visual desconocida · análisis no disponible.")
            return
        received = result.get('_source_received_at')
        if received is not None and not 0 <= time.time() - received <= FRAME_STALE_SECONDS:
            self._latest_analysis = None
            self._reset_analysis('DATOS INSUFICIENTES · análisis obsoleto.')
            return
        self._latest_analysis = result
        self._render_analysis(result)

    def _update_effective_fps(self, state, now):
        elapsed = now - self._fps_last_at
        if elapsed < 1.0:
            return
        if elapsed >= 1.0:
            received = state["frames_received_total"]
            self._receive_fps = max(0, received - self._fps_last_count) / elapsed
            self._display_fps = max(0, self.frame_count - self._display_fps_last_count) / elapsed
            self._fps_last_count = received
            self._display_fps_last_count = self.frame_count
            self._fps_last_at = now

        last_frame_at = state["last_jpeg_at"]
        age_ms = max(0.0, (time.time() - last_frame_at) * 1000) if last_frame_at else None
        age_text = f"{age_ms:.0f} ms" if age_ms is not None else "--"
        self.fps_var.set(
            f"Recibidos {self._receive_fps:.1f} FPS | Mostrados {self._display_fps:.1f} FPS | "
            f"descartados {state['frames_dropped_total'] + self._preview_drops} | "
            f"proc RX/UI {state['last_receive_processing_ms']:.1f}/{self._last_render_processing_ms:.1f} ms | "
            f"JPEG {self._decode_ms:.1f} ms | RX→vista {self._latency_ms:.0f} ms | edad {age_text}"
        )

    def _discard_pending_frames(self):
        while True:
            try:
                self.server.frame_queue.get_nowait()
            except queue.Empty:
                return

    def start_receiver(self):
        with self._session_lock:
            self._canonical_session = None
            self._analysis_generation += 1
            self.receiver_enabled = True
        self.ideas = IdeaHistory()
        self._discard_pending_frames()
        self.server.update_state(receiver_enabled=True, stop_requested=False, capture_state="idle",
                                 capture_title="", capture_error="", last_frame_at=None, last_jpeg_at=None)
        self._apply_capture_config()
        self._last_analysis_submitted_at = None
        self._latest_analysis = None
        self._discard_analysis_frames()
        self.frame_count = 0
        state = self.server.snapshot()
        self._fps_last_count = state["frames_received_total"]
        self._fps_last_at = time.monotonic()
        self._display_fps_last_count = self.frame_count
        self._receive_fps = 0.0
        self._display_fps = 0.0
        self._last_render_processing_ms = 0.0
        self.fps_var.set(
            f"Recibidos 0.0 FPS | Mostrados 0.0 FPS | descartados {state['frames_dropped_total']} | "
            "proc RX/UI 0/0 ms | antiguedad --"
        )
        self.last_frame_var.set("Última imagen: ninguna")
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self._clear_preview("Receptor activo. Pulsa el icono de la extensión\nen la pestaña que quieres observar.",
                            clear_tab=True)
        self._reset_analysis("ESPERAR: esperando la primera imagen.")
        self.status_var.set("Esperando a la extensión de Chrome…")

    def stop_receiver(self):
        with self._session_lock:
            self._canonical_session = None
            self._ocr_enabled = False
            self._analysis_generation += 1
            self.receiver_enabled = False
        self._ocr_enabled = False
        self._ocr_region = None
        self._ocr_session = None
        self.ocr_var.set("OCR detenido · selecciona región nuevamente")
        self._discard_analysis_frames()
        self._latest_analysis = None
        self.server.update_state(receiver_enabled=False, stop_requested=True,
                                 capture_state="stopped", capture_error="", last_jpeg_at=None)
        self._discard_pending_frames()
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self._clear_preview("Captura detenida. Inicia el receptor para volver a capturar.", clear_tab=True)
        self._reset_analysis("ESPERAR: captura detenida.")
        self.status_var.set("Receptor detenido. La extensión cerrará el flujo.")
        self.status_dot.itemconfigure(self.dot_id, fill=self.colors["red"])

    def _poll_receiver(self):
        try:
            while not self._ui_tasks.empty():
                self._ui_tasks.get_nowait()()
            self._poll_receiver_cycle()
        except Exception as exc:
            logger.exception("Falló el ciclo de actualización de la vista previa")
            self.server.update_state(
                capture_state="error",
                capture_error=f"No se pudo actualizar la vista previa: {exc}",
            )
            self.status_var.set(f"Error al actualizar la vista previa: {exc}")
        finally:
            if not self._closing:
                try:
                    self._poll_after_id = self.root.after(UI_POLL_INTERVAL_MS, self._poll_receiver)
                except tk.TclError:
                    logger.debug("La ventana se cerró antes de programar el siguiente ciclo")

    def _poll_receiver_cycle(self):
        self._apply_latest_analysis()
        if self._latest_analysis:
            received = self._latest_analysis.get('_source_received_at')
            if received is not None and not 0 <= time.time() - received <= FRAME_STALE_SECONDS:
                self._latest_analysis = None
                self._reset_analysis('DATOS INSUFICIENTES · análisis obsoleto.')
        try:
            reading = self._ocr_results.get_nowait()
            if '_session' not in reading or (self._ocr_enabled and reading['_session'] == self._canonical_session and reading['_generation'] == self._analysis_generation):
                if reading['state'] == 'observado_no_verificado': self._ocr_accepted += 1
                else: self._ocr_rejected += 1
                self.ocr_var.set(f"OCR {reading['state']} ? {reading.get('text', 'precio desconocido')} ? confianza {reading.get('confidence', '?')} ? aceptadas {self._ocr_accepted} / rechazadas {self._ocr_rejected}")
        except queue.Empty:
            pass
        self._view_settings = ((max(320, self.preview.winfo_width() - 24),
                                max(240, self.preview.winfo_height() - 24)),
                               self._latest_analysis if self.overlay_var.get() else None,
                               self._analysis_generation)
        try:
            latest = self._prepared.get_nowait()
        except queue.Empty:
            latest = None
        capture = self.server.snapshot()
        if (latest and self.receiver_enabled and capture["capture_state"] == "active"
                and time.time() - latest[3] < FRAME_STALE_SECONDS):
            try:
                self._render_frame(latest)
            except Exception as exc:
                logger.exception("No se pudo mostrar el frame recibido")
                self.server.update_state(capture_state="error", capture_error=f"No se pudo mostrar la imagen: {exc}")

        state = self.server.snapshot()
        self._update_effective_fps(state, time.monotonic())
        capture_state = state["capture_state"]
        title = state["capture_title"]
        last_frame = state["last_frame_at"]
        fresh = bool(last_frame and time.time() - last_frame <= FRAME_STALE_SECONDS)

        if not state["receiver_enabled"]:
            status = "Receptor detenido."
        elif capture_state == "tab_closed":
            status = f"Pestaña cerrada: {title or 'la pestaña capturada'}."
            self._clear_preview(status)
        elif capture_state == "error":
            status = f"Error de captura: {state['capture_error'] or 'error desconocido'}"
            self._clear_preview(status)
        elif capture_state == "stopped":
            status = "Captura detenida desde Chrome."
            self._clear_preview(status, clear_tab=True)
        elif capture_state in {"active", "disconnected"} and fresh:
            status = "Conectado · recibiendo imágenes de la pestaña."
        elif (capture_state in {"active", "disconnected"} and state["last_control_at"]
              and time.time() - state["last_control_at"] <= 3):
            status = "Stream conectado - sin frames nuevos del video."
            self._clear_preview(status)
        elif capture_state in {"active", "disconnected"}:
            status = "Conexión perdida · esperando nuevos frames."
            self._clear_preview(status)
            self.server.update_state(capture_state="disconnected")
        else:
            status = "Receptor activo · pulsa el icono de la extensión."

        dot_color = (self.colors["green"] if fresh and state["receiver_enabled"] else
                     self.colors["orange"] if state["receiver_enabled"] else self.colors["red"])
        self.status_dot.itemconfigure(self.dot_id, fill=dot_color)
        if status != self._last_status:
            if not fresh or capture_state != "active":
                self._latest_analysis = None
                self._analysis_generation += 1
                self._reset_analysis("DATOS INSUFICIENTES · esperando imágenes recientes.")
            self.status_var.set(status)
            self._last_status = status

    def _discard_analysis_frames(self):
        for pending in (self._analysis_queue, self._analysis_results):
            while True:
                try:
                    pending.get_nowait()
                except queue.Empty:
                    break

    def on_close(self):
        self._closing = True
        if self._poll_after_id is not None:
            self.root.after_cancel(self._poll_after_id)
            self._poll_after_id = None
        self._close_floating_scanner()
        self._stop_observation_lab()
        if self._lab_thread:
            self._lab_thread.join(timeout=3)
        self._analysis_stop.set()
        self.server.update_state(receiver_enabled=False, stop_requested=True)
        self.server.shutdown()
        self.server.server_close()
        self.root.destroy()
