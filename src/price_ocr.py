"""Localized OCR of a user-selected price label, with conservative validation."""
import re
import math
import numpy as np

PRICE = re.compile(r'^\d{1,8}[.,]\d{2,8}$')

def interpret(result, min_confidence=.85):
    if not result or len(result) != 1:
        return {'state':'indeterminado','reason':'Se requiere exactamente una lectura numérica.'}
    box, text, score = result[0]
    text = text.strip()
    if not PRICE.fullmatch(text) or not math.isfinite(float(score)) or score < min_confidence:
        return {'state':'indeterminado','reason':'Texto ambiguo o confianza OCR insuficiente.','text':text,'confidence':float(score)}
    return {'state':'observado_no_verificado','text':text,'value':float(text.replace(',','.')),
            'confidence':float(score),'box':box,'reason':'Requiere confirmación visual independiente.'}

def read_label(image, engine):
    result, _ = engine(np.asarray(image.convert('RGB')))
    return interpret(result)

def read_dynamic(image, engine):
    """Read only when one bright, isolated label is present in the search region."""
    import cv2
    rgb = np.asarray(image.convert('RGB'))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (0, 0, 150), (179, 90, 255))
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    h, w = rgb.shape[:2]
    boxes = []
    for x, y, bw, bh, area in stats[1:count]:
        if 15 <= bw <= w * .95 and 8 <= bh <= h * .45 and bw >= bh * 1.5 and area >= bw*bh*.45:
            boxes.append((x, y, bw, bh))
    if len(boxes) != 1:
        return {'state':'indeterminado','reason':'Etiqueta dinámica ausente o ambigua.'}
    x, y, bw, bh = boxes[0]
    result = read_label(image.crop((x,y,x+bw,y+bh)), engine)
    result['tracking'] = 'candidato único por fondo claro; no verificado'
    return result
