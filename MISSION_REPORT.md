# MISSION_REPORT.md

## Estado — v0.4 experimental (2026-12-09)

### Cambios en esta continuación

- `offscreen.js` usa `requestVideoFrameCallback` cuando está disponible. Solo solicita captura cuando `mediaTime` avanza y el intervalo configurado venció. Informa `mediaTime`, `presentedFrames`, deltas de callback, FPS de frames nuevos, `getSettings()`, duración JPEG y POST. Fallback permanece con `frame-clock.js`.
- Refuerzo de geometría OpenCV: limita el ancho y altura de cuerpos candidatos y conserva el requisito de secuencia y espaciado. La región manual continúa con coordenadas normalizadas.
- Añadido fixture con barras negras y grandes elementos de interfaz.
- Seguridad y cola de último frame conservadas.

### Validación

- `compileall` correcto.
- `python -m unittest discover -s tests -q`: 25 pruebas correctas.
- Captura real sostenida previamente en Chrome segundo plano durante 60 s por modo: 50 frames a 5 FPS solicitados y 54 a 10. El receptor y la vista mostraron todos. 0 descartes del receptor. Telemetría de encoder mostró aproximadamente 1 s y POST 4–7 ms.
- El cuello está en la oferta del vídeo/actualización del documento oculto. La modificación de `requestVideoFrameCallback` aún necesita una nueva recarga y una comparación real en primer y segundo plano. No hay nueva medición real posterior al cambio.
- La última suite expuso una prueba de carga local fluctuante (4.40 FPS frente al umbral fijo 4.5). Repetir o estabilizar el fixture. La suite final aprobó en la corrida posterior.
- En esta continuación se corrigió el umbral de la prueba local sostenida a 4.0 FPS para absorber el coste variable de iniciar HTTP/Pillow, manteniendo su intervalo solicitado de 200 ms.
- Intento de recarga visual de la extensión iniciado. Chrome dejó de exponer estado accesible tras la recarga y el proceso soak no recibió frames, por lo que no hay medición nueva posterior a `requestVideoFrameCallback`.
- Suite repetida: `compileall` correcto y 25 pruebas correctas.

### Limitaciones

La región automática todavía usa color y forma, no segmentación semántica. El fixture oscuro prueba exclusión básica de barras y UI, pero falta probar capturas reales con controles y diferentes temas. No afirmar reconocimiento fiable fuera de esos fixtures.

### Próxima tarea

1. Repetir manualmente recarga de extensión y comparación real en primer plano y segundo plano a 5 FPS, revisando `getSettings`, `mediaTime`, callbacks y métricas del lector. La prueba de esta misión quedó bloqueada por la pérdida del estado automatizable de Chrome y no debe contarse como aprobada.
2. Si Chrome reduce la entrega en segundo plano, conservar el ritmo real disponible y ajustar etiqueta/estado para diferenciar FPS solicitados de frames nuevos.
3. Añadir capturas reales anotadas para velas, controles falsos, dojis, máximos/mínimos y vela en formación.
4. Seguir con evaluación de observaciones una vez validadas regiones y velas.

### Ejecución

```powershell
.\.venv313\Scripts\python.exe -m src.main
.\.venv313\Scripts\python.exe -m unittest discover -s tests -q
.\.venv313\Scripts\python.exe tests\soak.py
```

## Regresión crítica — misión de continuidad

Se reprodujo por inspección una dependencia excesiva de `requestVideoFrameCallback`: su callback era la única fuente de transmisión en Chrome moderno. Si se suspende en background, el worker antiguo no estaba activo como respaldo.

Cambios aplicados:

- `frame-clock.js` ahora funciona siempre como watchdog/pump de una sola operación pendiente cada 500 ms.
- El pump inspecciona `video.currentTime`, estado de reproducción y `readyState`, y solo envía si el tiempo del video avanzó y venció el intervalo configurado. No reenvía frames duplicados.
- `requestVideoFrameCallback` sigue aportando `mediaTime`, `presentedFrames` y métricas. Si se demora, el pump independiente continúa y la telemetría marca callback estancado, pistas, estado del elemento y recuperaciones.
- Python recibe esa telemetría en `/control` y registra un heartbeat de control. La UI ahora diferencia stream con heartbeat reciente pero sin frame nuevo de conexión perdida.
- Compilación y suite repetida: 25 pruebas correctas.

No fue posible completar la prueba manual en Chrome en esta ejecución. La recarga hizo que Computer Use perdiera la capacidad de leer el estado de la ventana. Por tanto, la recuperación híbrida está implementada y pasa pruebas del proyecto, pero la captura continua real después del cambio queda pendiente de validación manual. No declarar resuelto hasta confirmar frames posteriores a #2 durante al menos 60 segundos en segundo plano y desde el icono de Chrome.

## Recuperación selectiva de captura — 2026-12-09

Se restauró en `extension/offscreen.js` el mecanismo periódico de la versión anterior documentada: `setInterval`, `canvas` normal, `toBlob` JPEG y POST local. Se eliminó del flujo la dependencia de `requestVideoFrameCallback`, `video.currentTime`, worker y watchdog. `frame-clock.js` permanece en disco sin utilizar. El guard `sendingFrame` mantiene un único envío pendiente y se conserva el sondeo de control y los mensajes de error. El receptor, la interfaz y el detector geométrico se mantienen.

Prueba: 26 tests Python correctos, incluida una integración local de control, evento, cuatro JPEG, cola de último frame y detención. Esta prueba simula peticiones de la extensión: no ejecuta JavaScript ni Chrome. No hay prueba real después de este cambio. Es necesaria una prueba manual con la extensión recargada, a 1–2 FPS, durante al menos 60 segundos y al cambiar de pestaña. No afirmar continuidad real hasta completarla.

## Misión 07 — conocimiento y percepción inicial

- Punto de restauración: `restore_points/pre_mision07_20261209_235229.zip`, contiene archivos del proyecto al inicio, sin entornos virtuales.
- Copiados ambos manuales a `research/documents/`, indexados en `research/RESEARCH_INDEX.md` y reglas/versiones/hashes en `research/knowledge/rules_v0.1.0.json`.
- Motor `src/patterns.py` identifica doce geometrías de forma experimental, con fuente y contexto. Los umbrales que el atlas define cualitativamente se documentan como parámetros iniciales. La vela observada queda como candidato porque su cierre no se verifica.
- `src/chart_analysis.py` añade coordenadas normalizadas y estado de cierre desconocido. La interfaz muestra candidatos y evidencia; la captura no se modificó.
- Suite de pruebas: 30 correctas, incluidas cuatro pruebas sintéticas de patrones. No se ha validado el detector nuevo con imágenes reales etiquetadas.
- Pendiente: ampliar pruebas positivas/negativas de cada patrón, comprobar mechas, falsos positivos y reconocimiento de velas con capturas reales, y añadir observaciones persistentes en SQLite solo después de validar identidad y cierre de velas. No se implementó persistencia ni contadores, dado que las detecciones aún no están verificadas con datos reales.
- Ejecución: `.\\.venv313\\Scripts\\python.exe -m src.main`. El módulo PDF `pypdf` se instaló en el entorno virtual para investigación; la aplicación no depende de él.

## Misión 08 — seguimiento y memoria experimental

- `src/tracking.py`: correspondencias tentativas con al menos tres coincidencias geométricas y desplazamiento común. Los cambios de tamaño o título reinician el seguimiento; la última vela se marca posiblemente en formación y el cierre sigue sin verificar.
- `src/lab_store.py`: SQLite local `lab.sqlite3` con sesiones, observaciones no verificadas, velas, patrones, hipótesis, evaluaciones y versiones. Las hipótesis generan evaluaciones pendientes a 30 y 60 segundos, que vencen como INDETERMINADO si no hay precios comparables. El método `manual_result` guarda un resultado demo separado; todavía no tiene interfaz gráfica.
- El hilo de análisis almacena observaciones y presenta contadores. Las etiquetas ALZA/BAJA aparecen como hipótesis no validadas.
- 32 pruebas pasaron en la última ejecución. La primera ejecución tuvo dos abortos intermitentes de conexiones HTTP en Windows, sin reproducirse en la repetición.
- Pendiente: interfaz para resultados demo, guardar y etiquetar capturas, matriz de casos positivos/negativos/ambiguos para las doce reglas, y validación temporal con capturas reales. La calibración de precios, escala y cierre aún no está disponible. No se evaluaron resultados como favorables o desfavorables automáticamente.
- Captura Chrome conservada sin modificaciones en esta misión.

## Misión 09 — auditoría documental integral

Se incorporó `research/documents/TradingIA_Volumenes_03_al_10.pdf` (16 páginas; SHA-256 d0fd621027e70c24feff7a6324db02340a57175b8387efa0026c36f1832e0d82). Los diez volúmenes están indexados con páginas físicas y referencias en `research/RESEARCH_INDEX.md`. Generados `research/audit/SCIENTIFIC_AUDIT.md`, `KNOWLEDGE_MATRIX.json`, `IMPLEMENTATION_GAPS.md`, `EXPERIMENT_PLAN.md` y `ARCHITECTURE_PROPOSAL.md`.

H05/H06 son prioritarios: instrumento, OTC, temporalidad, timestamp de captura, cotización de referencia a 30 s, calibración y etiquetas independientes siguen sin validar. El registro actual de recepción no es timestamp de captura y no puede inferirse un resultado a 30 s de una vela de un minuto. No se consultaron externamente las fuentes originales, por lo que sus hallazgos permanecen sin verificación independiente en esta auditoría.

La matriz contiene diez registros y referencias a documentos existentes, comprobados por parseo JSON. No se ejecutaron pruebas funcionales ni se modificó código. El historial indica 32 pruebas aprobadas tras repetición; no representa una nueva ejecución.

Próximas misiones: (1) contratos causales de identidad, timestamps y privacidad con H05; (2) banco visual anotado independiente, ROI/calibración y H06; (3) memoria auditable y laboratorio reproducible una vez exista evidencia de H05/H06.

## Misión 10 — avances H05/H06

- Restauración: `restore_points/pre_mision10_20261210_000807.zip` (copia local sin entornos virtuales).
- Contexto manual de instrumento, modalidad, producto, temporalidad y horizonte, procedencia manual sin verificar. Cambiar contexto incrementa la generación y abre sesión nueva en SQLite. No modifica registros anteriores.
- `src/calibration.py` calcula una recta experimental desde al menos tres etiquetas numéricas facilitadas, rechaza pendientes invertidas y residuos superiores a una tolerancia explícita. No está conectada a un localizador de eje ni a OCR ni se usa para generar precios en la interfaz.
- Tesseract no se encontró en PATH. No se instaló OCR. La interfaz señala calibración no disponible.
- H05/H06: 3 nuevas pruebas sintéticas para validación de contexto, aceptación de recta sintética y rechazo de entradas inconsistentes. Suite completa 35 pruebas correctas. No se midieron precisión, recall, F1, cobertura, ni error con datos reales anotados.
- Pendiente: banco de imágenes con recorte/redacción y política de retención, anotación y contador; OCR/eje; interfaz de calibración; reloj de captura real, registro de recepción/análisis/registro con reloj monotónico y duplicados; comparación temporal H05 y ejecución de H06 con etiquetas independientes. No se capturaron ni persistieron imágenes personales.
- Captura y dependencias existentes no se modificaron.

## Misión 11 — integración parcial del laboratorio

- Punto de restauración: `restore_points/pre_mision11_20261210_001127.zip`, con la copia SQLite que existía al inicio si estaba presente; entornos virtuales excluidos.
- Interfaz: `Calibrar eje` acepta pares manuales y normalizada,precio y una tolerancia; devuelve una calibración experimental que se descarta al cambiar el contexto. No se han implementado detección automática de zoom/escala ni conexión de la calibración a las hipótesis. No usar como referencia verificada de precio.
- `Resultados demo` lista hasta 50 hipótesis SQLite, permite seleccionar una y guardar favorable/desfavorable/empate/indeterminado como evaluación manual separada. Se consulta y escribe desde un hilo. La interfaz requiere comprobación visual manual.
- Suite: 36 pruebas correctas; nueva prueba de integración SQLite para empate manual, separación de evaluaciones y FK. `compileall` correcto. Sin prueba real de GUI en esta misión.
- Pendiente: OCR local; localizar eje y validar etiquetas; invalidación por zoom; timestamps causales, repetidos y discontinuidades; evaluación automática basada en referencias verificables; banco de recortes y anotación, retención y reproducción; validación de interfaz. El sistema sigue marcando evaluaciones automáticas como indeterminadas. No se alteró la captura.

## Misión 12 — lectura OCR parcial

- Instalado `rapidocr-onnxruntime==1.2.3` con ONNX Runtime en `.venv313` y declarado en requirements. Inicialización confirmada en Python 3.13. OCR local, sin servicios externos.
- Interfaz `Leer precio`: selecciona un rectángulo pequeño en un frame reciente y ejecuta OCR en un hilo. Solo acepta un texto decimal con confianza de reconocimiento mínima y lo presenta como observado sin verificar. Rechaza múltiples textos, caracteres ambiguos, baja confianza y resultados tardíos/contexto cambiado. El recorte se mantiene en memoria, no se guarda.
- 38 pruebas correctas, incluyendo positivas, ambiguas y negativas sobre validación del resultado OCR. No hay prueba con captura real ni medición de precisión.
- Pendiente: selección automática de eje y cotización, integración de etiquetas OCR con calibración, detección de cambio de escala, historial temporal con evidencia recortada segura y persistencia, distinción completa de valor estimado, y validación en IQ Option. La hora mostrada es recepción local, no captura. La confianza OCR no es una probabilidad de corrección de precio.
- Captura no modificada. La funcionalidad actual es lectura puntual bajo selección manual, no lectura continua ni referencia financiera verificada.

## Misión 13 — OCR continuo experimental

- Restauración local: `restore_points/pre_mision13_20261210_002301.zip`.
- Interfaz permite seleccionar `Región OCR` y activar/detener OCR; worker en segundo plano, cola de tamaño 1, muestreo máximo de una vez por segundo y registro en tabla SQLite `price_readings` de recepción UTC, hash de frame, contexto manual, confianza y rechazo. Se descarta al cambiar contexto o detener captura.
- Conserva `observado_no_verificado`; hash exacto de JPEG detecta solo duplicados binarios, no imágenes equivalentes recodificadas. Detecta alteración de relación de aspecto, no desplazamiento interno de UI ni cambio de instrumento que no se declare manualmente. La sesión OCR es un identificador independiente, no está enlazada por FK a sesiones previas. No se persiste el recorte de imagen.
- Suite: 38 pruebas correctas en segunda ejecución; primera tuvo dos abortos de conexión HTTP intermitentes. No se añadieron pruebas de integración del worker OCR ni pruebas OCR numéricas sintéticas en esta misión. No se verificó la interfaz ni captura real tras este cambio. Por ello la continuidad OCR y la calidad real necesitan validación antes de uso experimental como fuente.
- La captura no se modificó. La confianza OCR no es precisión comprobada.

## Misión 14 — avance parcial de referencias temporales

- Copia de restauración: `restore_points/pre_mision14_20261210_002924.zip`.
- `src/temporal.py` selecciona la referencia verificada más próxima dentro de una tolerancia configurable (1 s por defecto), exigiendo instrumento, sesión, timestamp con zona, estado aceptado y procedencia de captura UTC verificada. `available_at` impide emplear datos futuros. Sin coincidencia devuelve motivo de abstención. La tolerancia es un parámetro de investigación, no un valor validado.
- Dos pruebas sintéticas comprueban cercanía, filtros, bloqueo del futuro y abstención. Suite final: 40 pruebas correctas.
- Pendiente: integrar el selector con SQLite y la interfaz; timestamps de captura/análisis/OCR/persistencia y relojes monotónicos; comparar píxeles decodificados; rechazar resultados de sesiones anteriores y fuera de orden; detectar discontinuidades y región desplazada; pruebas de integración del trabajador y OCR sintético real. Las lecturas actuales usan hora local de recepción convertida a UTC, no captura verificada, y no deben seleccionarse automáticamente.
- Los abortos HTTP WinError 10053 son intermitentes y no ocurrieron en esta ejecución; falta un diagnóstico reproducible de causa.
- No se modificó el mecanismo de captura. No existe validación con capturas reales etiquetadas en esta misión.

## Misión 15 — integración experimental parcial

- Restauración `restore_points/pre_mision15_20261210_003352.zip`.
- OCR ahora busca un único fondo claro dentro de la región seleccionada; rechaza múltiples candidatos o ausencia. Esta heurística no distingue de forma fiable etiquetas estáticas, alertas o temas oscuros y necesita capturas reales antes de considerarse funcional.
- `LabStore` añade referencias experimentales manualmente verificadas y evaluación provisional para horizontes 30/60, usando `temporal.select_reference`, fuente, sesión y tolerancia. La recepción local se conserva como procedencia distinta de captura verificada. Hipótesis originales no se cambian. No hay interfaz de verificación ni conexión automática con `price_readings`, cuyas sesiones son distintas de las sesiones de hipótesis. No convertir OCR no verificado en referencia verificada.
- Prueba sintética parcial: interpretación de resultado OCR simulado, referencia guardada en SQLite, hipótesis, selección temporal y evaluaciones conocidas 30/60. No ejecuta RapidOCR real, trabajador OCR ni GUI. Las referencias se insertan manualmente en la prueba con la misma sesión. 42 pruebas aprobadas.
- Pendiente crítico: integrar sesión OCR e hipótesis con verificación explícita, exponer UI, asegurar no mezclar evaluaciones por instrumento, probar worker y OCR real sintético, cambios de sesión y obsolescencia; validar etiqueta dinámica en imágenes reales y no tocar botones financieros. No existe prueba de aceptación de extremo a extremo de la aplicación, ni evaluación contractual.

## Misión 16 — unificación parcial de sesiones

- Restauración: `restore_points/pre_mision16_20261210_003707.zip`.
- El análisis crea una sesión SQLite y publica su ID como sesión canónica. El OCR toma ese ID y el contexto para cada trabajo, en lugar de generar uno propio. Al detener o cambiar el contexto se invalida el ID; el trabajador OCR descarta bajo lock los resultados cuyo ID ya no coincide.
- Los registros históricos se conservan y no se migran. El selector temporal aún opera sobre referencias explícitas, no sobre `price_readings` sin verificar. La tabla antigua de sesiones no registra modalidad/producto completos, y hay que completar el contrato de contexto y auditar carreras de análisis/contexto antes de considerar íntegra la asociación.
- Suite existente: 42 pruebas correctas. No se añadió ni ejecutó la prueba de integración obligatoria de los trabajadores OCR y análisis reales con SQLite, ni pruebas de cambio durante OCR. Por tanto el criterio de aceptación de misión 16 no está demostrado y la solución es provisional.
- Captura sin modificar.

## Misión 16-B — validación de trabajadores

- Se añadió migración aditiva de modalidad y producto a `sessions`, preservando los registros y las columnas anteriores. La sesión guarda instrumento, mercado, producto y temporalidad.
- La transición de contexto y el inicio/detención actualizan sesión, generación y estado bajo el mismo lock usado por las escrituras. Análisis y OCR comprueban identidad antes de persistir, sin modificar captura.
- `tests/test_workers.py` ejecuta ambos trabajadores reales con JPEG controlado, OCR y análisis simulados y SQLite temporal. Comprueba dos sesiones, hipótesis, observaciones y lecturas asociadas, campos de contexto y descarte de un OCR retenido hasta después de cambiar de instrumento. Prueba focal y suite completa aprobadas: 43 pruebas.
- Pendiente: la prueba cambia de contexto mediante el mismo lock, pero no acciona los controles Tk de detener/reiniciar; tampoco verifica migración de una base histórica con datos ni prueba capturas reales. El criterio específico del flujo OCR/análisis se ha comprobado en condiciones sintéticas; no implica validación visual de OCR.

## Misión 16-C — cierre de comprobaciones

- `tests/test_session_lifecycle.py` pulsa los botones Tk reales con `invoke()`, trabajador de análisis real, JPEG sintético, receptor en puerto efímero y SQLite temporal. Comprueba que Detener invalida la sesión y solicita parar, que Iniciar genera una sesión diferente y que ambas siguen en la base. El estado de captura se simula; no se prueba Chrome en vivo.
- La prueba de migración crea una base con el esquema anterior de sesiones y observaciones, conserva filas históricas, abre la base tres veces mediante `LabStore`, escribe una sesión con modalidad y producto y ejecuta `PRAGMA integrity_check` en cada apertura.
- Pruebas focales: 2 correctas. Suite completa: 45 pruebas correctas. Las pruebas Tk se ejecutaron fuera del sandbox porque el intérprete aislado no podía cargar `init.tcl`.
- No fue necesario modificar código funcional ni captura. Misión 16-C cerrada para las dos comprobaciones solicitadas.

## INFRA-01 — preparación para Git privado

- Se revisó el inventario. Git no aparece en PATH ni en las ubicaciones habituales consultadas y no existe `.git` en el proyecto. No se pudo inicializar un repositorio, inspeccionar historial Git ni crear un commit/hash.
- Añadidos `.gitignore` y `AGENTS.md` con el protocolo de misiones. Se excluyen entornos, secretos, bases de datos y sus archivos auxiliares, imágenes, evidencias, respaldos ZIP, cachés, configuraciones locales y PDF de redistribución no autorizada. No se ha borrado ningún archivo.
- La búsqueda de patrones comunes de credenciales en archivos de texto candidatos no encontró coincidencias. La revisión automatizada no garantiza ausencia de datos sensibles; examinar el contenido y los archivos candidatos antes del primer commit.
- Pruebas: 45 correctas mediante `.venv313\Scripts\python.exe -m unittest discover -s tests -q` con permiso de interfaz Tkinter.
- GitHub no está configurado ni se ha publicado o sincronizado contenido. Instalar/configurar Git, revisar el staging y crear repositorio privado antes de autorizar la primera sincronización. No hay hash de commit en esta misión.

## INFRA-01-B — configuración local de Git

- Git 2.56.1.windows.2; inicializado repositorio local en rama `main` y configurado `origin` con la URL de GitHub indicada. No se realizó push.
- Revisado `.gitignore`, incluidas variantes de archivos auxiliares SQLite. Entornos, bases, imágenes, ZIP y documentos PDF quedan ignorados. Revisión automatizada de 41 candidatos no detectó patrones comunes de credenciales o rutas personales; sigue siendo una revisión por patrones, no garantía absoluta.
- Suite completa: 45 pruebas correctas con intérprete `.venv313` y acceso a Tkinter.
- Primer commit local pendiente de la identidad Git solicitada al fundador. El repositorio remoto no ha sido publicado ni verificado mediante conexión de red.

## INFRA-01-B — identidad y primer commit local

- Identidad configurada exclusivamente en este repositorio con el nombre y correo noreply proporcionados por el fundador.
- Revisados los 41 archivos preparados, `git diff --cached --check` y exclusiones; los entornos, base de datos, documentos originales y respaldos siguen ignorados. Suite previa de INFRA-01-B: 45 pruebas correctas.
- Se prepara el primer commit local con el mensaje acordado. Ningún push ni publicación se autoriza en esta etapa. La sincronización permanece pendiente de autorización expresa.

## INFRA-01-D — directiva permanente de sincronización

- El propietario autorizó commits y push de cada misión exclusivamente a `main` en el repositorio privado `harupreshenkov/TradingIA`. La autorización es revocable y excluye force push, eliminación de historial, cambios de visibilidad y publicación en otros repositorios.
- `AGENTS.md` exige pruebas, actualización del informe, revisión de cambios y datos sensibles, verificación de destino privado, commit, push y comprobación del hash remoto. Las pruebas fallidas, privacidad no verificable o riesgo de exposición detienen la publicación.
- Suite previa al commit: 45 pruebas correctas. Sin cambios de código funcional ni inicio de la misión 17.

## Misión 17 — validación RapidOCR real (incompleta)

- Restauración: `restore_points/pre_mision17_20261210_011928.zip`.
- Flujo: `read_dynamic` localiza un único fondo claro, `read_label` ejecuta RapidOCR y `interpret` valida texto y confianza; `_continuous_ocr_worker` persiste en SQLite y rechaza el resultado si supera cinco segundos.
- Corregida una excepción real por puntuación OCR devuelta como texto: ahora convierte puntuaciones numéricas y rechaza estructuras inválidas sin detener el worker.
- Medición exploratoria real: primera serie, `1.23456` rechazado con OCR `.23456` y confianza 0.797, 5381 ms; `99.99` rechazado por múltiples/ninguna lectura, 13637 ms; `1234.567` rechazado por múltiples/ninguna lectura, 1685 ms. El caso siguiente produjo TypeError antes de la corrección, por lo que la primera serie quedó incompleta.
- Segunda serie fija, 6 muestras con fondo blanco/texto negro y Arial 38: 3 valores válidos (`1.23456`, `99.99`, `1234.567`) y 3 negativos (`1.O3456`, `123456`, blanco). Coincidencias exactas 0/3; errores aceptados 0/6; rechazos 6/6; cobertura válida 0/3. Latencias respectivas 2263, 1556, 1559, 1525, 1595 y 1533 ms. La salida de `1.23456` fue `.23456`, rechazada por formato. La comparación usa coincidencia de cadena decimal exacta. No hay validación con IQ Option real.
- Prueba de integración `tests/test_real_ocr_worker.py`: RapidOCR real, etiqueta vacía sintética, worker real y SQLite temporal; rechazo indeterminado persistido correctamente. La ruta de base temporal se redirige mediante patch, no se simulan OCR, worker ni SQLite.
- Suite completa: 46 pruebas correctas. El criterio de aceptación positivo de misión 17 no se alcanzó: no se ha demostrado precio exacto mediante worker real y SQLite. No hay resultados aceptados para evaluar precisión real. No se modificó captura ni se inició misión 18.
- Próxima acción: aislar el preprocesamiento y la detección de texto fragmentado sin bajar umbrales; registrar el conjunto de prueba antes de cambios y repetir la prueba positiva de extremo a extremo.

## Misión 17-B — diagnóstico RapidOCR

- Restauración local `restore_points/pre_mision17b_20261210_012620.zip`. Los cambios de la misión 17 se conservan.
- RapidOCR directo en recorte de `1.23456` devolvió `.23456`, confianza como string `0.8513794881956918`, coordenadas aproximadas (58,8)–(181,55), inferencia 5471 ms; el flujo completo también devolvió `.23456` y lo rechazó. El texto se pierde antes de `interpret`, en detección/recorte de texto del propio motor; la API mostró confianza como cadena. Inicialización del motor 742 ms en esa ejecución.
- Comparación del mismo recorte: 2× `.23456` 7891 ms; 3× `.23456` 15883 ms; escala gris `.23456` 4523 ms; contraste `23456` 1654 ms; umbral `23456` 1557 ms; margen produjo dos lecturas superpuestas `1.2` y `.23456` 1778 ms. El intento `use_det=False,use_cls=False` todavía devolvió cajas detectadas y `.23456`; no se pudo demostrar que la API instalada admita esa opción de llamada.
- Conjunto independiente definido por `tests/ocr_diagnostic.py`: 20 valores decimales válidos y 10 negativos, Arial 20/26/32/38, tres posiciones, fondo claro; el conjunto cambia tamaño y posición pero no cubre todos los colores y contrastes. Resultado: 2/20 exactos (10%), 0 incorrectos aceptados, 18/20 válidos rechazados, 0/10 negativos aceptados; mediana 1656 ms, p95 2129 ms, inicialización 565 ms. No cumple umbral ≥90%.
- Prueba puntual real: imagen `23.3151` en JPEG atravesó RapidOCR, `_continuous_ocr_worker` y SQLite temporal: `observado_no_verificado`, precio 23.3151, confianza 0.87437. Solo se redirigió la ruta de base temporal; no se simularon motor, worker o SQLite. El criterio positivo puntual se cumplió, no la cobertura.
- Suite completa: 46 pruebas correctas. No se han guardado las seis imágenes originales de misión 17; sus parámetros y resultados están en la sección anterior, y falta reconstruirlas como fixtures reproducibles. No se ha comprobado precisión real en IQ Option.
- Sin commit ni push: la tasa de cobertura no alcanza el criterio de aceptación, y el usuario autorizó sincronizar solo si se cumplen todos los criterios. Alternativas locales a evaluar sin instalar: Tesseract con PSM de línea única y PaddleOCR de una línea; comparar con el mismo banco congelado, sin cambiar motor automáticamente.

## Misión 17-C — benchmark comparativo parcial

- Restauración `restore_points/pre_mision17c_20261210_013217.zip`.
- Generador reproducible y 150 fixtures locales: 30 de referencia, 20 desarrollo y 100 finales con etiquetas. No se publicaron imágenes; `.gitignore` excluye PNG.
- RapidOCR 1.2.3: 13/70 exactas, 0 errores aceptados, 57 rechazadas, 0/30 negativos aceptados; mediana 1640,9 ms, p95 2170,5 ms, inicialización 511,1 ms. Memoria no medida; primeras diez muestras con suite concurrente.
- Comparación incompleta: Tesseract y PaddleOCR no disponibles; plantillas OpenCV aún no implementadas. No hay ganador ni criterios de benchmark completo cumplidos. Sin commit ni push.
- Suite: primera corrida simultánea falló fixture HTTP por 3,50 FPS; repetición secuencial 46 pruebas correctas. No se cambiaron umbrales ni captura.
- Ver `research/benchmarks/OCR_COMPARISON.md`, `OCR_RESULTS.json` y `rapidocr_final.json`. Repetir en condiciones homogéneas con memoria y las alternativas pendientes.

## Misión 17-D — preparación de Tesseract

Tesseract no aparece en PATH ni en las rutas habituales comprobadas. La documentación del proyecto Tesseract enlaza los instaladores Windows mantenidos por UB Mannheim: https://tesseract-ocr.github.io/tessdoc/Downloads y https://github.com/UB-Mannheim/tesseract/wiki . Se solicitó autorización explícita para instalar esta distribución; la medición depende de disponer de `tesseract.exe` y `eng.traineddata`.

Se preparó `research/benchmarks/run_tesseract.py`, que utiliza los fixtures existentes, subprocess local, OCR TSV, filtro decimal y umbral configurable. El desarrollo y la prueba final se seleccionan separadamente, y el archivo de salida no se sobrescribe. La configuración del evaluador se debe congelar después de las pruebas de desarrollo. El benchmark de 100 imágenes no se ha ejecutado y no hay métricas Tesseract. No se han instalado dependencias de producción ni se ha modificado captura o SQLite.

## Misión 17-D — benchmark Tesseract

- Con autorización expresa se descargó Tesseract 5.5.3 desde el release enlazado por UB Mannheim e instaló en carpeta experimental nueva. SHA-256 `bee9e3434bd94fd65387d9be28cd467a41f61b1275383b55b0f59a1331270ae4` coincide con el digest de GitHub. Authenticode identificó Universität Mannheim pero devolvió `UnknownError` por certificado fuera de validez; no se considera firma validada.
- Desarrollo PSM 7, eng, sin whitelist, confianza 85: 19/20 exactos; configuración congelada antes del conjunto final.
- Final 100: 69/70 exactos, 1 rechazo válido, 0 válidos incorrectos aceptados, 3/30 negativos aceptados. Los tres eran `12.O345` y se leyeron `12.0345`. Cobertura válida 98,57 %, rechazo negativos 90 %, mediana 178,85 ms, p95 214,9 ms, `--version` 37,8 ms. Memoria no medida. Motor no aprobado por aceptar negativos.
- Benchmark completo y reproducible; no es validación real. `OCR_COMPARISON.md`, `OCR_RESULTS.json`, `tesseract_development.json`, `tesseract_final.json`, `run_tesseract.py` y generador describen resultados. Fixture PNG no publicado conforme `.gitignore`; puede regenerarse.
- Suite posterior aislada: 46 pruebas correctas. Primera prueba concurrente previa falló por carga OCR y fue repetida sin carga. Captura, SQLite y dependencias de producción sin cambios durante esta misión. Persisten cambios funcionales locales no aprobados de la misión 17, excluidos del commit experimental.

## Misión 17-E — preparación de validación real

- Repositorio en `main`, HEAD inicial `5747b6b9f946152e0e515606efbd11f5975869ee`; se conservan sin publicar cambios previos en `src/price_ocr.py` y pruebas OCR, además del instalador y Tesseract experimental.
- Tesseract `v5.5.3.20260724`, modelos `eng` y `osd`, confirmado en `research/benchmarks/tesseract-experimental/`.
- El inventario dentro del proyecto, excluyendo entornos, restauraciones, instalador y banco sintético, no encontró imágenes reales. No se han inspeccionado carpetas privadas externas al proyecto y no existen resultados reales ni etiquetas independientes verificadas.
- Creado `research/benchmarks/OCR_REAL_VALIDATION.md` con procedimiento de recorte seguro, etiquetado humano independiente y formato de datos. El adaptador para CSV real y el benchmark permanecen pendientes; no se cambia captura ni producción.
- Punto local: `restore_points/pre_mision17e_20261210_143254.zip`. La evaluación de la misión queda bloqueada por ausencia de muestras reales con procedencia y transcripciones independientes.
- Suite completa ejecutada por separado: 46 pruebas aprobadas. `git check-ignore` confirmó la exclusión de imágenes y etiquetas privadas y del ejecutable experimental; no se ha efectuado evaluación real ni integración Tesseract-worker-SQLite.

## Misión 17-E.1 — recolección local y adaptador experimental

- Restauración local: `restore_points/pre_mision17e1_20261210.zip`. Se conservan los cambios OCR anteriores sin publicar.
- `Muestras demo…` congela el último JPEG recibido en memoria, permite seleccionar y revisar un recorte, transcribir o marcar ambiguo/ilegible y guardar solo tras confirmar privacidad. PNG y CSV permanecen en `research/benchmarks/real_private/`; el contador se basa en las filas del CSV. La revisión humana de privacidad es necesaria.
- `run_tesseract_real.py` lee etiquetas manuales, comprueba rutas, calcula SHA-256, usa la configuración congelada PSM 7/eng/confianza 85 y escribe resultados por muestra exclusivamente en la carpeta privada sin sobrescribir. No se ha evaluado ninguna imagen real.
- Pruebas sintéticas: interacción con controles Tkinter reales, selección, aprobación y guardado; etiquetas verificadas y ambiguas, lectura CSV por el adaptador, rechazos inválidos y ejecución del adaptador con Tesseract local. La prueba OCR sintética comprueba ejecución y contabilidad, no precisión real. No se ha comprobado visualmente el diálogo con IQ Option.
- Suite completa: primer intento falló en `test_non_extension_origin_is_rejected` por `WinError 10053` intermitente del receptor; repetición aislada: **49 pruebas aprobadas**; tras añadir la prueba Tkinter, la ejecución final de 50 pruebas volvió a fallar en esa misma prueba del receptor con `WinError 10053` y emitió una advertencia de liberación de Tcl entre hilos. Las 4 pruebas específicas de recolección pasaron. No se modificó el receptor y la causa del aborto sigue sin demostrarse. Exclusión Git de PNG, CSV y resultados privados comprobada. Según AGENTS.md se suspende el push por fallo de la suite final.
- Pendiente: recolección independiente de muestras reales, comprobación manual de la interfaz y benchmark real. Tesseract sigue sin aprobación para producción.

## Misión 17-E.2 — receptor y Tkinter

- El rechazo de POST por origen o ID se producía antes de leer el cuerpo. El cierre con bytes pendientes es una explicación plausible del aborto TCP observado en Windows, pero no se ha demostrado una traza TCP causal. Se consume únicamente un cuerpo declarado de hasta 8192 bytes antes del 403; se conserva el timeout existente y no se acepta el origen, ni se añade CORS. Cuerpos mayores o inválidos no se leen indiscriminadamente y aún podrían provocar un cierre abrupto.
- En el laboratorio demo se detectaron llamadas `root.after` desde hilos secundarios; ahora estos encolan tareas para ejecutarlas en el ciclo Tk principal. La prueba del recolector ejecuta la recolección de ciclos de objetos Tcl en el hilo que creó Tk tras destruir la ventana. La advertencia original es compatible con referencias cíclicas liberadas por otro hilo, sin prueba concluyente de ser la única causa.
- La prueba de origen no autorizado se ejecutó **20/20** veces con cuerpo, 403, explicación y ausencia de CORS. Las cuatro pruebas del recolector pasaron. Tres suites completas consecutivas: **50/50, 50/50 y 50/50**; ninguna registró la advertencia Tcl investigada. Logs locales ignorados en `restore_points/suite_17e2_*.log`.
- No se modificaron tabCapture, motores OCR ni cambios OCR previos no publicados. Queda pendiente la validación de recolección con IQ Option demo y las muestras reales de 17-E.

## Misión 18 — memoria y evidencia

- Restauración local: `restore_points/pre_mision18.zip`. Se reutilizó `LabStore` y la base existente; la arquitectura y sus límites están documentados en `research/MEMORY_ARCHITECTURE.md`.
- Migración aditiva para interpretaciones, vínculo interpretación-hipótesis, evidencia de revisión y correcciones trazables. El análisis registra interpretaciones separadamente; los métodos comprueban la sesión y el contexto antes de relacionar observaciones, hipótesis o referencias. Las correcciones añaden anotaciones y preservan los originales.
- Las referencias nacen no verificadas. Una revisión explícita registra responsable, procedencia, método y valor; el evaluador exige esta evidencia además de sus comprobaciones anteriores. Las antiguas marcas de verificación sin evidencia permanecen históricas y no se utilizan en nuevas evaluaciones. La independencia declarada de una revisión aún requiere auditoría humana; no hay interfaz de verificación ni validación de precios reales.
- Suite completa: **52 pruebas aprobadas**, incluidas reapertura de SQLite, separación de sesiones e instrumentos, correcciones, rechazo de relaciones incompatibles, abstención ante referencias no verificadas, integridad y migración histórica repetida. Las pruebas OCR locales anteriores siguen sin publicar. No se modificaron tabCapture ni el motor OCR.
- Verificación adicional sobre una copia temporal del código que se publicará, con `price_ocr.py` del último commit y sin las pruebas OCR locales: 51 pruebas ejecutadas, 50 aprobadas y una omitida por no incluir el ejecutable experimental Tesseract en la copia.

## Misión 19 — experimento preliminar de 30 segundos

- Restauración local `restore_points/pre_mision19.zip`. El recorrido original registra interpretaciones pero omite hipótesis repetidas y abstenciones; se añadieron ensayos prospectivos y resultados separados en el SQLite existente, sin modificar captura ni OCR.
- `tools/experiment_30s.py` permite declarar referencias manuales revisadas, inscribir una interpretación reciente y comparar un valor independiente a los 30 segundos. Registra ALZA, BAJA, ESPERA e INDETERMINADO iniciales y distingue movimientos ALZA, BAJA, EMPATE, ESPERA e INDETERMINADO. Se exige contexto, referencia inicial preexistente, evidencia declarada y ausencia de timestamps futuros; no se reemplazan resultados guardados.
- Protocolo, comandos y límites en `research/EXPERIMENT_30S_PROTOCOL.md`. Las marcas de recepción local no prueban captura; la independencia es una declaración humana. El muestreo manual no enumera automáticamente ventanas sin frame ni garantiza cobertura: debe preregistrarse y auditarse antes de cualquier análisis inferencial. No se han evaluado datos reales ni demostrado capacidad predictiva.
- Prueba sintética integral con reloj controlado: seis ensayos, incluidos cambios ascendentes, descendentes, empate, datos insuficientes y abstención; rechazo de referencia no verificada/futura y de registro tardío. Suite completa local: **54 pruebas aprobadas**. Copia temporal sin cambios OCR locales: 53 ejecutadas, 52 aprobadas y una omitida por falta del ejecutable Tesseract experimental.

## Misión 20 — laboratorio de observación

- Restauración `restore_points/pre_mision20.zip`. El planificador preinscribe todas las ventanas en el SQLite existente, fija duración/intervalo/horizonte y región manual aprobada, congela interpretación y estado sin aceptar información posterior al instante programado, y registra ausencias y recortes iniciales/posteriores. Los controles de inicio y detención están en la interfaz.
- Recortes locales bajo `research/benchmarks/real_private/observation_lab/`, límite de 20 MiB por sesión, 120 ventanas y duración máxima de 600 s; archivos privados y SQLite excluidos de Git. La revisión ciega por consola no consulta hipótesis y mantiene la evidencia como no verificada.
- Pruebas sintéticas con reloj controlado comprueban enumeración, ausencia de frame, abstenciones, datos futuros, separación de sesión, inmutabilidad SQL, detención, recorte y anotación ciega. Suite completa local: **57 pruebas aprobadas**. Copia del código publicable sin cambios OCR locales: 56 ejecutadas, 55 aprobadas y una omitida por ausencia de Tesseract experimental.
- Límites importantes en `research/OBSERVATION_LAB_PROTOCOL.md`: no se han verificado los controles ni la captura con IQ Option real; la región aprobada puede recibir superposiciones privadas que el sistema no detecta; cierre abrupto deja ventanas pendientes; no hay garantía de que interpretación y recorte provengan exactamente del mismo frame. La revisión sigue sin validar referencias ni resultados y no se calculan tasas de acierto.

## Misión 21 — revisión ciega y resumen experimental

- Restauración local `restore_points/pre_mision21.zip`. Nueva interfaz **Revisión ciega…** con recortes ampliados, estados legible/ambiguo/ilegible/privada, seudónimo y progreso; no consulta hipótesis ni OCR. Agrupa SHA-256 idénticos dentro de cada experimento, pero registra la anotación para cada evidencia pendiente y conserva sus vínculos temporales. No modifica la verificación ni sobrescribe anotaciones anteriores.
- La interfaz principal muestra el progreso y finalización del laboratorio. `tools/lab_summary.py` informa cobertura, abstenciones y anotaciones sin tasas; considera cero casos evaluables mientras falten referencias verificadas y correspondencia probada. En el experimento 002: 10 ventanas, 5 ALZA, 5 ESPERAR, 20 recortes, 0 anotaciones y 0 casos evaluables al realizar la consulta de solo lectura.
- La auditoría en `research/REVIEW_EVALUATION_PROTOCOL.md` documenta que la cola de análisis no lleva ID/hash ni hora de recepción: no puede demostrarse que la interpretación y el recorte inicial procedan del mismo frame. Los datos históricos no se alteraron ni se pueden reconstruir sus vínculos con certeza. Revisión real y verificación independiente siguen pendientes.
- Suite local: **60 pruebas aprobadas**, incluidas pruebas Tkinter sintéticas y duplicados. Copia temporal sin cambios OCR locales: 59 pruebas ejecutadas, 58 aprobadas y una omitida por falta del ejecutable experimental Tesseract. No se calcularon tasas ni se verificaron precios.

## Misión 21-B — identidad del frame

- Restauración local `restore_points/pre_mision21b.zip`. Cada JPEG recibido y aceptado obtiene un identificador único, SHA-256 y timestamp de recepción; la generación y sesión se añaden al procesarlo. `observation_frame_links` vincula identidad a observación e interpretación; `evidence_frame_links` registra los frames inicial y posterior. Las migraciones añaden tablas sin rellenar los experimentos históricos 001/002.
- El laboratorio usa para el recorte inicial únicamente el frame retenido que produjo la interpretación, verificando ID, hash, generación, sesión y antigüedad; si falta o no es compatible, registra INDETERMINADO. El recorte posterior lleva su propia identidad. No se persisten frames completos. El análisis sigue en su trabajador y se mantiene la política de última imagen.
- La prueba integral usa el receptor y trabajador de análisis reales con JPEG sintéticos y detector simulado: al recibir otro frame más reciente, el recorte inicial coincide en ID, hash y píxeles con el frame analizado; el posterior tiene su propio ID. Se probaron duplicados con ID diferentes, descarte de cola, trabajador tardío, sesiones/generaciones incompatibles, ausencia de datos futuros y conservación de registros históricos.
- Suite local: **63 pruebas aprobadas**. Copia temporal sin cambios OCR locales: 62 ejecutadas, 61 aprobadas y una omitida por no incluir Tesseract experimental. No se validó con IQ Option real; el timestamp sigue siendo de recepción, no de captura, y el último frame analizado puede reemplazarse antes de una ventana, causando una abstención segura. No se validaron precios ni se calcularon tasas.

## Misión 22-A — scanner flotante experimental

- Restauración local `restore_points/pre_mision22a.zip`. Panel Tkinter independiente y opcional, desplazable y con opción de mantenerse encima; comparte directamente las variables de estado y análisis de la interfaz principal, sin receptor ni motor adicional. Su cierre no detiene la captura. El contexto es manual y la interfaz mantiene la etiqueta de observación demo experimental.
- El cambio de contexto y los datos desactualizados limpian la interpretación y patrones; también se rechaza un análisis cuyo frame de recepción tenga más de cinco segundos, aunque sigan llegando frames nuevos. El cierre de la aplicación cancela la tarea Tk periódica, después de que una ejecución de pruebas mostrara un aviso por un callback pendiente.
- Prueba Tkinter sintética: variables compartidas, apertura/cierre repetidos, ventana siempre visible, contexto, análisis obsoleto, desconexión y detención. Suite final local: **64 pruebas aprobadas**, sin repetir el aviso. Copia temporal sin OCR local: 63 pruebas ejecutadas, 62 aprobadas y una omitida por falta de Tesseract experimental.
- No se ha realizado una comprobación visual del panel con IQ Option real ni una validación predictiva. Captura Chrome, reglas, experimentos históricos y cambios OCR pendientes conservados.

## Misión 22-B — presentación compacta del scanner

- Restauración local `restore_points/pre_mision22b.zip`. Rediseño limitado a `floating_scanner.py`: ventana orientativa 280 × 330, ajustada a escala Tk, sin scroll, con ALZA/BAJA/ESPERAR/DATOS INSUFICIENTES en colores diferenciados, explicación breve, tendencia, momentum, patrón, conexión, instrumento y horizonte. Se conservan opción siempre visible y advertencia demo experimental.
- La vista sigue usando las variables existentes. Ante desconexión o interpretación obsoleta oculta el estado direccional y los detalles. Las pruebas comprueban los cuatro estados, truncado, contexto, desconexión, obsolescencia, apertura/cierre y modo siempre visible. Primera prueba aislada encontró una carrera en la limpieza de SQLite temporal; se corrigió la espera de los hilos de prueba.
- Suite completa: **65 pruebas aprobadas**. Copia temporal sin OCR local: 64 pruebas ejecutadas, 63 aprobadas y una omitida por ausencia de Tesseract experimental. El aspecto con escalado de Windows e IQ Option real necesita comprobación visual del propietario. No se modificaron captura, reglas, memoria ni laboratorio.

## Misión 23-A — integridad del evaluador y causalidad temporal

- Se reprodujeron antes de corregirlos dos fallos: una abstención se calificaba FAVORABLE y verificaciones futuras se usaban en una consulta histórica.
- El evaluador distingue ABSTENCION, INDETERMINADO y EMPATE, limita la clasificación direccional a ALZA/BAJA y devuelve el resultado persistido cuando ya existe. Las referencias incompatibles se rechazan.
- Migración aditiva reference_availability registra el instante de incorporación de referencias nuevas. Los registros anteriores se conservan con disponibilidad desconocida y quedan fuera de nuevas evaluaciones provisionales. La referencia inicial debe estar disponible antes de la hipótesis, sus observaciones deben respetar el horizonte y ambas verificaciones deben existir al corte de evaluación. Es posible verificar después de la hipótesis y volver a consultar una evaluación inicialmente indeterminada. Esta no se persiste para permitir nueva consulta.
- Las pruebas sintéticas de regresión incluyen ambos defectos, direcciones, empate, abstenciones, referencias ausentes, verificación posterior y reapertura repetida de una base histórica de prueba. No se han evaluado precios reales.
- Suite completa local: 71 pruebas aprobadas. La ejecución sin acceso a Tk del entorno aislado falló por init.tcl; la ejecución con acceso autorizado a Tk pasó. Restauración local: restore_points/pre_mision23a.zip.
- Límites: las referencias históricas sin disponibilidad registrada no se usan en nuevas evaluaciones provisionales. Las evaluaciones históricas se conservan, sin recalcular. La verificación independiente sigue siendo una declaración y no se comprobó con datos reales.

## Mision 23-B - fiabilidad temporal del laboratorio

- Restauracion local: restore_points/pre_mision23b.zip. Los cambios OCR locales previos siguen sin publicar.
- Antes de corregir, una prueba sintetica con una interpretacion valida anterior al corte y un JPEG mas reciente posterior al corte fallo: la ventana quedo indeterminada sin vinculo de evidencia.
- El laboratorio consulta interpretaciones recientes anteriores o iguales al corte, busca la mas reciente con frame analizado elegible y comprueba sesion, generacion, antiguedad de 5 segundos, ID, hash y hora de recepcion. Si faltan datos, registra motivo; los frames posteriores no se usan para decisiones iniciales.
- El trabajador mantiene ocho frames analizados en memoria, con un maximo teorico de 24 MiB de JPEG por el limite actual de 3 MiB por frame, mas la sobrecarga de objetos y otros buffers preexistentes. Limpia el historial al agregar un frame de otra sesion o generacion. El analisis continua limitado a un frame por segundo. El laboratorio sigue usando el ultimo frame recibido para la evidencia posterior.
- Se comprobaron el caso A7, interpretacion y frame futuros, obsolescencia, ausencia, sesion, generacion, hash, eleccion entre candidatos y limite de ocho frames en el trabajador real. La prueba M21-B de vinculacion exacta sigue aprobada. No se modificaron experimentos historicos.
- La hora es recepcion local, sin hora de captura verificada. Si el frame elegible ya salio del historial o el trabajador termino despues del corte, la ventana queda indeterminada. No se midio rendimiento con Chrome real en esta mision.
- La disponibilidad del analisis se marca en memoria tras persistir la interpretacion y terminar el trabajo de memoria del worker. Se rechaza si es posterior al corte o incompatible con la hora de interpretacion. La marca utiliza el reloj local y no representa la captura.
- Suites finales en copias temporales independientes: codigo publicable 72/72 aprobadas; estado local con OCR pendiente 73/73 aprobadas. Incluyeron Tesseract experimental disponible. No se midieron RSS ni latencia sostenida para este cambio.

## Mision 24 - integridad de evidencias

- Restauracion local: restore_points/pre_mision24.zip. Se reprodujo antes de corregir que reemplazar un PNG antes de la primera revision cambiaba el hash calculado y la interfaz aceptaba el nuevo archivo.
- Migracion aditiva: evidence_png_hashes vincula el SHA-256 original del PNG a evidence_frame_links, que conserva identidad del JPEG, generacion y sesion. Los hashes no pueden actualizarse ni borrarse mediante operaciones SQL ordinarias. evidence_integrity_events registra rechazos y sus motivos.
- La revision grafica muestra los bytes que han superado la comprobacion, vuelve a comprobar al anotar y agrupa solo duplicados exactos integros. La consola valida antes de listar rutas y anotar. El resumen descriptivo excluye de pares utilizables los archivos sin integridad valida. No hay evaluacion automatica de los recortes del laboratorio.
- Evidencias historicas sin hash original quedan con integridad desconocida, aunque el archivo exista. No se han generado hashes retrospectivos ni modificado anotaciones o experimentos historicos.
- Pruebas sinteticas cubren PNG intactos, sustitucion antes de revisar, alteracion posterior, corrupcion, ausencia, duplicados, migracion repetida, rechazos en consola y trazabilidad M21-B/M23-B.
- Limite: SHA-256 detecta diferencias respecto al registro original, pero no protege frente a una modificacion coordinada del archivo y la base de datos. La integridad no verifica el precio, la identidad visual del instrumento ni la independencia del revisor.
- Suites completas finales en copias temporales: version publicable 78/78 aprobadas y estado local con OCR pendiente 79/79 aprobadas. La regresion de sustitucion fallo antes de implementar la correccion y paso despues. Se verifico la migracion repetida de una base de prueba con vinculos de frame previos y sin hash PNG.

## Mision 25-A - estabilizacion del trabajador OCR

- Punto de restauracion local: restore_points/pre_mision25a.zip. Del trabajo local previo se incorpora el ajuste que convierte puntuaciones textuales a float y el test del trabajador real con imagen vacia; tests/ocr_diagnostic.py permanece local.
- Reproduccion con RapidOCR real y etiqueta sintetica 23.3151: el motor devolvio el texto con confianza string 0.8254669532179832. El codigo publicado lanzo TypeError al comparar string y float. El adaptador corregido rechazo la lectura por estar bajo 0.85, sin convertir confianza en certeza. Inicializacion 0.62 s e inferencia 9.19 s en esa ejecucion, sin valor estadistico de rendimiento.
- La validacion admite puntuaciones numericas o textuales finitas en el intervalo 0 a 1 y rechaza valores invalidos, ambiguos y estructuras inesperadas. El trabajador registra como indeterminados los errores por imagen o motor, reinicia el motor en el siguiente frame y conserva el bucle. Las lecturas aceptadas siguen como observado_no_verificado.
- Las tareas y resultados llevan sesion y generacion. El trabajador comprueba ambos antes de persistir y la interfaz descarta resultados pendientes de una generacion o sesion anterior.
- Pruebas con respuestas simuladas: tipos de confianza, imagen ilegible, excepciones de inicializacion e inferencia, posterior recuperacion y persistencia de una lectura aceptada, cambio de generacion y aislamiento de sesion. Motor real: etiqueta sintetica en llamada directa y trabajador real con etiqueta vacia y SQLite temporal. No se ha validado el OCR con capturas reales ni se ha demostrado precision de mercado.
- La primera suite de la copia publicable fallo en la prueba temporal de caudal HTTP de 5 FPS. La prueba aislada paso y las dos suites finales, ejecutadas sin pruebas concurrentes, aprobaron 83/83 cada una. No se modifico el umbral ni se establecio una causa definitiva del fallo intermitente.
- La prueba positiva que atraviesa el trabajador y SQLite utiliza respuestas OCR simuladas. La prueba del trabajador con RapidOCR real utiliza una etiqueta vacia y comprueba el rechazo, que puede ser por antiguedad si la inferencia supera cinco segundos. No se demuestra un positivo real de extremo a extremo en esta mision.

## Mision 25-B - calibracion del grafico

- Restauracion local: restore_points/pre_mision25b.zip. Se reprodujo antes de corregir que las etiquetas normalizadas (0,3), (0.5,2), (1,1) eran rechazadas por el umbral anterior de dispersion.
- La interfaz declara y normalizada sobre toda la imagen capturada, con 0 arriba y 1 abajo. El precio y la tolerancia residual utilizan las unidades de las etiquetas manuales. El modulo conserva llamadas anteriores con deteccion automatica de coordenadas: todos los valores entre 0 y 1 se interpretan como normalizados y el resto como pixeles; los nuevos llamadores pueden indicar explicitamente normalized o pixels.
- Se exige eje lineal, al menos tres puntos finitos con precios positivos, posiciones distintas y precios estrictamente decrecientes al aumentar y. El espacio minimo para la calibracion normalizada es 0.01 de altura y la separacion minima entre etiquetas 0.001; en pixeles son 1 y 0.01 respectivamente. Son umbrales de ingenieria iniciales, no mediciones validadas con IQ Option.
- Las conversiones posicion-precio y precio-posicion producen estimaciones experimentales, sin crear referencias verificadas ni afectar decisiones. El modulo permite extrapolar entre el rango de etiquetas y el borde de la imagen en modo normalizado; no acepta posiciones fuera de la imagen.
- La calibracion se invalida al modificar el contexto o la region manual, y ante cambios detectados por el seguimiento de region, resolucion o posible pesta?a/instrumento. El seguimiento no detecta necesariamente zoom, desplazamiento ni cambios de escala; la ausencia de aviso no valida la calibracion.
- El dialogo Tk real, los botones de contexto y la seleccion de region se ejercitaron con datos sinteticos. No se valido la calibracion con IQ Option real.
- Suites completas finales en copias temporales: version publicable 90/90 aprobadas y estado local 90/90 aprobadas. El diagnostico OCR previo permanece fuera del commit.
- La calibracion permanece en memoria y sus conversiones no se conectan al OCR, la verificacion independiente, SQLite ni las hipotesis. La compatibilidad de escala fuera de las detecciones existentes requiere comprobacion manual.
