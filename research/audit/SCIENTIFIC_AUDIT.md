# Auditor?a cient?fica y de implementaci?n ? 2026-12-10

La biblioteca contiene diez vol?menes en tres archivos originales. Los vol?menes 03?10 ocupan dos p?ginas cada uno del PDF compuesto. El ?ndice conserva hashes, p?ginas y fuentes. El material es s?ntesis narrativa y propuestas; su bibliograf?a no constituye evidencia de eficacia en este producto.

## Estado observado

- Captura de pesta?a mediante tabCapture y documento offscreen, JPEG peri?dico y receptor local con restricci?n de origen. El propietario confirm? funcionamiento a 1 FPS en la misi?n 07. Esta auditor?a no realiz? una nueva captura.
- ROI manual normalizada; OpenCV identifica candidatos por HSV, anchura y espaciamiento. La regi?n autom?tica es heur?stica. Cuerpos y mechas son medidas en pantalla, no OHLC. No hay evaluaci?n de precisi?n con capturas reales anotadas.
- Doce reglas de patrones devuelven estados y fuentes. `recognize` marca una coincidencia como candidato porque no confirma cierre. La mayor?a de pruebas disponibles cubre pocos casos sint?ticos, no la matriz completa de doce reglas.
- `CandleTracker` estima desplazamiento horizontal usando geometr?a coincidente; usa t?tulo de pesta?a como indicio de cambio, no identifica instrumento ni zoom con fiabilidad. Puede confundir movimientos verticales, cambio de escala o correspondencias coincidentes.
- `LabStore` registra sesiones, observaciones, velas, patrones, hip?tesis y evaluaciones. No hay tablas para fuente, regla, evidencia, errores o experimentos, ni garant?a general append-only. `expire_due` actualiza evaluaciones pendientes como indeterminadas. Las hip?tesis no se eval?an autom?ticamente a favor/en contra.
- Misi?n 08 registr? 32 pruebas aprobadas tras repetici?n y dos errores intermitentes WinError 10053 en una corrida anterior. Pruebas no ejecutadas en esta auditor?a documental.

## Evaluaci?n H05 y H06

Identidad de instrumento, marca OTC, modalidad y temporalidad no se extraen ni verifican. `capture_title` es t?tulo de pesta?a. `LabStore.record` acepta title pero guarda `instrument=None` y `timeframe` suele estar ausente. OTC es una modalidad de negociaci?n, no una explicaci?n del origen de la cotizaci?n ni sin?nimo del Forex interbancario. El contrato y la cuenta concreta no se verificaron.

`main.py` asigna `time.time()` al recibir un JPEG; no es timestamp de captura del navegador. `lab_store.utcnow()` registra hora de an?lisis/insertado. No hay trazabilidad de reloj, secuencia de frame, sincronizaci?n ni uncertainty. La frescura es una regla de 5 segundos y no prueba calidad visual o sincron?a.

Una vela de 60 s no determina la referencia en t+30 s, particularmente si se cruza su cierre. Sin dos cotizaciones verificadas, sus timestamps, fuente y tolerancia temporal, la evaluaci?n debe ser INDETERMINADA. El actual vencimiento por falta de datos es conservador, pero no constituye evaluaci?n de mercado ni registra por s? solo una referencia ausente con evidencia de muestreo.

La calibraci?n `precio=a*y+b` requiere eje lineal verificado, al menos dos etiquetas independientes y comprobaci?n adicional; ejes logar?tmicos requieren modelo distinto. Zoom y desplazamientos invalidan calibraci?n y correspondencias. El proyecto no incorpora OCR, calibraci?n, fuente de precio, verificaci?n de reloj ni un banco de etiquetas independiente. El flujo actual captura toda la pesta?a, que puede contener balance u otros datos; se necesita una pol?tica expl?cita de minimizaci?n antes de guardar im?genes.

## Trazabilidad y evidencia externa

Las fuentes originales est?n enumeradas en el ?ndice y en las p?ginas indicadas de cada PDF. No se consultaron art?culos originales en esta ejecuci?n; su accesibilidad y resultados se consideran no verificados independientemente. La documentaci?n de Chrome/OpenCV citada por el volumen 06 es una fuente t?cnica, no validaci?n cient?fica del detector. H05 y H06 son planes propuestos, no resultados.
