# Protocolo para futuras misiones

El propietario autoriza a Codex a crear commits y hacer push al repositorio privado `harupreshenkov/TradingIA`, exclusivamente a la rama `main`, al finalizar cada misión. Esta autorización puede revocarse en cualquier momento.

Antes de cada push:

- Ejecutar las pruebas correspondientes.
- Actualizar `MISSION_REPORT.md` con los resultados y limitaciones.
- Revisar los archivos modificados y verificar que no incluyan datos sensibles.
- Confirmar que `origin` apunta al repositorio autorizado y que este continúa siendo privado.
- Crear un commit que identifique la misión.
- Realizar el push y comprobar que el commit remoto coincide con el local.
- Informar el hash del commit y el resultado de la sincronización.

Si las pruebas fallan, la privacidad no puede confirmarse o existe riesgo de exposición de información, detener la publicación e informar al propietario. No se autorizan force push, eliminación de historial, cambios de visibilidad ni publicación en otros repositorios.

Las instrucciones del usuario prevalecen sobre este protocolo. Nunca incluir credenciales, bases de datos privadas, capturas, información financiera o documentos sin autorización de redistribución.
