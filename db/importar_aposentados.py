import csv
import os
from datetime import datetime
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
APOSENTADOS_CSV_PADRAO = os.getenv("APOSENTADOS_CSV", "db/APOSENTADOS_052026_FULL.csv")
CHUNKSIZE = 50_000
MAX_REGISTROS = int(os.getenv("MAX_REGISTROS", "0"))

COLUNAS_TABELA = [
    "nome", "cpf", "matricula", "orgao", "orgao_sigla", "cod_uorg", "cargo",
    "regime_juridico", "classe", "padrao", "nivel", "tipo_aposentadoria",
    "fundamentacao_legal", "observacao", "data_aposentadoria",
    "motivo_admissao", "data_ingresso", "valor_remuneracao",
]
NOMES_LEITURA = COLUNAS_TABELA + [f"_extra_{i}" for i in range(12)]
LIMITE_TAMANHO = {
    "nome": 255, "cpf": 11, "matricula": 20, "orgao": 255, "orgao_sigla": 20,
    "cod_uorg": 20, "cargo": 255, "regime_juridico": 5, "classe": 10,
    "padrao": 10, "nivel": 10, "tipo_aposentadoria": 100,
    "fundamentacao_legal": 255, "observacao": 255, "motivo_admissao": 255,
}


def strip_str(series):
    return series.astype(str).str.strip().replace({"": None, "nan": None, "None": None})


def parse_data_ddmmyyyy(series):
    def _parse(v):
        v = str(v).strip()
        if not v or v.lower() in {"nan", "none"} or len(v) != 8 or not v.isdigit():
            return None
        try:
            return datetime.strptime(v, "%d%m%Y").date()
        except ValueError:
            return None
    return series.map(_parse)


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


def carregar_aposentados(conn, caminho_csv=None, max_registros=MAX_REGISTROS):
    arquivo = caminho_csv or APOSENTADOS_CSV_PADRAO
    print(f"Lendo {arquivo} em chunks de {CHUNKSIZE} linhas...")
    total = 0

    reader = pd.read_csv(
        arquivo, sep=";", encoding="latin1", header=None, names=NOMES_LEITURA,
        dtype=str, chunksize=CHUNKSIZE, quoting=csv.QUOTE_NONE, on_bad_lines="warn",
    )

    with conn.cursor() as cur:
        for chunk in reader:
            chunk = chunk[COLUNAS_TABELA].copy()

            for col in LIMITE_TAMANHO:
                chunk[col] = strip_str(chunk[col])

            chunk["data_aposentadoria"] = parse_data_ddmmyyyy(chunk["data_aposentadoria"])
            chunk["data_ingresso"] = parse_data_ddmmyyyy(chunk["data_ingresso"])
            chunk["valor_remuneracao"] = parse_valor_brl(chunk["valor_remuneracao"])
            chunk = chunk[chunk["nome"].notna()]

            for col, tamanho_max in LIMITE_TAMANHO.items():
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
                    f"INSERT INTO aposentados ({', '.join(COLUNAS_TABELA)}) VALUES %s",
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
                                f"INSERT INTO aposentados ({', '.join(COLUNAS_TABELA)}) VALUES %s",
                                [row],
                            )
                        conn.commit()
                        linhas_ok.append(row)
                    except psycopg2.errors.StringDataRightTruncation:
                        conn.rollback()
                rows = linhas_ok

            total += len(rows)
            print(f"  -> {total} registros inseridos em 'aposentados'...")
            if max_registros > 0 and total >= max_registros:
                break

    print(f"Total final: {total} registros em 'aposentados'.")


if __name__ == "__main__":
    c = psycopg2.connect(DATABASE_URL) if DATABASE_URL else psycopg2.connect(**DB_CONFIG)
    try:
        carregar_aposentados(c)
    finally:
        c.close()
