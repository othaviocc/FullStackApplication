from collections import defaultdict, deque
import math
import os
import re
import threading
import time

from flask import Flask, jsonify, request
from psycopg2 import Error as ErroBanco
from psycopg2.errors import QueryCanceled

from database import get_db_connection, release_db_connection

app = Flask(__name__)
app.json.ensure_ascii = False

ORIGENS_PERMITIDAS = [
    o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
]

LIMITE_PADRAO = 20
LIMITE_MAXIMO = 100
TAMANHO_MAXIMO_FILTRO = 100

PARAMETROS_PERMITIDOS = {"nome", "similar", "cargo", "uf", "orgao", "situacao", "page", "limit"}

UFS_VALIDAS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA",
    "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN",
    "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

SITUACOES_VALIDAS = {
    "ATIVO": "ATIVO",
    "ATIVOS": "ATIVO",
    "APOSENTADO": "APOSENTADO",
    "APOSENTADOS": "APOSENTADO",
}

CARACTERES_PERMITIDOS = re.compile(r"^[\w\sÀ-ÿ.,'()/&ºª-]+$")
CARACTERES_PERMITIDOS_SIMILAR = re.compile(r"^[\w\sÀ-ÿ.,'()/&ºª%-]+$")

JANELA_RATE_LIMIT_SEG = 10
MAX_REQUISICOES_JANELA = int(os.getenv("RATE_LIMIT_MAX_REQ", "180"))
MAX_CONSULTAS_SIMULTANEAS = int(os.getenv("MAX_CONCURRENT_QUERIES", "12"))

_semaforo_consultas = threading.BoundedSemaphore(value=MAX_CONSULTAS_SIMULTANEAS)
_historico_ips = defaultdict(deque)
_trava_rate_limit = threading.Lock()


def verificar_rate_limit(ip: str) -> bool:
    agora = time.monotonic()
    with _trava_rate_limit:
        fila = _historico_ips[ip]
        while fila and (agora - fila[0]) > JANELA_RATE_LIMIT_SEG:
            fila.popleft()
        if len(fila) >= MAX_REQUISICOES_JANELA:
            return False
        fila.append(agora)
        return True


def obter_ip_cliente() -> str:
    encaminhado = request.headers.get("X-Forwarded-For", "")
    if encaminhado:
        return encaminhado.split(",")[0].strip()
    return request.remote_addr or "desconhecido"


@app.after_request
def adicionar_cors(resposta):
    origem = request.headers.get("Origin")
    if "*" in ORIGENS_PERMITIDAS:
        resposta.headers["Access-Control-Allow-Origin"] = "*"
    elif origem and origem.rstrip("/") in ORIGENS_PERMITIDAS:
        resposta.headers["Access-Control-Allow-Origin"] = origem
        resposta.headers["Vary"] = "Origin"
    return resposta


class ErroValidacao(Exception):
    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def resposta_erro(mensagem, status, headers=None):
    resp = jsonify({"erro": mensagem})
    resp.status_code = status
    if headers:
        for k, v in headers.items():
            resp.headers[k] = v
    return resp


def escapar_like(texto):
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def ler_texto(nome_parametro, padrao_permitido=CARACTERES_PERMITIDOS, remover_aspas=False):
    valor = request.args.get(nome_parametro, "").strip()
    if remover_aspas and len(valor) >= 2 and (
        (valor.startswith('"') and valor.endswith('"'))
        or (valor.startswith("'") and valor.endswith("'"))
    ):
        valor = valor[1:-1].strip()

    if not valor:
        return None
    if len(valor) < 2:
        raise ErroValidacao(f"O filtro '{nome_parametro}' precisa de ao menos dois caracteres.")
    if len(valor) > TAMANHO_MAXIMO_FILTRO:
        raise ErroValidacao(
            f"O filtro '{nome_parametro}' aceita no máximo {TAMANHO_MAXIMO_FILTRO} caracteres."
        )
    if not padrao_permitido.match(valor):
        raise ErroValidacao(
            f"O filtro '{nome_parametro}' contém caracteres não permitidos.", status=422
        )
    return valor


def ler_inteiro(nome_parametro, padrao):
    valor = request.args.get(nome_parametro, "").strip()
    if not valor:
        return padrao
    if not valor.isdigit():
        raise ErroValidacao(f"O parâmetro '{nome_parametro}' deve ser um número inteiro positivo.")
    return int(valor)


def montar_filtros():
    desconhecidos = set(request.args.keys()) - PARAMETROS_PERMITIDOS
    if desconhecidos:
        lista = ", ".join(sorted(desconhecidos))
        raise ErroValidacao(f"Parâmetro(s) de busca inválido(s): {lista}.", status=400)

    nome = ler_texto("nome")
    similar = ler_texto("similar", CARACTERES_PERMITIDOS_SIMILAR, remover_aspas=True)
    if similar is not None and len(similar.replace("%", "").strip()) < 2:
        raise ErroValidacao(
            "O filtro 'similar' deve conter ao menos dois caracteres além de '%'."
        )

    cargo = ler_texto("cargo")
    orgao = ler_texto("orgao")

    uf = request.args.get("uf", "").strip().upper() or None
    if uf is not None and uf not in UFS_VALIDAS:
        raise ErroValidacao(f"UF inválida: {uf}. Use a sigla de um estado brasileiro.")

    situacao_raw = request.args.get("situacao", "").strip().upper() or None
    situacao = None
    if situacao_raw is not None:
        if situacao_raw not in SITUACOES_VALIDAS:
            raise ErroValidacao("Situação inválida. Use ATIVO ou APOSENTADO.")
        situacao = SITUACOES_VALIDAS[situacao_raw]

    if not any([nome, similar, cargo, uf, orgao]):
        raise ErroValidacao("Informe pelo menos um critério de busca.")

    pagina = ler_inteiro("page", 1)
    if pagina < 1:
        raise ErroValidacao("O parâmetro 'page' deve ser maior ou igual a 1.")

    limite = ler_inteiro("limit", LIMITE_PADRAO)
    if limite < 1:
        raise ErroValidacao("O parâmetro 'limit' deve ser maior ou igual a 1.")
    if limite > LIMITE_MAXIMO:
        raise ErroValidacao(
            f"O limite máximo é de {LIMITE_MAXIMO} registros por página.", status=413
        )

    condicoes, parametros = [], []

    if nome:
        condicoes.append("UPPER(f_unaccent(nome)) = UPPER(f_unaccent(%s))")
        parametros.append(nome)

    if similar:
        if "%" in similar:
            partes = [escapar_like(p) for p in similar.split("%")]
            padrao = "%".join(partes)
        else:
            padrao = f"%{escapar_like(similar)}%"
        condicoes.append("f_unaccent(nome) ILIKE f_unaccent(%s)")
        parametros.append(padrao)

    if cargo:
        condicoes.append("f_unaccent(cargo) ILIKE f_unaccent(%s)")
        parametros.append(f"%{escapar_like(cargo)}%")

    if uf:
        condicoes.append("uf = %s")
        parametros.append(uf)

    if situacao:
        condicoes.append("situacao = %s")
        parametros.append(situacao)

    return condicoes, parametros, orgao, pagina, limite


def resolver_nomes_por_sigla(cur, termo_orgao: str) -> list[str]:
    termo_limpo = termo_orgao.strip()
    if len(termo_limpo) > 30:
        return []
    cur.execute(
        """
        SELECT nome_orgao
        FROM catalogo_orgaos
        WHERE sigla IS NOT NULL
          AND (
              UPPER(sigla) = UPPER(%s)
              OR f_unaccent(sigla) ILIKE f_unaccent(%s)
          )
        """,
        (termo_limpo, f"{escapar_like(termo_limpo)}%"),
    )
    return [row[0] for row in cur.fetchall()]


def para_json(linha):
    id_, nome, cargo, orgao, orgao_sigla, uf, situacao, remuneracao = linha
    return {
        "id": id_,
        "nome": nome,
        "cargo": cargo,
        "orgao": orgao,
        "orgao_sigla": orgao_sigla,
        "uf": uf,
        "situacao": situacao,
        "remuneracao": float(remuneracao) if remuneracao is not None else None,
    }


@app.errorhandler(404)
def rota_nao_encontrada(_erro):
    return resposta_erro("Endpoint não encontrado.", 404)


@app.errorhandler(405)
def metodo_nao_permitido(_erro):
    return resposta_erro("Método HTTP não permitido.", 405)


@app.errorhandler(500)
def erro_interno(_erro):
    return resposta_erro("Erro interno inesperado no servidor.", 500)


@app.route("/", methods=["GET"])
def index():
    return jsonify({"status": "ok"})


@app.route("/api/sugestoes", methods=["GET"])
def sugerir_valores():
    campo = request.args.get("campo", "").strip().lower()
    termo = request.args.get("q", "").strip()

    if campo not in {"orgao", "cargo"}:
        return resposta_erro("O parâmetro 'campo' deve ser 'orgao' ou 'cargo'.", 400)
    if len(termo) < 2 or len(termo) > TAMANHO_MAXIMO_FILTRO:
        return jsonify({"sugestoes": []})
    if not CARACTERES_PERMITIDOS.match(termo):
        return jsonify({"sugestoes": []})

    conn = get_db_connection()
    if conn is None:
        return jsonify({"sugestoes": []})

    try:
        padrao_contem = f"%{escapar_like(termo)}%"
        padrao_prefixo = f"{escapar_like(termo)}%"
        with conn.cursor() as cur:
            if campo == "orgao":
                cur.execute(
                    """
                    SELECT nome_orgao, sigla, total
                    FROM catalogo_orgaos
                    WHERE f_unaccent(COALESCE(sigla, '')) ILIKE f_unaccent(%s)
                       OR f_unaccent(nome_orgao) ILIKE f_unaccent(%s)
                    ORDER BY
                        CASE
                            WHEN UPPER(COALESCE(sigla, '')) = UPPER(%s) THEN 0
                            WHEN f_unaccent(COALESCE(sigla, '')) ILIKE f_unaccent(%s) THEN 1
                            WHEN f_unaccent(nome_orgao) ILIKE f_unaccent(%s) THEN 2
                            ELSE 3
                        END,
                        total DESC
                    LIMIT 12
                    """,
                    (padrao_contem, padrao_contem, termo, padrao_prefixo, padrao_prefixo),
                )
                sugestoes = [
                    {
                        "valor": sigla if sigla else nome_orgao,
                        "sigla": sigla,
                        "nome": nome_orgao,
                        "total": total,
                    }
                    for nome_orgao, sigla, total in cur.fetchall()
                ]
            else:
                cur.execute(
                    """
                    SELECT nome_cargo, total
                    FROM catalogo_cargos
                    WHERE f_unaccent(nome_cargo) ILIKE f_unaccent(%s)
                    ORDER BY
                        CASE
                            WHEN f_unaccent(nome_cargo) ILIKE f_unaccent(%s) THEN 0
                            ELSE 1
                        END,
                        total DESC
                    LIMIT 12
                    """,
                    (padrao_contem, padrao_prefixo),
                )
                sugestoes = [
                    {
                        "valor": nome_cargo,
                        "sigla": None,
                        "nome": nome_cargo,
                        "total": total,
                    }
                    for nome_cargo, total in cur.fetchall()
                ]
        conn.commit()
        return jsonify({"sugestoes": sugestoes})
    except ErroBanco:
        return jsonify({"sugestoes": []})
    finally:
        release_db_connection(conn)


@app.route("/api/servidores", methods=["GET"])
def buscar_servidores():
    if not verificar_rate_limit(obter_ip_cliente()):
        return resposta_erro(
            "Excesso de requisições em sequência. Aguarde alguns instantes.",
            429,
            headers={"Retry-After": str(JANELA_RATE_LIMIT_SEG)},
        )

    try:
        condicoes, parametros, orgao, pagina, limite = montar_filtros()
    except ErroValidacao as erro:
        return resposta_erro(erro.mensagem, erro.status)

    if not _semaforo_consultas.acquire(timeout=2.0):
        return resposta_erro(
            "Servidor sobrecarregado no momento. Tente novamente em instantes.",
            429,
            headers={"Retry-After": "3"},
        )

    conn = None
    fechar_conn = False
    try:
        conn = get_db_connection()
        if conn is None:
            return resposta_erro("Banco de dados indisponível.", 503)

        with conn.cursor() as cur:
            if orgao:
                nomes_sigla = resolver_nomes_por_sigla(cur, orgao)
                if nomes_sigla:
                    condicoes.append("(f_unaccent(orgao) ILIKE f_unaccent(%s) OR UPPER(TRIM(orgao)) = ANY(%s))")
                    parametros.extend([f"%{escapar_like(orgao)}%", nomes_sigla])
                else:
                    condicoes.append("f_unaccent(orgao) ILIKE f_unaccent(%s)")
                    parametros.append(f"%{escapar_like(orgao)}%")

            where_sql = " AND ".join(condicoes)

            cur.execute(f"SELECT COUNT(*) FROM servidores WHERE {where_sql}", parametros)
            total = cur.fetchone()[0]

            if total > 0:
                total_paginas = math.ceil(total / limite)
                if pagina > total_paginas:
                    return resposta_erro(
                        f"Página {pagina} inexistente. A busca possui {total_paginas} página(s).",
                        404,
                    )

                cur.execute(
                    f"""
                    SELECT id, nome, cargo, orgao, orgao_sigla, uf, situacao, remuneracao
                    FROM servidores
                    WHERE {where_sql}
                    ORDER BY nome, situacao, id
                    LIMIT %s OFFSET %s
                    """,
                    parametros + [limite, (pagina - 1) * limite],
                )
                registros = [para_json(linha) for linha in cur.fetchall()]
            else:
                if pagina > 1:
                    return resposta_erro("Página inexistente para uma busca sem resultados.", 404)
                registros = []

        conn.commit()
    except QueryCanceled:
        fechar_conn = True
        return resposta_erro(
            "Tempo de busca excedido. Refine os filtros e tente novamente.", 504
        )
    except ErroBanco as erro:
        fechar_conn = True
        app.logger.exception("Erro ao consultar o banco: %s", erro)
        return resposta_erro("Erro ao consultar o banco de dados.", 503)
    finally:
        if conn is not None:
            if fechar_conn: conn.rollback()
            release_db_connection(conn)
        _semaforo_consultas.release()

    return jsonify({
        "dados": registros,
        "total": total,
        "pagina": pagina,
        "limite": limite,
        "total_paginas": max(1, math.ceil(total / limite)) if total > 0 else 1,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
