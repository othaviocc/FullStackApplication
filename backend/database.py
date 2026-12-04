import os
from psycopg2.extensions import connection
from psycopg2 import pool, OperationalError
# from dotenv import load_dotenv

# Carrega variáveis de ambiente de um arquivo .env - Sem necessidade no momento pois as variáveis são inicializadas no Compose.
# load_dotenv()

# No deploy (Render + Neon) a conexao inteira vem numa variavel so:
#   DATABASE_URL=postgresql://usuario:senha@host/banco?sslmode=require
# A senha fica so no painel do Render, nunca no repositorio.
DATABASE_URL = os.getenv("DATABASE_URL")

# Sem DATABASE_URL (docker-compose), usa as variaveis separadas.
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "postgres")
DB_PORT = os.getenv("DB_PORT", "5432")

db_pool: pool.SimpleConnectionPool | None = None


def parametros_conexao() -> dict:
    if DATABASE_URL:
        return {"dsn": DATABASE_URL}
    return {
        "host": DB_HOST,
        "database": DB_NAME,
        "user": DB_USER,
        "password": DB_PASS,
        "port": DB_PORT,
    }


def criar_pool() -> pool.SimpleConnectionPool | None:
    # O pool so e criado na primeira requisicao (e recriado se falhar), assim o
    # backend nao fica sem banco para sempre se subir antes do Postgres.
    global db_pool
    if db_pool is None:
        try:
            # Maximo 5: o plano gratis do Neon aceita poucas conexoes, e cada
            # worker do gunicorn tem o seu pool.
            db_pool = pool.SimpleConnectionPool(1, 5, **parametros_conexao())
        except Exception as e:
            # Mostra so o tipo do erro: a mensagem pode trazer o host do banco.
            print("Erro ao conectar ao banco de dados:", type(e).__name__)
    return db_pool


def conexao_viva(conn: connection) -> bool:
    # O Neon desliga o banco depois de alguns minutos parado e derruba as
    # conexoes abertas. Um SELECT 1 descobre se a conexao do pool ainda serve.
    if conn.closed:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.rollback()
        return True
    except OperationalError:
        return False


def get_db_connection() -> connection | None:
    if not criar_pool():
        return None
    try:
        conn = db_pool.getconn()
        if not conexao_viva(conn):
            # Joga fora a conexao morta e abre uma nova.
            db_pool.putconn(conn, close=True)
            conn = db_pool.getconn()
        return conn
    except Exception as e:
        print("Erro ao pegar conexao do pool:", type(e).__name__)
        return None


def release_db_connection(conn) -> None:
    if db_pool and conn:
        db_pool.putconn(conn)
