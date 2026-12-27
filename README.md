# Telegram Bot

Bot privado de Telegram desarrollado en Python y diseñado para ejecutarse
en una Raspberry Pi 5 mediante Docker.

El proyecto está organizado mediante una arquitectura modular para permitir
incorporar nuevas funcionalidades sin acoplar la lógica de negocio
a Telegram.

## Características previstas

- Consulta de la dirección IP pública.
- Detección de cambios de dirección IP.
- Monitorización periódica configurable.
- Modo noche configurable.
- Consultas mediante comandos de Telegram.
- Acceso restringido a un usuario autorizado.
- Registro de actividad con rotación de archivos.
- Ejecución mediante Docker Compose.
- Arquitectura preparada para futuras funcionalidades.

## Arquitectura

```text
telegram-bot/
├── app/
│   ├── core/
│   ├── monitoring/
│   ├── services/
│   ├── storage/
│   ├── telegram/
│   └── main.py
├── tests/
├── config.yaml
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .dockerignore
└── .gitignore
```

### Responsabilidades

- `core`: configuración y componentes centrales.
- `monitoring`: procesos de monitorización.
- `services`: servicios reutilizables.
- `storage`: persistencia de datos.
- `telegram`: integración y comandos de Telegram.
- `tests`: pruebas automatizadas.

## Requisitos

- Python 3.13.
- Docker.
- Docker Compose.
- Raspberry Pi 5 o sistema compatible con ARM64.

## Configuración

La configuración general se encuentra en `config.yaml`.

Los secretos y credenciales se gestionan mediante variables de entorno.

Para preparar las variables de entorno:

1. Copiar `.env.example` a `.env`.
2. Introducir el token del bot de Telegram.
3. Introducir el identificador numérico del usuario autorizado.

El archivo `.env` no debe publicarse en Git.

## Desarrollo local

Crear un entorno virtual:

```bash
python3 -m venv .venv
```

Activarlo:

```bash
source .venv/bin/activate
```

Instalar dependencias:

```bash
python -m pip install -r requirements.txt
```

Ejecutar la aplicación:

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

## Seguridad

El diseño contempla los siguientes principios:

- Ejecución con usuario sin privilegios.
- Sin puertos publicados.
- Sin acceso al socket de Docker.
- Sin capacidades adicionales de Linux.
- Sistema de archivos raíz de solo lectura.
- Secretos fuera del repositorio.
- Acceso restringido al usuario autorizado.
- Persistencia limitada a los directorios necesarios.

## Estado del proyecto

El proyecto se encuentra en fase inicial de desarrollo.

La estructura base y los componentes de configuración se están preparando
antes de incorporar las funcionalidades de monitorización y Telegram.
