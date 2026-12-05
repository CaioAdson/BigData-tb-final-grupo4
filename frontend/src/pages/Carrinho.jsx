
import { useCallback, useEffect, useState } from 'react'
import {
  buscarCarrinho,
  removerQuestao,
  limparCarrinho,
  exportarCarrinho,
} from '../services/servicoCarrinho'

function Carrinho() {
  const [carrinho, setCarrinho] = useState({
    total: 0,
    maximo: 0,
    expira_em: 0,
    questoes: [],
  })
  const [incluirGabarito, setIncluirGabarito] = useState(false)
  const [carregando, setCarregando] = useState(true)
  const [exportando, setExportando] = useState(false)
  const [mensagem, setMensagem] = useState('')
  const [erro, setErro] = useState('')

  const usuario = (() => {
    try {
      return JSON.parse(sessionStorage.getItem('usuario') || '{}')
    } catch {
      return {}
    }
  })()

  const ehProfessor = usuario.perfil === 'professor'

  const carregarCarrinho = useCallback(async () => {
    setCarregando(true)
    setErro('')

    try {
      const dados = await buscarCarrinho()
      setCarrinho(dados)
    } catch {
      setErro('Não foi possível carregar o carrinho. Verifique sua sessão.')
    } finally {
      setCarregando(false)
    }
  }, [])

  useEffect(() => {
    let cancelado = false

    async function carregar() {
      try {
        const dados = await buscarCarrinho()

        if (!cancelado) {
          setCarrinho(dados)
        }
      } catch {
        if (!cancelado) {
          setErro('Não foi possível carregar o carrinho. Verifique sua sessão.')
        }
      } finally {
        if (!cancelado) {
          setCarregando(false)
        }
      }
    }

    carregar()

    return () => {
      cancelado = true
    }
  }, [])

  function mensagemErro(error, padrao) {
    const detalhe = error?.response?.data

    if (detalhe instanceof Blob) {
      return detalhe.text().then((texto) => {
        try {
          const dados = JSON.parse(texto)
          return dados?.erro?.mensagem || padrao
        } catch {
          return padrao
        }
      })
    }

    return Promise.resolve(detalhe?.erro?.mensagem || padrao)
  }

  async function handleRemover(id) {
    setErro('')
    setMensagem('')

    try {
      const dados = await removerQuestao(id)
      setCarrinho(dados)
      setMensagem('Questão removida do carrinho.')
    } catch (error) {
      setErro(await mensagemErro(error, 'Não foi possível remover a questão.'))
    }
  }

  async function handleLimpar() {
    if (!window.confirm('Deseja remover todas as questões do carrinho?')) return

    setErro('')
    setMensagem('')

    try {
      await limparCarrinho()
      await carregarCarrinho()
      setMensagem('Carrinho esvaziado.')
    } catch {
      setErro('Não foi possível limpar o carrinho.')
    }
  }

  async function handleExportar(formato) {
    setErro('')
    setMensagem('')
    setExportando(true)

    try {
      const resposta = await exportarCarrinho(
        formato,
        ehProfessor && incluirGabarito
      )

      const arquivo = new Blob([resposta.data], {
        type: formato === 'pdf' ? 'application/pdf' : 'application/json',
      })

      const disposicao = resposta.headers['content-disposition'] || ''
      const nomeEncontrado = disposicao.match(/filename="?([^";]+)"?/i)
      const nomeArquivo = nomeEncontrado?.[1] || `simulado-enade.${formato}`

      const url = URL.createObjectURL(arquivo)
      const link = document.createElement('a')
      link.href = url
      link.download = nomeArquivo
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)

      setMensagem(`Simulado exportado em ${formato.toUpperCase()}.`)
    } catch (error) {
      setErro(
        await mensagemErro(
          error,
          'Não foi possível exportar. Verifique se há questões no carrinho.'
        )
      )
    } finally {
      setExportando(false)
    }
  }

  if (carregando) {
    return (
      <main className="pagina-carrinho">
        <p>Carregando carrinho...</p>
      </main>
    )
  }

  return (
    <main className="pagina-carrinho">
      <header className="cabecalho-pagina-carrinho">
        <div>
          <p className="subtitulo-pagina">ENADE • SIMULADOS</p>
          <h1>Meu carrinho</h1>
          <p>Revise as questões selecionadas antes de exportar seu simulado.</p>
        </div>

        <div className="acoes-carrinho">
          <button
            className="botao-secundario"
            onClick={() => window.history.back()}
          >
            ← Voltar
          </button>

          <button
            className="botao-secundario"
            onClick={() => {
              window.location.href = '/questoes'
            }}
          >
            Consultar questões
          </button>
        </div>
      </header>

      <section className="resumo-carrinho">
        <div>
          <span>Questões selecionadas</span>
          <strong>
            {carrinho.total} / {carrinho.maximo}
          </strong>
        </div>

        <div>
          <span>Tempo restante do carrinho</span>
          <strong>
            {Math.max(0, carrinho.expira_em || 0)} segundos
          </strong>
        </div>
      </section>

      {mensagem && <p className="mensagem-sucesso">{mensagem}</p>}
      {erro && <p className="mensagem-erro">{erro}</p>}

      {carrinho.questoes.length === 0 ? (
        <section className="carrinho-vazio">
          <h2>Seu carrinho está vazio</h2>
          <p>
            Pesquise questões do ENADE e adicione-as para montar seu simulado.
          </p>

          <button
            className="botao-principal"
            onClick={() => {
              window.location.href = '/questoes'
            }}
          >
            Buscar questões
          </button>
        </section>
      ) : (
        <>
          <div className="lista-carrinho">
            {carrinho.questoes.map((questao) => (
              <article className="item-carrinho" key={questao.id}>
                <div className="item-carrinho-cabecalho">
                  <div>
                    <span className="identificador-questao">
                      Questão {questao.numero} • {questao.ano}
                    </span>

                    <h2>{questao.curso}</h2>

                    <p>
                      {questao.area} • {questao.tipo_prova} •{' '}
                      {questao.tipo_questao}
                    </p>
                  </div>

                  <button
                    className="botao-remover"
                    onClick={() => handleRemover(questao.id)}
                  >
                    Remover
                  </button>
                </div>

                {questao.texto_base && (
                  <div className="texto-base-carrinho">
                    {questao.texto_base}
                  </div>
                )}

                <p className="enunciado-carrinho">{questao.enunciado}</p>

                {questao.alternativas?.length > 0 && (
                  <ol className="alternativas-carrinho" type="A">
                    {questao.alternativas.map((alternativa) => (
                      <li key={alternativa.letra}>
                        {alternativa.texto}
                      </li>
                    ))}
                  </ol>
                )}

                {ehProfessor && questao.gabarito && (
                  <p className="gabarito-carrinho">
                    Gabarito: <strong>{questao.gabarito}</strong>
                  </p>
                )}
              </article>
            ))}
          </div>

          <section className="exportacao-carrinho">
            <div>
              <h2>Exportar simulado</h2>
              <p>Baixe as questões selecionadas em PDF ou JSON.</p>

              {ehProfessor && (
                <label className="opcao-gabarito">
                  <input
                    type="checkbox"
                    checked={incluirGabarito}
                    onChange={(event) =>
                      setIncluirGabarito(event.target.checked)
                    }
                  />
                  Incluir gabarito no arquivo
                </label>
              )}
            </div>

            <div className="acoes-exportacao">
              <button
                className="botao-principal"
                onClick={() => handleExportar('pdf')}
                disabled={exportando}
              >
                Exportar PDF
              </button>

              <button
                className="botao-secundario"
                onClick={() => handleExportar('json')}
                disabled={exportando}
              >
                Exportar JSON
              </button>

              <button
                className="botao-perigo"
                onClick={handleLimpar}
                disabled={exportando}
              >
                Limpar carrinho
              </button>
            </div>
          </section>
        </>
      )}
    </main>
  )
}

export default Carrinho
