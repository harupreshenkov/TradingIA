"""Prospective, passive window enumeration with locally confined crop evidence."""
import io
import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PIL import Image

try:
    from .evidence_integrity import ensure_schema
except ImportError:
    from evidence_integrity import ensure_schema

MAX_BYTES = 20 * 1024 * 1024
MAX_WINDOWS = 120
PRIVATE_ROOT = Path(__file__).resolve().parents[1] / 'research' / 'benchmarks' / 'real_private' / 'observation_lab'


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


class ObservationLab:
    def __init__(self, db_path, evidence_root=PRIVATE_ROOT):
        self.db = sqlite3.connect(db_path, timeout=3)
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS observation_runs (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), started REAL NOT NULL, duration INTEGER NOT NULL, interval INTEGER NOT NULL, horizon INTEGER NOT NULL, region_json TEXT NOT NULL, state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS observation_windows (id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES observation_runs(id), ordinal INTEGER NOT NULL, scheduled REAL NOT NULL, UNIQUE(run_id, ordinal));
        CREATE TABLE IF NOT EXISTS window_decisions (window_id TEXT PRIMARY KEY REFERENCES observation_windows(id), recorded REAL NOT NULL, state TEXT NOT NULL, interpretation_id TEXT REFERENCES interpretations(id), frozen_json TEXT, reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS window_evidence (id TEXT PRIMARY KEY, window_id TEXT NOT NULL REFERENCES observation_windows(id), phase TEXT NOT NULL, recorded REAL NOT NULL, received REAL, file TEXT, reason TEXT NOT NULL, verification TEXT NOT NULL DEFAULT 'no_verificado', UNIQUE(window_id,phase));
        CREATE TABLE IF NOT EXISTS evidence_reviews (evidence_id TEXT PRIMARY KEY REFERENCES window_evidence(id), reviewed_at REAL NOT NULL, status TEXT NOT NULL, manual_price TEXT, reviewer TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS run_frame_generations (run_id TEXT PRIMARY KEY REFERENCES observation_runs(id), generation INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS evidence_frame_links (evidence_id TEXT PRIMARY KEY REFERENCES window_evidence(id), frame_id TEXT NOT NULL, sha256 TEXT NOT NULL, received REAL NOT NULL, generation INTEGER NOT NULL, session_id TEXT NOT NULL REFERENCES sessions(id));
        CREATE TRIGGER IF NOT EXISTS protect_window_decision_update BEFORE UPDATE ON window_decisions BEGIN SELECT RAISE(ABORT,'immutable decision'); END;
        CREATE TRIGGER IF NOT EXISTS protect_window_decision_delete BEFORE DELETE ON window_decisions BEGIN SELECT RAISE(ABORT,'immutable decision'); END;
        ''')
        ensure_schema(self.db)
        self.root = Path(evidence_root)

    def start(self, session, started, duration, interval, horizon, region, generation=None):
        if not (isinstance(duration, int) and isinstance(interval, int) and isinstance(horizon, int) and 1 <= duration <= 600 and 5 <= interval <= 600 and 1 <= horizon <= 60 and math.ceil(duration / interval) <= MAX_WINDOWS):
            raise ValueError('Límites: duración 1–600 s, intervalo 5–600 s, horizonte 1–60 s y máximo 120 ventanas.')
        if len(region) != 4 or not (0 <= region[0] < region[2] <= 1 and 0 <= region[1] < region[3] <= 1):
            raise ValueError('Se requiere una región aprobada válida.')
        if not self.db.execute('SELECT 1 FROM sessions WHERE id=?', (session,)).fetchone():
            raise ValueError('Sesión inexistente.')
        run = uuid4().hex
        with self.db:
            self.db.execute('INSERT INTO observation_runs VALUES (?,?,?,?,?,?,?,?)', (run, session, started, duration, interval, horizon, json.dumps(region), 'activo'))
            if generation is not None:
                self.db.execute('INSERT INTO run_frame_generations VALUES (?,?)', (run, generation))
            self.db.executemany('INSERT INTO observation_windows VALUES (?,?,?,?)', [(uuid4().hex, run, n, started+n*interval) for n in range(math.ceil(duration/interval))])
        return run

    def _evidence(self, run, window, phase, due, now, session, region, snapshot, reason=''):
        evidence_id = uuid4().hex
        received = None
        relative = None
        if not reason and now - due > 1:
            reason = 'ventana atendida tarde'
        if not reason and (not snapshot or snapshot[2] != session):
            reason = 'sin frame o sesión incompatible'
        if not reason:
            frame, received = snapshot[:2]
            receipt = snapshot[3] if len(snapshot) > 3 else None
            generation = snapshot[4] if len(snapshot) > 4 else None
            expected = self.db.execute('SELECT generation FROM run_frame_generations WHERE run_id=?', (run,)).fetchone()
            if not receipt or not expected or generation != expected[0] or receipt.data != frame or receipt.received != received or hashlib.sha256(frame).hexdigest() != receipt.sha256:
                reason = 'identidad de frame incompatible o desconocida'
            elif not 0 <= due-received <= 5:
                reason = 'frame futuro u obsoleto'
            else:
                try:
                    with Image.open(io.BytesIO(frame)) as image:
                        x1,y1,x2,y2 = region
                        crop = image.crop((int(x1*image.width),int(y1*image.height),int(x2*image.width),int(y2*image.height)))
                        data = io.BytesIO()
                        crop.save(data, 'PNG')
                    folder = self.root / run
                    folder.mkdir(parents=True, exist_ok=True)
                    used = sum(p.stat().st_size for p in folder.glob('*.png'))
                    if used + len(data.getvalue()) > MAX_BYTES:
                        reason = 'límite de almacenamiento alcanzado'
                    else:
                        path = folder / (evidence_id + '.png')
                        with path.open('xb') as f:
                            f.write(data.getvalue())
                        relative = run + '/' + path.name
                except (OSError, ValueError) as exc:
                    reason = 'error de recorte: ' + type(exc).__name__
        self.db.execute('INSERT INTO window_evidence VALUES (?,?,?,?,?,?,?,?)', (evidence_id,window,phase,now,received,relative,reason,'no_verificado'))
        if relative:
            self.db.execute('INSERT INTO evidence_frame_links VALUES (?,?,?,?,?,?)', (evidence_id,receipt.frame_id,receipt.sha256,received,generation,session))
            self.db.execute('INSERT INTO evidence_png_hashes VALUES (?,?)',
                            (evidence_id, hashlib.sha256(data.getvalue()).hexdigest()))
        return reason

    def tick(self, run, now, snapshot, analysed=None):
        row = self.db.execute('SELECT session_id,horizon,region_json,state,started,duration FROM observation_runs WHERE id=?', (run,)).fetchone()
        if not row or row[3] != 'activo':
            return False
        session, horizon, region_json, _, started, duration = row
        region = json.loads(region_json)
        windows = self.db.execute('SELECT id,scheduled FROM observation_windows WHERE run_id=? ORDER BY ordinal', (run,)).fetchall()
        with self.db:
            for window, due in windows:
                if now >= due and not self.db.execute('SELECT 1 FROM window_decisions WHERE window_id=?', (window,)).fetchone():
                    reason = ''
                    decision = None
                    if now - due > 1:
                        reason = 'ventana atendida tarde'
                    else:
                        candidates = self.db.execute('''SELECT i.id,i.data_json,i.created_at,
                            f.frame_id,f.sha256,f.received,f.generation,f.session_id
                            FROM interpretations i LEFT JOIN observation_frame_links f ON f.observation_id=i.observation_id
                            WHERE i.session_id=? AND i.created_at>=? AND i.created_at<=?
                            ORDER BY i.created_at DESC, i.rowid DESC''',
                            (session,iso(due-5),iso(due))).fetchall()
                        history = analysed or ()
                        if history and isinstance(history[0], bytes):
                            history = (history,)
                        expected = self.db.execute('SELECT generation FROM run_frame_generations WHERE run_id=?', (run,)).fetchone()
                        selected = None
                        reason = ('interpretación sin frame analizado disponible' if candidates
                                  else 'sin interpretación anterior y reciente')
                        for candidate in candidates:
                            if due - datetime.fromisoformat(candidate[2]).timestamp() > 5:
                                break
                            for item in history:
                                if len(item) < 7 or item[5] != candidate[0]:
                                    continue
                                frame, received, frame_session, receipt, generation, _, available = item
                                if not datetime.fromisoformat(candidate[2]).timestamp() <= available <= due:
                                    reason = 'análisis disponible después del corte o con reloj incompatible'
                                    continue
                                if frame_session != session or not expected or generation != expected[0]:
                                    reason = 'sesión o generación del frame incompatible'
                                    continue
                                if not 0 <= due - received <= 5:
                                    reason = 'frame futuro u obsoleto'
                                    continue
                                if (receipt and receipt.data == frame
                                        and receipt.received == received and hashlib.sha256(frame).hexdigest() == receipt.sha256
                                        and candidate[3:] == (receipt.frame_id, receipt.sha256, received, generation, frame_session)):
                                    decision, selected, reason = candidate, item, ''
                                    break
                                reason = 'identidad o hash del frame incompatible'
                            if decision:
                                break
                    evidence_reason = self._evidence(run,window,'inicial',due,now,session,region,selected if decision and not reason else None,reason)
                    if evidence_reason:
                        reason = evidence_reason
                    data = json.loads(decision[1]) if decision else {}
                    state = 'INDETERMINADO' if reason else data.get('state', 'INDETERMINADO')
                    self.db.execute('INSERT INTO window_decisions VALUES (?,?,?,?,?,?)', (window,now,state,decision[0] if decision else None,decision[1] if decision else None,reason))
                final_due = due+horizon
                if now >= final_due and not self.db.execute("SELECT 1 FROM window_evidence WHERE window_id=? AND phase='posterior'", (window,)).fetchone():
                    self._evidence(run,window,'posterior',final_due,now,session,region,snapshot)
            if now >= started+duration+horizon:
                self.db.execute("UPDATE observation_runs SET state='finalizado' WHERE id=?", (run,))
                return False
        return True

    def stop(self, run, now):
        row = self.db.execute('SELECT session_id,horizon,region_json,state FROM observation_runs WHERE id=?', (run,)).fetchone()
        if not row or row[3] != 'activo':
            return
        session,horizon,region_json,_ = row
        with self.db:
            for window, due in self.db.execute('SELECT id,scheduled FROM observation_windows WHERE run_id=?', (run,)).fetchall():
                self.db.execute("INSERT OR IGNORE INTO window_decisions VALUES (?,?,?,NULL,NULL,?)", (window,now,'AUSENCIA','experimento detenido'))
                for phase in ('inicial','posterior'):
                    if not self.db.execute('SELECT 1 FROM window_evidence WHERE window_id=? AND phase=?', (window,phase)).fetchone():
                        self._evidence(run,window,phase,due,now,session,json.loads(region_json),None,'experimento detenido')
            self.db.execute("UPDATE observation_runs SET state='detenido' WHERE id=?", (run,))

    def progress(self, run):
        return self.db.execute('''SELECT count(*),count(d.window_id),
            sum(CASE WHEN p.window_id IS NOT NULL THEN 1 ELSE 0 END)
            FROM observation_windows w LEFT JOIN window_decisions d ON d.window_id=w.id
            LEFT JOIN window_evidence p ON p.window_id=w.id AND p.phase='posterior'
            WHERE w.run_id=?''', (run,)).fetchone()

    def close(self):
        self.db.close()
