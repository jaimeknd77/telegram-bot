# Telegram Bot

Bot privado de Telegram desarrollado en Python para monitorizar la dirección IP pública de un sistema, diseñado para ejecutarse en una Raspberry Pi 5 mediante Docker.

La aplicación está organizada mediante una arquitectura modular que permite incorporar nuevas funcionalidades sin acoplar la lógica de negocio a Telegram.

## Funcionalidades implementadas

- Consulta de la dirección IP pública mediante proveedores externos.
- Validación de direcciones IPv4 públicas.
- Detección y registro de cambios de IP.
- Monitorización periódica cada 15 minutos, alineada con los cuartos de hora (`:00`, `:15`, `:30` y `:45`).
- Modo noche configurable para pausar la monitorización periódica.
- Consulta de la IP bajo demanda mediante el comando `/ip` de Telegram.
- Acceso restringido a un único usuario autorizado y exclusivamente desde chats privados.
- Caché de consultas de cinco minutos compartida entre la monitorización y las peticiones de Telegram.
- Persistencia del estado de la IP pública en un archivo JSON.
- Registro de actividad con rotación de archivos.
- Ejecución mediante Docker Compose.

El bot no envía notificaciones automáticas cuando cambia la IP.

## Arquitectura

```text
telegram-bot/
├── app/
│   ├── core/
│   │   └── config.py
│   ├── monitoring/
│   │   ├── public_ip_monitor.py
│   │   └── public_ip_scheduler.py
│   ├── services/
│   │   └── public_ip.py
│   ├── storage/
│   │   └── public_ip_store.py
│   ├── telegram/
│   │   ├── bot.py
│   │   └── handlers.py
│   └── main.py
├── tests/
├── data/
├── logs/
├── config.yaml
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .dockerignore
└── .gitignore
```

### Responsabilidades

- `core`: carga y validación de la configuración.
- `monitoring`: coordinación de consultas y planificación de la monitorización periódica.
- `services`: consulta y validación de la IP pública.
- `storage`: persistencia del estado de la IP.
- `telegram`: inicialización del bot, autorización y gestión de comandos.
- `main.py`: punto de entrada y coordinación de los servicios.
- `tests`: pruebas automatizadas.

## Requisitos

- Python 3.13 o superior compatible con las dependencias.
- Docker.
- Docker Compose.
- Raspberry Pi 5 o sistema compatible con la arquitectura de la imagen.

## Configuración

La configuración general se encuentra en `config.yaml`.

Los secretos y credenciales se gestionan mediante variables de entorno.

### Variables de entorno

Crear el archivo `.env` a partir de la plantilla:

```bash
cp .env.example .env
```

Configurar las siguientes variables:

| Variable | Descripción |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Token del bot proporcionado por BotFather. |
| `TELEGRAM_AUTHORIZED_USER_ID` | Identificador numérico del usuario autorizado. |

No compartir el archivo `.env` ni publicar sus credenciales en Git.

### Configuración de monitorización

En `config.yaml` se pueden configurar:

- `monitoring.public_ip.enabled`: activa o desactiva la monitorización periódica.
- `monitoring.public_ip.interval_minutes`: intervalo documentado en la configuración. Actualmente, el planificador mantiene una cadencia fija de 15 minutos.
- `night_mode.enabled`: activa o desactiva el modo noche.
- `night_mode.timezone`: zona horaria utilizada para interpretar el horario nocturno.
- `night_mode.start_time`: inicio de la pausa.
- `night_mode.end_time`: final de la pausa.
- `night_mode.pause_monitoring`: determina si el modo noche pausa la monitorización periódica.
- `telegram.polling_timeout_seconds`: tiempo de espera del polling de Telegram.

El modo noche no impide consultar la IP mediante `/ip`.

## Persistencia

El estado de la IP pública se guarda en:

```text
data/public_ip.json
```

Este archivo conserva:

- La IP actual y la fecha de la última consulta válida.
- La IP vigente desde el último cambio detectado.
- La IP anterior al último cambio, cuando existe.

Los registros de actividad se guardan en:

```text
logs/telegram-bot.log
```

Ambos directorios se excluyen del repositorio Git y se mantienen fuera de la imagen Docker mediante volúmenes persistentes.

## Desarrollo local

Crear un entorno virtual:

```bash
python3 -m venv .venv
```

Activarlo:

```bash
source .venv/bin/activate
```

Instalar las dependencias:

```bash
python -m pip install -r requirements.txt
```

Para ejecutar las pruebas automatizadas:

```bash
pytest
```

**Importante:** ejecutar la aplicación inicia el bot real de Telegram y la monitorización de la IP pública. Es necesario tener configuradas las variables de entorno y disponer de conexión a Internet.

Para iniciar la aplicación:

```bash
python -m app.main
```

## Docker

Construir la imagen:

```bash
docker compose build
```

Iniciar el servicio:

```bash
docker compose up -d
```

Consultar los registros:

```bash
docker compose logs -f telegram-bot
```

Detener el servicio:

```bash
docker compose down
```

Los datos persistentes y los registros se conservan en los directorios locales `data/` y `logs/`.

El contenedor se ejecuta con un usuario sin privilegios (`10001`). En sistemas Linux, hay que asegurarse de que dicho usuario tenga permisos de escritura en los directorios utilizados como volúmenes.

## Seguridad

La configuración de Docker aplica los siguientes principios:

- Ejecución con usuario sin privilegios.
- Sin puertos publicados.
- Sin acceso al socket de Docker.
- Eliminación de capacidades de Linux.
- Sistema de archivos raíz de solo lectura.
- Directorio temporal limitado mediante `tmpfs`.
- Protección frente a la elevación de privilegios.
- Secretos fuera de la imagen y del repositorio.
- Acceso al bot restringido al usuario autorizado.

## Estado del proyecto

La funcionalidad básica de monitorización de IP pública y consulta mediante Telegram está implementada.

El proyecto está preparado para continuar incorporando funcionalidades, como un futuro panel web y nuevas herramientas de monitorización.