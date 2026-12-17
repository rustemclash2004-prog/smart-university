import logging


def setup_logging(level: str = "INFO") -> None:
    """Единый формат логов приложения (в Docker читаются через `docker compose logs`)."""
    logging.basicConfig(level=level.upper(), format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
