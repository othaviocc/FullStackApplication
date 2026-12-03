import { useEffect, useRef, useState } from 'react'
import AvisoErro from './AvisoErro.jsx'
import Paginacao from './Paginacao.jsx'
import './ResultadosBusca.css'

const formatadorMoeda = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL'
})

function formatarRemuneracao(valor) {
  if (valor === null || valor === undefined || valor === '') return '—'
  const numero = Number(valor)
  return Number.isFinite(numero) ? formatadorMoeda.format(numero) : '—'
}

const UF_AUSENTE = 'A base de aposentados não informa a UF'

function SeloSituacao({ situacao }) {
  if (!situacao) return '—'
  const classe = situacao === 'APOSENTADO' ? 'selo--aposentado' : 'selo--ativo'
  const rotulo = situacao === 'APOSENTADO' ? 'Aposentado' : 'Ativo'
  return <span className={`selo ${classe}`}>{rotulo}</span>
}

function OrgaoComSigla({ orgao, sigla }) {
  if (!orgao && !sigla) return '—'
  return (
    <span className="orgao-celula">
      {sigla && <span className="selo selo--sigla">{sigla}</span>}
      <span>{orgao || sigla}</span>
    </span>
  )
}

function FichaServidor({ servidor, aoFechar }) {
  const [copiado, setCopiado] = useState(false)

  const linhas = [
    ['Cargo', servidor.cargo],
    [
      'Órgão',
      servidor.orgao_sigla ? `${servidor.orgao_sigla} — ${servidor.orgao}` : servidor.orgao
    ],
    ['UF', servidor.uf ?? (servidor.situacao === 'APOSENTADO' ? 'Não informada' : null)],
    ['Remuneração', formatarRemuneracao(servidor.remuneracao)]
  ]

  function copiarDados() {
    const texto = [
      `Nome: ${servidor.nome}`,
      `Situação: ${servidor.situacao}`,
      ...linhas.map(([r, v]) => `${r}: ${v || '—'}`)
    ].join('\n')
    navigator.clipboard?.writeText(texto)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 2000)
  }

  return (
    <article className="ficha anima-surgir">
      <header className="ficha__cabecalho">
        <h3 className="ficha__nome">{servidor.nome}</h3>
        <SeloSituacao situacao={servidor.situacao} />
        <div className="ficha__acoes">
          <button type="button" className="atalho-chip" onClick={copiarDados}>
            {copiado ? 'Copiado!' : 'Copiar ficha'}
          </button>
          {aoFechar && (
            <button type="button" className="atalho-chip" onClick={aoFechar}>
              Fechar
            </button>
          )}
        </div>
      </header>
      <dl className="ficha__dados">
        {linhas.map(([rotulo, valor]) => (
          <div key={rotulo} className="ficha__linha">
            <dt>{rotulo}</dt>
            <dd>{valor || '—'}</dd>
          </div>
        ))}
      </dl>
    </article>
  )
}

function TabelaServidores({ registros, selecionado, aoSelecionar }) {
  return (
    <div className="tabela-rolagem">
      <table className="tabela">
        <thead>
          <tr>
            <th scope="col">Nome</th>
            <th scope="col">Cargo</th>
            <th scope="col">Órgão</th>
            <th scope="col">UF</th>
            <th scope="col">Remuneração</th>
            <th scope="col">Situação</th>
          </tr>
        </thead>
        <tbody>
          {registros.map((servidor, indice) => {
            const ativo = selecionado?.chave === servidor.chave
            return (
              <tr
                key={servidor.chave ?? indice}
                className={`anima-surgir tabela__linha-clicavel${ativo ? ' tabela__linha--ativa' : ''}`}
                style={{ '--atraso': `${indice * 25}ms` }}
                onClick={() => aoSelecionar(ativo ? null : servidor)}
                title="Clique para abrir a ficha detalhada"
              >
                <td className="tabela__nome" data-rotulo="Nome">{servidor.nome}</td>
                <td data-rotulo="Cargo">{servidor.cargo}</td>
                <td data-rotulo="Órgão">
                  <OrgaoComSigla orgao={servidor.orgao} sigla={servidor.orgao_sigla} />
                </td>
                <td data-rotulo="UF" title={servidor.uf ? undefined : UF_AUSENTE}>
                  {servidor.uf ?? '—'}
                </td>
                <td data-rotulo="Remuneração" className="tabela__moeda">
                  {formatarRemuneracao(servidor.remuneracao)}
                </td>
                <td data-rotulo="Situação">
                  <SeloSituacao situacao={servidor.situacao} />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function ResultadosBusca({
  status,
  dados,
  erro,
  aoTentarNovamente,
  aoMudarPagina
}) {
  const secaoRef = useRef(null)
  const [selecionado, setSelecionado] = useState(null)

  useEffect(() => {
    setSelecionado(null)
  }, [dados])

  if (status === 'ocioso') return null

  const registros = dados?.registros ?? []
  const temDados = registros.length > 0
  const carregando = status === 'carregando'

  if (carregando && !temDados) {
    return (
      <section className="resultados resultados--carregando" aria-live="polite" aria-busy="true">
        <span className="spinner" aria-hidden="true" />
        <p>Consultando servidores…</p>
      </section>
    )
  }

  const semResultados = status === 'erro' && erro?.status === 404
  const falhou = status === 'erro' && !semResultados

  if (falhou && !temDados) {
    return (
      <section className="resultados resultados--erro anima-surgir">
        <AvisoErro erro={erro} aoTentarNovamente={aoTentarNovamente} />
      </section>
    )
  }

  if (!temDados || semResultados) {
    return (
      <section className="resultados resultados--vazio anima-surgir" aria-live="polite">
        <p>Nenhum servidor encontrado para os filtros informados.</p>
      </section>
    )
  }

  const total = dados.total ?? registros.length

  function mudarPagina(pagina) {
    secaoRef.current?.scrollIntoView({ block: 'start' })
    aoMudarPagina(pagina)
  }

  return (
    <section ref={secaoRef} className="resultados anima-surgir" aria-live="polite" aria-busy={carregando}>
      <header className="resultados__cabecalho">
        <h2>Resultados</h2>
        <span className="resultados__total">
          {total === 1
            ? '1 registro encontrado'
            : `${total.toLocaleString('pt-BR')} registros encontrados · clique em uma linha para ver a ficha`}
        </span>
      </header>

      {falhou && (
        <AvisoErro erro={erro} aoTentarNovamente={aoTentarNovamente} compacto />
      )}

      {selecionado && total > 1 && (
        <FichaServidor servidor={selecionado} aoFechar={() => setSelecionado(null)} />
      )}

      <div className={`resultados__corpo${carregando ? ' resultados__corpo--carregando' : ''}`}>
        {carregando && (
          <div className="resultados__sobreposicao">
            <span className="spinner" aria-hidden="true" />
            <span className="apenas-leitor-tela">Carregando página…</span>
          </div>
        )}

        {total === 1 ? (
          <FichaServidor servidor={registros[0]} />
        ) : (
          <TabelaServidores
            registros={registros}
            selecionado={selecionado}
            aoSelecionar={setSelecionado}
          />
        )}
      </div>

      {total > 1 && (
        <Paginacao
          pagina={dados.pagina}
          totalPaginas={dados.totalPaginas}
          aoMudarPagina={mudarPagina}
          desabilitado={carregando}
        />
      )}
    </section>
  )
}
