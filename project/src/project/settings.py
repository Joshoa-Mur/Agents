"""Пути задаются явно и не зависят от папки запуска."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv('OLIST_DB_PATH', str(ROOT / 'olist.db')))
