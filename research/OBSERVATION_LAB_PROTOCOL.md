# Laboratorio prospectivo de observación

Uso exclusivamente pasivo en demo u offline; las interpretaciones son heurísticas, no instrucciones. Ninguna anotación del laboratorio se convierte automáticamente en una referencia verificada ni se calculan tasas de acierto.

1. Ejecuta `.\.venv313\Scripts\python.exe src\main.py`, inicia el receptor y la extensión en la pestaña demo y espera el análisis de una sesión. Selecciona **Región…** y delimita manualmente solo el área del gráfico pertinente. Debe excluir saldo, operaciones, nombre, credenciales y cualquier otra información personal. El sistema no detecta datos personales dentro del recorte: no inicies el laboratorio si pueden aparecer alertas, menús u otros elementos privados sobre esa región.
2. Pulsa **Laboratorio…**, confirma la privacidad de la región y fija duración, intervalo y horizonte antes de iniciar. Límites: duración 1–600 s, intervalo 5–600 s, horizonte 1–60 s, máximo 120 ventanas y 20 MiB de PNG por experimento. Las ventanas se registran antes de procesarlas. No hacen falta comandos durante la observación; **Detener lab** marca como ausentes las ventanas pendientes. La finalización normal incluye el horizonte posterior de la última ventana.
3. Se congela la interpretación más reciente de la misma sesión disponible antes del instante programado, siempre que no tenga más de cinco segundos de antigüedad. Se anotan AUSENCIA y motivo cuando faltan datos o se atiende tarde. Los recortes inicial y posterior se generan únicamente desde la región aprobada, si existe un frame de la misma sesión recibido como máximo cinco segundos antes del instante y no posterior a él. Se registran horarios UTC de programación y recepción, que no prueban la hora real de captura. Los recortes se almacenan bajo `research/benchmarks/real_private/observation_lab/`, ignorado por Git; los metadatos quedan en `lab.sqlite3`, también ignorado.
4. Tras la sesión, un revisor independiente puede listar recortes pendientes sin ver hipótesis:

   ```powershell
   .\.venv313\Scripts\python.exe tools\review_lab_evidence.py --db .\lab.sqlite3 pendientes
   ```

   El revisor abre el recorte indicado y anota, usando un seudónimo y sin consultar resultados del modelo:

   ```powershell
   .\.venv313\Scripts\python.exe tools\review_lab_evidence.py --db .\lab.sqlite3 anotar --evidencia ID --estado legible --precio 1.2345 --revisor R1
   ```

   El precio es un ejemplo sintáctico. Para `ambiguo` o `ilegible` no se añade `--precio`. Una anotación es una revisión declarada, no prueba independiente y la evidencia permanece `no_verificado`.

El sistema no puede garantizar ausencia de información personal que aparezca posteriormente dentro de una región aprobada; la supervisión del entorno y la revisión de los recortes son necesarias. Los límites son por sesión, no una política global de retención; el propietario debe revisar el espacio local. Una interrupción abrupta del proceso o del equipo puede dejar ventanas preinscritas sin decisión, que deben tratarse como incompletas; no se recuperan automáticamente. Desde 21-B los experimentos nuevos requieren identidad exacta del frame analizado para el recorte inicial; si no está disponible, la ventana queda indeterminada. Esta comprobación no puede aplicarse retroactivamente a 001 y 002. La sincronización visual con IQ Option y las propiedades estadísticas con datos reales no han sido verificadas. No se debe utilizar el banco para evaluar aciertos hasta resolver estos límites y establecer validación independiente.
