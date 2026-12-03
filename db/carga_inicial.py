import glob
import os
import time
import psycopg2
from importar_aposentados import carregar_aposentados
from importar_dados import carregar_ativos

DATABASE_URL = os.getenv("DATABASE_URL")
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "servidores_db"),
    "user": os.getenv("DB_USER", "admin_executivo"),
    "password": os.getenv("DB_PASS") or os.getenv("DB_PASSWORD", "senha_segura"),
}
DIRETORIO_DADOS = os.getenv("DIRETORIO_DADOS", "/dados" if os.path.isdir("/dados") else "db")
MAX_REGISTROS = int(os.getenv("MAX_REGISTROS", "0"))

SQL_CATALOGOS = """
INSERT INTO mapa_orgaos (nome_orgao, sigla)
SELECT
    UPPER(TRIM(orgao)) AS nome_orgao,
    MODE() WITHIN GROUP (ORDER BY UPPER(TRIM(orgao_sigla))) AS sigla
FROM aposentados
WHERE orgao IS NOT NULL AND TRIM(orgao) <> ''
  AND orgao_sigla IS NOT NULL AND TRIM(orgao_sigla) <> ''
GROUP BY UPPER(TRIM(orgao))
ON CONFLICT (nome_orgao) DO UPDATE SET sigla = EXCLUDED.sigla;

TRUNCATE catalogo_orgaos;
INSERT INTO catalogo_orgaos (nome_orgao, sigla, total)
SELECT
    u.nome_orgao,
    MAX(m.sigla) AS sigla,
    SUM(u.qtd)::INTEGER AS total
FROM (
    SELECT UPPER(TRIM(orgao_atuacao)) AS nome_orgao, COUNT(*) AS qtd
    FROM servidores_ativos
    WHERE orgao_atuacao IS NOT NULL AND TRIM(orgao_atuacao) <> ''
    GROUP BY UPPER(TRIM(orgao_atuacao))
    UNION ALL
    SELECT UPPER(TRIM(orgao)) AS nome_orgao, COUNT(*) AS qtd
    FROM aposentados
    WHERE orgao IS NOT NULL AND TRIM(orgao) <> ''
    GROUP BY UPPER(TRIM(orgao))
) u
LEFT JOIN mapa_orgaos m
  ON REGEXP_REPLACE(f_unaccent(m.nome_orgao), '^FUNDACAO\\s+', '')
   = REGEXP_REPLACE(f_unaccent(u.nome_orgao), '^FUNDACAO\\s+', '')
GROUP BY u.nome_orgao;

INSERT INTO mapa_orgaos (nome_orgao, sigla)
SELECT nome_orgao, sigla FROM catalogo_orgaos WHERE sigla IS NOT NULL
ON CONFLICT (nome_orgao) DO UPDATE SET sigla = EXCLUDED.sigla;

TRUNCATE catalogo_cargos;
INSERT INTO catalogo_cargos (nome_cargo, total)
SELECT nome_cargo, SUM(qtd)::INTEGER
FROM (
    SELECT UPPER(TRIM(descricao_cargo)) AS nome_cargo, COUNT(*) AS qtd
    FROM servidores_ativos
    WHERE descricao_cargo IS NOT NULL AND TRIM(descricao_cargo) <> ''
    GROUP BY UPPER(TRIM(descricao_cargo))
    UNION ALL
    SELECT UPPER(TRIM(cargo)) AS nome_cargo, COUNT(*) AS qtd
    FROM aposentados
    WHERE cargo IS NOT NULL AND TRIM(cargo) <> ''
    GROUP BY UPPER(TRIM(cargo))
) c
GROUP BY nome_cargo;
"""


def conectar_com_retentativa(tentativas=30, intervalo=2):
    for tentativa in range(1, tentativas + 1):
        try:
            if DATABASE_URL:
                return psycopg2.connect(DATABASE_URL)
            return psycopg2.connect(**DB_CONFIG)
        except psycopg2.OperationalError as erro:
            print(f"[Aguardando banco {tentativa}/{tentativas}] {erro}")
            time.sleep(intervalo)
    raise RuntimeError("Não foi possível conectar ao PostgreSQL.")


def localizar_arquivo(env_var, padroes):
    caminho_env = os.getenv(env_var)
    if caminho_env and os.path.isfile(caminho_env):
        return caminho_env
    for padrao in padroes:
        encontrados = sorted(glob.glob(os.path.join(DIRETORIO_DADOS, padrao)))
        if encontrados:
            return encontrados[0]
    return None


def tabela_tem_dados(conn, tabela):
    with conn.cursor() as cur:
        cur.execute(f"SELECT EXISTS (SELECT 1 FROM {tabela} LIMIT 1);")
        existe = bool(cur.fetchone()[0])
    conn.commit()
    return existe


def main():
    print("=== Iniciando verificação da carga inicial do banco ===")
    conn = conectar_com_retentativa()
    try:
        if tabela_tem_dados(conn, "servidores_ativos"):
            print("Tabela 'servidores_ativos' já possui registros. Importação ignorada.")
        else:
            arq = localizar_arquivo("CARREIRA_CSV", ["CARREIRA*.txt", "CARREIRA*.csv"])
            if arq:
                print(f"Arquivo de carreira encontrado: {arq}")
                carregar_ativos(conn, arq, max_registros=MAX_REGISTROS)

        if tabela_tem_dados(conn, "aposentados"):
            print("Tabela 'aposentados' já possui registros. Importação ignorada.")
        else:
            arq = localizar_arquivo("APOSENTADOS_CSV", ["APOSENTADOS*.csv", "APOSENTADOS*.txt"])
            if arq:
                print(f"Arquivo de aposentados encontrado: {arq}")
                carregar_aposentados(conn, arq, max_registros=MAX_REGISTROS)

        with conn.cursor() as cur:
            print("Atualizando mapa de siglas e catálogos de sugestões...")
            cur.execute(SQL_CATALOGOS)
            print("Executando ANALYZE nas tabelas...")
            cur.execute("ANALYZE servidores_ativos;")
            cur.execute("ANALYZE aposentados;")
            cur.execute("ANALYZE mapa_orgaos;")
            cur.execute("ANALYZE catalogo_orgaos;")
            cur.execute("ANALYZE catalogo_cargos;")
        conn.commit()
    finally:
        conn.close()
    print("=== Processo de carga inicial finalizado com sucesso ===")


if __name__ == "__main__":
    main()
