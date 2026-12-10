"""Colección experimental de recortes aprobados manualmente."""
import csv
import io
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk

ROOT = Path(__file__).resolve().parents[1] / 'research' / 'benchmarks' / 'real_private'
FIELDS = ['sample_id','file','label_status','manual_price','reviewer','source','instrument','timeframe','product','received_at_utc','time_source','width','height','conditions','notes']
NUMBER = re.compile(r'^\d{1,8}[.,]\d{2,8}$')


def save_sample(crop, status, price, received_at, root=ROOT):
    if status not in ('verified', 'ambiguous', 'illegible'):
        raise ValueError('Selecciona un estado de lectura.')
    price = price.strip()
    if status == 'verified' and not NUMBER.fullmatch(price):
        raise ValueError('Introduce el precio decimal exactamente como aparece.')
    if status != 'verified' and price:
        raise ValueError('Las muestras ambiguas o ilegibles no llevan precio.')
    if crop.width < 2 or crop.height < 2:
        raise ValueError('Selecciona un recorte válido.')
    root = Path(root)
    images = root / 'images'
    images.mkdir(parents=True, exist_ok=True)
    label_file = root / 'labels.csv'
    if label_file.exists():
        with label_file.open(encoding='utf-8', newline='') as f:
            if next(csv.reader(f), None) != FIELDS:
                raise ValueError('El formato de labels.csv no coincide; no se modificó.')
    sample_id = uuid.uuid4().hex
    image_path = images / (sample_id + '.png')
    row = dict.fromkeys(FIELDS, '')
    row.update(sample_id=sample_id, file='images/' + image_path.name, label_status=status,
               manual_price=price, source='IQ Option demo; recorte aprobado manualmente',
               time_source='recepcion_local' if received_at else 'unknown',
               received_at_utc=datetime.fromtimestamp(received_at, timezone.utc).isoformat() if received_at else '',
               width=str(crop.width), height=str(crop.height))
    try:
        with image_path.open('xb') as f:
            crop.save(f, format='PNG')
        with label_file.open('a', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            if f.tell() == 0:
                writer.writeheader()
            writer.writerow(row)
    except Exception:
        image_path.unlink(missing_ok=True)
        raise
    return sample_id


def sample_count(root=ROOT):
    path = Path(root) / 'labels.csv'
    if not path.exists():
        return 0
    with path.open(encoding='utf-8', newline='') as f:
        return sum(1 for _ in csv.DictReader(f))


def open_collector(parent, frame_bytes, received_at):
    if not frame_bytes:
        messagebox.showinfo('Muestras', 'Espera a recibir una imagen.', parent=parent)
        return
    with Image.open(io.BytesIO(frame_bytes)) as source:
        frame = source.convert('RGB')
    dialog = tk.Toplevel(parent)
    dialog.title('Muestra demo: selecciona solo la etiqueta de precio')
    # Cubrir la interfaz principal evita que una lectura OCR previa sesgue la etiqueta.
    dialog.attributes('-fullscreen', True)
    shown = frame.copy()
    shown.thumbnail((1000, 500))
    photo = ImageTk.PhotoImage(shown, master=dialog)
    canvas = tk.Canvas(dialog, width=shown.width, height=shown.height, highlightthickness=0)
    canvas.pack()
    canvas.create_image(0, 0, image=photo, anchor='nw')
    canvas.image = photo
    rectangle = canvas.create_rectangle(0, 0, 0, 0, outline='yellow', width=2)
    anchor, selection = [], []
    def begin(event):
        anchor[:] = [max(0, min(shown.width, event.x)), max(0, min(shown.height, event.y))]
    def drag(event):
        if anchor:
            canvas.coords(rectangle, *anchor, max(0, min(shown.width, event.x)), max(0, min(shown.height, event.y)))
    def end(event):
        if not anchor:
            return
        drag(event)
        a, b, c, d = canvas.coords(rectangle)
        box = (int(min(a,c)*frame.width/shown.width), int(min(b,d)*frame.height/shown.height),
               int(max(a,c)*frame.width/shown.width), int(max(b,d)*frame.height/shown.height))
        if box[2]-box[0] < 2 or box[3]-box[1] < 2:
            return
        selection[:] = [frame.crop(box)]
        thumb = selection[0].copy()
        thumb.thumbnail((700, 120))
        preview.image = ImageTk.PhotoImage(thumb, master=dialog)
        preview.configure(image=preview.image, text='')
        approved.set(False)
    canvas.bind('<ButtonPress-1>', begin)
    canvas.bind('<B1-Motion>', drag)
    canvas.bind('<ButtonRelease-1>', end)
    ttk.Label(dialog, text='Revisa el recorte: excluye balances, operaciones y datos personales.').pack()
    preview = ttk.Label(dialog, text='Arrastra para seleccionar la etiqueta')
    preview.pack()
    fields = ttk.Frame(dialog)
    fields.pack()
    status, price, approved = tk.StringVar(value='verified'), tk.StringVar(), tk.BooleanVar(value=False)
    ttk.Label(fields, text='Lectura manual:').pack(side='left')
    ttk.Entry(fields, textvariable=price, width=18).pack(side='left')
    ttk.Combobox(fields, textvariable=status, values=('verified', 'ambiguous', 'illegible'), state='readonly', width=12).pack(side='left')
    ttk.Checkbutton(dialog, text='Confirmo que el recorte no contiene información privada', variable=approved).pack()
    count = tk.StringVar(value=f'Muestras guardadas: {sample_count()}')
    ttk.Label(dialog, textvariable=count).pack()
    def save():
        if not selection or not approved.get():
            messagebox.showerror('Muestras', 'Selecciona y revisa el recorte antes de aprobarlo.', parent=dialog)
            return
        try:
            sample_id = save_sample(selection[0], status.get(), price.get(), received_at)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Muestras', str(exc), parent=dialog)
            return
        selection.clear()
        approved.set(False)
        price.set('')
        preview.configure(image='', text='Selecciona otro recorte')
        count.set(f'Muestras guardadas: {sample_count()}')
        messagebox.showinfo('Muestra guardada', f'Identificador: {sample_id}', parent=dialog)
    ttk.Button(dialog, text='Guardar muestra', command=save).pack()
    ttk.Button(dialog, text='Cerrar', command=dialog.destroy).pack()
