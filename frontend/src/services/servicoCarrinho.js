import api from './api'

export async function buscarCarrinho() {
  const resposta = await api.get('/api/carrinho')
  return resposta.data
}

export async function adicionarQuestao(id) {
  const resposta = await api.post('/api/carrinho/questoes', { id })
  return resposta.data
}

export async function removerQuestao(id) {
  const resposta = await api.delete(
    `/api/carrinho/questoes/${encodeURIComponent(id)}`
  )
  return resposta.data
}

export async function limparCarrinho() {
  await api.delete('/api/carrinho')
}

export async function exportarCarrinho(formato, incluirGabarito = false) {
  const resposta = await api.get('/api/carrinho/exportar', {
    params: {
      formato,
      incluir_gabarito: incluirGabarito,
    },
    responseType: 'blob',
  })

  return resposta
}
