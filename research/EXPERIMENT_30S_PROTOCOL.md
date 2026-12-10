# Experimento preliminar de 30 segundos

Uso pasivo y demo/offline. Esta prueba mide movimiento visual comparado con una hipótesis heurística; no representa una operación ni valida rentabilidad. No hay capacidad predictiva demostrada.

## Auditoría y límites

El trabajador visual registra imágenes procesadas como `observations` y el resultado heurístico como `interpretations`; el flujo anterior crea hipótesis solo al cambiar entre ALZA y BAJA. Eso deja fuera abstenciones y no constituye una muestra prospectiva completa. El nuevo flujo usa las tablas existentes y agrega `experiment_trials` y `experiment_outcomes`: registra la interpretación específica, versión, sesión, hora UTC de inscripción y referencia inicial; conserva ESPERA y DATOS INSUFICIENTES como abstenciones. La salida posterior es ALZA, BAJA, EMPATE, ESPERA o INDETERMINADO, y no equivale al resultado de un contrato.

La interpretación y la observación deben tener menos de cinco segundos de antigüedad al inscribir. En ALZA/BAJA se requiere una referencia inicial de la misma sesión e instrumento, con revisión independiente declarada y fecha no futura de hasta cinco segundos. El resultado se calcula a partir de una segunda referencia de la misma sesión, instrumento, fuente y reloj, dentro de una tolerancia fijada previamente respecto a 30 segundos. El código impide cerrar antes del horizonte, rechaza referencias futuras y no permite reemplazar un resultado ya guardado. La hora disponible es local de recepción o registro, **no una hora de captura verificada**; el contenido de la imagen no permite garantizar por sí mismo que no haya demoras anteriores. La independencia de la revisión es una declaración humana, no una propiedad que el programa pueda demostrar.

No hay todavía un planificador de ventanas ni captura automática de ocasiones sin frame: el código registra abstenciones de interpretaciones que se inscriben, pero no garantiza que se inscriban todas las ocasiones. Por ello **no debe calcularse una tasa de acierto a partir de una selección manual**. Antes de un experimento inferencial hace falta preregistrar e implementar la enumeración completa de ventanas, marcar las ausentes, congelar el plan y auditar la cobertura. La primera sesión sirve para comprobar el procedimiento, no para demostrar viabilidad estadística.

## Procedimiento humano preliminar

1. En demo, registrar por adelantado instrumento, modalidad, temporalidad, periodos de observación, calendario fijo de ventanas, tolerancia (máximo 5 segundos) y responsable independiente. Mantener registro de todas las ventanas, incluso las que carezcan de frame. No cambiar reglas ni excluir casos después de ver resultados.
2. Usar una fuente visual independiente y comparable para anotar el valor visible y revisar manualmente su exactitud, sin usar OCR ni consultar el resultado futuro. Anotar la hora local de entrada y la procedencia; si no se puede verificar el valor, la sesión o el momento, abstenerse. No registrar información de cuenta.
3. Con la aplicación en marcha, buscar la sesión en la base local y listar interpretaciones recientes:

   ```powershell
   .\.venv313\Scripts\python.exe tools\experiment_30s.py --db .\lab.sqlite3 interpretaciones --session ID_SESION
   ```

4. Para una interpretación ALZA/BAJA, introducir la referencia inicial manual y revisar el valor **antes** de registrar el ensayo. El comando usa la hora de entrada local, no pretende recuperar una hora de captura:

   ```powershell
   .\.venv313\Scripts\python.exe tools\experiment_30s.py --db .\lab.sqlite3 referencia --session ID_SESION --instrumento INSTRUMENTO --precio 1.2345 --revisor REVISOR --procedencia FUENTE_INDEPENDIENTE
   .\.venv313\Scripts\python.exe tools\experiment_30s.py --db .\lab.sqlite3 registrar --interpretacion ID_INTERPRETACION --referencia ID_REFERENCIA
   ```

   Los valores son ejemplos sintácticos; no son cotizaciones. La ventana máxima de cinco segundos hace que la entrada manual pueda resultar demasiado lenta: si se rechaza, registrar la ventana como ausente en el registro externo del plan, sin forzar ni alterar marcas de tiempo. Para ESPERAR o DATOS INSUFICIENTES, registrar sin `--referencia`.
5. Tras 30 segundos, el responsable independiente anota un segundo valor comparable usando el mismo comando `referencia` y evalúa con `evaluar --ensayo ID_ENSAYO --referencia ID_REFERENCIA_FINAL --tolerancia 1`. Si no hay referencia comparable, ejecutar `evaluar --ensayo ID_ENSAYO` y se conservará INDETERMINADO. Las abstenciones se cierran sin referencia. No editar retrospectivamente hipótesis ni resultados.
6. Conservar la base exclusivamente local y documentar las ventanas omitidas y los motivos. La revisión visual real y el mecanismo de inscripción completa de ventanas siguen pendientes antes de extraer conclusiones.
