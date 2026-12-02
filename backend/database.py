import os
import threading

from dotenv import load_dotenv
from psycopg2 import OperationalError, pool

# Carrega variáveis de ambiente de um arquivo .env
load_dotenv()

# Em produção (Render + Neon) a conexão vem inteira em DATABASE_URL, no formato
# postgresql://usuario:senha@host/banco?sslmode=require. Ela é configurada no
# painel do Render e nunca vai para o repositório.
DATABASE_URL = os.getenv("DATABASE_URL")

# Localmente, sem DATABASE_URL, usa as variáveis separadas abaixo.
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")
DB_PORT = os.getenv("DB_PORT", "5432")

# O pool é criado na primeira requisição (e recriado se falhar), para a API
# subir mesmo que o banco ainda não esteja pronto. ThreadedConnectionPool
# porque o Gunicorn atende requisições em várias threads ao mesmo tempo.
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
                        1, 10, connect_timeout=10, **parametros
                    )
                except OperationalError as e:
                    print("Erro ao conectar ao banco de dados:", e)
    return _db_pool


def get_db_connection():
    db_pool = _obter_pool()
    if db_pool is None:
        return None
    try:
        conn = db_pool.getconn()
    except pool.PoolError:
        return None
    # Conexão derrubada pelo servidor (ex: banco reiniciado): descarta e pega outra.
    if conn.closed:
        db_pool.putconn(conn, close=True)
        conn = db_pool.getconn()
    return conn


def release_db_connection(conn):
    if _db_pool and conn:
        _db_pool.putconn(conn, close=bool(conn.closed))
