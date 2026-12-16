"""Application Server Entrypoint for SEYSES Labor Compliance 360."""
from __future__ import annotations

from aiohttp import web

from app.api import create_app
from app.config import APP_HOST, APP_PORT, DB_PATH, STORAGE_DIR
from app.db import Database
from app.engines.cloud_persistence import restore_db_from_cloud
from app.seed import seed_demo_data


def bootstrap() -> web.Application:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    restore_db_from_cloud(DB_PATH)
    db = Database(DB_PATH)
    db.init_schema()
    seed_demo_data(db)
    return create_app(db)


def main() -> None:
    app = bootstrap()
    print(f"SEYSES Labor Compliance 360 iniciado en http://{APP_HOST}:{APP_PORT}")
    web.run_app(app, host=APP_HOST, port=APP_PORT)


if __name__ == "__main__":
    main()
