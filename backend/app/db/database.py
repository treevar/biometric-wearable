"""Managed connections to the Azure PostgreSQL databases."""

from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine

from app.config import Settings


class DatabaseConnections:
    """Own the connection pools for wearable data and user accounts."""

    def __init__(self, settings: Settings) -> None:
        if not settings.database_configured:
            raise ValueError("Database settings are incomplete")

        password = settings.database_password.get_secret_value()
        self.user_data = self._create_engine(
            settings, password, settings.user_data_database
        )
        self.user_accounts = self._create_engine(
            settings, password, settings.user_account_database
        )

    @staticmethod
    def _create_engine(
        settings: Settings, password: str, database: str
    ) -> Engine:
        url = URL.create(
            drivername="postgresql+psycopg",
            username=settings.database_user,
            password=password,
            host=settings.database_host,
            port=settings.database_port,
            database=database,
        )
        return create_engine(
            url,
            pool_pre_ping=True,
            connect_args={"sslmode": "require"},
        )

    @staticmethod
    def check(engine: Engine) -> None:
        """Raise an exception when a database cannot answer a simple query."""
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

    def check_all(self) -> None:
        self.check(self.user_data)
        self.check(self.user_accounts)

    def close(self) -> None:
        self.user_data.dispose()
        self.user_accounts.dispose()
