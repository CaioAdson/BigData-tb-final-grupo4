
import api from './api'

export async function fazerLogin(usuario, senha) {
  const resposta = await api.post('/api/auth/login', {
    usuario,
    senha,
  })

  const { access_token, usuario: dadosUsuario } = resposta.data

  sessionStorage.setItem('access_token', access_token)
  sessionStorage.setItem('usuario', JSON.stringify(dadosUsuario))

  return dadosUsuario
}

export async function buscarUsuarioLogado() {
  const resposta = await api.get('/api/auth/me')
  const usuario = resposta.data

  sessionStorage.setItem('usuario', JSON.stringify(usuario))

  return usuario
}

export async function fazerLogout() {
  try {
    await api.post('/api/auth/logout')
  } finally {
    sessionStorage.removeItem('access_token')
    sessionStorage.removeItem('usuario')
  }
}
