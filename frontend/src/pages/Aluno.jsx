
import { useEffect, useState } from 'react'
import {
  criarTentativa,
  responderQuestao,
  finalizarTentativa,
  buscarHistorico,
  buscarDetalhesTentativa,
} from '../services/servicoTentativas'
import { buscarQuestoes } from '../services/servicoQuestoes'

function Aluno() {
  const [curso, setCurso] = useState('Engenharia de Computação')
  const [ano, setAno] = useState('2023')
  const [tentativa, setTentativa] = useState(null)
  const [questoes, setQuestoes] = useState([])
  const [indice, setIndice] = useState(0)
  const [resposta, setResposta] = useState('')
  const [resultado, setResultado] = useState(null)
  const [historico, setHistorico] = useState([])
  const [detalhes, setDetalhes] = useState(null)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState('')
  const [aba, setAba] = useState('inicio')

  const questaoAtual = questoes[indice]
  const percentual = resultado?.desempenho?.percentual ?? 0
  const progresso = questoes.length
    ? ((indice + (resultado ? 1 : 0)) / questoes.length) * 100
    : 0

  async function carregarHistorico() {
    try {
      const dados = await buscarHistorico()
      setHistorico(dados.tentativas || [])
    } catch {
      setErro('Não foi possível carregar o histórico.')
    }
  }

  useEffect(() => {
    let cancelado = false

    async function carregar() {
      try {
        const dados = await buscarHistorico()

        if (!cancelado) {
          setHistorico(dados.tentativas || [])
        }
      } catch {
        if (!cancelado) {
          setErro('Não foi possível carregar o histórico.')
        }
      }
    }

    carregar()

    return () => {
      cancelado = true
    }
  }, [])

  async function iniciar() {
    try {
      setCarregando(true)
      setErro('')
      setResultado(null)
      setResposta('')
      setDetalhes(null)

      const dadosTentativa = await criarTentativa({
        curso,
        ano: Number(ano),
      })

      const dadosQuestoes = await buscarQuestoes({
        curso,
        ano,
        tipoQuestao: 'objetiva',
        tamanho: 100,
      })

      const disponiveis = (dadosQuestoes.questoes || []).filter(
        (questao) => !questao.anulada
      )

      if (!disponiveis.length) {
        setErro('Não existem questões objetivas disponíveis para esta edição.')
        await finalizarTentativa(dadosTentativa.id)
        return
      }

      setTentativa(dadosTentativa)
      setQuestoes(disponiveis)
      setIndice(0)
      setAba('responder')
    } catch (erroApi) {
      setErro(
        erroApi.response?.data?.detail ||
        erroApi.response?.data?.erro?.mensagem ||
        'Não foi possível iniciar a tentativa.'
      )
    } finally {
      setCarregando(false)
    }
  }

  async function enviarResposta() {
    if (!resposta || !questaoAtual || !tentativa) return

    try {
      setCarregando(true)
      setErro('')

      const dados = await responderQuestao(
        tentativa.id,
        questaoAtual.id,
        resposta
      )

      setResultado(dados)
    } catch (erroApi) {
      setErro(
        erroApi.response?.data?.detail ||
        erroApi.response?.data?.erro?.mensagem ||
        'Não foi possível registrar a resposta.'
      )
    } finally {
      setCarregando(false)
    }
  }

  function proximaQuestao() {
    setResposta('')
    setResultado(null)
    setIndice((valor) => valor + 1)
  }

  async function concluir() {
    try {
      setCarregando(true)
      setErro('')

      await finalizarTentativa(tentativa.id)

      setTentativa(null)
      setQuestoes([])
      setResultado(null)
      setResposta('')
      setAba('inicio')

      await carregarHistorico()
    } catch {
      setErro('Não foi possível finalizar a tentativa.')
    } finally {
      setCarregando(false)
    }
  }

  async function abrirDetalhes(id) {
    try {
      setCarregando(true)
      setErro('')

      const dados = await buscarDetalhesTentativa(id)
      setDetalhes(dados)
      setAba('detalhes')
    } catch {
      setErro('Não foi possível carregar os detalhes da tentativa.')
    } finally {
      setCarregando(false)
    }
  }

  const totalAcertos = historico.reduce(
    (total, item) => total + Number(item.acertos || 0),
    0
  )

  const totalErros = historico.reduce(
    (total, item) => total + Number(item.erros || 0),
    0
  )

  const totalRespondidas = totalAcertos + totalErros

  const mediaGeral = historico.length
    ? historico.reduce(
        (total, item) => total + Number(item.percentual || 0),
        0
      ) / historico.length
    : 0

  return (
    <main className="area-aluno">
      <header className="area-cabecalho">
        <div>
          <span className="area-etiqueta">ENADE SEARCH</span>
          <h1>Área do estudante</h1>
          <p>Prepare-se para o ENADE e acompanhe sua evolução.</p>
        </div>

        <button
          onClick={() => {
            sessionStorage.removeItem('access_token')
            sessionStorage.removeItem('usuario')
            window.location.href = '/login'
          }}
        >
          Sair
        </button>
      </header>

      <nav className="area-navegacao">
        <button
          className={aba === 'inicio' ? 'ativo' : ''}
          onClick={() => setAba('inicio')}
        >
          Visão geral
        </button>

        <button
          className={aba === 'historico' || aba === 'detalhes' ? 'ativo' : ''}
          onClick={() => {
            carregarHistorico()
            setAba('historico')
          }}
        >
          Meu histórico
        </button>

        <button onClick={() => window.location.href = '/questoes'}>
          Consultar questões
        </button>

        <button onClick={() => window.location.href = '/carrinho'}>
          Meu carrinho
        </button>
      </nav>

      {erro && <div className="area-erro">{erro}</div>}

      {aba === 'inicio' && (
        <>
          <section className="aluno-boas-vindas">
            <div>
              <span>SEU ESPAÇO DE APRENDIZADO</span>
              <h2>Continue evoluindo!</h2>
              <p>
                Pratique com questões das provas anteriores e acompanhe
                seu desempenho.
              </p>
            </div>
            <div className="aluno-boas-vindas-icone">✎</div>
          </section>

          <section className="aluno-indicadores">
            <article className="aluno-indicador">
              <span>Tentativas realizadas</span>
              <strong>{historico.length}</strong>
              <small>Simulados concluídos</small>
            </article>

            <article className="aluno-indicador">
              <span>Questões respondidas</span>
              <strong>{totalRespondidas}</strong>
              <small>Total de respostas</small>
            </article>

            <article className="aluno-indicador">
              <span>Acertos</span>
              <strong>{totalAcertos}</strong>
              <small>Respostas corretas</small>
            </article>

            <article className="aluno-indicador">
              <span>Aproveitamento médio</span>
              <strong>{mediaGeral.toFixed(1)}%</strong>
              <small>Considerando as tentativas</small>
            </article>
          </section>

          <section className="aluno-inicio-grade">
            <div className="area-card aluno-iniciar-card">
              <span className="aluno-card-etiqueta">NOVO SIMULADO</span>
              <h2>Iniciar nova tentativa</h2>
              <p>
                Escolha o curso e o ano da prova para começar a responder.
              </p>

              <label htmlFor="curso-aluno">Curso</label>
              <select
                id="curso-aluno"
                value={curso}
                onChange={(e) => setCurso(e.target.value)}
                disabled={!!tentativa || carregando}
              >
                <option value="Engenharia de Computação">
                  Engenharia de Computação
                </option>
                <option value="Licenciatura em Matemática">
                  Licenciatura em Matemática
                </option>
              </select>

              <label htmlFor="ano-aluno">Ano da prova</label>
              <select
                id="ano-aluno"
                value={ano}
                onChange={(e) => setAno(e.target.value)}
                disabled={!!tentativa || carregando}
              >
                <option value="2023">2023</option>
                <option value="2024">2024</option>
              </select>

              <button
                className="botao-principal"
                onClick={iniciar}
                disabled={carregando || !!tentativa}
              >
                {carregando ? 'Preparando questões...' : 'Começar simulado'}
              </button>

              {tentativa && (
                <p className="aluno-aviso">
                  Você possui uma tentativa em andamento.
                </p>
              )}
            </div>

            <div className="area-card aluno-desempenho-card">
              <span className="aluno-card-etiqueta">SEU DESEMPENHO</span>
              <h2>Resumo dos estudos</h2>

              <div className="aluno-resumo-linha">
                <span>Acertos</span>
                <strong className="aluno-acertos">{totalAcertos}</strong>
              </div>

              <div className="aluno-resumo-barra">
                <span
                  style={{
                    width: totalRespondidas
                      ? `${(totalAcertos / totalRespondidas) * 100}%`
                      : '0%',
                  }}
                />
              </div>

              <div className="aluno-resumo-linha">
                <span>Erros</span>
                <strong className="aluno-erros">{totalErros}</strong>
              </div>

              <div className="aluno-resumo-linha">
                <span>Taxa de acerto</span>
                <strong>
                  {totalRespondidas
                    ? `${((totalAcertos / totalRespondidas) * 100).toFixed(1)}%`
                    : '0%'}
                </strong>
              </div>

              <button
                className="botao-secundario"
                onClick={() => setAba('historico')}
              >
                Consultar histórico
              </button>
            </div>
          </section>
        </>
      )}

      {aba === 'responder' && questaoAtual && (
        <section className="aluno-responder">
          <div className="aluno-simulado-topo">
            <div>
              <span className="aluno-card-etiqueta">SIMULADO EM ANDAMENTO</span>
              <h2>{curso} — {ano}</h2>
              <p>Responda com atenção antes de confirmar sua alternativa.</p>
            </div>

            <strong>
              {indice + 1} / {questoes.length}
            </strong>
          </div>

          <div className="aluno-progresso">
            <div>
              <span>Progresso do simulado</span>
              <strong>{Math.round(progresso)}%</strong>
            </div>
            <div className="aluno-progresso-trilho">
              <span style={{ width: `${progresso}%` }} />
            </div>
          </div>

          <div className="area-card aluno-questao-card">
            <div className="aluno-questao-identificacao">
              <span>QUESTÃO {questaoAtual.numero || indice + 1}</span>
              <span>{questaoAtual.tipo_questao || 'Objetiva'}</span>
            </div>

            {questaoAtual.texto_base && (
              <div className="questao-enunciado">
                {questaoAtual.texto_base}
              </div>
            )}

            <h2>Enunciado</h2>
            <div className="questao-enunciado">
              {questaoAtual.enunciado}
            </div>

            <h3 className="aluno-alternativas-titulo">
              Selecione uma alternativa
            </h3>

            <div className="aluno-lista-alternativas">
              {questaoAtual.alternativas?.map((item, index) => {
                const letra =
                  item.letra || String.fromCharCode(65 + index)

                return (
                  <label
                    key={letra}
                    className={`alternativa-selecao ${
                      resposta === letra ? 'selecionada' : ''
                    }`}
                  >
                    <input
                      type="radio"
                      name="resposta"
                      value={letra}
                      checked={resposta === letra}
                      onChange={() => setResposta(letra)}
                      disabled={!!resultado || carregando}
                    />

                    <strong>{letra}</strong>
                    <span>{item.texto}</span>
                  </label>
                )
              })}
            </div>

            {!resultado && (
              <button
                className="botao-principal"
                onClick={enviarResposta}
                disabled={!resposta || carregando}
              >
                {carregando ? 'Enviando resposta...' : 'Confirmar resposta'}
              </button>
            )}

            {resultado && (
              <div className={`feedback-resposta ${
                resultado.correta ? 'correta' : 'incorreta'
              }`}>
                <h3>
                  {resultado.correta
                    ? 'Resposta correta!'
                    : 'Resposta incorreta'}
                </h3>

                <p>
                  Sua resposta: <strong>{resultado.resposta}</strong>
                </p>

                <p>
                  Gabarito: <strong>{resultado.gabarito}</strong>
                </p>

                <p>
                  Aproveitamento: <strong>{percentual}%</strong>
                </p>

                {indice + 1 < questoes.length ? (
                  <button
                    className="botao-principal"
                    onClick={proximaQuestao}
                  >
                    Próxima questão
                  </button>
                ) : (
                  <button
                    className="botao-principal"
                    onClick={concluir}
                    disabled={carregando}
                  >
                    {carregando ? 'Finalizando...' : 'Finalizar simulado'}
                  </button>
                )}
              </div>
            )}
          </div>
        </section>
      )}

      {aba === 'historico' && (
        <section className="area-card aluno-historico">
          <div className="aluno-secao-cabecalho">
            <div>
              <span className="aluno-card-etiqueta">ACOMPANHAMENTO</span>
              <h2>Meu histórico</h2>
              <p>Consulte os resultados das suas tentativas anteriores.</p>
            </div>

            <button
              className="botao-secundario"
              onClick={carregarHistorico}
              disabled={carregando}
            >
              Atualizar
            </button>
          </div>

          {historico.length === 0 ? (
            <div className="aluno-vazio">
              <span>▤</span>
              <h3>Nenhuma tentativa ainda</h3>
              <p>Quando você concluir um simulado, os resultados aparecerão aqui.</p>
              <button
                className="botao-principal"
                onClick={() => setAba('inicio')}
              >
                Começar a estudar
              </button>
            </div>
          ) : (
            <div className="aluno-lista-historico">
              {historico.map((item) => (
                <article className="historico-item" key={item.id}>
                  <div className="aluno-historico-info">
                    <span className="aluno-card-etiqueta">
                      PROVA {item.ano}
                    </span>
                    <strong>{item.curso}</strong>
                    <p>
                      {item.acertos} acertos · {item.erros} erros
                    </p>
                    <span className="aluno-status">
                      Status: {item.status}
                    </span>
                  </div>

                  <div className="aluno-historico-resultado">
                    <strong>{Number(item.percentual || 0).toFixed(1)}%</strong>
                    <span>de aproveitamento</span>
                    <button onClick={() => abrirDetalhes(item.id)}>
                      Ver detalhes
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {aba === 'detalhes' && detalhes && (
        <section className="area-card aluno-historico">
          <button
            className="botao-secundario"
            onClick={() => setAba('historico')}
          >
            Voltar ao histórico
          </button>

          <div className="aluno-secao-cabecalho">
            <div>
              <span className="aluno-card-etiqueta">RESULTADO DA TENTATIVA</span>
              <h2>Tentativa #{detalhes.id}</h2>
              <p>
                {detalhes.curso} — {detalhes.ano}
              </p>
            </div>

            <strong className="aluno-detalhe-percentual">
              {Number(detalhes.percentual || 0).toFixed(1)}%
            </strong>
          </div>

          <div className="aluno-indicadores aluno-indicadores-detalhes">
            <article className="aluno-indicador">
              <span>Acertos</span>
              <strong>{detalhes.acertos || 0}</strong>
            </article>
            <article className="aluno-indicador">
              <span>Erros</span>
              <strong>{detalhes.erros || 0}</strong>
            </article>
          </div>

          <h3 className="aluno-alternativas-titulo">Respostas registradas</h3>

          {detalhes.respostas?.length ? (
            detalhes.respostas.map((item) => (
              <article className="aluno-detalhe-resposta" key={item.id}>
                <strong>{item.questao_id}</strong>
                <span>Sua resposta: {item.resposta}</span>
                <span>Gabarito: {item.gabarito}</span>
                <span className={item.correta ? 'aluno-correta' : 'aluno-incorreta'}>
                  {item.correta ? 'Correta' : 'Incorreta'}
                </span>
              </article>
            ))
          ) : (
            <p>Não há respostas registradas nesta tentativa.</p>
          )}
        </section>
      )}
    </main>
  )
}

export default Aluno
