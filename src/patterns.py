"""Experimental visual geometry rules. Ratios are research parameters, not probabilities."""

VERSION = "0.1.0"
RULES = {
    "doji": (3, "B/R ≤ 0.10", None),
    "peonza": (4, "B/R ≤ 0.35; U>B y D>B", None),
    "martillo": (5, "D≥2B; U≤B; B/R≤0.35", "descenso"),
    "hombre_colgado": (5, "D≥2B; U≤B; B/R≤0.35", "ascenso"),
    "martillo_invertido": (6, "U≥2B; D≤B; B/R≤0.35", "descenso"),
    "estrella_fugaz": (6, "U≥2B; D≤B; B/R≤0.35", "ascenso"),
    "marubozu_alcista": (4, "B/R≥0.90; color alcista", None),
    "marubozu_bajista": (5, "B/R≥0.90; color bajista", None),
    "envolvente_alcista": (6, "segundo cuerpo alcista cubre cuerpo bajista", "descenso"),
    "envolvente_bajista": (7, "segundo cuerpo bajista cubre cuerpo alcista", "ascenso"),
    "harami_alcista": (7, "cuerpo alcista pequeño dentro del bajista", "descenso"),
    "harami_bajista": (7, "cuerpo bajista pequeño dentro del alcista", "ascenso"),
}


def recognize(candles, index, quality="baja"):
    """Return all rule states for one candidate; y increases downward.

    A single screenshot cannot establish candle closure or true market trend.
    """
    results = []
    c = candles[index] if 0 <= index < len(candles) else None
    prev = candles[index-1] if c and index > 0 else None
    earlier = candles[max(0, index-5):max(0, index-1)] if c else []
    trend = "desconocida"
    if len(earlier) >= 3:
        centers = [(x["body_top"]+x["body_bottom"])/2 for x in earlier]
        move = centers[0]-centers[-1]
        typical = sorted(max(1, x["body_height"]) for x in earlier)[len(earlier)//2]
        if abs(move) >= typical:
            trend = "ascenso" if move > 0 else "descenso"
    for name, (page, rule, required) in RULES.items():
        state, match, evidence = "indeterminado", None, "Geometría insuficiente."
        if c and all(k in c for k in ("body_height", "range_height", "upper_wick", "lower_wick", "direction", "body_top", "body_bottom")):
            b, r, u, d = (c[k] for k in ("body_height", "range_height", "upper_wick", "lower_wick"))
            if r > 0 and b >= 0 and u >= 0 and d >= 0:
                small = b/r <= .35
                lower = small and b > 0 and d >= 2*b and u <= b
                upper = small and b > 0 and u >= 2*b and d <= b
                cond = {"doji": b/r <= .1, "peonza": small and u > b and d > b,
                        "martillo": lower, "hombre_colgado": lower,
                        "martillo_invertido": upper, "estrella_fugaz": upper,
                        "marubozu_alcista": b/r >= .9 and c["direction"] == "alcista",
                        "marubozu_bajista": b/r >= .9 and c["direction"] == "bajista"}
                if prev and all(k in prev for k in ("direction", "body_top", "body_bottom", "body_height")):
                    opposite = prev["direction"] != c["direction"]
                    outer = c["body_top"] <= prev["body_top"] and c["body_bottom"] >= prev["body_bottom"]
                    inner = c["body_top"] >= prev["body_top"] and c["body_bottom"] <= prev["body_bottom"] and b <= prev["body_height"]*.5
                    for direction in ("alcista", "bajista"):
                        cond["envolvente_"+direction] = opposite and c["direction"] == direction and outer
                        cond["harami_"+direction] = opposite and c["direction"] == direction and inner
                match = cond.get(name)
                evidence = f"B/R={b/r:.2f}, U={u}, D={d}, contexto visual={trend}."
                if match is False: state = "no detectado"
                elif match is True:
                    if required and trend == "desconocida": state = "indeterminado"
                    elif required and trend != required: state = "no detectado"
                    else: state = "candidato"  # cierre no verificable en esta captura
        results.append(dict(id=name, regla=rule, contexto=trend, evidencia=evidence,
                            calidad=quality, estado=state, version=VERSION,
                            fuente=f"atlas_v1:p{page}", limitacion="Cierre y OHLC no verificados visualmente."))
    return results
