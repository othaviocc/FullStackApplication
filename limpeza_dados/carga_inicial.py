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

Arquivos esperados na pasta de dados (../db local, /dados no container),
baixados de https://repositorio.dados.gov.br/segrt/ :
    CARREIRA_082026.txt          servidores ativos (Cargos e Carreiras/2026)
    APOSENTADOS_052026_FULL.csv  base completa de aposentados (Aposentados/2026)
    APOSENTADOS_082026.csv       aposentadorias do mes (ja vem no repositorio)
"""

import os

import psycopg2

import importar_aposentados
import importar_dados

PASTA_DADOS = importar_aposentados.PASTA_DADOS
INIT_SQL = os.getenv("INIT_SQL", os.path.join(PASTA_DADOS, "init.sql"))

# Aposentados: a base completa (_FULL, maio/2026) e o arquivo do mes mais
# recente (agosto/2026). Ativos: o arquivo de carreiras de agosto/2026.
APOSENTADOS_MES_CSV = os.getenv(
    "APOSENTADOS_MES_CSV", os.path.join(PASTA_DADOS, "APOSENTADOS_082026.csv")
)

CARGAS = [
    ("aposentados",
     [importar_aposentados.APOSENTADOS_CSV, APOSENTADOS_MES_CSV],
     importar_aposentados.carregar_aposentados),
    ("servidores_ativos",
     [importar_dados.CARREIRA_CSV],
     importar_dados.carregar_ativos),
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
        for tabela, arquivos, carregar in CARGAS:
            if not tabela_vazia(conn, tabela):
                print(f"[{tabela}] ja possui dados, importacao pulada.")
                continue
            for arquivo in arquivos:
                if os.path.exists(arquivo):
                    carregar(conn, arquivo)
                else:
                    print(f"[{tabela}] {arquivo} nao encontrado, pulado.")
    finally:
        conn.close()
    print("Carga inicial concluida.")


if __name__ == "__main__":
    main()
