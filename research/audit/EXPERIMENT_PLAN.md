# Plan de experimentos reproducibles

Todos los estudios son pasivos en demo u offline. Registrar hip?tesis, protocolo, reglas congeladas, hashes de datos/c?digo, poblaci?n, tolerancias, muestra objetivo y umbrales de aceptaci?n antes de observar el conjunto final. Reservar sesiones completas posteriores como prueba; separar cronol?gicamente desarrollo, validaci?n y test, purgar ventanas solapadas y aplicar gap al menos igual al horizonte y mayor si la dependencia lo requiere. Reportar tama?o de muestra, faltantes, abstenciones, intervalos por bloques de sesi?n y resultados negativos. No utilizar Brier sin probabilidades calibradas ni presentar cobertura como precisi?n.

## H05-01 ? validez de medici?n, prioridad cr?tica

- H0: la cobertura y el error de identificaci?n, timestamp y referencia no alcanzan los umbrales de ingenier?a preregistrados.
- Variables: instrumento literal, OTC/no OTC, modalidad, demo, timeframe, captured/received/observed UTC, edad, fuente de cotizaci?n, precisi?n, t0 y t+30/60, huecos y desviaci?n del reloj.
- Baseline: registro manual independiente con reloj contrastado y referencias visibles o feed autorizado con procedencia. No usar Forex convencional como verdad del producto OTC.
- Datos: sesiones demo consecutivas y anotaciones independientes por sesi?n, dispositivo y modalidad. Registrar la incertidumbre temporal y los frames ausentes.
- M?tricas: exactitud de identidad/modalidad, cobertura de timeframe, error y sesgo temporal, p?rdida de frames, error de cotizaci?n contra referencia, cobertura y tasa indeterminada.
- Aceptaci?n: umbrales y tama?os de muestra fijados antes de recoger test; cumplimiento en cada modalidad y verificaci?n independiente. Hoy no hay valores medidos para fijar umbrales emp?ricos.
- Abstenerse si identidad, hora, escala, fuente o referencia dentro de la tolerancia faltan. No sustituir t+30 por el cierre de una vela de 60 s ni interpolar ficticiamente.

## H06-01 ? robustez visual, prioridad cr?tica

- H0: la segmentaci?n no alcanza requisitos predefinidos de localizaci?n y abstenci?n en sesiones no vistas.
- Variables: ROI, tema, resoluci?n, zoom/pan, compresi?n, cuerpo, mechas, orden, controles falsos, cierre y latencia.
- Baselines: ROI manual y anotaciones humanas independientes; im?genes sint?ticas generadas con OHLC conocidos. Concordancia entre anotadores antes de puntuar.
- Datos: variedad sint?tica y capturas demo autorizadas, redactadas y divididas por sesi?n, instrumento y fecha; nunca dividir frames casi id?nticos entre conjuntos.
- M?tricas: precisi?n/recall/F1 de vela y patr?n por clase, IoU, error en p?xeles, tasa de falsos botones y abstenci?n, latencia p50/p95; error de precio solo con referencia calibrada.
- Aceptaci?n: requisitos cuantitativos predefinidos por clase y estrato; evidencia visual revisable y prueba bloqueada no usada para ajustar. Abstenerse ante ROI incierta, escala inestable, zoom, frame viejo, instrumentos desconocidos o poca concordancia.

## Resto de vol?menes

| ID | H0 y comparaci?n | Datos, m?tricas y aceptaci?n espec?fica | Abstenci?n |
|---|---|---|---|
| H01 | Geometr?a + contexto no mejora baseline geom?trico | OHLC temporal verificado; cobertura y desempe?o fuera de muestra, intervalo por sesi?n y umbral predefinido | OHLC ausente |
| H02 | Patrones no se reconocen mejor que baseline simple | Im?genes etiquetadas; precisi?n/recall/F1 por clase y cierre | Etiqueta o cierre ambiguo |
| H03 | Estructura causal no a?ade informaci?n | Pivotes confirmados y ATR, comparar modelo id?ntico sin estructura; Brier solo si calibrado | Pivote no confirmado o ATR inv?lido |
| H04 | Indicadores no aportan frente a retornos base | OHLC cerrado, ventanas congeladas; error de c?lculo vs referencia y rendimiento por r?gimen | Calentamiento o faltantes |
| H07 | Modelo complejo no mejora detector/base lineal | Dataset versionado y splits por sesi?n; macro-F1, calibraci?n y cobertura | Datos insuficientes/fuera de distribuci?n |
| H08 | Experimento no es reproducible o no supera baseline | Dos ejecuciones con semillas fijas, diferencias y tolerancias registradas, bootstrap por sesi?n | Fuga, split inv?lido o muestra insuficiente |
| H09 | Detector de drift no mejora referencia sin alarma | Cambios de tema sint?ticos y datos demo; demora, falsas alarmas, degradaci?n | Etiquetas futuras pendientes |
| H10 | Simulaci?n difiere de f?rmulas bajo supuestos | Datos hipot?ticos; error contra f?rmula, sensibilidad a pagos/empates y l?mites conocidos | Pago o pol?tica desconocidos; no inferir rentabilidad |

Todos estos estudios comparten preregistro, muestra objetivo, separaci?n cronol?gica, criterios fijados previamente y documentaci?n de limitaciones. H01?H04, H07 y H08 requieren fuentes originales y referencias num?ricas independientes; H09 necesita eventos etiquetados; H10 es educativo y no estima desempe?o financiero real.
