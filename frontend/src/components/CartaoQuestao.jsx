
import { useState } from 'react'
import api from '../services/api'
import { adicionarQuestao } from '../services/servicoCarrinho'

function CartaoQuestao({ questao }) {
  const [adicionando, setAdicionando] = useState(false)
  const [mensagem, setMensagem] = useState('')
  const [erro, setErro] = useState('')

  const textoBase = questao.texto_base?.trim() || ''
  const enunciadoOriginal = questao.enunciado?.trim() || ''
  const textoBruto = questao.texto_bruto?.trim() || ''

  const textoApoio = textoBase &&
    enunciadoOriginal &&
    enunciadoOriginal.includes(textoBase)
      ? ''
      : textoBase

  const enunciado = enunciadoOriginal ||
    (!textoApoio ? textoBruto : '')

  const alternativas = Array.isArray(questao.alternativas)
    ? questao.alternativas
    : []

  const midias = Array.isArray(questao.midia)
    ? questao.midia
    : []

  function obterUrlImagem(caminho) {
    const nomeArquivo = caminho?.split(/[\\/]/).pop()

    if (!nomeArquivo || !Number.isInteger(Number(questao.ano))) {
      return null
    }

    return `${api.defaults.baseURL}/api/midia/${questao.ano}/${encodeURIComponent(nomeArquivo)}`
  }

  async function handleAdicionar() {
    if (!questao.id || adicionando) return

    try {
      setAdicionando(true)
      setMensagem('')
      setErro('')

      await adicionarQuestao(questao.id)
      setMensagem('Questão adicionada ao carrinho!')
    } catch (erroApi) {
      setErro(
        erroApi.response?.data?.detail ||
        erroApi.response?.data?.erro?.mensagem ||
        'Não foi possível adicionar a questão.'
      )
    } finally {
      setAdicionando(false)
    }
  }

  return (
    <article className="questao-card">
      <div className="questao-topo">
        <div>
          <span className="questao-identificacao">
            QUESTÃO {questao.numero ?? '—'}
          </span>
          <h2>{questao.area || 'Área não informada'}</h2>
        </div>

        <span className="questao-ano">{questao.ano || '—'}</span>
      </div>

      <div className="questao-informacoes">
        <span>{questao.tipo_prova || 'Prova não informada'}</span>
        <span>{questao.tipo_questao || 'Tipo não informado'}</span>
        {questao.anulada && (
          <span className="questao-anulada">Anulada</span>
        )}
      </div>

      {textoApoio && (
        <section className="questao-texto-apoio">
          <strong>Texto de apoio</strong>
          <p className="questao-enunciado">{textoApoio}</p>
        </section>
      )}

      {enunciado && (
        <section className="questao-enunciado-container">
          {textoApoio && <strong>Enunciado</strong>}
          <p className="questao-enunciado">{enunciado}</p>
        </section>
      )}

      {midias.map((midia, indice) => {
        if (midia.tipo === 'imagem') {
          const url = obterUrlImagem(midia.arquivo)

          return (
            <figure className="questao-midia" key={`imagem-${indice}`}>
              {url ? (
                <img
                  src={url}
                  alt={`Imagem da questão ${questao.numero ?? ''}`}
                  loading="lazy"
                />
              ) : (
                <p>Imagem não disponível.</p>
              )}

              <figcaption>
                Página {midia.pagina ?? '—'} · Imagem ·
                {' '}{midia.status || 'sem status de revisão'}
              </figcaption>
            </figure>
          )
        }

        if (midia.tipo === 'tabela' && midia.conteudo) {
          return (
            <section className="questao-tabela" key={`tabela-${indice}`}>
              <pre>{midia.conteudo}</pre>
              <small>
                Página {midia.pagina ?? '—'} · Tabela ·
                {' '}{midia.status || 'sem status de revisão'}
              </small>
            </section>
          )
        }

        return null
      })}

      {alternativas.length > 0 && (
        <div className="alternativas">
          {alternativas.map((alternativa, indice) => {
            const letra =
              alternativa.letra || String.fromCharCode(65 + indice)

            return (
              <div className="alternativa" key={`${letra}-${indice}`}>
                <strong>{letra}</strong>
                <span>
                  {alternativa.texto || 'Texto não disponível.'}
                </span>
              </div>
            )
          })}
        </div>
      )}

      {questao.gabarito && (
        <div className="questao-gabarito">
          <strong>Gabarito:</strong> {questao.gabarito}
        </div>
      )}

      {questao.midia_pendente && (
        <p className="questao-aviso">
          Esta questão possui mídia que ainda precisa ser conferida.
        </p>
      )}

      {questao.qualidade?.segmentacao_incerta && (
        <p className="questao-aviso">
          Atenção: a segmentação do texto desta questão é incerta.
        </p>
      )}

      {questao.qualidade?.alternativas_incompletas && (
        <p className="questao-aviso">
          Atenção: podem existir alternativas incompletas.
        </p>
      )}

      <div className="questao-acoes">
        <button
          type="button"
          onClick={handleAdicionar}
          disabled={adicionando || !questao.id}
        >
          {adicionando ? 'Adicionando...' : 'Adicionar ao carrinho'}
        </button>

        {mensagem && <p className="cadastro-sucesso">{mensagem}</p>}
        {erro && <p className="area-erro">{erro}</p>}
      </div>
    </article>
  )
}

export default CartaoQuestao
