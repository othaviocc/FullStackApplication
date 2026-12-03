/*
 * Exibe o estado atual da busca: carregando, erro, sem resultados, um unico
 * registro (ficha detalhada, como pede o enunciado) ou lista de registros.
 *
 * Com varios resultados, a tabela vem acompanhada da barra de paginacao.
 */

import { useRef } from 'react'
import { ORDENACOES } from '../api/client.js'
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

/* A base de aposentados nao traz UF; explicar evita parecer dado faltando. */
const UF_AUSENTE = 'A base de aposentados não informa a UF'

function SeloSituacao({ situacao }) {
  if (!situacao) return '—'
  const classe = situacao === 'APOSENTADO' ? 'selo--aposentado' : 'selo--ativo'
  const rotulo = situacao === 'APOSENTADO' ? 'Aposentado' : 'Ativo'
  return <span className={`selo ${classe}`}>{rotulo}</span>
}

function FichaServidor({ servidor }) {
  const linhas = [
    ['Cargo', servidor.cargo],
    ['Órgão', servidor.orgao],
    ['UF', servidor.uf ?? (servidor.situacao === 'APOSENTADO' ? 'Não informada' : null)],
    ['Remuneração', formatarRemuneracao(servidor.remuneracao)]
  ]

  return (
    <article className="ficha anima-surgir">
      <header className="ficha__cabecalho">
        <h3 className="ficha__nome">{servidor.nome}</h3>
        <SeloSituacao situacao={servidor.situacao} />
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

function TabelaServidores({ registros }) {
  return (
    <div className="tabela-rolagem">
      <table className="tabela">
        <thead>
          <tr>
            <th scope="col">Nome</th>
            <th scope="col">Cargo</th>
            <th scope="col">Órgão</th>
            <th scope="col" className="tabela__valor">Remuneração</th>
            <th scope="col">UF</th>
            <th scope="col">Situação</th>
          </tr>
        </thead>
        <tbody>
          {registros.map((servidor, indice) => (
            /* Cada linha entra um pouco depois da anterior. Como a chave
               muda ao trocar de pagina, a nova pagina tambem anima. */
            <tr
              key={servidor.chave ?? indice}
              className="anima-surgir"
              style={{ '--atraso': `${indice * 30}ms` }}
            >
              {/* data-rotulo vira o titulo de cada campo no layout de cards
                  do celular, onde o cabecalho da tabela fica escondido. */}
              <td className="tabela__nome" data-rotulo="Nome">{servidor.nome}</td>
              <td data-rotulo="Cargo">{servidor.cargo}</td>
              <td data-rotulo="Órgão">{servidor.orgao}</td>
              <td className="tabela__valor" data-rotulo="Remuneração">
                {formatarRemuneracao(servidor.remuneracao)}
              </td>
              <td data-rotulo="UF" title={servidor.uf ? undefined : UF_AUSENTE}>
                {servidor.uf ?? '—'}
              </td>
              <td data-rotulo="Situação">
                <SeloSituacao situacao={servidor.situacao} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SeletorOrdem({ ordem, aoOrdenar, desabilitado }) {
  return (
    <label className="ordenacao">
      <span className="ordenacao__rotulo">Ordenar por</span>
      <select
        className="ordenacao__select"
        value={ordem}
        onChange={(evento) => aoOrdenar(evento.target.value)}
        disabled={desabilitado}
      >
        {ORDENACOES.map((opcao) => (
          <option key={opcao.valor} value={opcao.valor}>
            {opcao.rotulo}
          </option>
        ))}
      </select>
    </label>
  )
}

export default function ResultadosBusca({
  status,
  dados,
  erro,
  aoTentarNovamente,
  aoMudarPagina,
  ordem,
  aoOrdenar
}) {
  const secaoRef = useRef(null)

  if (status === 'ocioso') return null

  const registros = dados?.registros ?? []
  const temDados = registros.length > 0
  const carregando = status === 'carregando'

  /* Primeira carga de uma busca: ainda nao ha nada para mostrar. */
  if (carregando && !temDados) {
    return (
      <section className="resultados resultados--carregando" aria-live="polite" aria-busy="true">
        <span className="spinner" aria-hidden="true" />
        <p>Consultando servidores…</p>
      </section>
    )
  }

  /* A API pode responder 404 para "nome nao encontrado": para o usuario
     isso e uma busca sem resultados, nao uma falha. */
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

  /* Quem clica em "Proxima" esta no fim da tabela; levar a tela ao inicio
     dos resultados mostra o indicador de carregamento e o primeiro item. */
  function mudarPagina(pagina) {
    secaoRef.current?.scrollIntoView({ block: 'start' })
    aoMudarPagina(pagina)
  }

  return (
    <section ref={secaoRef} className="resultados anima-surgir" aria-live="polite" aria-busy={carregando}>
      <header className="resultados__cabecalho">
        <h2>Resultados</h2>
        <div className="resultados__info">
          <span className="resultados__total">
            {total === 1 ? '1 registro encontrado' : `${total.toLocaleString('pt-BR')} registros encontrados`}
          </span>
          {total > 1 && aoOrdenar && (
            <SeletorOrdem ordem={ordem} aoOrdenar={aoOrdenar} desabilitado={carregando} />
          )}
        </div>
      </header>

      {falhou && (
        <AvisoErro erro={erro} aoTentarNovamente={aoTentarNovamente} compacto />
      )}

      {/* Ao trocar de pagina a anterior continua visivel, esmaecida, ate a
          nova chegar: a tela nao "pisca" e o usuario nao perde a posicao. */}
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
          <TabelaServidores registros={registros} />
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
