# Revisión ciega y evaluación experimental — misión 21

## Revisión del experimento 002

1. Ejecutar `.\.venv313\Scripts\python.exe src\main.py` y pulsar **Revisión ciega…**. Seleccionar **Experimento 002**. La ventana ocupa la pantalla y consulta solo experimentos, evidencias y anotaciones: no consulta ni muestra interpretaciones o hipótesis. Usar las barras de desplazamiento para inspeccionar el recorte al doble de tamaño.
2. Una persona independiente introduce un seudónimo y transcribe únicamente lo que puede leer. Elegir `legible` con el precio completo, o `ambiguo`, `ilegible` o `privada` sin precio. `privada` marca contenido sensible para revisión posterior y no elimina el archivo. Pulsar **Guardar anotación**.
3. Los archivos idénticos por SHA-256 dentro del mismo experimento se presentan una vez. La anotación se registra por separado para cada identificador de evidencia pendiente del grupo, preservando su ventana y fase. Las anotaciones anteriores no se sobrescriben ni se propagan retroactivamente. La revisión registra una declaración humana; las evidencias siguen `no_verificado`. No se utiliza OCR.
4. El contador muestra evidencias anotadas, grupos pendientes y archivos no disponibles. Cerrar y reabrir conserva el progreso. La revisión sintética se probó con Tkinter; la revisión interactiva real del experimento 002 queda pendiente.

El resumen descriptivo local, sin precios ni tasas de acierto, se consulta con:

```powershell
.\.venv313\Scripts\python.exe tools\lab_summary.py --db .\lab.sqlite3 --run ID_EXPERIMENTO
```

El identificador se muestra al iniciar el laboratorio. El resumen distingue ventanas, estados, recortes, anotaciones y pares legibles no validados. `casos_evaluables` permanece en cero hasta contar con referencias verificadas y correspondencia demostrada entre interpretación y frame; no es un conteo de resultados predictivos. Los experimentos históricos pueden tener parejas legibles, pero siguen sin esa garantía.

## Auditoría de correspondencia

El receptor guarda el JPEG y una hora de recepción local. La vista agenda para análisis `(frame_bytes, generation)` en una cola de tamaño uno y guarda por separado el último `(frame, received, session)` para el laboratorio. El trabajador registra observación e interpretación sin identificador ni hash del frame ni su hora de recepción. El planificador elige la interpretación previa más reciente por sesión y fecha, y el recorte usando la última imagen disponible. Por ello, cercanía temporal y sesión no demuestran que la interpretación provenga del mismo frame que la evidencia inicial. El timestamp existente es de recepción local, no una captura verificada.

Para demostrar la correspondencia en un experimento futuro se requiere asignar un identificador o hash a cada frame recibido, transportar ID, generación, sesión y hora de recepción por la cola de análisis, persistirlos con la observación e interpretación, vincularlos a la evidencia inicial y comprobar identidad, orden, frescura y cambios de sesión. Deben probarse duplicados, frames descartados y desfases de procesamiento. Estas referencias no pueden reconstruirse con certeza para los experimentos 001 y 002 y no se deben completar retrospectivamente.

No se ha evaluado ningún precio real, verificado evidencia ni calculado tasas de acierto. Los datos e imágenes privadas permanecen fuera de Git.

## Actualización 21-B: nuevos experimentos

Cada JPEG aceptado por el receptor recibe un ID único, SHA-256 y hora de recepción local. La generación y la sesión se adjuntan al despachar el análisis. `observation_frame_links` conserva la identidad con la observación; la interpretación apunta a esa observación. El laboratorio conserva solo el último frame analizado en memoria y comprueba ID, hash, tiempo, sesión, generación e interpretación antes de recortarlo como evidencia inicial. `evidence_frame_links` registra la identidad de cada recorte inicial y posterior. Una coincidencia ausente, antigua o incompatible produce INDETERMINADO; no se sustituye por la última imagen disponible.

La correspondencia se probó mediante el receptor y el trabajador de análisis reales con imágenes sintéticas y detección simulada. No se ha realizado una comprobación visual con IQ Option. La hora sigue siendo de recepción, y la identidad no garantiza que los datos del proveedor estén actualizados. Solo se conserva en memoria un frame analizado: si otro análisis lo reemplaza o se retrasa, la ventana puede quedar indeterminada. Los experimentos 001 y 002 no tienen estos vínculos y permanecen sin reconstrucción. La identidad visual no verifica precios ni habilita tasas de acierto.
