"""Punto de entrada principal de la aplicación."""

import asyncio
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.config import ConfigurationError, load_config


def setup_logging(config: dict) -> None:
    """
    Configura el sistema de registro de actividad.

    Los mensajes se escriben tanto en un archivo
    como en la salida estándar del contenedor.
    """
    logging_config = config["logging"]

    log_directory = Path(logging_config["directory"])
    log_filename = logging_config["filename"]

    max_bytes = logging_config["max_bytes"]
    backup_count = logging_config["backup_count"]

    log_directory.mkdir(parents=True, exist_ok=True)

    log_file = log_directory / log_filename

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
        fmt="%(asctime)s | %(levelname)s | "
            "%(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        filename=log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )

    console_handler = logging.StreamHandler(sys.stdout)

    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logging.basicConfig(
        level=log_level,
        handlers=[
            file_handler,
            console_handler,
        ],
        force=True,
    )


async def main() -> None:
    """Inicializa y ejecuta la aplicación."""
    config = load_config()

    setup_logging(config)

    logger = logging.getLogger(__name__)

    logger.info("Iniciando aplicación...")
    logger.info("Configuración cargada correctamente.")

    # La inicialización del bot y de las monitorizaciones
    # se incorporará en los siguientes pasos.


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
        logging.exception("Error inesperado durante el arranque.")
        sys.exit(1)
