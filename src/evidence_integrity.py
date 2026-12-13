"""Check locally stored PNG evidence against its original digest."""
import hashlib
import io
import logging
import time
from pathlib import Path

from PIL import Image

logger = logging.getLogger('iqai.evidence')


def ensure_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS evidence_frame_links (
        evidence_id TEXT PRIMARY KEY REFERENCES window_evidence(id), frame_id TEXT NOT NULL,
        sha256 TEXT NOT NULL, received REAL NOT NULL, generation INTEGER NOT NULL,
        session_id TEXT NOT NULL REFERENCES sessions(id))''')
    db.execute('''CREATE TABLE IF NOT EXISTS evidence_png_hashes (
        evidence_id TEXT PRIMARY KEY REFERENCES evidence_frame_links(evidence_id),
        sha256 TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS evidence_integrity_events (
        id INTEGER PRIMARY KEY, evidence_id TEXT NOT NULL REFERENCES window_evidence(id),
        checked_at REAL NOT NULL, reason TEXT NOT NULL)''')
    db.execute("""CREATE TRIGGER IF NOT EXISTS protect_evidence_png_hash_update
        BEFORE UPDATE ON evidence_png_hashes BEGIN SELECT RAISE(ABORT,'immutable PNG hash'); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS protect_evidence_png_hash_delete
        BEFORE DELETE ON evidence_png_hashes BEGIN SELECT RAISE(ABORT,'immutable PNG hash'); END""")
    db.commit()


def check_evidence(db, root, evidence_id, record=False):
    """Return verified bytes or a reason. Historical evidence has unknown integrity."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_png_hashes'").fetchone():
        logger.warning('evidencia rechazada id=%s motivo=integridad desconocida', evidence_id)
        return None, 'integridad desconocida: falta hash original'
    row = db.execute('''SELECT e.file, h.sha256, f.session_id, r.session_id
        FROM window_evidence e
        JOIN observation_windows w ON w.id=e.window_id
        JOIN observation_runs r ON r.id=w.run_id
        LEFT JOIN evidence_frame_links f ON f.evidence_id=e.id
        LEFT JOIN evidence_png_hashes h ON h.evidence_id=e.id
        WHERE e.id=?''', (evidence_id,)).fetchone()
    reason = None
    data = None
    if not row:
        return None, 'evidencia inexistente'
    relative, expected, frame_session, run_session = row
    if not expected or not frame_session:
        reason = 'integridad desconocida: falta hash original o identidad del frame'
    elif frame_session != run_session:
        reason = 'sesión del frame incompatible'
    elif not relative:
        reason = 'archivo ausente'
    else:
        root = Path(root).resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            reason = 'ruta fuera del almacén de evidencias'
        else:
            try:
                data = path.read_bytes()
                with Image.open(io.BytesIO(data)) as image:
                    if image.format != 'PNG':
                        raise ValueError('formato no PNG')
                    image.verify()
                with Image.open(io.BytesIO(data)) as image:
                    image.load()
                if hashlib.sha256(data).hexdigest() != expected:
                    reason = 'hash del PNG distinto del original'
            except FileNotFoundError:
                reason = 'archivo ausente'
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                reason = 'archivo corrupto o inaccesible'
    if reason:
        logger.warning('evidencia rechazada id=%s motivo=%s', evidence_id, reason)
        if record:
            with db:
                db.execute('INSERT INTO evidence_integrity_events (evidence_id,checked_at,reason) VALUES (?,?,?)',
                           (evidence_id, time.time(), reason))
        return None, reason
    return data, None
