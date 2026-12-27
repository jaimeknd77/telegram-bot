"""Punto de entrada principal de la aplicación."""
import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv

from app.core.config import ConfigurationError, load_config
from app.monitoring.public_ip_scheduler import run_public_ip_scheduler
from app.telegram.bot import (
    load_telegram_settings,
    run_telegram_bot,
)


def setup_logging(config: dict) -> None:
    """Configura el registro en archivo y salida estándar."""
    logging_config = config["logging"]
    log_directory = Path(logging_config["directory"])
    log_filename = logging_config["filename"]

    log_directory.mkdir(parents=True, exist_ok=True)

    log_level = getattr(
        logging,
        logging_config["level"].upper(),
        None,
    )

    if not isinstance(log_level, int):
        raise ConfigurationError(
            "El nivel de logging configurado no es válido."
        )

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        filename=log_directory / log_filename,
        maxBytes=logging_config["max_bytes"],
        backupCount=logging_config["backup_count"],
        encoding="utf-8",
    )

    console_handler = logging.StreamHandler(sys.stdout)

    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logging.basicConfig(
        level=log_level,
        handlers=[file_handler, console_handler],
        force=True,
    )

    # Evita registrar las URL completas de las peticiones HTTP.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


async def main() -> None:
    """Carga la configuración e inicia los servicios."""
    load_dotenv()
    config = load_config()
    token, authorized_user_id = load_telegram_settings()

    setup_logging(config)

    logger = logging.getLogger(__name__)

    logger.info("Iniciando aplicación...")
    logger.info("Configuración cargada correctamente.")

    async with asyncio.TaskGroup() as task_group:
        task_group.create_task(
            run_public_ip_scheduler(config),
            name="public-ip-scheduler",
        )

        task_group.create_task(
            run_telegram_bot(
                config,
                token,
                authorized_user_id,
            ),
            name="telegram-bot",
        )

    logger.info("Aplicación detenida.")


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except ConfigurationError as exc:
        logging.basicConfig(level=logging.ERROR)
        logging.error("Error de configuración: %s", exc)
        sys.exit(1)

    except KeyboardInterrupt:
        logging.info("Aplicación detenida manualmente.")

    except Exception:
        logging.exception(
            "Error inesperado durante la ejecución."
        )
        sys.exit(1)
