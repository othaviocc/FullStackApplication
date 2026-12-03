# Consulta de Servidores Públicos — Executivo Federal

Aplicação full stack para consulta de dados de servidores ativos e aposentados do Poder Executivo Federal, a partir das bases públicas do **Portal Brasileiro de Dados Abertos** (dados.gov.br). Projeto desenvolvido para a disciplina de Sistemas para Internet II (3º bimestre: aplicação; 4º bimestre: deploy).

## Aplicação publicada (branch `matheus`)

| | Endereço |
|---|---|
| Site | https://servidores-matheus.onrender.com |
| API | https://servidores-api-matheus.onrender.com |
| Banco de dados | PostgreSQL 18 no [Neon](https://neon.com) (AWS us-east-1) |

O site e a API rodam no [Render](https://render.com), no plano gratuito. A API desliga após 15 minutos sem uso, e a primeira requisição depois disso leva cerca de 50 segundos.

## Sobre o projeto

O sistema permite consultar registros de servidores públicos federais por **nome (exato ou por similaridade)**, **cargo/profissão**, **estado (UF)** e **instituição/órgão** (pelo nome ou pela sigla, como FURG), com combinação de filtros, paginação e a remuneração de cada servidor.

Base de dados atual:
- **Servidores ativos:** `CARREIRA_082026.txt` (agosto de 2026), com 1.092.160 registros
- **Aposentados:** `APOSENTADOS_052026_FULL.csv` (base completa de maio de 2026, 412.354 registros) somado a `APOSENTADOS_082026.csv` (722 aposentadorias de julho de 2026), num total de 413.076

Os arquivos vêm de [repositorio.dados.gov.br/segrt](https://repositorio.dados.gov.br/segrt/) e não ficam no git, por causa do tamanho.

## Equipe

| Integrante | Função |
|---|---|
| Othavio Christmann Correa | Líder Técnico |
| Matheus Nunes Buttow | Desenvolvedor |
| Theo Corvello Soares | Desenvolvedor |
| Luis Henrique K. Reichow | Desenvolvedor |

> O líder técnico é responsável pela divisão das tarefas diárias e pela liderança técnica de engenharia de software do projeto.

## Tecnologias utilizadas

| Camada | Tecnologias |
|---|---|
| Back-end / API | Python 3.12, Flask, Gunicorn (multi-threading), psycopg2 |
| Banco de dados | PostgreSQL com a extensão `pg_trgm` (busca por similaridade) |
| Front-end | React 18 + Vite |
| Infraestrutura | Docker; Render (site e API) e Neon (banco) |

## Estrutura de pastas

```
├── backend/            API Flask
│   ├── backend.py      rota /api/servidores (filtros, validação, paginação, CORS)
│   ├── database.py     pool de conexões (DATABASE_URL ou DB_*)
│   ├── Dockerfile      imagem usada no Render
│   └── .env.example    variáveis de ambiente, sem valores
├── frontend/           site React/Vite
├── db/
│   ├── init.sql            tabelas, índices e a view "servidores"
│   ├── siglas_orgaos.sql   siglas dos órgãos (FURG, UFRGS, INSS...)
│   └── Dockerfile          imagem do PostgreSQL local
├── limpeza_dados/      scripts de importação dos arquivos do governo
├── docs/               relatório do deploy
└── docker.yml
```

## API

`GET /api/servidores` — pelo menos um filtro é obrigatório, e todos podem ser combinados.

| Parâmetro | Descrição |
|---|---|
| `nome` | nome exato (não diferencia maiúsculas) |
| `similar` | parte do nome; `%` funciona como curinga (ex.: `JOAO%SILVA`) |
| `cargo` | parte do cargo |
| `uf` | sigla do estado (só ativos têm UF) |
| `orgao` | parte do nome do órgão ou a sigla (ex.: `FURG`, `cefet-mg`) |
| `page` | página, a partir de 1 (padrão 1) |
| `limit` | registros por página, de 1 a 100 (padrão 20) |

Resposta: `{"dados": [...], "total": N, "pagina": P, "limite": L}`. Cada registro traz `nome`, `cargo`, `orgao`, `uf`, `situacao` (ATIVO/APOSENTADO) e `remuneracao`.

Erros em `{"erro": "mensagem"}`: **400** filtro inválido ou ausente, **413** `limit` acima de 100, **422** caracteres não permitidos, **503** banco indisponível.

Exemplo: https://servidores-api-matheus.onrender.com/api/servidores?orgao=FURG&cargo=professor&limit=5

## Variáveis de ambiente

**API** (ver `backend/.env.example`):

| Variável | Uso |
|---|---|
| `DATABASE_URL` | string de conexão completa (Neon, com `?sslmode=require`). Tem prioridade sobre as `DB_*` |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASS` | conexão local, usadas quando não há `DATABASE_URL` |
| `CORS_ORIGINS` | endereço(s) do site, separados por vírgula; vazio libera qualquer origem |
| `PORT` | porta do Gunicorn (o Render define sozinho; padrão 8000) |

**Site:** `VITE_API_URL`, o endereço da API com `/api` no final (padrão `/api`).

> Credenciais ficam só no arquivo `.env` (ignorado pelo git) e no painel do Render. Nunca faça commit delas.

## Como rodar localmente

Pré-requisitos: Python 3.11+, Node 20+ e um PostgreSQL (local ou no Neon).

**1. Banco de dados**
```
psql "<sua conexão>" -f db/init.sql
cd limpeza_dados
python importar_dados.py          # lê ../db/CARREIRA_082026.txt
python importar_aposentados.py    # lê ../db/APOSENTADOS_052026_FULL.csv
APOSENTADOS_CSV=../db/APOSENTADOS_082026.csv python importar_aposentados.py   # aposentadorias mais recentes
psql "<sua conexão>" -f ../db/siglas_orgaos.sql
```
Antes de reimportar, esvazie a tabela (`TRUNCATE servidores_ativos;` ou `TRUNCATE aposentados;`) para não duplicar registros. O `importar_aposentados.py` aceita `DATABASE_URL`; para cargas grandes no Neon, use a conexão direta (sem `-pooler`).

**2. API** (porta 5000, a que o proxy do Vite espera)
```
cd backend
pip install -r requirements.txt
# crie backend/.env a partir do .env.example
python -m flask --app backend run -p 5000
```

**3. Site**
```
cd frontend
npm install
npm run dev                        # http://localhost:3000
```

## Deploy

| | API (Web Service) | Site (Static Site) |
|---|---|---|
| Root Directory | `backend` | `frontend` |
| Build | Docker (`./Dockerfile`) | `npm install && npm run build`, publica `dist` |
| Variáveis | `DATABASE_URL` (string *pooled* do Neon) | `VITE_API_URL=https://servidores-api-matheus.onrender.com/api` |
| Extra | Health Check Path `/` | Rewrite `/*` → `/index.html` |

O passo a passo completo está em [`docs/Relatorio_Deploy_Matheus_Buttow.pdf`](docs/Relatorio_Deploy_Matheus_Buttow.pdf).
