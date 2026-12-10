"""Descriptive evidence from one viewport. Y increases down the screen."""
from datetime import datetime, timezone
from statistics import median
from uuid import uuid4


def interpret(reading):
    # The last visible body can still change. A screenshot cannot confirm closure.
    series = reading["candles"][:-1]
    report = dict(state="DATOS INSUFICIENTES", evidence=[], contrary=[],
                  invalidation="Nueva región, escala o pérdida de continuidad visual.",
                  reason="Se requieren cinco cuerpos anteriores al de la derecha.",
                  quality=reading["quality"], version="visual-demo-0.1")
    if not reading["recognized"] or len(series) < 5:
        return report
    centers = [(c["body_top"] + c["body_bottom"])/2 for c in series]
    unit = max(1, median(c["body_height"] for c in series))
    total = (centers[0]-centers[-1])/unit
    recent = (centers[-3]-centers[-1])/unit
    support, resistance = max(c["low"] for c in series), min(c["high"] for c in series)
    report["evidence"] = [
        f"{len(series)} cuerpos previos. Desplazamiento general {total:+.1f} y reciente {recent:+.1f} cuerpos.",
        f"Extremos visibles en píxeles: superior {resistance}, inferior {support}.",
    ]
    report["state"] = "ESPERAR"
    if abs(total) < 1 or abs(recent) < .5:
        report["reason"] = "Desplazamiento pequeño respecto al cuerpo típico."
    elif total*recent < 0:
        report["reason"] = "Posible retroceso."
        report["contrary"].append("El movimiento reciente se opone al general.")
    elif reading["quality"] == "media":
        report["state"] = "ALZA" if total > 0 else "BAJA"
        report["reason"] = "El desplazamiento reciente y el general tienen la misma dirección."
        kind = "alcista" if total > 0 else "bajista"
        opposing = sum(c["direction"] != kind for c in series)
        if opposing:
            report["contrary"].append(f"{opposing} cuerpos de color contrario.")
        report["invalidation"] = "El desplazamiento reciente cambia de signo o la región deja de ser fiable."
    else:
        report["reason"] = "La lectura de los cuerpos es ambigua."
    return report


class IdeaHistory:
    def __init__(self):
        self.current = None
        self.items = []

    def observe(self, report):
        if self.current and self.current["state"] == report["state"]:
            return self.current
        self.current = dict(report, id=uuid4().hex, timestamp=datetime.now(timezone.utc).isoformat())
        self.items.append(self.current)
        del self.items[:-50]
        return self.current
