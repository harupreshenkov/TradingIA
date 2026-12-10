"""Select independently verified, comparable observations without interpolation."""
from datetime import datetime, timezone


def select_reference(readings, target_utc, session_id, instrument, tolerance_seconds=1.0, available_at=None, allow_local=False):
    if not session_id or not instrument or tolerance_seconds < 0:
        return {'status':'indeterminado','reason':'Sesión, instrumento o tolerancia inválidos.'}
    if target_utc.tzinfo is None or (available_at is not None and available_at.tzinfo is None):
        return {'status':'indeterminado','reason':'Se requieren timestamps UTC explícitos.'}
    candidates=[]
    for r in readings:
        if r.get('session_id') != session_id or r.get('instrument') != instrument:
            continue
        if r.get('verification') != 'verificado' or r.get('status') != 'aceptado':
            continue
        if r.get('clock_source') not in ({'captura_utc_verificada', 'recepcion_utc_local'} if allow_local else {'captura_utc_verificada'}):
            continue
        try:
            timestamp = datetime.fromisoformat(r['timestamp'])
        except (KeyError, ValueError, TypeError):
            continue
        if timestamp.tzinfo is None or (available_at and timestamp > available_at):
            continue
        delta = abs((timestamp-target_utc).total_seconds())
        if delta <= tolerance_seconds:
            candidates.append((delta,timestamp,r))
    if not candidates:
        return {'status':'indeterminado','reason':'No existe referencia verificada comparable dentro de la tolerancia.'}
    candidates.sort(key=lambda x:(x[0],x[1]))
    return {'status':'disponible','reading':candidates[0][2],'difference_seconds':candidates[0][0]}
