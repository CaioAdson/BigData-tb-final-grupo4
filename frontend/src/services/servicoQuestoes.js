import api from './api'

export async function buscarQuestoes({
  pesquisa = '',
  area = '',
  ano = '',
  tipoProva = '',
  tipoQuestao = '',
  pagina = 1,
  tamanho = 10,
} = {}) {
  const parametros = {
    pagina,
    tamanho,
  }

  if (pesquisa.trim()) parametros.q = pesquisa.trim()
  if (area) parametros.area = area
  if (ano) parametros.ano = ano
  if (tipoProva) parametros.tipo_prova = tipoProva
  if (tipoQuestao) parametros.tipo_questao = tipoQuestao

  const resposta = await api.get('/api/questoes', {
    params: parametros,
  })

  return resposta.data
}
