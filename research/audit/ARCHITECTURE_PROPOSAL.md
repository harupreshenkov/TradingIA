# Arquitectura evolutiva propuesta

Mantener los m?dulos actuales y a?adir interfaces peque?as conforme haya evidencia. Ning?n m?dulo de an?lisis invoca ?rdenes ni controla la interfaz del broker.

| M?dulo | Responsabilidad | Contrato m?nimo | Dependencias |
|---|---|---|---|
| Knowledge | Cat?logo versionado, fuentes y reglas | source_id, hash, p?ginas, rule_id, versi?n, umbrales y evidencia | Biblioteca local |
| Vision | ROI, calidad y objetos geom?tricos | frame_id, dimensiones, ROI, bbox, incertidumbre, coordenadas normalizadas | Captura existente; Knowledge |
| Temporal | Asociar observaciones y detectar discontinuidad | track_id, m?todo, timestamp, shift, estado y motivo de ambig?edad | Vision; identidad y escala |
| Patterns | Aplicar reglas a velas con estado expl?cito | rule_id, versi?n, candle_ids, estado, evidencia y contexto | Knowledge, Temporal |
| Context | Tendencia y estructura observada | ventana causal, unidades, pivotes y cu?ndo se confirmaron, abstenci?n | Temporal; OHLC verificado cuando aplique |
| Intelligence | Hip?tesis inmutables, sin recomendaci?n | id, observaci?n inicial, evidencia, contradicciones, calidad, versi?n | Context, Patterns |
| Memory | Eventos y evidencia auditables | id, UTC, procedencia, integridad, versi?n, estado de privacidad | SQLite y migraciones |
| Research Lab | Dise?o y ejecuci?n reproducibles | hypothesis_id, dataset hash, split, baseline, m?trica, abstenciones | Memory; datos validados |
| Learning | Candidatos congelados y registro de versiones | dataset/modelo/hash, disponibilidad temporal, m?tricas, aprobaci?n | Research Lab; etiquetas verificadas |

FrameEnvelope debe separar captured_at_utc (solo si conocido), received_at_utc, monotonic durations, origen, secuencia, tama?o, hash opcional y calidad. InstrumentContext debe incluir identificador exacto, OTC, modalidad, timeframe, provenance y status unknown/verified. PriceReference debe contener valor, unidad, fuente, instante, precisi?n, incertidumbre y calibraci?n; no derivarlo de p?xeles sin evidencia. Evaluaci?n debe ser evento posterior inmutable y referenciar horizonte y disponibilidad de datos.

## SQLite

Mantener tablas actuales como origen legado. Proponer migraciones versionadas y nuevas tablas `sources`, `rules`, `evidence`, `errors`, `experiments`, `dataset_versions`, `model_versions` y eventos de rectificaci?n. Separar `visual_evaluations` y `demo_manual_results`, registrar autor/origen y FK. A?adir procedencia temporal, hash y estado de validaci?n a observaciones, versiones de motor por evento, restricciones e ?ndices de deduplicaci?n con claves estables. Evitar sobrescrituras: resultado pendiente y resoluci?n como eventos append-only. La actual `UNIQUE(hypothesis_id,horizon_seconds,kind)` no garantiza unicidad cuando horizon es NULL en SQLite. `pattern_events` por candle_id depende de seguimiento a?n ambiguo.

No almacenar balances, credenciales ni datos personales. Elegir por defecto no guardar im?genes; si se autoriza evidencia, recortar/redactar antes de persistir, registrar hash, consentimiento, ubicaci?n, retenci?n y controles de acceso. No aplicar migraciones durante la auditor?a.
