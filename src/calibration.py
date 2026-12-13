"""Experimental linear price-axis calibration from manual labels.

Normalized y is measured over the full captured image, with 0 at the top
and 1 at the bottom. The legacy default also accepts pixel coordinates.
"""
import math


def calibrate(labels, max_error, scale='linear', coordinate_space='auto'):
    """Fit price = slope * y + intercept; residual tolerance is in price units."""
    try:
        tolerance = float(max_error)
        points = [(float(y), float(price)) for y, price in labels]
    except (TypeError, ValueError, OverflowError):
        return {'status': 'indeterminado', 'reason': 'Etiquetas o tolerancia inválidas.'}
    if (scale != 'linear' or coordinate_space not in ('auto', 'normalized', 'pixels')
            or len(points) < 3 or not math.isfinite(tolerance) or tolerance <= 0):
        return {'status': 'indeterminado', 'reason': 'Se requieren tres etiquetas y tolerancia positiva para eje lineal.'}
    if any(not math.isfinite(y) or not math.isfinite(price) or price <= 0 for y, price in points):
        return {'status': 'indeterminado', 'reason': 'Etiqueta no válida.'}
    if coordinate_space == 'auto':
        coordinate_space = 'normalized' if all(0 <= y <= 1 for y, _ in points) else 'pixels'
    if any(y < 0 or (coordinate_space == 'normalized' and y > 1) for y, _ in points):
        return {'status': 'indeterminado', 'reason': 'Coordenada vertical fuera del intervalo permitido.'}
    positions = sorted(y for y, _ in points)
    minimum_span = .01 if coordinate_space == 'normalized' else 1.0
    minimum_spacing = .001 if coordinate_space == 'normalized' else .01
    if (positions[-1] - positions[0] + 1e-12 < minimum_span
            or any(b - a + 1e-12 < minimum_spacing for a, b in zip(positions, positions[1:]))):
        return {'status': 'indeterminado', 'reason': 'Etiquetas repetidas o sin separación vertical suficiente.'}
    ordered_prices = [price for _, price in sorted(points)]
    if any(a <= b for a, b in zip(ordered_prices, ordered_prices[1:])):
        return {'status': 'indeterminado', 'reason': 'Las etiquetas no siguen la orientación descendente del eje.'}
    try:
        ym = math.fsum(y for y, _ in points) / len(points)
        pm = math.fsum(price for _, price in points) / len(points)
        denominator = math.fsum((y - ym) ** 2 for y, _ in points)
        if not math.isfinite(denominator) or denominator <= 0:
            raise ValueError('dispersión inválida')
        slope = math.fsum((y - ym) * (price - pm) for y, price in points) / denominator
        intercept = pm - slope * ym
        error = max(abs(slope * y + intercept - price) for y, price in points)
    except (ValueError, OverflowError, ZeroDivisionError):
        return {'status': 'indeterminado', 'reason': 'Escala numéricamente inválida.'}
    if not all(math.isfinite(value) for value in (slope, intercept, error)) or slope >= 0 or error > tolerance:
        return {'status': 'indeterminado', 'reason': 'Escala inconsistente o error excesivo.', 'max_error': error}
    return {'status': 'experimental', 'slope': slope, 'intercept': intercept,
            'max_error': error, 'observations': len(points), 'coordinate_space': coordinate_space,
            'source': 'etiquetas proporcionadas manualmente', 'price_type': 'estimado'}


def estimate_price(calibration, y):
    """Convert a position to an estimated price without extrapolating off-image."""
    try:
        y = float(y)
        if (calibration['status'] != 'experimental' or calibration['coordinate_space'] not in ('normalized', 'pixels')
                or not math.isfinite(calibration['slope']) or calibration['slope'] >= 0
                or not math.isfinite(calibration['intercept']) or not math.isfinite(y) or y < 0):
            raise ValueError
        if calibration['coordinate_space'] == 'normalized' and y > 1:
            raise ValueError
        price = calibration['slope'] * y + calibration['intercept']
        if not math.isfinite(price) or price <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError):
        return {'status': 'indeterminado', 'reason': 'Posición o calibración inválida.'}
    return {'status': 'experimental', 'price_type': 'estimado', 'value': price}


def estimate_position(calibration, price):
    """Convert an estimated price to a vertical position in the same units."""
    try:
        price = float(price)
        if (calibration['status'] != 'experimental' or calibration['coordinate_space'] not in ('normalized', 'pixels')
                or not math.isfinite(calibration['slope']) or calibration['slope'] >= 0
                or not math.isfinite(calibration['intercept']) or not math.isfinite(price) or price <= 0):
            raise ValueError
        y = (price - calibration['intercept']) / calibration['slope']
        if not math.isfinite(y) or y < 0 or (calibration['coordinate_space'] == 'normalized' and y > 1):
            raise ValueError
    except (KeyError, TypeError, ValueError, OverflowError, ZeroDivisionError):
        return {'status': 'indeterminado', 'reason': 'Precio o calibración inválida.'}
    return {'status': 'experimental', 'position_type': 'estimado', 'value': y,
            'coordinate_space': calibration['coordinate_space']}
