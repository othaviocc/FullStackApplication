import csv
import os
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

DATABASE_URL = os.getenv("DATABASE_URL")
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "servidores_db"),
    "user": os.getenv("DB_USER", "admin_executivo"),
    "password": os.getenv("DB_PASS") or os.getenv("DB_PASSWORD", "senha_segura"),
}
CARREIRA_CSV_PADRAO = os.getenv("CARREIRA_CSV", "db/CARREIRA_082026.txt")
CHUNKSIZE = 50_000
MAX_REGISTROS = int(os.getenv("MAX_REGISTROS", "0"))

NOMES_POR_POSICAO = [
    "nome", "cpf", "codigo_carreira", "descricao_cargo",
    "uf", "orgao_atuacao", "mes_referencia", "valor_remuneracao", "_extra",
]
COLUNAS_TABELA = [
    "nome", "cpf", "codigo_carreira", "descricao_cargo",
    "uf", "orgao_atuacao", "mes_referencia", "valor_remuneracao",
]
LIMITE_TAMANHO = {
    "nome": 255, "cpf": 11, "codigo_carreira": 20, "descricao_cargo": 255,
    "uf": 2, "orgao_atuacao": 255, "mes_referencia": 10,
}
REGEX_LINHA_TOTAL = r"^TOTAL( DA CARREIRA \S+| GERAL)\s*:"


def linhas_antes_do_header(caminho):
    with open(caminho, encoding="latin1") as f:
        primeira = f.readline()
    return 0 if primeira.lstrip().upper().startswith("NOME;") else 1


def strip_str(series):
    return series.astype(str).str.strip().replace({"": None, "nan": None, "None": None})


def parse_valor_brl(series):
    def _parse(v):
        v = str(v).strip()
        if not v or v.lower() in {"nan", "none"}:
            return None
        try:
            return float(v.replace(".", "").replace(",", "."))
        except ValueError:
            return None
    return series.map(_parse)


def carregar_ativos(conn, caminho_csv=None, max_registros=MAX_REGISTROS):
    arquivo = caminho_csv or CARREIRA_CSV_PADRAO
    print(f"Lendo {arquivo} em chunks de {CHUNKSIZE} linhas...")
    total = 0

    reader = pd.read_csv(
        arquivo, sep=";", encoding="latin1", dtype=str,
        skiprows=linhas_antes_do_header(arquivo),
        chunksize=CHUNKSIZE, quoting=csv.QUOTE_NONE,
    )

    with conn.cursor() as cur:
        for chunk in reader:
            n = min(len(chunk.columns), len(NOMES_POR_POSICAO))
            chunk.columns = NOMES_POR_POSICAO[:n] + list(chunk.columns[n:])
            if "_extra" in chunk.columns:
                chunk = chunk.drop(columns=["_extra"])

            for col in LIMITE_TAMANHO:
                if col in chunk.columns:
                    chunk[col] = strip_str(chunk[col])

            chunk["valor_remuneracao"] = parse_valor_brl(chunk["valor_remuneracao"])
            chunk = chunk[~chunk["nome"].fillna("").str.match(REGEX_LINHA_TOTAL)]
            chunk = chunk[chunk["nome"].notna()]

            for col, tamanho_max in LIMITE_TAMANHO.items():
                if col in chunk.columns:
                    invalido = chunk[col].notna() & (chunk[col].str.len() > tamanho_max)
                    if invalido.any():
                        chunk.loc[invalido, col] = None

            rows = list(chunk[COLUNAS_TABELA].itertuples(index=False, name=None))
            if max_registros > 0:
                restante = max_registros - total
                if restante <= 0:
                    break
                rows = rows[:restante]

            if not rows:
                continue

            try:
                execute_values(
                    cur,
                    f"INSERT INTO servidores_ativos ({', '.join(COLUNAS_TABELA)}) VALUES %s",
                    rows, page_size=1000,
                )
                conn.commit()
            except psycopg2.errors.StringDataRightTruncation:
                conn.rollback()
                linhas_ok = []
                for row in rows:
                    try:
                        with conn.cursor() as cur_t:
                            execute_values(
                                cur_t,
                                f"INSERT INTO servidores_ativos ({', '.join(COLUNAS_TABELA)}) VALUES %s",
                                [row],
                            )
                        conn.commit()
                        linhas_ok.append(row)
                    except psycopg2.errors.StringDataRightTruncation:
                        conn.rollback()
                rows = linhas_ok

            total += len(rows)
            print(f"  -> {total} registros inseridos em 'servidores_ativos'...")
            if max_registros > 0 and total >= max_registros:
                break

    print(f"Total final: {total} registros em 'servidores_ativos'.")


if __name__ == "__main__":
    c = psycopg2.connect(DATABASE_URL) if DATABASE_URL else psycopg2.connect(**DB_CONFIG)
    try:
        carregar_ativos(c)
    finally:
        c.close()
