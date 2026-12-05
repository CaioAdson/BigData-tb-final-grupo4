
import { useCallback, useEffect, useState } from 'react'
import { cadastrarAluno } from '../services/servicoAlunos'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  PieChart,
  Pie,
  Cell,
} from 'recharts'

import {
  buscarAlunos,
  buscarDesempenhoAlunos,
  buscarPainelProfessor,
} from '../services/servicoTentativas'

const CORES = ['#3977d5', '#16a085', '#e6a23c', '#e45b68', '#8064c9']

function Professor() {
  const [painel, setPainel] = useState(null)
  const [alunos, setAlunos] = useState([])
  const [tentativas, setTentativas] = useState([])
  const [curso, setCurso] = useState('')
  const [ano, setAno] = useState('')
  const [carregando, setCarregando] = useState(true)
  const [erro, setErro] = useState('')
  const [novoAluno, setNovoAluno] = useState({
    nome: '',
    usuario: '',
    senha: '',
  })
  const [cadastrando, setCadastrando] = useState(false)
  const [mensagemCadastro, setMensagemCadastro] = useState('')
  const [erroCadastro, setErroCadastro] = useState('')

  async function handleCadastrarAluno(e) {
    e.preventDefault()

    setCadastrando(true)
    setMensagemCadastro('')
    setErroCadastro('')

    try {
      const resposta = await cadastrarAluno(novoAluno)

      setMensagemCadastro(
        `${resposta.aluno.nome} cadastrado com sucesso! Usuário: ${resposta.aluno.id}`
      )

      setNovoAluno({
        nome: '',
        usuario: '',
        senha: '',
      })
    } catch (erroApi) {
      const status = erroApi.response?.status
      const mensagem =
        erroApi.response?.data?.erro?.mensagem ||
        erroApi.response?.data?.detail

      if (status === 409) {
        setErroCadastro('Esse nome de usuário já está cadastrado.')
      } else {
        setErroCadastro(mensagem || 'Não foi possível cadastrar o aluno.')
      }
    } finally {
      setCadastrando(false)
    }
  }

  const carregarDados = useCallback(async () => {
    try {
      setCarregando(true)
      setErro('')

      const [dadosPainel, dadosAlunos, dadosDesempenho] =
        await Promise.all([
          buscarPainelProfessor(),
          buscarAlunos({ curso, ano }),
          buscarDesempenhoAlunos({ curso, ano }),
        ])

      setPainel(dadosPainel)
      setAlunos(dadosAlunos.alunos || [])
      setTentativas(dadosDesempenho.tentativas || [])
    } catch (erroApi) {
      setErro(
        erroApi.response?.data?.detail ||
        erroApi.response?.data?.erro?.mensagem ||
        'Não foi possível carregar os dados do painel.'
      )
    } finally {
      setCarregando(false)
    }
  }, [curso, ano])

  useEffect(() => {
    let cancelado = false

    async function carregar() {
      try {
        const [dadosPainel, dadosAlunos, dadosDesempenho] =
          await Promise.all([
            buscarPainelProfessor(),
            buscarAlunos({ curso, ano }),
            buscarDesempenhoAlunos({ curso, ano }),
          ])

        if (!cancelado) {
          setPainel(dadosPainel)
          setAlunos(dadosAlunos.alunos || [])
          setTentativas(dadosDesempenho.tentativas || [])
          setErro('')
        }
      } catch (erroApi) {
        if (!cancelado) {
          setErro(
            erroApi.response?.data?.detail ||
            erroApi.response?.data?.erro?.mensagem ||
            'Não foi possível carregar os dados do painel.'
          )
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
  }, [curso, ano])

  const totalTentativas = alunos.reduce(
    (total, aluno) => total + Number(aluno.total_tentativas || 0),
    0
  )

  const totalAcertos = alunos.reduce(
    (total, aluno) => total + Number(aluno.acertos || 0),
    0
  )

  const totalErros = alunos.reduce(
    (total, aluno) => total + Number(aluno.erros || 0),
    0
  )

  const mediaGeral = alunos.length
    ? alunos.reduce(
        (total, aluno) => total + Number(aluno.media_percentual || 0),
        0
      ) / alunos.length
    : 0

  const estatisticas = painel?.estatisticas || {}
  const qualidade = painel?.qualidade || {}
  const cache = painel?.cache || {}

  const dadosTipos = (estatisticas.por_tipo_questao || []).map((item) => ({
    nome: item.nome,
    quantidade: item.quantidade,
  }))

  const dadosGabaritos = (painel?.gabaritos_por_ano || []).map((item) => ({
    ano: String(item.ano),
    gabaritos: item.quantidade,
    anuladas:
      (painel?.anuladas_por_ano || []).find(
        (anulada) => anulada.ano === item.ano
      )?.quantidade || 0,
  }))

  return (
    <main className="area-professor">
      <header className="area-cabecalho">
        <div>
          <span className="area-etiqueta">ENADE SEARCH</span>
          <h1>Painel do professor</h1>
          <p>Acompanhe o acervo e o desempenho dos estudantes.</p>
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
        <button className="ativo">Visão geral</button>

        <button onClick={() => (window.location.href = '/questoes')}>
          Consultar questões
        </button>

        <button onClick={() => (window.location.href = '/carrinho')}>
          Meu carrinho
        </button>
      </nav>

      <section className="area-card cadastro-aluno">
        <h2>Cadastrar novo aluno</h2>
        <p>
          Crie uma conta de estudante. O acesso será disponibilizado
          automaticamente pelo sistema.
        </p>

        <form onSubmit={handleCadastrarAluno}>
          <div className="cadastro-aluno-campos">
            <label>
              Nome completo
              <input
                type="text"
                value={novoAluno.nome}
                onChange={(e) =>
                  setNovoAluno({ ...novoAluno, nome: e.target.value })
                }
                minLength={3}
                maxLength={120}
                placeholder="Nome do estudante"
                required
              />
            </label>

            <label>
              Nome de usuário
              <input
                type="text"
                value={novoAluno.usuario}
                onChange={(e) =>
                  setNovoAluno({ ...novoAluno, usuario: e.target.value })
                }
                minLength={3}
                maxLength={32}
                pattern="[a-zA-Z0-9._-]+"
                placeholder="Ex.: aluno01"
                required
              />
            </label>

            <label>
              Senha inicial
              <input
                type="password"
                value={novoAluno.senha}
                onChange={(e) =>
                  setNovoAluno({ ...novoAluno, senha: e.target.value })
                }
                minLength={8}
                maxLength={256}
                placeholder="Mínimo de 8 caracteres"
                autoComplete="new-password"
                required
              />
            </label>
          </div>

          <button
            type="submit"
            className="botao-principal"
            disabled={cadastrando}
          >
            {cadastrando ? 'Cadastrando...' : 'Cadastrar aluno'}
          </button>
        </form>

        {mensagemCadastro && (
          <div className="cadastro-sucesso" role="status">
            {mensagemCadastro}
          </div>
        )}

        {erroCadastro && (
          <div className="area-erro" role="alert">
            {erroCadastro}
          </div>
        )}
      </section>

      <section className="filtros-professor">
        <label>
          Curso
          <select value={curso} onChange={(e) => setCurso(e.target.value)}>
            <option value="">Todos os cursos</option>
            <option value="Engenharia de Computação">
              Engenharia de Computação
            </option>
            <option value="Licenciatura em Matemática">
              Licenciatura em Matemática
            </option>
          </select>
        </label>

        <label>
          Ano
          <select value={ano} onChange={(e) => setAno(e.target.value)}>
            <option value="">Todos os anos</option>
            <option value="2023">2023</option>
            <option value="2024">2024</option>
          </select>
        </label>

        <button onClick={carregarDados} disabled={carregando}>
          Atualizar
        </button>
      </section>

      {erro && <div className="area-erro">{erro}</div>}

      {carregando ? (
        <div className="area-card">Carregando indicadores...</div>
      ) : (
        <>
          <section className="grade-indicadores">
            <article className="indicador-professor">
              <span>Questões no acervo</span>
              <strong>{estatisticas.total_questoes ?? 0}</strong>
            </article>

            <article className="indicador-professor">
              <span>Estudantes ativos</span>
              <strong>{alunos.length}</strong>
            </article>

            <article className="indicador-professor">
              <span>Tentativas realizadas</span>
              <strong>{totalTentativas}</strong>
            </article>

            <article className="indicador-professor">
              <span>Média de aproveitamento</span>
              <strong>{mediaGeral.toFixed(1)}%</strong>
            </article>
          </section>

          <section className="grade-graficos">
            <article className="area-card">
              <h2>Distribuição de questões por ano</h2>
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={estatisticas.por_ano || []}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="nome" />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="quantidade" fill="#3977d5" name="Questões" />
                </BarChart>
              </ResponsiveContainer>
            </article>

            <article className="area-card">
              <h2>Tipos de questão</h2>
              <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                  <Pie
                    data={dadosTipos}
                    dataKey="quantidade"
                    nameKey="nome"
                    outerRadius={90}
                    label
                  >
                    {dadosTipos.map((item, index) => (
                      <Cell
                        key={item.nome}
                        fill={CORES[index % CORES.length]}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </article>

            <article className="area-card">
              <h2>Gabaritos e questões anuladas por ano</h2>
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={dadosGabaritos}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="ano" />
                  <YAxis />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="gabaritos" fill="#16a085" />
                  <Bar dataKey="anuladas" fill="#e45b68" />
                </BarChart>
              </ResponsiveContainer>
            </article>

            <article className="area-card">
              <h2>Desempenho dos estudantes</h2>
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={alunos} margin={{ bottom: 45 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    dataKey="estudante_nome"
                    angle={-20}
                    textAnchor="end"
                    interval={0}
                  />
                  <YAxis domain={[0, 100]} />
                  <Tooltip />
                  <Bar
                    dataKey="media_percentual"
                    fill="#8064c9"
                    name="Aproveitamento (%)"
                  />
                </BarChart>
              </ResponsiveContainer>
            </article>
          </section>

          <section className="area-card">
            <h2>Desempenho geral</h2>
            <div className="area-indicadores">
              <div>
                <strong>{totalAcertos}</strong>
                <span>Acertos</span>
              </div>
              <div>
                <strong>{totalErros}</strong>
                <span>Erros</span>
              </div>
              <div>
                <strong>
                  {cache.hit_rate != null
                    ? `${(cache.hit_rate * 100).toFixed(1)}%`
                    : '—'}
                </strong>
                <span>Taxa de acerto do cache</span>
              </div>
            </div>
          </section>

          <section className="area-card">
            <h2>Qualidade do acervo</h2>
            <div className="area-indicadores">
              <div>
                <strong>{qualidade.sem_gabarito ?? 0}</strong>
                <span>Sem gabarito</span>
              </div>
              <div>
                <strong>{qualidade.anuladas ?? 0}</strong>
                <span>Anuladas</span>
              </div>
              <div>
                <strong>{qualidade.segmentacao_incerta ?? 0}</strong>
                <span>Segmentação incerta</span>
              </div>
              <div>
                <strong>{qualidade.alternativas_incompletas ?? 0}</strong>
                <span>Alternativas incompletas</span>
              </div>
              <div>
                <strong>{qualidade.midia_pendente ?? 0}</strong>
                <span>Mídia pendente</span>
              </div>
            </div>
          </section>

          <section className="area-card">
            <h2>Estudantes</h2>

            {alunos.length === 0 ? (
              <p>
                Nenhum estudante possui tentativas para os filtros selecionados.
              </p>
            ) : (
              <div className="tabela-responsiva">
                <table className="tabela-professor">
                  <thead>
                    <tr>
                      <th>Estudante</th>
                      <th>Tentativas</th>
                      <th>Questões</th>
                      <th>Acertos</th>
                      <th>Erros</th>
                      <th>Média</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alunos.map((aluno) => (
                      <tr key={aluno.estudante_id}>
                        <td>{aluno.estudante_nome}</td>
                        <td>{aluno.total_tentativas}</td>
                        <td>{aluno.questoes_respondidas}</td>
                        <td>{aluno.acertos}</td>
                        <td>{aluno.erros}</td>
                        <td>
                          {Number(aluno.media_percentual).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="area-card">
            <h2>Tentativas recentes</h2>

            {tentativas.length === 0 ? (
              <p>Nenhuma tentativa encontrada.</p>
            ) : (
              <div className="tabela-responsiva">
                <table className="tabela-professor">
                  <thead>
                    <tr>
                      <th>Estudante</th>
                      <th>Curso</th>
                      <th>Ano</th>
                      <th>Acertos</th>
                      <th>Erros</th>
                      <th>Aproveitamento</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tentativas.map((item) => (
                      <tr key={item.id}>
                        <td>{item.estudante_nome}</td>
                        <td>{item.curso}</td>
                        <td>{item.ano}</td>
                        <td>{item.acertos}</td>
                        <td>{item.erros}</td>
                        <td>{item.percentual}%</td>
                        <td>{item.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  )
}

export default Professor
