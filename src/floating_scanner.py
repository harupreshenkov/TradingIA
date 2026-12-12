"""Compact view of existing Tk variables; no capture or analysis worker."""
import tkinter as tk
from tkinter import ttk


class FloatingScanner:
    def __init__(self, root, variables, on_close):
        self.window = tk.Toplevel(root)
        self.window.title('TradingIA · Observación demo')
        self.window.geometry('390x610')
        self.window.minsize(320, 350)
        self.window.protocol('WM_DELETE_WINDOW', on_close)
        self.on_top = tk.BooleanVar(master=self.window, value=False)
        body = ttk.Frame(self.window, padding=12)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='EXPERIMENTAL · OBSERVACIÓN DEMO', wraplength=340).pack(anchor='w')
        ttk.Checkbutton(body, text='Mantener siempre visible', variable=self.on_top,
                        command=self._set_top).pack(anchor='w', pady=(4, 6))
        canvas = tk.Canvas(body, highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y'); canvas.pack(side='left', fill='both', expand=True)
        content = ttk.Frame(canvas)
        window_id = canvas.create_window((0,0), window=content, anchor='nw')
        content.bind('<Configure>', lambda event: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda event: canvas.itemconfigure(window_id, width=event.width))
        fields = (
            ('Conexión', 'status'), ('Última imagen', 'last_frame'),
            ('Pestaña', 'tab'), ('Instrumento · modalidad · horizonte', 'context'),
            ('Interpretación experimental', 'scenario'), ('Tendencia', 'trend'),
            ('Momentum', 'momentum'), ('Velas · última al final', 'candles'),
            ('Patrones', 'patterns'), ('Calidad visual', 'quality'),
        )
        for label, name in fields:
            ttk.Label(content, text=label).pack(anchor='w', pady=(7,0))
            ttk.Label(content, textvariable=variables[name], wraplength=320,
                      justify='left').pack(anchor='w', fill='x')

    def _set_top(self):
        self.window.attributes('-topmost', self.on_top.get())

    def close(self):
        self.window.destroy()
