"""
Carga inicial do banco, executada pelo servico "importador" do docker-compose.

Roda os dois scripts de importacao, mas so importa uma tabela se ela ainda
estiver vazia: assim um novo "docker compose up" nao duplica os registros.
Se o CSV de algum dataset nao existir, aquela importacao e pulada.

Antes de importar, roda o db/init.sql para criar as tabelas e a view. No
docker-compose o container do banco ja fez isso (o script so usa "IF NOT
EXISTS"/"OR REPLACE", entao rodar de novo nao estraga nada). No Neon e esse
passo que cria tudo:

    DATABASE_URL="postgresql://...neon.tech/...?sslmode=require" python carga_inicial.py
"""

import os

import psycopg2

import importar_aposentados
import importar_dados

# Caminho do init.sql: /dados no container do importador, ../db rodando local.
INIT_SQL = os.getenv("INIT_SQL", "../db/init.sql")

CARGAS = [
    ("aposentados", importar_aposentados.APOSENTADOS_CSV, importar_aposentados.carregar_aposentados),
    ("servidores_ativos", importar_dados.CARREIRA_CSV, importar_dados.carregar_ativos),
]


def criar_tabelas(conn) -> None:
    if not os.path.exists(INIT_SQL):
        print(f"{INIT_SQL} nao encontrado, criacao das tabelas pulada.")
        return
    with open(INIT_SQL, encoding="utf-8") as arquivo, conn.cursor() as cur:
        cur.execute(arquivo.read())
    conn.commit()
    print("Tabelas e view criadas (ou ja existiam).")


def tabela_vazia(conn, tabela: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(f"SELECT NOT EXISTS (SELECT 1 FROM {tabela})")
        return cur.fetchone()[0]


def main():
    conn = psycopg2.connect(**importar_aposentados.DB_CONFIG)
    try:
        criar_tabelas(conn)
        for tabela, arquivo, carregar in CARGAS:
            if not os.path.exists(arquivo):
                print(f"[{tabela}] {arquivo} nao encontrado, importacao pulada.")
            elif not tabela_vazia(conn, tabela):
                print(f"[{tabela}] ja possui dados, importacao pulada.")
            else:
                carregar(conn)
    finally:
        conn.close()
    print("Carga inicial concluida.")


if __name__ == "__main__":
    main()
