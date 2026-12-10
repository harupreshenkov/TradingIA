"""Conservative, image-only observations for IQ Option chart screenshots.

This is a visual heuristic, not OCR or market data. It deliberately returns an
unknown / wait state when it cannot isolate enough candle-shaped pixels.
"""

from statistics import median

from PIL import Image

if __package__:
    from .vision import geometry
    from .patterns import recognize
else:
    from vision import geometry
    from patterns import recognize


def analyze_chart(image, manual_region=None):
    """Extract cautious observations from one PIL image; no prices/probabilities."""
    if not isinstance(image, Image.Image):
        raise TypeError("image debe ser una instancia PIL.Image.Image")
    size, region, candles = geometry(image, manual_region)
    recent = candles[-8:]
    result = {
        "recognized": region is not None and len(recent) >= 4,
        "region_mode": "manual" if manual_region else "automática",
        "all_candles": candles,
        "image_size": size,
        "region": region,
        "candles": recent,
        "trend": "Sin evidencia suficiente",
        "momentum": "Sin evidencia suficiente",
        "volatility": "Sin evidencia suficiente",
        "scenario": "ESPERAR: no se reconocen suficientes velas con esta imagen.",
        "quality": "baja",
        "patterns": [],
    }
    for candle in candles:
        candle["normalized"] = {
            "x": candle["x"] / size[0],
            "body_top": candle["body_top"] / size[1],
            "body_bottom": candle["body_bottom"] / size[1],
            "high": candle["high"] / size[1],
            "low": candle["low"] / size[1],
        }
        candle["closure"] = "desconocido"
    if not result["recognized"]:
        result["reason"] = "No se pudo verificar una secuencia regular de cuatro cuerpos en la región."
        return result

    centers = [(candle["body_top"] + candle["body_bottom"]) / 2 for candle in recent]
    body_sizes = [max(1, candle["body_height"]) for candle in recent]
    typical_body = median(body_sizes)
    net_up = centers[0] - centers[-1]
    directions = [candle["direction"] for candle in recent]
    recent_region_height = max(1, region[3] - region[1])
    threshold = max(typical_body * 0.75, recent_region_height * 0.012)
    if net_up > threshold:
        result["trend"] = "Alcista visual"
        trend_direction = "alcista"
    elif net_up < -threshold:
        result["trend"] = "Bajista visual"
        trend_direction = "bajista"
    else:
        result["trend"] = "Lateral / sin desplazamiento claro"
        trend_direction = None

    closes = [c["body_top"] if c["direction"] == "alcista" else c["body_bottom"]
              for c in recent[-5:]]
    close_move_up = closes[0] - closes[-1]
    momentum_threshold = max(typical_body * 0.8, recent_region_height * 0.01)
    if close_move_up > momentum_threshold:
        result["momentum"] = "Alcista observado"
        momentum_direction = "alcista"
    elif close_move_up < -momentum_threshold:
        result["momentum"] = "Bajista observado"
        momentum_direction = "bajista"
    else:
        result["momentum"] = "Débil / mixto"
        momentum_direction = None

    range_ratio = median(c["range_height"] for c in recent) / recent_region_height
    if range_ratio < 0.045:
        result["volatility"] = "Baja en las velas visibles"
    elif range_ratio < 0.11:
        result["volatility"] = "Moderada en las velas visibles"
    else:
        result["volatility"] = "Alta en las velas visibles"

    aligned = trend_direction and trend_direction == momentum_direction
    matching = sum(direction == trend_direction for direction in directions) if trend_direction else 0
    result["quality"] = "media" if len(recent) >= 5 and matching >= len(recent) * 0.6 else "baja"
    result["patterns"] = recognize(candles, len(candles)-1, result["quality"])
    if aligned and result["quality"] == "media":
        result["scenario"] = (
            f"Escenario visual: continuidad {trend_direction} posible si las siguientes velas confirman; "
            "no es una señal ni una predicción."
        )
    else:
        result["scenario"] = (
            "ESPERAR: tendencia y momentum no coinciden con claridad en las velas visibles."
        )
    result["reason"] = (
        f"{len(recent)} cuerpos de color compatibles; región {result['region_mode']}."
    )
    return result


def draw_analysis_overlay(image, analysis):
    """Return an annotated in-memory preview without changing the source frame."""
    from PIL import ImageDraw

    preview = image.convert("RGB").copy()
    sx = preview.width / max(1, analysis["image_size"][0])
    sy = preview.height / max(1, analysis["image_size"][1])
    if not analysis["region"]:
        return preview
    x0, y0, x1, y1 = analysis["region"]
    draw = ImageDraw.Draw(preview)
    draw.rectangle((x0 * sx, y0 * sy, x1 * sx, y1 * sy), outline="#4ba3ff", width=2)
    for candle in analysis.get("all_candles", analysis["candles"]):
        color = "#39d98a" if candle["direction"] == "alcista" else "#ff685b"
        x = candle["x"] * sx
        half = candle["width"] * sx / 2
        draw.line((x, candle["high"] * sy, x, candle["low"] * sy), fill=color)
        draw.rectangle((x - half, candle["body_top"] * sy, x + half,
                        candle["body_bottom"] * sy), outline=color, width=2)
    return preview
