"""
API de consulta de servidores públicos do Executivo Federal.

Rota principal:
    GET /api/servidores?nome=&similar=&cargo=&uf=&orgao=&ordem=nome&page=1&limit=20

Filtros (pelo menos um é obrigatório, todos combináveis):
    nome     nome exato (sem diferenciar maiúsculas/minúsculas)
    similar  busca por similaridade; aceita % como curinga (ex: JOAO%SILVA).
             Sem nenhum %, procura o texto em qualquer parte do nome.
    cargo    parte do cargo/profissão
    uf       sigla do estado (só existe para servidores ativos)
    orgao    parte do nome do órgão/instituição, ou a sigla (ex: UFPEL)

Ordenação:
    ordem    nome (padrão, A-Z), nome_desc (Z-A), remuneracao_desc (maior
             primeiro) ou remuneracao (menor primeiro)

Paginação:
    page     página, começando em 1 (padrão 1)
    limit    registros por página, de 1 a 100 (padrão 20)

Resposta 200:
    {"dados": [...], "total": N, "pagina": P, "limite": L}

Erros devolvem {"erro": "mensagem"} com status 400, 413, 422 ou 503.
"""

import os
import re

from flask import Flask, jsonify, request
from psycopg2 import Error as ErroBanco

from database import get_db_connection, release_db_connection

app = Flask(__name__)
app.json.ensure_ascii = False  # devolve acentos legíveis no JSON

# No Render o frontend (site estático) e a API ficam em domínios diferentes,
# então o navegador só aceita a resposta com o cabeçalho CORS. CORS_ORIGINS
# recebe o endereço do frontend (ou vários, separados por vírgula); sem ela,
# qualquer origem é aceita, o que serve para uma API pública só de leitura.
ORIGENS_PERMITIDAS = [
    o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
]


@app.after_request
def adicionar_cors(resposta):
    origem = request.headers.get("Origin")
    if "*" in ORIGENS_PERMITIDAS:
        resposta.headers["Access-Control-Allow-Origin"] = "*"
    elif origem and origem.rstrip("/") in ORIGENS_PERMITIDAS:
        resposta.headers["Access-Control-Allow-Origin"] = origem
        resposta.headers["Vary"] = "Origin"
    return resposta

LIMITE_PADRAO = 20
LIMITE_MAXIMO = 100
TAMANHO_MAXIMO_FILTRO = 100

UFS_VALIDAS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA",
    "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN",
    "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

# Valor aceito em ?ordem= -> ORDER BY. O SQL vem só deste dicionário, nunca
# do texto enviado pelo usuário. Registros sem remuneração ficam no fim.
ORDENACOES = {
    "nome": "nome ASC, situacao, id",
    "nome_desc": "nome DESC, situacao, id",
    "remuneracao_desc": "remuneracao DESC NULLS LAST, nome, id",
    "remuneracao": "remuneracao ASC NULLS LAST, nome, id",
}
ORDEM_PADRAO = "nome"

# Letras (com acento), números, espaço e pontuação comum em nomes de cargos e
# órgãos. O % é liberado só no filtro "similar", onde funciona como curinga.
CARACTERES_PERMITIDOS = re.compile(r"^[\w\sÀ-ÿ.,'()/&ºª-]+$")
CARACTERES_PERMITIDOS_SIMILAR = re.compile(r"^[\w\sÀ-ÿ.,'()/&ºª%-]+$")


class ErroValidacao(Exception):
    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def resposta_erro(mensagem, status):
    return jsonify({"erro": mensagem}), status


def escapar_like(texto):
    """Faz % e _ digitados pelo usuário valerem como texto comum no LIKE."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def ler_texto(nome_parametro, padrao_permitido=CARACTERES_PERMITIDOS):
    valor = request.args.get(nome_parametro, "").strip()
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
    """Lê e valida a query string. Devolve (where_sql, parametros, ordem_sql, pagina, limite)."""
    nome = ler_texto("nome")
    similar = ler_texto("similar", CARACTERES_PERMITIDOS_SIMILAR)
    cargo = ler_texto("cargo")
    orgao = ler_texto("orgao")

    uf = request.args.get("uf", "").strip().upper() or None
    if uf is not None and uf not in UFS_VALIDAS:
        raise ErroValidacao(f"UF inválida: {uf}. Use a sigla de um estado brasileiro.")

    if not any([nome, similar, cargo, uf, orgao]):
        raise ErroValidacao("Informe pelo menos um critério de busca.")

    ordem = request.args.get("ordem", "").strip().lower() or ORDEM_PADRAO
    if ordem not in ORDENACOES:
        raise ErroValidacao(
            f"Ordem inválida: {ordem}. Use uma destas: {', '.join(ORDENACOES)}."
        )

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
        # Os nomes estão gravados em maiúsculas e sem espaços sobrando.
        condicoes.append("nome = %s")
        parametros.append(nome.upper())

    if similar:
        if "%" in similar:
            # O usuário controla onde ficam os curingas; o resto vale como texto.
            partes = [escapar_like(p) for p in similar.split("%")]
            padrao = "%".join(partes)
        else:
            padrao = f"%{escapar_like(similar)}%"
        condicoes.append("nome ILIKE %s")
        parametros.append(padrao)

    if cargo:
        condicoes.append("cargo ILIKE %s")
        parametros.append(f"%{escapar_like(cargo)}%")

    if uf:
        condicoes.append("uf = %s")
        parametros.append(uf)

    if orgao:
        # Aceita parte do nome ("UNIVERSIDADE FEDERAL") ou a sigla ("UFPEL",
        # "cefet-mg"). As siglas ficam na tabela orgao_siglas, gravadas só
        # com letras e números em maiúsculas.
        sigla = re.sub(r"[^A-Z0-9]", "", orgao.upper())
        condicoes.append(
            "(orgao ILIKE %s OR orgao IN "
            "(SELECT os.orgao FROM orgao_siglas os WHERE os.sigla = %s))"
        )
        parametros.extend([f"%{escapar_like(orgao)}%", sigla])

    return " AND ".join(condicoes), parametros, ORDENACOES[ordem], pagina, limite


def para_json(linha):
    id_, nome, cargo, orgao, uf, situacao, remuneracao = linha
    return {
        "id": id_,
        "nome": nome,
        "cargo": cargo,
        "orgao": orgao,
        "uf": uf,
        "situacao": situacao,
        "remuneracao": float(remuneracao) if remuneracao is not None else None,
    }


@app.route("/", methods=["GET"])
def index():
    return jsonify({"status": "ok"})


@app.route("/api/servidores", methods=["GET"])
def buscar_servidores():
    try:
        where_sql, parametros, ordem_sql, pagina, limite = montar_filtros()
    except ErroValidacao as erro:
        return resposta_erro(erro.mensagem, erro.status)

    conn = get_db_connection()
    if conn is None:
        return resposta_erro("Banco de dados indisponível.", 503)

    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM servidores WHERE {where_sql}", parametros)
            total = cur.fetchone()[0]

            registros = []
            if total > 0:
                cur.execute(
                    f"""
                    SELECT id, nome, cargo, orgao, uf, situacao, remuneracao
                    FROM servidores
                    WHERE {where_sql}
                    ORDER BY {ordem_sql}
                    LIMIT %s OFFSET %s
                    """,
                    parametros + [limite, (pagina - 1) * limite],
                )
                registros = [para_json(linha) for linha in cur.fetchall()]
        conn.commit()
    except ErroBanco as erro:
        conn.rollback()
        app.logger.exception("Erro ao consultar o banco: %s", erro)
        return resposta_erro("Erro ao consultar o banco de dados.", 503)
    finally:
        release_db_connection(conn)

    return jsonify({
        "dados": registros,
        "total": total,
        "pagina": pagina,
        "limite": limite,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
