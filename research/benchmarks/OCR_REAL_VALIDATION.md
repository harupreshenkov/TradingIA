# Validación de Tesseract con IQ Option real — misión 17-E

## Estado

**Bloqueada por falta de muestras reales identificadas y transcripciones independientes.** En el inventario del proyecto no se encontraron imágenes fuera del banco sintético y de los directorios excluidos de la búsqueda. Esto no certifica que no existan imágenes en otras carpetas del equipo. No se ejecutó Tesseract sobre imágenes reales y no hay métricas reales. El benchmark sintético anterior no valida el rendimiento en IQ Option.

El ejecutable experimental disponible es `research/benchmarks/tesseract-experimental/tesseract.exe`, versión 5.5.3.20260724, idiomas `eng` y `osd`. Configuración congelada para la primera evaluación: `eng`, `--psm 7`, una sola palabra OCR, umbral de confianza 85, sin whitelist y coincidencia estricta decimal. Referencia: `research/benchmarks/run_tesseract.py` y resultados de misión 17-D. El repositorio local parte de `5747b6b9f946152e0e515606efbd11f5975869ee`; los cambios funcionales anteriores en `src/price_ocr.py` se mantienen locales y no forman parte de esta misión.

## Recolección manual por el fundador

1. Abrir IQ Option en la cuenta demo y situarse en la pestaña del instrumento deseado. No pulsar controles de compra o venta.
2. Hacer recortes **solo del gráfico y su etiqueta de cotización**, con margen mínimo suficiente para leer el primer y último dígito. Antes de guardarlos, comprobar visualmente que no aparecen balance, datos de cuenta, nombre, credenciales, operaciones, notificaciones ni información personal. Si aparece cualquiera de ellos, descartar esa captura y crear un recorte más estrecho.
3. Guardar los recortes aprobados localmente en `research/benchmarks/real_private/images/`, con nombres aleatorios sin información de cuenta, por ejemplo `sample-001.png`. Esta ruta debe permanecer fuera de Git. Objetivo orientativo: 30 recortes distintos, variando posición vertical, escala y contraste cuando ocurran naturalmente. No hace falta alcanzar 30 para informar que la muestra sigue siendo insuficiente.
4. Crear localmente `research/benchmarks/real_private/labels.csv` con una fila por recorte. Columnas propuestas: `sample_id,file,label_status,manual_price,reviewer,source,instrument,timeframe,product,received_at_utc,time_source,width,height,conditions,notes`. `label_status` debe ser `verified`, `ambiguous` o `illegible`. Solo `verified` requiere una transcripción exacta, introducida por una persona mirando el recorte **antes de ver la salida OCR**. Para las demás, dejar `manual_price` vacío. No incorporar balances ni datos personales en notas.
5. Si se conoce solo la recepción local, registrar ese instante con `time_source=recepcion_local`; si no hay un timestamp fiable, dejarlo vacío y escribir `unknown`. No llamarlo hora de captura verificada. Registrar dimensiones y condiciones visuales sin inferir precios.
6. Revisar que `git check-ignore -v research/benchmarks/real_private/images/sample-001.png` indique una regla de exclusión. También debe ignorarse el CSV y cualquier resultado por muestra, porque pueden revelar información privada. No añadirlos ni usar `git add -f`.

## Protocolo de evaluación pendiente

Congelar el archivo de etiquetas y calcular su SHA-256 local antes de ejecutar el OCR. Conservar una copia de solo lectura fuera de Git. Ejecutar la configuración 17-D sin ajustes sobre los recortes; guardar por muestra la salida, confianza, aceptación o motivo de rechazo y latencia local en `real_private/`. No modificar etiquetas después de ver el OCR. Si se corrige una etiqueta, registrar una nueva versión y separar el nuevo conjunto de evaluación.

Reportar denominadores y resultados por muestra: coincidencia exacta sobre las etiquetas `verified`, errores aceptados, rechazos válidos, ambiguas/ilegibles aceptadas, mediana y p95. Marcar explícitamente omisión del primer dígito, movimiento y superposición cuando la anotación independiente lo documente; no inferir la causa solo por el texto OCR. Evaluar imágenes ambiguas sin transcripción como rechazo esperado. Con menos material o sin referencia independiente, informar cobertura y categoría como **no evaluables**, sin extrapolar a precisión real.

## Recolección desde la aplicación (17-E.1)

1. Ejecutar `.\.venv313\Scripts\python.exe src\main.py`, iniciar el receptor y la extensión en la pestaña demo. Esperar un frame. Detener la lectura OCR automática y evitar mirar resultados OCR durante la transcripción.
2. Pulsar **Muestras demo…**. Sobre la imagen congelada arrastrar un rectángulo pequeño que contenga la etiqueta completa. Revisar el recorte mostrado; descartar cualquier selección con balance, nombres, operaciones o información personal.
3. Transcribir el precio visible manualmente y elegir `verified`, o elegir `ambiguous`/`illegible` dejando el precio vacío. Marcar la casilla de privacidad y pulsar **Guardar muestra**. El contador indica las muestras existentes. Repetir con nuevos frames y circunstancias variadas, hasta reunir orientativamente 30 recortes. El sistema no puede detectar por sí solo todos los datos privados: la revisión humana es imprescindible.
4. Los PNG y `labels.csv` quedan en `research/benchmarks/real_private/`, excluidos de Git. El timestamp, cuando existe, es de recepción local, no captura. Si se conocen metadatos de instrumento, producto o temporalidad, se pueden completar manualmente en el CSV antes de congelar las etiquetas, sin datos personales.

El adaptador `run_tesseract_real.py` lee este CSV y guarda resultados exclusivamente en `real_private/`, sin sobrescribir resultados previos. Tras congelar y verificar las etiquetas, puede ejecutarse, desde la raíz del proyecto:

```powershell
.\.venv313\Scripts\python.exe research\benchmarks\run_tesseract_real.py --exe research\benchmarks\tesseract-experimental\tesseract.exe --output research\benchmarks\real_private\results.json
```

La evaluación real no se ha ejecutado. No conectar las lecturas a hipótesis ni evaluaciones automáticas.
