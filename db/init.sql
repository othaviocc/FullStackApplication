CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE OR REPLACE FUNCTION f_unaccent(text)
  RETURNS text
  LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT AS
$func$
  SELECT public.unaccent('public.unaccent', $1)
$func$;

CREATE TABLE IF NOT EXISTS servidores_ativos (
    id                  SERIAL PRIMARY KEY,
    nome                VARCHAR(255) NOT NULL,
    cpf                 VARCHAR(11),
    codigo_carreira     VARCHAR(20),
    descricao_cargo     VARCHAR(255),
    uf                  VARCHAR(2),
    orgao_atuacao       VARCHAR(255),
    mes_referencia      VARCHAR(10),
    valor_remuneracao   NUMERIC(12, 2)
);

CREATE TABLE IF NOT EXISTS aposentados (
    id                      SERIAL PRIMARY KEY,
    nome                    VARCHAR(255) NOT NULL,
    cpf                     VARCHAR(11),
    matricula               VARCHAR(20),
    orgao                   VARCHAR(255),
    orgao_sigla             VARCHAR(20),
    cod_uorg                VARCHAR(20),
    cargo                   VARCHAR(255),
    regime_juridico         VARCHAR(5),
    classe                  VARCHAR(10),
    padrao                  VARCHAR(10),
    nivel                   VARCHAR(10),
    tipo_aposentadoria      VARCHAR(100),
    fundamentacao_legal     VARCHAR(255),
    observacao              VARCHAR(255),
    data_aposentadoria      DATE,
    motivo_admissao         VARCHAR(255),
    data_ingresso           DATE,
    valor_remuneracao       NUMERIC(12, 2)
);

CREATE TABLE IF NOT EXISTS mapa_orgaos (
    nome_orgao  VARCHAR(255) PRIMARY KEY,
    sigla       VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS catalogo_orgaos (
    nome_orgao  VARCHAR(255) PRIMARY KEY,
    sigla       VARCHAR(30),
    total       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS catalogo_cargos (
    nome_cargo  VARCHAR(255) PRIMARY KEY,
    total       INTEGER NOT NULL DEFAULT 0
);

CREATE OR REPLACE VIEW servidores AS
    SELECT
        a.id,
        a.nome,
        a.descricao_cargo AS cargo,
        a.orgao_atuacao   AS orgao,
        m.sigla           AS orgao_sigla,
        a.uf,
        'ATIVO'::VARCHAR(15) AS situacao,
        a.valor_remuneracao  AS remuneracao
    FROM servidores_ativos a
    LEFT JOIN mapa_orgaos m ON UPPER(TRIM(a.orgao_atuacao)) = m.nome_orgao
    UNION ALL
    SELECT
        p.id,
        p.nome,
        p.cargo,
        p.orgao,
        COALESCE(NULLIF(TRIM(p.orgao_sigla), ''), m.sigla) AS orgao_sigla,
        NULL::VARCHAR(2) AS uf,
        'APOSENTADO'::VARCHAR(15) AS situacao,
        p.valor_remuneracao AS remuneracao
    FROM aposentados p
    LEFT JOIN mapa_orgaos m ON UPPER(TRIM(p.orgao)) = m.nome_orgao;

CREATE INDEX IF NOT EXISTS idx_ativos_uf ON servidores_ativos (uf);
CREATE INDEX IF NOT EXISTS idx_ativos_orgao_upper ON servidores_ativos (UPPER(TRIM(orgao_atuacao)));
CREATE INDEX IF NOT EXISTS idx_ativos_nome_unaccent_trgm ON servidores_ativos USING GIN (f_unaccent(nome) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_ativos_cargo_unaccent_trgm ON servidores_ativos USING GIN (f_unaccent(descricao_cargo) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_ativos_orgao_unaccent_trgm ON servidores_ativos USING GIN (f_unaccent(orgao_atuacao) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_aposentados_orgao_upper ON aposentados (UPPER(TRIM(orgao)));
CREATE INDEX IF NOT EXISTS idx_aposentados_nome_unaccent_trgm ON aposentados USING GIN (f_unaccent(nome) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_aposentados_cargo_unaccent_trgm ON aposentados USING GIN (f_unaccent(cargo) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_aposentados_orgao_unaccent_trgm ON aposentados USING GIN (f_unaccent(orgao) gin_trgm_ops);
