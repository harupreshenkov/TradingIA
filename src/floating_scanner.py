"""Compact presentation of existing state; no capture or analysis worker."""
import re
import textwrap
import tkinter as tk


COLORS = {'ALZA':'#34d399', 'BAJA':'#fb7185', 'ESPERAR':'#fbbf24',
          'DATOS INSUFICIENTES':'#a4afbd'}
BG = '#101820'


def compact_view(status, scenario, context, trend, momentum, patterns):
    """Extract only presentation text from the application's existing fields."""
    connected = status.strip().casefold().startswith('conectado')
    match = re.match(r'^Hipótesis no validada:\s*(ALZA|BAJA|ESPERAR|DATOS INSUFICIENTES)\s*·\s*([^\n]*)', scenario)
    if not connected:
        state, reason = 'DATOS INSUFICIENTES', 'Sin conexión o sin imágenes recientes.'
    elif match:
        state, reason = match.group(1), match.group(2)
    else:
        state = 'DATOS INSUFICIENTES'
        reason = 'Esperando un análisis reciente.'
    reason = textwrap.shorten(' '.join(reason.split()), width=78, placeholder='…')
    parts = [p.strip() for p in context.split('·')]
    instrument = parts[0] if parts and parts[0] != 'Instrumento desconocido' else ''
    horizon = parts[2].split('(')[0].strip() if len(parts) > 2 else ''
    market = ' · '.join(p for p in (instrument, horizon) if p) or 'Contexto no configurado'
    pattern = patterns.partition(':')[2].strip().split(';')[0].split('(')[0].strip()
    if not pattern or pattern in ('ninguno verificable', 'sin datos recientes', 'esperando imagen'):
        pattern = '—'
    if state == 'DATOS INSUFICIENTES':
        trend = momentum = pattern = '—'
    return {'state':state, 'reason':reason, 'connected':connected, 'market':market,
            'trend':textwrap.shorten(trend or '—',width=28,placeholder='…'),
            'momentum':textwrap.shorten(momentum or '—',width=28,placeholder='…'),
            'pattern':textwrap.shorten(pattern,width=28,placeholder='…')}


class FloatingScanner:
    def __init__(self, root, variables, on_close):
        self.variables = variables
        self.window = tk.Toplevel(root)
        self.window.title('TradingIA · Demo')
        scale = max(1.0, min(1.75, float(self.window.tk.call('tk','scaling')) / (96/72)))
        self.window.geometry(f'{round(280*scale)}x{round(330*scale)}')
        self.window.minsize(round(260*scale), round(310*scale))
        self.window.configure(background=BG)
        self.window.protocol('WM_DELETE_WINDOW', on_close)
        self.on_top = tk.BooleanVar(master=self.window, value=False)
        body = tk.Frame(self.window, background=BG, padx=13, pady=9)
        body.pack(fill='both', expand=True)
        header = tk.Frame(body, background=BG); header.pack(fill='x')
        tk.Label(header,text='TRADINGIA',bg=BG,fg='#e8eff6',font=('Segoe UI',10,'bold')).pack(side='left')
        self.connection_label = tk.Label(header,bg=BG,font=('Segoe UI',8))
        self.connection_label.pack(side='right')
        self.context_label = tk.Label(body,bg=BG,fg='#a7b7c6',font=('Segoe UI',9),anchor='w')
        self.context_label.pack(fill='x',pady=(2,2))
        self.state_label = tk.Label(body,bg=BG,font=('Segoe UI',15,'bold'),wraplength=250,justify='center')
        self.state_label.pack(fill='x',pady=(4,0))
        self.reason_label = tk.Label(body,bg=BG,fg='#cbd6df',font=('Segoe UI',9),wraplength=250,justify='center',height=2)
        self.reason_label.pack(fill='x')
        details = tk.Frame(body,bg='#1a2732',padx=9,pady=5); details.pack(fill='x',pady=(6,3))
        self.detail_labels = {}
        for row,(label,key) in enumerate((('Tendencia','trend'),('Momentum','momentum'),('Patrón','pattern'))):
            tk.Label(details,text=label,bg='#1a2732',fg='#94a6b5',font=('Segoe UI',8),anchor='w').grid(row=row,column=0,sticky='w')
            value = tk.Label(details,bg='#1a2732',fg='#eef3f6',font=('Segoe UI',8),anchor='e')
            value.grid(row=row,column=1,sticky='e'); self.detail_labels[key]=value
        details.columnconfigure(1,weight=1)
        tk.Checkbutton(body,text='Siempre visible',variable=self.on_top,command=self._set_top,
                       bg=BG,fg='#d6e0e9',selectcolor=BG,activebackground=BG,activeforeground='white',
                       font=('Segoe UI',8)).pack(anchor='w')
        tk.Label(body,text='EXPERIMENTAL · OBSERVACIÓN DEMO',bg=BG,fg='#9aabb8',
                 font=('Segoe UI',7,'bold')).pack(anchor='w',side='bottom')
        self._traces = []
        for name in ('status','scenario','context','trend','momentum','patterns'):
            variable = self.variables[name]
            self._traces.append((variable, variable.trace_add('write', self._refresh)))
        self._refresh()

    def _refresh(self, *_):
        view = compact_view(*(self.variables[n].get() for n in ('status','scenario','context','trend','momentum','patterns')))
        self.connection_label.configure(text='● Conectado' if view['connected'] else '● Sin datos',
                                        fg='#34d399' if view['connected'] else '#a4afbd')
        self.context_label.configure(text=view['market'])
        self.state_label.configure(text=view['state'],fg=COLORS[view['state']])
        self.reason_label.configure(text=view['reason'])
        for key,label in self.detail_labels.items(): label.configure(text=view[key])

    def _set_top(self):
        self.window.attributes('-topmost', self.on_top.get())

    def close(self):
        for variable, token in self._traces:
            variable.trace_remove('write', token)
        self._traces.clear()
        self.window.destroy()
