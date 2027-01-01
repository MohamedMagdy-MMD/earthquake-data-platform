import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig")


def get_connection():
    return psycopg.connect(host=os.environ["DB_HOST"], port=int(os.environ["DB_PORT"]),
                           dbname=os.environ["DB_NAME"], user=os.environ["DB_USER"],
                           password=os.environ["DB_PASSWORD"], connect_timeout=10)
