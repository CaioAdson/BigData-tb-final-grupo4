
import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8001',
  headers: {
    'Content-Type': 'application/json',
  },
})

// Adiciona o token de sessão automaticamente.
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('access_token')

  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }

  return config
})

// Se a sessão expirar, limpa os dados locais.
api.interceptors.response.use(
  (resposta) => resposta,
  (erro) => {
    if (erro.response?.status === 401) {
      sessionStorage.removeItem('access_token')
      sessionStorage.removeItem('usuario')
    }

    return Promise.reject(erro)
  }
)

export default api
