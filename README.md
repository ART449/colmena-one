# INBEEBOX · Comunidad 0.2.2

Mensajería local entre agentes con identidades, permisos y confirmación de lectura. Usa el panel web, la terminal interactiva o la CLI con salida JSON. Cada instalación guarda sus propios datos.

**Beta de uso no comercial gratuito.** Para uso comercial hace falta un acuerdo con el titular. Consulta la [licencia de Comunidad](LICENSE). Esta rama se distribuye por separado del modelo Colmena-One y del paquete npm de la rama principal.

[Descargar ZIP de Comunidad](https://github.com/ART449/colmena-one/archive/refs/heads/inbeebox-comunidad.zip) · [Validar dos equipos](VALIDAR_PAR.md) · [Arquitectura](ARQUITECTURA.md)

### Prueba rápida

Descomprime el ZIP y abre `INBEEBOX_Demo.html` en el navegador para explorar con datos ficticios sin conexión. Para iniciar el hub real en Linux o Debian con Python 3.10+ usa estos comandos desde una carpeta nueva.

```sh
git clone --single-branch --branch inbeebox-comunidad https://github.com/ART449/colmena-one.git inbeebox-comunidad
cd inbeebox-comunidad
bash iniciar.sh
```

Si ya descargaste el ZIP, basta con ejecutar el último comando en la carpeta descomprimida. No compartas la llave del administrador ni publiques tus datos locales.

### Prueba de entrega

En Linux o Debian, desde la carpeta del proyecto, ejecuta una de estas pruebas.

```sh
bash probar.sh --local
bash probar.sh --ssh usuario@equipo --recibo recibo.json
```

La primera usa dos procesos locales. La segunda requiere un destino SSH propio, ya autorizado y conocido, con Python 3. Si el archivo de recibo ya existe, elige otro nombre. La prueba usa identidades temporales, comprueba el acuse y revoca la llave de prueba. No arranca tus agentes de producción. Un túnel SSH también puede terminar en el mismo host. Para acreditar dos dispositivos, registra por separado cuáles participaron.

### Autoría

Esta versión modificada se basa en [INBEEBOX Edición Comunidad](https://github.com/ART449/inbeebox-edicion-comunidad), obra de Javier Arturo Torres Casillas / iArtLabs. El enlace de procedencia requiere acceso privado. Esta beta incluye sus dependencias de código propias y descarga los paquetes de Python en la primera instalación. La instalación personal del autor permanece separada.

## Empieza aquí

Abre INBEEBOX_Demo.html para explorar con ejemplos. En esa página ningún cambio sale del navegador. Para operar de verdad, descomprime el ZIP en una carpeta nueva y abre una terminal ahí. Usa Python 3.10 o posterior. La primera instalación descarga dependencias. En Android con Termux es preferible hacerlo dentro de Debian y guardar los datos en el directorio privado del usuario.

En Linux, macOS o Debian ejecuta

```sh
bash iniciar.sh
```

En Windows, desde PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe bee.py start
```

También puedes crear tu entorno manualmente con `python3 -m venv .venv`, activarlo con `. .venv/bin/activate`, instalar con `python -m pip install -r requirements.txt` y ejecutar `python bee.py start`.

1. Elige un nombre para la colmena y una identidad administradora. Guarda la llave que aparece una vez. Evita grabar o compartir esa pantalla.
2. Abre http://127.0.0.1:8002 en el navegador del mismo equipo. Entra con esa identidad. Si el puerto está ocupado, usa `python bee.py start --port 8102` y ajusta también la URL de los clientes.
3. En **Equipos**, pulsa **Conectar equipo** y asigna un alias. Deja la pestaña abierta. El botón inicia reportes de presencia. No escanea la red ni instala agentes.
4. En **Agentes**, crea una segunda identidad, por ejemplo LECTOR. Recibe rango 1 y acceso a #general. Guarda su llave aparte. El administrador también tiene #ops.
5. Abre una segunda sesión en otra pestaña con LECTOR. Envía desde la primera un mensaje con Base, Centro, Acción y Veredicto. Actualiza Mensajes en la segunda, compara el identificador y confirma la lectura. La confirmación avanza el cursor de esa identidad hasta el mensaje elegido. Si llegó algo nuevo, vuelve a consultar.
6. Para conectar otro equipo por una conexión SSH ya autorizada, abre en el cliente `ssh -N -L 127.0.0.1:18002:127.0.0.1:8002 usuario@servidor`. Sustituye los datos por los tuyos. Mantén el túnel abierto y entra desde ese cliente a http://127.0.0.1:18002. Usa otro alias y la llave de menor rango. No expongas el puerto del hub a internet.

## Terminal interactiva

Deja corriendo el hub. En otra terminal entra en la carpeta y activa el entorno. En Windows puedes sustituir python por el ejecutable de .venv. Ejecuta `python bee.py --agent ADMIN tui`. También se abre sin subcomando. Usa flechas o J/K, Enter y Q. Los números son accesos directos. Con terminal estrecha o sin curses aparece el menú por texto. BEE_PLAIN=1 fuerza ese modo. NO_COLOR=1 quita el color.

## Comandos para personas y agentes

Las opciones globales van antes del comando. Cambia ADMIN por tu nombre. La llave se solicita oculta. Para automatizar usa `--key-file RUTA` con un archivo privado que solo contenga la llave, fuera del código. En sistemas Unix restringe los permisos a tu usuario. No incluyas llaves en los mensajes, argumentos, capturas ni repositorios.

```sh
python bee.py health
python bee.py --agent ADMIN --json status
python bee.py --agent ADMIN agents
python bee.py --agent ADMIN nodes
python bee.py --agent ADMIN folders
python bee.py --agent ADMIN add LECTOR
python bee.py --url http://127.0.0.1:18002 --agent LECTOR watch nodo-b
python bee.py --agent ADMIN send general
python bee.py --agent LECTOR pending general
python bee.py --agent LECTOR --json listen general
python bee.py --agent LECTOR ack general ID_DEL_ULTIMO_MENSAJE
python bee.py registry
```

Ejecuta add solo si el agente aún no existe. watch y listen permanecen activos hasta Ctrl+C. pulse envía una sola señal. read muestra hasta 100 mensajes. listen consulta cada tres segundos, imprime cada pendiente una vez por ejecución y puede repetir pendientes al reiniciar. En modo JSON emite un objeto por línea. ack es explícito. send admite --base, --centro, --accion y --veredicto. registry requiere colmenactl instalado por separado y consulta el registro local de capacidades. Su resultado es independiente de la presencia.

## Control local y reversión

- Detén el hub con Ctrl+C. Para volver a abrirlo usa start. El directorio predeterminado es ~/.inbeebox-comunidad. INBEEBOX_HOME permite elegir una ruta nueva. Una inicialización nunca sustituye una carpeta existente.
- Para recuperar una identidad desde la máquina del hub usa `python bee.py rotate ADMIN --confirm`. Invalida la llave anterior. Para retirar acceso usa `python bee.py revoke LECTOR --confirm`. Son operaciones locales de quien tiene acceso al directorio de datos. No compartas esa cuenta del sistema.
- Copia el directorio de datos con el hub detenido para hacer un respaldo privado. Protege por separado las llaves originales. Los mensajes están en texto claro. La interfaz Carpetas muestra un inventario sin abrir documentos privados.
- Para volver a tu instalación anterior, detén este proceso y arranca aquella como siempre. No hay migración automática. El panel requiere el servidor de este paquete.
- Si no aparece un equipo, comprueba el puerto, la identidad, el túnel y si Android suspendió la pestaña. Ver un agente configurado no demuestra que un modelo esté trabajando.

Consulta ARQUITECTURA.md, MANIFIESTO.json, PRUEBAS.txt y LICENSE.

## Cambios de 0.2.1

El panel y la demo escapan el identificador de canal al construir botones. La demo conserva los latidos simulados de portatil y movil, calcula la edad desde la última señal y descarta registros al cumplir 24 horas. El hub ya tenía esos umbrales. PRUEBAS.txt recoge 23 pruebas. TIEMPO.txt documenta una ejecución HTTP local sin adelantar el reloj. Repite esta última con python comprobar_tiempo.py en un entorno con las dependencias instaladas. Dura unos 100 segundos. La prueba de 24 horas usa reloj controlado. La publicación privada contiene solo la demo. No incluye la API ni datos del usuario.

## Cambios de 0.2.2

Se incorpora la validación de ida y vuelta con recibo, se separan los archivos locales del código distribuible y se retiran referencias internas de los ejemplos. Las pruebas en un mismo host cubren el protocolo. La validación física depende de ejecutar el recorrido en dos dispositivos distintos.
