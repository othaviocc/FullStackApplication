import { REGISTROS_MOCK } from './mock.js'

const USAR_MOCK = import.meta.env.VITE_USAR_MOCK === 'true'
const URL_BASE = import.meta.env.VITE_API_URL || '/api'

export const LIMITE_MAXIMO = 100
export const ITENS_POR_PAGINA = 20

export const ESTADOS_BRASIL = [
  { sigla: 'AC', nome: 'Acre' },
  { sigla: 'AL', nome: 'Alagoas' },
  { sigla: 'AP', nome: 'Amapá' },
  { sigla: 'AM', nome: 'Amazonas' },
  { sigla: 'BA', nome: 'Bahia' },
  { sigla: 'CE', nome: 'Ceará' },
  { sigla: 'DF', nome: 'Distrito Federal' },
  { sigla: 'ES', nome: 'Espírito Santo' },
  { sigla: 'GO', nome: 'Goiás' },
  { sigla: 'MA', nome: 'Maranhão' },
  { sigla: 'MT', nome: 'Mato Grosso' },
  { sigla: 'MS', nome: 'Mato Grosso do Sul' },
  { sigla: 'MG', nome: 'Minas Gerais' },
  { sigla: 'PA', nome: 'Pará' },
  { sigla: 'PB', nome: 'Paraíba' },
  { sigla: 'PR', nome: 'Paraná' },
  { sigla: 'PE', nome: 'Pernambuco' },
  { sigla: 'PI', nome: 'Piauí' },
  { sigla: 'RJ', nome: 'Rio de Janeiro' },
  { sigla: 'RN', nome: 'Rio Grande do Norte' },
  { sigla: 'RS', nome: 'Rio Grande do Sul' },
  { sigla: 'RO', nome: 'Rondônia' },
  { sigla: 'RR', nome: 'Roraima' },
  { sigla: 'SC', nome: 'Santa Catarina' },
  { sigla: 'SP', nome: 'São Paulo' },
  { sigla: 'SE', nome: 'Sergipe' },
  { sigla: 'TO', nome: 'Tocantins' }
]

export const UFS_VALIDAS = ESTADOS_BRASIL.map((e) => e.sigla)

const TEMPO_LIMITE_MS = 15000

export class ErroApi extends Error {
  constructor(mensagem, codigo = 'desconhecido', status = null, detalhe = null) {
    super(mensagem)
    this.name = 'ErroApi'
    this.codigo = codigo
    this.status = status
    this.detalhe = detalhe
  }
}

async function lerDetalheErro(resposta) {
  if (!resposta.headers.get('content-type')?.includes('application/json')) {
    return null
  }
  try {
    const corpo = await resposta.json()
    const detalhe =
      corpo?.erro ?? corpo?.mensagem ?? corpo?.message ?? corpo?.description ?? corpo?.error
    return typeof detalhe === 'string' && detalhe.trim() !== '' ? detalhe.trim() : null
  } catch {
    return null
  }
}

function mensagemParaStatus(status) {
  switch (status) {
    case 400:
      return 'Parâmetros de busca inválidos. Revise os campos preenchidos.'
    case 404:
      return 'Nenhum registro encontrado para os filtros informados.'
    case 413:
      return `Busca ampla demais. Reduza o limite para no máximo ${LIMITE_MAXIMO} registros.`
    case 422:
      return 'Algum filtro contém caracteres não permitidos.'
    case 429:
      return 'Muitas buscas em sequência. Aguarde alguns instantes e tente novamente.'
    case 503:
      return 'O serviço de consulta está indisponível no momento.'
    case 504:
      return 'A busca demorou mais que o esperado. Tente refinar os filtros.'
    default:
      if (status >= 500) return 'Erro interno no servidor de consulta.'
      return 'Não foi possível completar a busca.'
  }
}

export function validarFiltros(filtros) {
  const erros = {}
  const { nome, similar, cargo, uf, orgao, limite } = filtros

  const temAlgumFiltro = [nome, similar, cargo, uf, orgao].some(
    (valor) => valor && String(valor).trim() !== ''
  )

  if (!temAlgumFiltro) {
    erros.geral = 'Informe pelo menos um critério de busca.'
  }

  if (uf && !UFS_VALIDAS.includes(String(uf).toUpperCase())) {
    erros.uf = 'UF inválida. Use a sigla de duas letras de um estado brasileiro.'
  }

  if (limite !== undefined && limite !== '') {
    const numero = Number(limite)
    if (!Number.isInteger(numero) || numero < 1 || numero > LIMITE_MAXIMO) {
      erros.limite = `O limite deve ser um número inteiro entre 1 e ${LIMITE_MAXIMO}.`
    }
  }

  for (const campo of ['nome', 'similar', 'cargo', 'orgao']) {
    const valor = filtros[campo]
    if (valor && String(valor).trim().length === 1) {
      erros[campo] = 'Informe ao menos dois caracteres.'
    }
  }

  return erros
}

function montarQuery(filtros, pagina, limite) {
  const parametros = new URLSearchParams()

  for (const campo of ['nome', 'similar', 'cargo', 'uf', 'orgao', 'situacao']) {
    const valor = filtros[campo]
    if (valor && String(valor).trim() !== '') {
      parametros.set(campo, String(valor).trim())
    }
  }

  parametros.set('page', String(pagina))
  parametros.set('limit', String(limite))

  return parametros.toString()
}

function normalizarRegistro(registro) {
  const situacao = registro.situacao ? String(registro.situacao).toUpperCase() : null

  return {
    ...registro,
    nome: registro.nome ?? '',
    cargo: registro.cargo ?? registro.descricao_cargo ?? null,
    orgao: registro.orgao ?? registro.orgao_atuacao ?? null,
    orgao_sigla: registro.orgao_sigla ?? null,
    uf: registro.uf ?? null,
    situacao,
    remuneracao: registro.remuneracao ?? registro.valor_remuneracao ?? null,
    chave: `${situacao ?? 'X'}-${registro.id ?? registro.nome}`
  }
}

function normalizarResposta(corpo, pagina, limite) {
  const lista = Array.isArray(corpo)
    ? corpo
    : corpo?.dados ?? corpo?.resultados ?? corpo?.servidores ?? []

  const total = Number(corpo?.total ?? corpo?.total_registros ?? lista.length)

  return {
    registros: lista.map(normalizarRegistro),
    total,
    pagina: Number(corpo?.pagina ?? corpo?.page ?? pagina),
    limite: Number(corpo?.limite ?? corpo?.limit ?? limite),
    totalPaginas: Math.max(1, Math.ceil(total / limite))
  }
}

export async function buscarSugestoes(campo, termo, sinal) {
  if (USAR_MOCK || !termo || termo.trim().length < 2) return []
  try {
    const params = new URLSearchParams({ campo, q: termo.trim() })
    const resposta = await fetch(`${URL_BASE}/sugestoes?${params.toString()}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: sinal
    })
    if (!resposta.ok) return []
    const corpo = await resposta.json()
    return Array.isArray(corpo?.sugestoes) ? corpo.sugestoes : []
  } catch {
    return []
  }
}

export async function buscarServidores(
  filtros = {},
  { pagina = 1, limite = ITENS_POR_PAGINA, sinal } = {}
) {
  if (USAR_MOCK) {
    return buscarNoMock(filtros, pagina, limite)
  }

  const controlador = new AbortController()
  const temporizador = setTimeout(() => controlador.abort(), TEMPO_LIMITE_MS)

  if (sinal) {
    sinal.addEventListener('abort', () => controlador.abort(), { once: true })
  }

  try {
    const query = montarQuery(filtros, pagina, limite)
    const resposta = await fetch(`${URL_BASE}/servidores?${query}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controlador.signal
    })

    if (!resposta.ok) {
      throw new ErroApi(
        mensagemParaStatus(resposta.status),
        `http_${resposta.status}`,
        resposta.status,
        await lerDetalheErro(resposta)
      )
    }

    let corpo
    try {
      corpo = await resposta.json()
    } catch {
      throw new ErroApi(
        'A API respondeu em um formato inesperado.',
        'resposta_invalida',
        resposta.status
      )
    }
    return normalizarResposta(corpo, pagina, limite)
  } catch (erro) {
    if (erro instanceof ErroApi) throw erro

    if (erro.name === 'AbortError') {
      throw new ErroApi(
        'A busca excedeu o tempo limite. Tente refinar os filtros.',
        'timeout'
      )
    }

    throw new ErroApi(
      'Não foi possível conectar à API. Verifique se o back-end está no ar.',
      'rede'
    )
  } finally {
    clearTimeout(temporizador)
  }
}

function padraoSimilaridadeParaRegex(padrao) {
  const escapado = padrao
    .trim()
    .replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    .replace(/%/g, '.*')
  return new RegExp(`^${escapado}$`, 'i')
}

async function buscarNoMock(filtros, pagina, limite) {
  await new Promise((resolver) => setTimeout(resolver, 350))
  let resultado = REGISTROS_MOCK

  if (filtros.nome) {
    const alvo = filtros.nome.trim().toLowerCase()
    resultado = resultado.filter((r) => r.nome.toLowerCase() === alvo)
  }
  if (filtros.similar) {
    const expressao = padraoSimilaridadeParaRegex(filtros.similar)
    resultado = resultado.filter((r) => expressao.test(r.nome))
  }
  if (filtros.cargo) {
    const alvo = filtros.cargo.trim().toLowerCase()
    resultado = resultado.filter((r) => r.cargo.toLowerCase().includes(alvo))
  }
  if (filtros.uf) {
    const alvo = filtros.uf.trim().toUpperCase()
    resultado = resultado.filter((r) => r.uf === alvo)
  }
  if (filtros.orgao) {
    const alvo = filtros.orgao.trim().toLowerCase()
    resultado = resultado.filter((r) => r.orgao.toLowerCase().includes(alvo))
  }
  if (filtros.situacao) {
    resultado = resultado.filter((r) => r.situacao === filtros.situacao)
  }

  const total = resultado.length
  const inicio = (pagina - 1) * limite

  return {
    registros: resultado.slice(inicio, inicio + limite).map(normalizarRegistro),
    total,
    pagina,
    limite,
    totalPaginas: Math.max(1, Math.ceil(total / limite))
  }
}
