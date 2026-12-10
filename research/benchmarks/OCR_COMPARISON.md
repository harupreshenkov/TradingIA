# Benchmark OCR ? parcial

El conjunto final contiene 70 etiquetas v?lidas y 30 negativas. `generate_fixtures.py` genera 30 muestras de referencia, 20 de desarrollo y 100 de evaluaci?n. Las im?genes son sint?ticas, con Arial instalado en Windows; `fixtures/labels.json` contiene etiquetas. Las im?genes y fixtures locales se excluyen de Git por la pol?tica de capturas, incluso si son sint?ticas.

RapidOCR 1.2.3 / ONNX Runtime 1.32.0 / OpenCV 5.1.0, pipeline actual sin ajustes: 13/70 exactas (18,57 %), 0 v?lidas incorrectas aceptadas, 57 v?lidas rechazadas, 0/30 negativos aceptados; mediana 1640,9 ms, p95 2170,5 ms, inicializaci?n 511,1 ms. Memoria no medida. Los primeros diez casos se ejecutaron durante una suite concurrente y sus tiempos pueden estar afectados. `rapidocr_final.json` conserva cada resultado.

Tesseract no estaba disponible en PATH. No se desarroll? a?n una comparaci?n independiente de plantillas OpenCV. PaddleOCR no estaba instalado ni se comprob? su compatibilidad. No se puede recomendar un ganador ni declarar terminado el benchmark.

Repetir secuencialmente en entorno aislado y medir memoria, completar los dem?s candidatos, verificar versiones y registrar todos los par?metros antes de seleccionar. Las im?genes generadas no demuestran desempe?o en IQ Option.


## Tesseract ? misi?n 17-D

Tesseract 5.5.3.20260724, `eng`, PSM 7, sin lista blanca y confianza m?nima 85. Seleccionado antes de evaluar el conjunto final a partir de 20 ejemplos de desarrollo v?lidos. Desarrollo: 19/20 exactos, ning?n error aceptado.

Final, 70 v?lidos y 30 negativos: 69 exactos, un rechazo v?lido, cero v?lidos incorrectos aceptados y tres negativos aceptados. Los tres negativos conten?an `12.O345` y el motor ley? `12.0345`. Cobertura v?lida 98,57 %; rechazo de negativos 27/30 (90 %); mediana 178,85 ms, p95 por rango m?s pr?ximo 214,9 ms. Comando `--version`: 37,8 ms; no representa inicializaci?n interna reutilizable, porque cada imagen inicia un proceso Tesseract independiente. Memoria no medida.

El benchmark se complet?, pero el motor no cumple el requisito de cero negativos aceptados. RapidOCR en la ejecuci?n previa tuvo 13/70 exactos y 0/30 negativos aceptados, con p95 2170,5 ms; las primeras diez muestras coincidieron con una suite concurrente y ese p95 no es estrictamente comparable. Ambos conjuntos son sint?ticos y comparten Arial; no se ha validado IQ Option real.

Procedencia: instalador 64 bits enlazado por UB Mannheim en https://github.com/UB-Mannheim/tesseract/wiki . SHA-256 `bee9e3434bd94fd65387d9be28cd467a41f61b1275383b55b0f59a1331270ae4`, coincidente con el digest de la versi?n oficial GitHub 5.5.3. Windows identific? al firmante Universit?t Mannheim, pero Authenticode devolvi? `UnknownError` por certificado fuera del periodo de validez. Instalaci?n aislada, sin cambio de dependencias de producci?n.
