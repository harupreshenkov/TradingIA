"""Experimental calibration from independently supplied axis labels."""
import math


def calibrate(labels, max_error, scale='linear'):
    if scale != 'linear' or len(labels) < 3 or not math.isfinite(max_error) or max_error <= 0:
        return {'status':'indeterminado','reason':'Se requieren tres etiquetas y tolerancia positiva para eje lineal.'}
    points=[]
    for y, price in labels:
        y, price=float(y),float(price)
        if not (math.isfinite(y) and math.isfinite(price) and price>0):
            return {'status':'indeterminado','reason':'Etiqueta no válida.'}
        points.append((y,price))
    ym=sum(y for y,_ in points)/len(points); pm=sum(p for _,p in points)/len(points)
    den=sum((y-ym)**2 for y,_ in points)
    if den < 1:
        return {'status':'indeterminado','reason':'Etiquetas sin separación vertical suficiente.'}
    a=sum((y-ym)*(p-pm) for y,p in points)/den; b=pm-a*ym
    error=max(abs(a*y+b-p) for y,p in points)
    if a>=0 or error>max_error:
        return {'status':'indeterminado','reason':'Escala inconsistente o error excesivo.','max_error':error}
    return {'status':'experimental','slope':a,'intercept':b,'max_error':error,'observations':len(points),
            'source':'etiquetas proporcionadas manualmente','price_type':'estimado'}
