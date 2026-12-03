import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  buscarSugestoes,
  ESTADOS_BRASIL,
  LIMITE_MAXIMO,
  validarFiltros
} from '../api/client.js'
import './FormularioBusca.css'

const MODOS = [
  { id: 'nome', rotulo: 'Nome exato', campos: ['nome'] },
  { id: 'similar', rotulo: 'Similaridade', campos: ['similar', 'situacao', 'limite'] },
  { id: 'cargo', rotulo: 'Cargo', campos: ['cargo', 'situacao'] },
  { id: 'uf', rotulo: 'Estado (UF)', campos: ['uf', 'situacao'] },
  { id: 'orgao', rotulo: 'Órgão / Sigla', campos: ['orgao', 'situacao'] },
  {
    id: 'combinada',
    rotulo: 'Busca combinada',
    campos: ['similar', 'cargo', 'uf', 'orgao', 'situacao']
  }
]

const VALORES_INICIAIS = {
  nome: '',
  similar: '',
  limite: String(LIMITE_MAXIMO),
  cargo: '',
  uf: '',
  orgao: '',
  situacao: ''
}

const ATALHOS_POR_MODO = {
  orgao: [
    { rotulo: 'FURG', campo: 'orgao', valor: 'FURG' },
    { rotulo: 'UFRGS', campo: 'orgao', valor: 'UFRGS' },
    { rotulo: 'UFPEL', campo: 'orgao', valor: 'UFPEL' },
    { rotulo: 'IFRS', campo: 'orgao', valor: 'IFRS' },
    { rotulo: 'INSS', campo: 'orgao', valor: 'INSS' },
    { rotulo: 'MEC', campo: 'orgao', valor: 'MEC' }
  ],
  cargo: [
    { rotulo: 'Professor Magistério Superior', campo: 'cargo', valor: 'PROFESSOR DO MAGISTERIO SUPERIOR' },
    { rotulo: 'Assistente em Administração', campo: 'cargo', valor: 'ASSISTENTE EM ADMINISTRACAO' },
    { rotulo: 'Técnico Assuntos Educacionais', campo: 'cargo', valor: 'TECNICO EM ASSUNTOS EDUCACIONAIS' },
    { rotulo: 'Médico', campo: 'cargo', valor: 'MEDICO' }
  ],
  uf: [
    { rotulo: 'RS — Rio Grande do Sul', campo: 'uf', valor: 'RS' },
    { rotulo: 'DF — Distrito Federal', campo: 'uf', valor: 'DF' },
    { rotulo: 'SP — São Paulo', campo: 'uf', valor: 'SP' },
    { rotulo: 'RJ — Rio de Janeiro', campo: 'uf', valor: 'RJ' }
  ],
  similar: [
    { rotulo: '%SILVA%', campo: 'similar', valor: '%SILVA%' },
    { rotulo: 'MARIA%', campo: 'similar', valor: 'MARIA%' },
    { rotulo: '%SANTOS%', campo: 'similar', valor: '%SANTOS%' }
  ]
}

const DICAS = {
  similar: 'Aceita texto parcial ou curinga %. Ex.: JOAO SILVA ou %JOAO%SILVA%',
  limite: `Quantidade máxima de nomes retornados (1 a ${LIMITE_MAXIMO}).`,
  orgao: 'Digite a sigla (ex.: FURG, UFRGS, INSS) ou parte do nome da instituição.',
  combinada: 'Combine dois ou mais filtros (nome, cargo, UF, órgão ou situação).'
}

export default function FormularioBusca({ aoBuscar, carregando = false }) {
  const [modo, setModo] = useState('orgao')
  const [valores, setValores] = useState(VALORES_INICIAIS)
  const [erros, setErros] = useState({})
  const [sugestoes, setSugestoes] = useState({ campo: null, itens: [] })

  const abasRef = useRef(null)
  const [indicador, setIndicador] = useState(null)

  useLayoutEffect(() => {
    const lista = abasRef.current
    if (!lista) return undefined

    function medir() {
      const ativa = lista.querySelector('[aria-selected="true"]')
      if (!ativa) return
      setIndicador({ esquerda: ativa.offsetLeft, largura: ativa.offsetWidth })

      const fimAtiva = ativa.offsetLeft + ativa.offsetWidth
      if (ativa.offsetLeft < lista.scrollLeft || fimAtiva > lista.scrollLeft + lista.clientWidth) {
        lista.scrollTo({ left: ativa.offsetLeft - 16, behavior: 'smooth' })
      }
    }

    medir()
    document.fonts?.ready.then(medir)
    const observador = new ResizeObserver(medir)
    observador.observe(lista)
    return () => observador.disconnect()
  }, [modo])

  useEffect(() => {
    const campoAtivo = sugestoes.campo
    if (!campoAtivo) return undefined
    const termo = valores[campoAtivo]?.trim() || ''
    if (termo.length < 2) {
      setSugestoes({ campo: null, itens: [] })
      return undefined
    }

    const controlador = new AbortController()
    const timer = setTimeout(async () => {
      const itens = await buscarSugestoes(campoAtivo, termo, controlador.signal)
      if (!controlador.signal.aborted) {
        setSugestoes((atual) => (atual.campo === campoAtivo ? { campo: campoAtivo, itens } : atual))
      }
    }, 220)

    return () => {
      clearTimeout(timer)
      controlador.abort()
    }
  }, [valores.orgao, valores.cargo, sugestoes.campo])

  const camposVisiveis = MODOS.find((m) => m.id === modo).campos

  function trocarModo(novoModo) {
    setModo(novoModo)
    setErros({})
    setSugestoes({ campo: null, itens: [] })
  }

  function atualizarCampo(evento) {
    const { name, value } = evento.target
    setValores((anteriores) => ({ ...anteriores, [name]: value }))

    if (name === 'orgao' || name === 'cargo') {
      setSugestoes((atual) => ({ campo: name, itens: atual.campo === name ? atual.itens : [] }))
    }

    if (erros[name] || erros.geral) {
      setErros((anteriores) => ({ ...anteriores, [name]: undefined, geral: undefined }))
    }
  }

  function selecionarSugestao(campo, item) {
    const proximos = { ...valores, [campo]: item.valor }
    setValores(proximos)
    setSugestoes({ campo: null, itens: [] })
    setErros({})

    const filtros = {}
    for (const c of camposVisiveis) {
      filtros[c] = proximos[c]
    }
    if (Object.keys(validarFiltros(filtros)).length === 0) {
      aoBuscar(filtros)
    }
  }

  function aplicarAtalho(atalho) {
    const proximos = { ...valores, [atalho.campo]: atalho.valor }
    setValores(proximos)
    setSugestoes({ campo: null, itens: [] })
    setErros({})

    const filtros = {}
    for (const c of camposVisiveis) {
      filtros[c] = proximos[c]
    }
    if (Object.keys(validarFiltros(filtros)).length === 0) {
      aoBuscar(filtros)
    }
  }

  function migrarParaSimilaridade() {
    const termoAtual = valores.nome.trim()
    const padrao = termoAtual ? `%${termoAtual}%` : ''
    setValores((ant) => ({ ...ant, similar: padrao }))
    setModo('similar')
    setErros({})
  }

  function limpar() {
    setValores(VALORES_INICIAIS)
    setErros({})
    setSugestoes({ campo: null, itens: [] })
  }

  function enviar(evento) {
    evento.preventDefault()
    setSugestoes({ campo: null, itens: [] })

    const filtros = {}
    for (const campo of camposVisiveis) {
      filtros[campo] = valores[campo]
    }

    const encontrados = validarFiltros(filtros)
    if (Object.keys(encontrados).length > 0) {
      setErros(encontrados)
      return
    }

    aoBuscar(filtros)
  }

  function renderizarAutocomplete(campo) {
    if (sugestoes.campo !== campo || sugestoes.itens.length === 0) return null
    return (
      <ul className="campo__sugestoes" role="listbox" aria-label={`Sugestões de ${campo}`}>
        {sugestoes.itens.map((item, idx) => (
          <li key={`${item.nome}-${idx}`}>
            <button
              type="button"
              className="campo__sugestao-item"
              onMouseDown={(e) => {
                e.preventDefault()
                selecionarSugestao(campo, item)
              }}
            >
              {item.sigla && <span className="campo__sugestao-sigla">{item.sigla}</span>}
              <span className="campo__sugestao-nome">{item.nome}</span>
              <span className="campo__sugestao-total">
                {Number(item.total).toLocaleString('pt-BR')}
              </span>
            </button>
          </li>
        ))}
      </ul>
    )
  }

  function renderizarCampo(campo) {
    const id = `campo-${campo}`
    const idErro = `${id}-erro`
    const idDica = `${id}-dica`
    const erro = erros[campo]

    const atributosComuns = {
      id,
      name: campo,
      value: valores[campo],
      onChange: atualizarCampo,
      disabled: carregando,
      'aria-invalid': Boolean(erro),
      'aria-describedby': [erro && idErro, DICAS[campo] && idDica]
        .filter(Boolean)
        .join(' ') || undefined
    }

    let rotulo
    let controle

    switch (campo) {
      case 'nome':
        rotulo = 'Nome completo (exato)'
        controle = (
          <input
            {...atributosComuns}
            type="text"
            placeholder="Ex.: MARIA APARECIDA DA SILVA"
            autoComplete="off"
          />
        )
        break
      case 'similar':
        rotulo = 'Nome ou padrão (%)'
        controle = (
          <input
            {...atributosComuns}
            type="text"
            placeholder="Ex.: OTHAVIO ou %JOAO%SILVA%"
            autoComplete="off"
          />
        )
        break
      case 'limite':
        rotulo = 'Limite de resultados'
        controle = (
          <input {...atributosComuns} type="number" min="1" max={LIMITE_MAXIMO} step="1" inputMode="numeric" />
        )
        break
      case 'cargo':
        rotulo = 'Cargo / profissão'
        controle = (
          <div className="campo__autocomplete">
            <input
              {...atributosComuns}
              type="text"
              placeholder="Ex.: PROFESSOR DO MAGISTERIO SUPERIOR"
              autoComplete="off"
              onFocus={() => setSugestoes((atual) => ({ ...atual, campo: 'cargo' }))}
              onBlur={() => setTimeout(() => setSugestoes({ campo: null, itens: [] }), 150)}
            />
            {renderizarAutocomplete('cargo')}
          </div>
        )
        break
      case 'uf':
        rotulo = 'Estado (UF)'
        controle = (
          <select {...atributosComuns}>
            <option value="">Todos os estados…</option>
            {ESTADOS_BRASIL.map((estado) => (
              <option key={estado.sigla} value={estado.sigla}>
                {estado.sigla} — {estado.nome}
              </option>
            ))}
          </select>
        )
        break
      case 'orgao':
        rotulo = 'Instituição / órgão ou sigla'
        controle = (
          <div className="campo__autocomplete">
            <input
              {...atributosComuns}
              type="text"
              placeholder="Ex.: FURG, UFRGS, INSS ou UNIVERSIDADE FEDERAL"
              autoComplete="off"
              onFocus={() => setSugestoes((atual) => ({ ...atual, campo: 'orgao' }))}
              onBlur={() => setTimeout(() => setSugestoes({ campo: null, itens: [] }), 150)}
            />
            {renderizarAutocomplete('orgao')}
          </div>
        )
        break
      case 'situacao':
        rotulo = 'Situação funcional'
        controle = (
          <select {...atributosComuns}>
            <option value="">Todos (Ativos e Aposentados)</option>
            <option value="ATIVO">Somente Ativos</option>
            <option value="APOSENTADO">Somente Aposentados</option>
          </select>
        )
        break
      default:
        return null
    }

    return (
      <div key={campo} className={`campo campo--${campo}`}>
        <label htmlFor={id}>{rotulo}</label>
        {controle}
        {campo === 'nome' && (
          <small className="campo__dica">
            Sabe só parte do nome?{' '}
            <button type="button" className="campo__link" onClick={migrarParaSimilaridade}>
              Buscar por parte do nome / similaridade →
            </button>
          </small>
        )}
        {DICAS[campo] && (
          <small id={idDica} className="campo__dica">
            {DICAS[campo]}
          </small>
        )}
        {erro && (
          <small id={idErro} className="campo__erro" role="alert">
            {erro}
          </small>
        )}
      </div>
    )
  }

  const atalhos = ATALHOS_POR_MODO[modo] || []

  return (
    <form className="formulario-busca" onSubmit={enviar} noValidate>
      <div
        ref={abasRef}
        className="formulario-busca__modos"
        role="tablist"
        aria-label="Tipo de busca"
      >
        {MODOS.map((m) => (
          <button
            key={m.id}
            type="button"
            role="tab"
            aria-selected={modo === m.id}
            className="formulario-busca__modo"
            onClick={() => trocarModo(m.id)}
            disabled={carregando}
          >
            {m.rotulo}
          </button>
        ))}
        {indicador && (
          <span
            className="formulario-busca__indicador"
            aria-hidden="true"
            style={{
              transform: `translateX(${indicador.esquerda}px)`,
              width: `${indicador.largura}px`
            }}
          />
        )}
      </div>

      {modo === 'combinada' && (
        <p className="formulario-busca__descricao">{DICAS.combinada}</p>
      )}

      <div className={`formulario-busca__campos formulario-busca__campos--${modo}`}>
        {camposVisiveis.map(renderizarCampo)}
      </div>

      {atalhos.length > 0 && (
        <div className="formulario-busca__atalhos" aria-label="Exemplos rápidos">
          <span className="formulario-busca__atalhos-titulo">Atalhos rápidos:</span>
          {atalhos.map((atalho) => (
            <button
              key={atalho.rotulo}
              type="button"
              className="atalho-chip"
              onClick={() => aplicarAtalho(atalho)}
              disabled={carregando}
            >
              {atalho.rotulo}
            </button>
          ))}
        </div>
      )}

      {erros.geral && (
        <p className="formulario-busca__erro-geral" role="alert">
          {erros.geral}
        </p>
      )}

      <div className="formulario-busca__acoes">
        <button type="button" className="botao botao--secundario" onClick={limpar} disabled={carregando}>
          Limpar
        </button>
        <button type="submit" className="botao botao--primario" disabled={carregando}>
          {carregando ? 'Buscando…' : 'Buscar'}
        </button>
      </div>
    </form>
  )
}
