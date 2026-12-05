import api from './api'

export async function cadastrarAluno(dados) {
  const resposta = await api.post('/api/professor/alunos', dados)
  return resposta.data
}
