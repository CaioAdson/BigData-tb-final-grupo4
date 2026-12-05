import api from './api'

export async function criarTentativa({ curso, ano }) {
  const resposta = await api.post('/api/tentativas', { curso, ano })
  return resposta.data
}

export async function responderQuestao(tentativaId, questaoId, resposta) {
  const resultado = await api.post(
    `/api/tentativas/${tentativaId}/respostas`,
    { questao_id: questaoId, resposta }
  )
  return resultado.data
}

export async function finalizarTentativa(tentativaId) {
  const resposta = await api.post(`/api/tentativas/${tentativaId}/finalizar`)
  return resposta.data
}

export async function buscarHistorico() {
  const resposta = await api.get('/api/tentativas')
  return resposta.data
}

export async function buscarDetalhesTentativa(tentativaId) {
  const resposta = await api.get(`/api/tentativas/${tentativaId}`)
  return resposta.data
}

export async function buscarAlunos({ curso = '', ano = '' } = {}) {
  const resposta = await api.get('/api/professor/alunos', {
    params: { ...(curso && { curso }), ...(ano && { ano }) },
  })
  return resposta.data
}

export async function buscarDesempenhoAlunos({
  curso = '',
  ano = '',
  limite = 100,
} = {}) {
  const resposta = await api.get('/api/professor/desempenho', {
    params: { ...(curso && { curso }), ...(ano && { ano }), limite },
  })
  return resposta.data
}

export async function buscarPainelProfessor() {
  const resposta = await api.get('/api/painel/professor')
  return resposta.data
}