# Brechas priorizadas

| Prioridad | Brecha y evidencia de c?digo | Estado | Criterio para cerrar |
|---|---|---|---|
| Cr?tica | Identidad, OTC y temporalidad ausentes; `lab_store.record` guarda instrumento vac?o | Bloqueado | Identidad y modalidad confirmadas por entrada humana o fuente verificable, conservando desconocido |
| Cr?tica | `captured_at` realmente es recepci?n en `main.submit_frame` | Parcial | Definir relojes de captura/recepci?n/an?lisis y medir desfase, error y gaps |
| Cr?tica | Horizonte 30 s sin cotizaci?n inicial/final verificable | Incompatible con im?genes actuales | Referencias t0/t+30 con tolerancia y fuente; faltante => indeterminado |
| Cr?tica | ROI por colores, sin etiquetas independientes ni calibraci?n | Parcial | H06 con anotaciones separadas por sesi?n, m?tricas de error y abstenci?n |
| Alta | Asociaci?n horizontal por geometr?a; zoom, pan vertical e instrumento no identificados | Parcial | Secuencias rotuladas con zoom/pan, ambig?edad y cambio de instrumento |
| Alta | ?ltima vela posiblemente abierta; ninguna cerrada confirmada | Parcial | Reloj y temporalidad verificados o estado desconocido |
| Alta | `patterns.py` contiene 12 reglas; solo parte de los casos tiene prueba | Parcial | Positivos/negativos/ambiguos por regla y acuerdo humano independiente |
| Alta | Memoria carece de fuentes, evidencias, errores, experimentos, integridad y migraciones | Parcial | Esquema versionado, hashes, permisos, correcciones auditables y pol?tica de retenci?n |
| Alta | `expire_due` solo ejecuta durante actividad de an?lisis | Parcial | Procesamiento de vencimientos al reiniciar y registro de motivo/timestamp |
| Alta | Evaluaci?n manual existe como m?todo, sin interfaz | Parcial | Captura expl?cita de resultado demo con proveniencia y auditor?a |
| Media | Ideas usan centros en p?xeles sin calibrar y etiquetan ALZA/BAJA como hip?tesis | Parcial | No interpretar pan/zoom como cambio de precio; incorporar evidencia y abstenci?n |
| Media | Historial de interfaz en memoria limitado a 50, independiente de SQLite | Parcial | Consultar memoria fuera del hilo Tk y diferenciar sesiones |
| Media | Indicadores, validaci?n temporal, ML y drift | Pendiente | Primero H05/H06 y dataset independiente |
| Alta | Pantalla completa de pesta?a puede mostrar balance | Parcial | Minimizar o redactar evidencia, definir consentimiento, retenci?n y acceso |

No se modific? c?digo funcional. El umbral relajado de prueba de throughput de la misi?n 07 mide un fixture local y no certifica la frecuencia de captura real.
