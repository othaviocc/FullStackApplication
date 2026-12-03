import os
import threading

from dotenv import load_dotenv
from psycopg2 import DatabaseError, InterfaceError, OperationalError, pool

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")
DB_PORT = os.getenv("DB_PORT", "5432")

_db_pool = None
_trava = threading.Lock()


def _obter_pool():
    global _db_pool
    if _db_pool is None:
        with _trava:
            if _db_pool is None:
                if DATABASE_URL:
                    parametros = {"dsn": DATABASE_URL}
                else:
                    parametros = {
                        "host": DB_HOST,
                        "database": DB_NAME,
                        "user": DB_USER,
                        "password": DB_PASS,
                        "port": DB_PORT,
                    }
                try:
                    _db_pool = pool.ThreadedConnectionPool(
                        1, 10, connect_timeout=15, **parametros
                    )
                except OperationalError as e:
                    print("Erro ao conectar ao banco de dados:", e)
    return _db_pool


def _conexao_saudavel(conn) -> bool:
    if conn is None or conn.closed:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
        conn.rollback()
        return True
    except (OperationalError, InterfaceError, DatabaseError):
        return False


def get_db_connection():
    db_pool = _obter_pool()
    if db_pool is None:
        return None
    try:
        conn = db_pool.getconn()
    except pool.PoolError:
        return None

    if not _conexao_saudavel(conn):
        try:
            db_pool.putconn(conn, close=True)
        except Exception:
            pass
        try:
            conn = db_pool.getconn()
            if not _conexao_saudavel(conn):
                db_pool.putconn(conn, close=True)
                return None
        except (OperationalError, pool.PoolError):
            return None

    return conn


def release_db_connection(conn):
    if _db_pool and conn:
        try:
            _db_pool.putconn(conn, close=bool(conn.closed))
        except Exception:
            pass
