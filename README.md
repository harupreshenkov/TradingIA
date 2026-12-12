# IQ Option Visual Reader 0.3

Captura exclusivamente el vídeo de la pestaña que el usuario elige desde el icono de Chrome y presenta imágenes localmente en la aplicación Python. Incluye un prototipo heurístico de observación de píxeles. No captura audio ni interactúa con IQ Option; las herramientas de evidencia pueden guardar recortes locales con intervención del usuario.

La ventana principal ofrece **Abrir/cerrar scanner** para mostrar un panel flotante compacto de observación demo. El estado de interpretación usa verde para ALZA, rojo para BAJA, amarillo para ESPERAR y gris para datos insuficientes; también muestra conexión, instrumento, horizonte y un resumen breve. El panel comparte los datos de la aplicación y oculta las lecturas direccionales si se interrumpe la conexión o el análisis queda obsoleto. Su opción **Siempre visible** es voluntaria y cerrarlo no detiene la captura. ALZA y BAJA son descripciones heurísticas no validadas, no instrucciones de operación. El laboratorio puede guardar recortes locales únicamente cuando se habilita y se aprueba una región manual.

## Requisitos

- Windows 10/11.
- Python 3.10 o superior con Tcl/Tk disponible para la interfaz.
- Google Chrome 116 o superior.
- IQ Option abierto en la pestaña que se quiere observar.

## Instalar y ejecutar el lector

Desde PowerShell, en la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src\main.py
```

Pulsa **Iniciar receptor** en la aplicación. El receptor escucha únicamente en `127.0.0.1:8765`.

## Cargar la extensión descomprimida

1. Abre `chrome://extensions`.
2. Activa **Modo desarrollador**.
3. Pulsa **Cargar descomprimida**.
4. Selecciona la carpeta `extension` de este repositorio.
5. Fija la extensión en la barra de Chrome para tener accesible el icono.
6. Con el receptor Python iniciado, vuelve a la pestaña de IQ Option y haz clic en el icono de la extensión.
7. La extensión captura la pestaña activa. Haz clic otra vez en el icono para detener el flujo. Puedes cambiar a otras pestañas mientras Python sigue recibiendo la pestaña capturada.

El primer acceso a `127.0.0.1` puede requerir que Chrome permita a la extensión comunicarse con una aplicación local. Acepta el permiso si Chrome lo solicita. Si lo bloqueaste, revisa los permisos de red local/loopback para la extensión en la configuración de Chrome. La extensión realiza la solicitud desde su documento offscreen (no desde el service worker), incluye `targetAddressSpace: "loopback"` y limita las solicitudes al host local declarado.

La extensión fija su ID mediante una clave pública del manifiesto. El ID fijado es `gehcbkngejonjeebhbghaghmeibbeppa`. Si ya habías cargado una versión anterior sin esa clave, pulsa **Quitar** en `chrome://extensions` y vuelve a cargar la carpeta `extension`.

## Controles y límites

- **Iniciar receptor** habilita la recepción en Python; el usuario inicia la captura con el icono de Chrome, requisito de gesto explícito de `chrome.tabCapture`.
- **Detener** en Python solicita cerrar el stream; la extensión aplica la orden en su siguiente consulta de control.
- Si se cierra la pestaña capturada o termina su stream, Python informa que la pestaña dejó de transmitir.
- La frecuencia de recepción es configurable a 1, 2, 3 o 5 imágenes por segundo (predeterminado: 3); el ancho máximo predeterminado es 1280 píxeles. La observación visual se ejecuta en un hilo separado a un máximo de 1 FPS para mantener fluida la vista. El receptor conserva el frame más reciente, cuenta los descartes por saturación y no escribe imágenes al disco.
- El servidor acepta peticiones solo desde el origen exacto `chrome-extension://gehcbkngejonjeebhbghaghmeibbeppa` y escucha únicamente en `127.0.0.1`.

## Observaciones visuales experimentales

- Busca cuerpos verdes y rojos en una zona del gráfico estimada por proporciones de la imagen. La posición de la zona cambia con el diseño, zoom y tamaño de la pestaña.
- Si encuentra al menos tres cuerpos compatibles, muestra una tendencia y momentum aproximados a partir de su posición vertical, además de volatilidad relativa al área estimada.
- Marca la zona estimada y las velas candidatas en la vista previa. El panel muestra las velas de izquierda a derecha y un escenario condicional, sin precios, probabilidades ni predicción.
- Si no reconoce suficientes velas o los datos visibles son mixtos, indica **ESPERAR**. Esta heurística no está calibrada para todos los instrumentos, temas o escalas de IQ Option y requiere validación visual antes de confiar en ella.

## Pruebas automatizadas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para comprobar JavaScript y el manifiesto si tienes Node.js instalado:

```powershell
node --check extension\service-worker.js
node --check extension\offscreen.js
Get-Content extension\manifest.json -Raw | ConvertFrom-Json | Out-Null
```
