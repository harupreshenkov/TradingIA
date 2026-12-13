"""Blind local review; the reviewer interface never queries decisions."""
import hashlib
import io
import re
import sqlite3
import time
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk

try:
    from .observation_lab import PRIVATE_ROOT
    from .evidence_integrity import check_evidence, ensure_schema
except ImportError:
    from observation_lab import PRIVATE_ROOT
    from evidence_integrity import check_evidence, ensure_schema

NUMBER = re.compile(r'^\d{1,8}[.,]\d{2,8}$')


class BlindReview:
    def __init__(self, db_path, root=PRIVATE_ROOT):
        self.db = sqlite3.connect(db_path, timeout=3)
        self.db.execute('PRAGMA foreign_keys=ON')
        ensure_schema(self.db)
        self.root = Path(root).resolve()

    def runs(self):
        return self.db.execute('SELECT id FROM observation_runs ORDER BY started,id').fetchall()

    def groups(self, run):
        rows = self.db.execute('''SELECT e.id,e.file,r.status FROM window_evidence e
            JOIN observation_windows w ON w.id=e.window_id
            LEFT JOIN evidence_reviews r ON r.evidence_id=e.id
            WHERE w.run_id=? AND e.file IS NOT NULL ORDER BY e.id''', (run,)).fetchall()
        groups, missing = {}, 0
        for eid, relative, status in rows:
            data, reason = check_evidence(self.db, self.root, eid, record=True)
            if reason:
                missing += 1
                continue
            path = (self.root / relative).resolve()
            digest = hashlib.sha256(data).hexdigest()
            item = groups.setdefault(digest, {'path':path, 'data':data, 'all':[], 'pending':[]})
            item['all'].append(eid)
            if status is None:
                item['pending'].append(eid)
        return groups, len(rows), sum(status is not None for _,_,status in rows), missing

    def annotate(self, run, digest, status, price, reviewer):
        if status not in ('legible','ambiguo','ilegible','privada') or not reviewer.strip():
            raise ValueError('Indica un estado y un seudónimo.')
        price = price.strip()
        if (status == 'legible' and not NUMBER.fullmatch(price)) or (status != 'legible' and price):
            raise ValueError('Solo una imagen legible admite un precio decimal completo.')
        groups, _, _, _ = self.groups(run)
        group = groups.get(digest)
        if not group or not group['pending']:
            raise ValueError('El recorte cambió o ya fue revisado; actualiza la lista.')
        with self.db:
            for eid in group['pending']:
                self.db.execute('INSERT INTO evidence_reviews VALUES (?,?,?,?,?)',
                                (eid,time.time(),status,price or None,reviewer.strip()))
        return len(group['pending'])

    def close(self):
        self.db.close()


def open_review(parent, db_path):
    dialog = tk.Toplevel(parent)
    dialog.title('Revisión ciega de recortes')
    dialog.attributes('-fullscreen', True)
    review = BlindReview(db_path)
    runs = [r[0] for r in review.runs()]
    if not runs:
        review.close()
        dialog.destroy()
        messagebox.showinfo('Revisión', 'No hay experimentos.', parent=parent)
        return
    selected = tk.StringVar(value=f'Experimento {len(runs):03d}')
    box = ttk.Combobox(dialog, textvariable=selected, state='readonly', values=[f'Experimento {i+1:03d}' for i in range(len(runs))])
    box.pack()
    progress = tk.StringVar()
    ttk.Label(dialog, textvariable=progress).pack()
    area = ttk.Frame(dialog); area.pack(fill='both', expand=True)
    preview = tk.Canvas(area, background='#151b24', highlightthickness=0)
    scroll_x = ttk.Scrollbar(area, orient='horizontal', command=preview.xview)
    scroll_y = ttk.Scrollbar(area, orient='vertical', command=preview.yview)
    preview.configure(xscrollcommand=scroll_x.set, yscrollcommand=scroll_y.set)
    scroll_x.pack(side='bottom',fill='x'); scroll_y.pack(side='right',fill='y')
    preview.pack(side='left',fill='both',expand=True)
    row = ttk.Frame(dialog); row.pack()
    ttk.Label(row, text='Transcripción manual:').pack(side='left')
    price = tk.StringVar(); ttk.Entry(row,textvariable=price,width=16).pack(side='left')
    status = tk.StringVar(value='legible')
    ttk.Combobox(row,textvariable=status,values=('legible','ambiguo','ilegible','privada'),state='readonly',width=12).pack(side='left')
    reviewer = tk.StringVar()
    ttk.Label(row,text='Seudónimo:').pack(side='left')
    ttk.Entry(row,textvariable=reviewer,width=12).pack(side='left')
    state = {'run':None, 'digest':None}
    def refresh(*_):
        run = runs[box.current()]
        groups, total, done, missing = review.groups(run)
        pending = [(digest,item) for digest,item in sorted(groups.items()) if item['pending']]
        progress.set(f'Revisadas {done}/{total} evidencias · grupos pendientes {len(pending)} · integridad no válida o desconocida {missing}')
        state['run'] = run
        state['digest'] = None
        price.set('')
        preview.delete('all')
        if not pending:
            preview.create_text(20,20,anchor='nw',fill='white',text='No quedan recortes disponibles pendientes.')
            preview.image = None
            return
        digest,item = pending[0]
        with Image.open(io.BytesIO(item['data'])) as source:
            image = source.convert('RGB')
        image = image.resize((image.width*2,image.height*2),Image.Resampling.LANCZOS)
        preview.image = ImageTk.PhotoImage(image,master=dialog)
        preview.create_image(0,0,image=preview.image,anchor='nw')
        preview.configure(scrollregion=(0,0,image.width,image.height))
        state['digest'] = digest
    def save():
        try:
            if not state['digest']:
                return
            review.annotate(state['run'],state['digest'],status.get(),price.get(),reviewer.get())
            refresh()
        except (ValueError, OSError, sqlite3.Error) as exc:
            messagebox.showerror('Revisión',str(exc),parent=dialog)
    def close():
        review.close()
        dialog.destroy()
    ttk.Button(dialog,text='Guardar anotación',command=save).pack()
    ttk.Button(dialog,text='Cerrar',command=close).pack()
    dialog.protocol('WM_DELETE_WINDOW',close)
    box.bind('<<ComboboxSelected>>',refresh)
    box.current(len(runs)-1)
    refresh()
