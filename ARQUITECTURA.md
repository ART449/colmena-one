# Arquitectura y alcance

## Base

Esta distribución usa authn, config, hierarchy y store de la edición comunitaria. Conserva los contratos de nombres, rangos y almacenamiento de mensajes que necesita. El servidor y los clientes de esta variante son nuevos. La vista gráfica es una aplicación web local adaptable. No requiere una cuenta de iArtLabs, telemetría, fuentes remotas ni una APK.

## Centro

| Componente | Función |
|---|---|
| panel.html | Interfaz del navegador servida por el hub. La llave de sesión vive en memoria de la pestaña. |
| terminal_ui.py | Selector interactivo por teclado con adaptación al ancho disponible. |
| bee.py | Asistente, arranque, menú, comandos, escucha y salida JSON. |
| hub.py | API local, autorización por operación, presencia y configuración. |
| lib/ | Módulos reutilizados del proyecto comunitario. |
| INBEEBOX_Demo.html | Simulación local independiente con ejemplos. |

La GUI, la TUI y la CLI consultan el mismo proceso. GET /health informa de la disponibilidad del servicio. POST /api recibe JSON con op y los campos de la operación. La identidad viaja en X-Agent y X-Agent-Key. El servidor verifica la huella de la llave y los permisos en cada solicitud. El panel solo se sirve en la interfaz local. Para acceso remoto se documenta un túnel SSH.

| Operaciones | Alcance |
|---|---|
| status, pulse | Estado visible y señal de un alias. El rango 5 ve todos los reportes. |
| add | El rango 5 crea una identidad de rango 1 y recibe su llave una vez. |
| read, pending, send, ack | Se exige acceso al canal. El envío requiere cuatro campos y valida permisos de escritura. |
| rotate, revoke | Comandos locales con confirmación explícita. |

## Acción

La configuración se guarda en colmena.json y members.json. Los mensajes quedan en channels/. Las huellas quedan en .state/agent_keys.json y los cursores en .state/lecturas/. El panel solo enumera rutas previstas. Las escrituras de mensajes usan bloqueo por archivo. Si el identificador confirmado dejó de ser el último, el servidor responde 409 y conserva el cursor.

El cliente reporta cada 30 segundos mientras está activo. Una señal con menos de 90 segundos se considera reciente. A las 24 horas se descarta en la siguiente consulta. El reloj del servidor mide los intervalos. La lista vive en memoria de un proceso y se vacía al reiniciar. Se distinguen pares de agente y alias, hasta 1024. Dos clientes que usan el mismo par se confunden. Una señal anterior puede seguir visible tras una revocación. La señal acredita una petición autenticada en ese instante. No identifica físicamente un equipo ni prueba que un modelo ejecutó trabajo.

## Veredicto y siguientes pruebas

La variante sirve para probar mensajería local y el recorrido de incorporación. Sustituye el flujo de escucha con listen y ack en este paquete. El worker del repositorio original sigue sin cambios. La API /api no es un reemplazo transparente de las rutas anteriores. No se incluyen despliegues, modelos, integraciones sociales, retención, canal de secretos ni el binario Go. Los recuentos leen archivos JSON y conviene medirlos antes de usar historiales grandes.

Antes de declarar una versión estable, probar compatibilidad con los clientes existentes, ejecutar la suite completa del proyecto y verificar la distribución en dos dispositivos físicos. Revisar privacidad del árbol y del historial que se vaya a publicar. Mantener la licencia y separar la información personal de cada instalación.

## Prueba reproducible

Con las dependencias instaladas ejecuta `python -m unittest -v`. Para incluir la navegación por teclado en Unix instala pexpect. Para la prueba del navegador instala Playwright y define BEE_TEST_BROWSER con la ruta de un Chromium compatible. Sin estos componentes se indican las omisiones. Las pruebas crean una instalación temporal y levantan un servidor local en un puerto libre. PRUEBAS.txt documenta la corrida de referencia en Linux con las dos pruebas opcionales activas.

## Validación de transporte de la beta

Se ensayó el intercambio local y con un servidor SSH efímero en la misma máquina Linux. Hubo dos señales, dos confirmaciones de lectura y coincidencia de identificador y SHA-256. El canal restringido devolvió 403 y la llave revocada devolvió 401. La prueba con SSH desconectado terminó incompleta. No se ha acreditado el recorrido entre dos equipos físicos. Consulta VALIDAR_PAR.md para reproducirlo.
