"""SQLite storage for unverified experimental observations."""
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from uuid import uuid4
try:
    from .temporal import select_reference
except ImportError:
    from temporal import select_reference


def utcnow():
    return datetime.now(timezone.utc).isoformat()

class LabStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=3)
        self.db.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS engine_versions (version TEXT PRIMARY KEY, description TEXT);
        CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, started_at TEXT NOT NULL, source TEXT, instrument TEXT, timeframe TEXT);
        CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), observed_at TEXT NOT NULL, instrument TEXT, timeframe TEXT, quality TEXT, tracking TEXT, data_json TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS candles (observation_id TEXT NOT NULL REFERENCES observations(id), candle_id TEXT NOT NULL, closure TEXT, data_json TEXT NOT NULL, PRIMARY KEY(observation_id,candle_id));
        CREATE TABLE IF NOT EXISTS pattern_events (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), candle_id TEXT NOT NULL, pattern_id TEXT NOT NULL, rule_version TEXT NOT NULL, observed_at TEXT NOT NULL, status TEXT, data_json TEXT NOT NULL, UNIQUE(session_id,candle_id,pattern_id,rule_version));
        CREATE TABLE IF NOT EXISTS hypotheses (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), observation_id TEXT NOT NULL REFERENCES observations(id), created_at TEXT NOT NULL, direction TEXT NOT NULL, engine_version TEXT NOT NULL, data_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS evaluations (id TEXT PRIMARY KEY, hypothesis_id TEXT NOT NULL REFERENCES hypotheses(id), horizon_seconds INTEGER, due_at TEXT, evaluated_at TEXT, kind TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT, UNIQUE(hypothesis_id,horizon_seconds,kind));
        CREATE TABLE IF NOT EXISTS experimental_references (id TEXT PRIMARY KEY, session_id TEXT NOT NULL, instrument TEXT NOT NULL, timestamp TEXT NOT NULL, clock_source TEXT NOT NULL, status TEXT NOT NULL, verification TEXT NOT NULL, price REAL NOT NULL, source TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS interpretations (id TEXT PRIMARY KEY, observation_id TEXT NOT NULL REFERENCES observations(id), session_id TEXT NOT NULL REFERENCES sessions(id), created_at TEXT NOT NULL, rule_version TEXT NOT NULL, data_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS hypothesis_interpretations (hypothesis_id TEXT PRIMARY KEY REFERENCES hypotheses(id), interpretation_id TEXT NOT NULL REFERENCES interpretations(id));
        CREATE TABLE IF NOT EXISTS reference_availability (reference_id TEXT PRIMARY KEY REFERENCES experimental_references(id), available_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS verified_evidence (id TEXT PRIMARY KEY, reference_id TEXT NOT NULL UNIQUE REFERENCES experimental_references(id), verified_at TEXT NOT NULL, method TEXT NOT NULL, reviewer TEXT NOT NULL, provenance TEXT NOT NULL, price REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS corrections (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id), entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, created_at TEXT NOT NULL, author TEXT NOT NULL, reason TEXT NOT NULL, corrected_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS experiment_trials (id TEXT PRIMARY KEY, hypothesis_id TEXT NOT NULL UNIQUE REFERENCES hypotheses(id), interpretation_id TEXT NOT NULL UNIQUE REFERENCES interpretations(id), initial_reference_id TEXT REFERENCES experimental_references(id), registered_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS experiment_outcomes (trial_id TEXT PRIMARY KEY REFERENCES experiment_trials(id), evaluated_at TEXT NOT NULL, movement TEXT NOT NULL, final_reference_id TEXT REFERENCES experimental_references(id), reason TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS observation_frame_links (observation_id TEXT PRIMARY KEY REFERENCES observations(id), frame_id TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL, received REAL NOT NULL, generation INTEGER NOT NULL, session_id TEXT NOT NULL REFERENCES sessions(id));
        ''')
        columns = {row[1] for row in self.db.execute('PRAGMA table_info(sessions)')}
        for column in ('market', 'product'):
            if column not in columns:
                self.db.execute(f'ALTER TABLE sessions ADD COLUMN {column} TEXT')
        self.db.execute('INSERT OR IGNORE INTO engine_versions VALUES (?,?)', ('visual-demo-0.1','Observación visual experimental'))
        self.db.commit()

    def start_session(self, source='', instrument=None, timeframe=None, market=None, product=None):
        sid=uuid4().hex
        self.db.execute('INSERT INTO sessions (id,started_at,source,instrument,timeframe,market,product) VALUES (?,?,?,?,?,?,?)',
                        (sid,utcnow(),source,instrument,timeframe,market,product))
        self.db.commit()
        return sid

    def record(self, session, result, tracking, title='', timeframe=None, instrument=None, frame_identity=None):
        self._check_context(session, instrument, timeframe)
        oid=uuid4().hex; now=utcnow()
        data=json.dumps(result,ensure_ascii=False)
        with self.db:
            self.db.execute('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,0)',
                (oid,session,now,instrument,timeframe,result.get('quality'),tracking['status'],data))
            if frame_identity is not None:
                frame_id, digest, received, generation, frame_session = frame_identity
                if frame_session != session:
                    raise ValueError('Frame y sesión incompatibles')
                self.db.execute('INSERT INTO observation_frame_links VALUES (?,?,?,?,?,?)',
                                (oid,frame_id,digest,received,generation,session))
            for c in tracking['candles']:
                self.db.execute('INSERT INTO candles VALUES (?,?,?,?)',(oid,c['id'],c.get('closure'),json.dumps(c,ensure_ascii=False)))
            if tracking['candles']:
                cid=tracking['candles'][-1]['id']
                for p in result.get('patterns',[]):
                    if p['estado'] == 'candidato':
                        self.db.execute('INSERT OR IGNORE INTO pattern_events VALUES (?,?,?,?,?,?,?,?)',
                            (uuid4().hex,session,cid,p['id'],p['version'],now,p['estado'],json.dumps(p,ensure_ascii=False)))
        return oid

    def _check_context(self, session, instrument=None, timeframe=None):
        row = self.db.execute('SELECT instrument,timeframe FROM sessions WHERE id=?', (session,)).fetchone()
        if row is None or (instrument and row[0] != instrument) or (timeframe and row[1] != timeframe):
            raise ValueError('Sesión o contexto incompatibles')

    def record_interpretation(self, session, observation, report):
        row = self.db.execute('SELECT session_id FROM observations WHERE id=?', (observation,)).fetchone()
        if not row or row[0] != session or not report.get('version'):
            raise ValueError('Observación o versión incompatibles')
        iid = uuid4().hex
        with self.db:
            self.db.execute('INSERT INTO interpretations VALUES (?,?,?,?,?,?)',
                            (iid, observation, session, utcnow(), report['version'], json.dumps(report, ensure_ascii=False)))
        return iid

    def create_hypothesis(self, session, observation, report, interpretation=None):
        row = self.db.execute('SELECT session_id FROM observations WHERE id=?', (observation,)).fetchone()
        if not row or row[0] != session:
            raise ValueError('Observación y sesión incompatibles')
        if interpretation is not None:
            row = self.db.execute('SELECT session_id,observation_id FROM interpretations WHERE id=?', (interpretation,)).fetchone()
            if row != (session, observation):
                raise ValueError('Interpretación incompatible')
        hid=uuid4().hex; now=datetime.now(timezone.utc)
        with self.db:
            self.db.execute('INSERT INTO hypotheses VALUES (?,?,?,?,?,?,?)',
                (hid,session,observation,now.isoformat(),report['state'],report['version'],json.dumps(report,ensure_ascii=False)))
            if interpretation is not None:
                self.db.execute('INSERT INTO hypothesis_interpretations VALUES (?,?)', (hid, interpretation))
            for horizon in (30,60):
                self.db.execute('INSERT INTO evaluations VALUES (?,?,?,?,?,?,?,?)',
                    (uuid4().hex,hid,horizon,(now+timedelta(seconds=horizon)).isoformat(),None,'visual','PENDIENTE',None))
        return hid

    def expire_due(self):
        with self.db:
            self.db.execute("UPDATE evaluations SET outcome='INDETERMINADO',evaluated_at=?,reason=? WHERE kind='visual' AND outcome='PENDIENTE' AND due_at<=?",
                (utcnow(),'No hay escala y correspondencia de precio verificadas.',utcnow()))

    def manual_result(self, hypothesis, outcome, note):
        if outcome not in ('favorable','desfavorable','empate','indeterminado'):
            raise ValueError('Resultado demo inválido')
        with self.db:
            self.db.execute('INSERT INTO evaluations VALUES (?,?,?,?,?,?,?,?)',
                (uuid4().hex,hypothesis,None,None,utcnow(),'demo_manual',outcome,note))

    def add_reference(self, session, instrument, timestamp, price, source, clock_source='recepcion_utc_local'):
        import math
        stamp = datetime.fromisoformat(timestamp)
        if not session or not instrument or not source or stamp.tzinfo is None or not math.isfinite(price) or price <= 0:
            raise ValueError('Referencia incompleta')
        if clock_source not in ('captura_utc_verificada', 'recepcion_utc_local'):
            raise ValueError('Reloj inválido')
        self._check_context(session, instrument)
        rid = uuid4().hex
        with self.db:
            self.db.execute('INSERT INTO experimental_references VALUES (?,?,?,?,?,?,?,?,?)',
                (rid,session,instrument,timestamp,clock_source,'aceptado','no_verificado',price,source))
            self.db.execute('INSERT INTO reference_availability VALUES (?,?)', (rid, utcnow()))
        return rid

    def verify_reference(self, reference_id, method, reviewer, provenance, observed_price):
        """Record an explicit independent review; never infer it from an OCR or hypothesis."""
        if method not in ('revision_manual_independiente', 'fixture_sintetico') or not reviewer.strip() or not provenance.strip():
            raise ValueError('Se requiere procedencia y revisión independiente explícita')
        row = self.db.execute('SELECT price FROM experimental_references WHERE id=?', (reference_id,)).fetchone()
        if row is None or row[0] != observed_price:
            raise ValueError('La evidencia no coincide con la referencia')
        with self.db:
            self.db.execute('INSERT INTO verified_evidence VALUES (?,?,?,?,?,?,?)',
                            (uuid4().hex, reference_id, utcnow(), method, reviewer.strip(), provenance.strip(), observed_price))
            self.db.execute("UPDATE experimental_references SET verification='verificado' WHERE id=?", (reference_id,))

    def correct(self, session, entity_type, entity_id, corrected, author, reason):
        tables = {'observation': 'observations', 'hypothesis': 'hypotheses', 'interpretation': 'interpretations', 'reference': 'experimental_references'}
        if entity_type not in tables or not author.strip() or not reason.strip() or not isinstance(corrected, dict) or not corrected:
            raise ValueError('Corrección incompleta')
        row = self.db.execute(f'SELECT session_id FROM {tables[entity_type]} WHERE id=?', (entity_id,)).fetchone()
        if not row or row[0] != session:
            raise ValueError('Corrección incompatible con la sesión')
        cid = uuid4().hex
        with self.db:
            self.db.execute('INSERT INTO corrections VALUES (?,?,?,?,?,?,?,?)',
                            (cid, session, entity_type, entity_id, utcnow(), author.strip(), reason.strip(), json.dumps(corrected, ensure_ascii=False)))
        return cid

    def evaluate_experiment(self, hypothesis_id, instrument, horizon, now, tolerance=1.0):
        if horizon not in (30,60) or now.tzinfo is None:
            raise ValueError('Horizonte o reloj inválido')
        row = self.db.execute('SELECT session_id,created_at,direction FROM hypotheses WHERE id=?',(hypothesis_id,)).fetchone()
        if not row: raise ValueError('Hipótesis inexistente')
        session, created, direction = row
        start = datetime.fromisoformat(created)
        try:
            self._check_context(session, instrument)
        except ValueError:
            return {'status':'INDETERMINADO', 'reason':'Instrumento incompatible con la sesion.'}
        target = start + timedelta(seconds=horizon)
        if now < target: return {'status':'pendiente','reason':'Horizonte no alcanzado'}
        existing = self.db.execute(
            "SELECT outcome, reason, evaluated_at FROM evaluations WHERE hypothesis_id=? AND horizon_seconds=? AND kind='visual_provisional'",
            (hypothesis_id, horizon)).fetchone()
        if existing and (not existing[2] or datetime.fromisoformat(existing[2]) > now):
            return {'status':'INDETERMINADO', 'reason':'La evaluacion almacenada aun no estaba disponible.'}
        if existing and direction not in ('ALZA', 'BAJA') and existing[0] in ('FAVORABLE', 'DESFAVORABLE', 'EMPATE'):
            return {'status':'INDETERMINADO', 'reason':'Resultado historico incompatible con una abstencion; se conserva para auditoria.'}
        if existing:
            return {'status': existing[0], 'reason': existing[1]}
        reason = 'Referencia inicial o posterior no disponible o no comparable'
        outcome = 'INDETERMINADO'
        if direction in ('ESPERAR', 'ESPERA'):
            outcome, reason = 'ABSTENCION', 'La hipotesis se abstuvo.'
        elif direction in ('ALZA', 'BAJA'):
            columns = ('id','session_id','instrument','timestamp','clock_source','status','verification','price','source','available_at','verified_at')
            refs = [dict(zip(columns, r)) for r in self.db.execute(
                'SELECT r.*, a.available_at, e.verified_at FROM experimental_references r '
                'JOIN reference_availability a ON a.reference_id=r.id '
                'JOIN verified_evidence e ON e.reference_id=r.id '
                'WHERE r.session_id=? AND r.instrument=?', (session, instrument))]
            eligible = []
            for ref in refs:
                try:
                    available = datetime.fromisoformat(ref['available_at'])
                    verified = datetime.fromisoformat(ref['verified_at'])
                    if available.tzinfo is not None and verified.tzinfo is not None and available <= now and verified <= now:
                        eligible.append(ref)
                except (TypeError, ValueError):
                    continue
            initial_refs = [ref for ref in eligible if datetime.fromisoformat(ref['available_at']) <= start]
            first = select_reference(initial_refs, start, session, instrument, tolerance, available_at=start, allow_local=True)
            later = select_reference(eligible, target, session, instrument, tolerance, available_at=now, allow_local=True)
            if first['status'] == 'disponible' and later['status'] == 'disponible':
                a, b = first['reading'], later['reading']
                if a['clock_source'] == b['clock_source'] and a['source'] == b['source']:
                    delta = b['price'] - a['price']
                    outcome = 'EMPATE' if delta == 0 else ('FAVORABLE' if (delta > 0) == (direction == 'ALZA') else 'DESFAVORABLE')
                    reason = f"Movimiento visual provisional; referencias {a['id']} y {b['id']}; no es resultado contractual."
        if outcome == 'INDETERMINADO':
            return {'status': outcome, 'reason': reason}
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO evaluations VALUES (?,?,?,?,?,?,?,?)',
                (uuid4().hex,hypothesis_id,horizon,target.isoformat(),now.isoformat(),'visual_provisional',outcome,reason))
            stored = self.db.execute(
                "SELECT outcome, reason FROM evaluations WHERE hypothesis_id=? AND horizon_seconds=? AND kind='visual_provisional'",
                (hypothesis_id, horizon)).fetchone()
        return {'status':stored[0], 'reason':stored[1]}

    def register_trial(self, interpretation_id, initial_reference_id=None):
        """Freeze a recent interpretation before any 30-second outcome exists."""
        row = self.db.execute('SELECT i.session_id,i.observation_id,i.created_at,i.rule_version,i.data_json,o.observed_at,s.instrument FROM interpretations i JOIN observations o ON o.id=i.observation_id JOIN sessions s ON s.id=i.session_id WHERE i.id=? AND o.session_id=i.session_id', (interpretation_id,)).fetchone()
        if not row:
            raise ValueError('Interpretación inexistente o incompatible')
        session, observation, interpreted_at, version, data, observed_at, instrument = row
        now = datetime.fromisoformat(utcnow())
        for stamp in (observed_at, interpreted_at):
            age = (now - datetime.fromisoformat(stamp)).total_seconds()
            if not 0 <= age <= 5:
                raise ValueError('Observación o interpretación futura u obsoleta')
        report = json.loads(data)
        direction = {'ALZA':'ALZA', 'BAJA':'BAJA', 'ESPERAR':'ESPERA', 'DATOS INSUFICIENTES':'INDETERMINADO'}.get(report.get('state'))
        if direction is None:
            raise ValueError('Estado de interpretación desconocido')
        if direction in ('ALZA', 'BAJA'):
            ref = self.db.execute('SELECT r.session_id,r.instrument,r.timestamp,e.verified_at FROM experimental_references r JOIN verified_evidence e ON e.reference_id=r.id WHERE r.id=? AND r.verification=\'verificado\' AND r.status=\'aceptado\'', (initial_reference_id,)).fetchone()
            if not ref or ref[:2] != (session, instrument):
                raise ValueError('Referencia inicial no verificada o incompatible')
            age = (now - datetime.fromisoformat(ref[2])).total_seconds()
            if not 0 <= age <= 5 or datetime.fromisoformat(ref[3]) > now:
                raise ValueError('Referencia inicial futura, obsoleta o no disponible')
        elif initial_reference_id is not None:
            raise ValueError('La abstención no requiere referencia inicial')
        hid, trial = uuid4().hex, uuid4().hex
        with self.db:
            self.db.execute('INSERT INTO hypotheses VALUES (?,?,?,?,?,?,?)', (hid, session, observation, now.isoformat(), direction, version, data))
            self.db.execute('INSERT INTO hypothesis_interpretations VALUES (?,?)', (hid, interpretation_id))
            self.db.execute('INSERT INTO experiment_trials VALUES (?,?,?,?,?)', (trial, hid, interpretation_id, initial_reference_id, now.isoformat()))
        return trial

    def finish_trial(self, trial_id, final_reference_id=None, tolerance_seconds=1.0):
        if not 0 <= tolerance_seconds <= 5:
            raise ValueError('Tolerancia inválida')
        row = self.db.execute('SELECT t.registered_at,t.initial_reference_id,h.direction,h.session_id FROM experiment_trials t JOIN hypotheses h ON h.id=t.hypothesis_id WHERE t.id=?', (trial_id,)).fetchone()
        if not row:
            raise ValueError('Ensayo inexistente')
        registered, initial_id, direction, session = row
        now = datetime.fromisoformat(utcnow())
        target = datetime.fromisoformat(registered) + timedelta(seconds=30)
        if now < target:
            raise ValueError('Horizonte de 30 segundos no alcanzado')
        if self.db.execute('SELECT 1 FROM experiment_outcomes WHERE trial_id=?', (trial_id,)).fetchone():
            raise ValueError('El ensayo ya tiene resultado')
        movement, reason, accepted_final = 'INDETERMINADO', 'No existe referencia final comparable verificada.', None
        if direction == 'ESPERA':
            movement, reason = 'ESPERA', 'Abstención registrada antes del horizonte.'
        elif direction == 'INDETERMINADO':
            reason = 'La interpretación inicial era indeterminada.'
        elif final_reference_id:
            initial = self.db.execute('SELECT instrument,price,source,clock_source FROM experimental_references WHERE id=?', (initial_id,)).fetchone()
            final = self.db.execute('SELECT r.instrument,r.price,r.source,r.clock_source,r.timestamp,e.verified_at,r.session_id FROM experimental_references r JOIN verified_evidence e ON e.reference_id=r.id WHERE r.id=? AND r.verification=\'verificado\' AND r.status=\'aceptado\'', (final_reference_id,)).fetchone()
            if initial and final and final[0] == initial[0] and final[2:4] == initial[2:4] and final[6] == session:
                stamp, verified = datetime.fromisoformat(final[4]), datetime.fromisoformat(final[5])
                if datetime.fromisoformat(registered) < stamp <= now and verified <= now and abs((stamp-target).total_seconds()) <= tolerance_seconds:
                    movement = 'ALZA' if final[1] > initial[1] else 'BAJA' if final[1] < initial[1] else 'EMPATE'
                    reason, accepted_final = 'Movimiento observado experimental; no es resultado contractual.', final_reference_id
        with self.db:
            self.db.execute('INSERT INTO experiment_outcomes VALUES (?,?,?,?,?)', (trial_id, now.isoformat(), movement, accepted_final, reason))
        return {'movement': movement, 'reason': reason}

    def counts(self):
        return (self.db.execute('SELECT COUNT(*) FROM observations').fetchone()[0],
                self.db.execute("SELECT COUNT(*) FROM evaluations WHERE outcome='INDETERMINADO'").fetchone()[0])

    def close(self): self.db.close()
