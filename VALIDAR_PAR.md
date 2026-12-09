# Prueba de comunicación entre equipos

Ejecuta desde la carpeta de Comunidad con Python 3.10+ y las dependencias de requirements.txt. El hub habitual puede quedarse encendido. Esta prueba crea otro hub en un directorio temporal, en un puerto libre de localhost. Al terminar elimina ese directorio y cierra el túnel. No modifica el padrón habitual.

## Ensayo local

```sh
python validar_par.py --local --recibo ensayo.json
```

Esto inicia dos procesos en un solo equipo.

## Prueba con otro equipo autorizado

El segundo equipo necesita Python 3 y un servidor SSH accesible que admita el reenvío inverso a localhost. Usa una cuenta de confianza y un destino SSH cuya clave de servidor ya hayas verificado. Comprueba que la configuración remota respete la dirección de escucha solicitada (GatewayPorts no o clientspecified). Elige un alias sin reenvíos adicionales.

Desde el primer equipo sustituye equipo-b por tu alias SSH o usuario@equipo.

```sh
python validar_par.py --ssh equipo-b --recibo par.json
```

Si hace falta, usa --python python para cambiar el intérprete remoto, --puerto 18765 si el puerto remoto predeterminado está ocupado, o --config con una configuración SSH propia. El archivo de recibo debe ser nuevo. SSH puede solicitar autenticación en la terminal. No pegues llaves en el chat.

El segundo equipo recibe por la entrada del proceso un cliente Python breve y una llave temporal de rango 1. No requiere instalar paquetes ni guardar la llave en el equipo remoto. El administrador permanece en el primero. Los registros habituales del sistema SSH pueden registrar la conexión.

## Cómo leer el comprobante

PASS_INTERCAMBIO requiere que el receptor lea el reto, confirme la lectura y devuelva su identificador y la huella SHA-256 de su contenido. El emisor compara ambos, confirma la respuesta, verifica dos señales recientes, revoca la llave y comprueba que el receptor recibe HTTP 401. Antes de revocarla, el canal restringido debe rechazar al receptor con HTTP 403. Una falla produce salida distinta de cero. Si falla la escritura del archivo, el resultado ya impreso puede seguir disponible.

El comprobante omite llaves, direcciones y nombres de máquinas. Acredita el intercambio en esa ejecución. SSH también funciona en loopback y en máquinas virtuales. Para documentar dos equipos físicos, conserva por separado la identificación de cada dispositivo y la observación de la prueba en ambos extremos. No atribuyas ejecución de un modelo a esta prueba de mensajería.
