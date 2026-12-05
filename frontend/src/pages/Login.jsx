
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fazerLogin } from '../services/servicoAuth'

function Login({ aoEntrar }) {
  const navigate = useNavigate()
  const [usuario, setUsuario] = useState('')
  const [senha, setSenha] = useState('')
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState('')

  async function entrar(evento) {
    evento.preventDefault()
    setErro('')
    setCarregando(true)

    try {
      const dadosUsuario = await fazerLogin(usuario, senha)
      aoEntrar(dadosUsuario)
      
      if (dadosUsuario.perfil === 'professor') {
        navigate('/professor')
      } else if (dadosUsuario.perfil === 'estudante') {
        navigate('/aluno')
      } else {
        setErro('Perfil de usuário não reconhecido.')
      }
    } catch (erroApi) {
      const status = erroApi.response?.status

      if (status === 401) {
        setErro('Usuário ou senha inválidos.')
      } else if (status === 403) {
        setErro('Usuário sem perfil de estudante ou professor.')
      } else if (status === 429) {
        setErro('Muitas tentativas. Aguarde alguns minutos.')
      } else {
        setErro('Não foi possível conectar ao servidor.')
      }
    } finally {
      setCarregando(false)
    }
  }

  return (
    <main className="tela-login">
      <form className="cartao-login" onSubmit={entrar}>
        <div className="login-marca">E</div>

        <h1>ENADE Search</h1>
        <p>Acesse sua área de estudos</p>

        <label htmlFor="usuario">Usuário</label>
        <input
          id="usuario"
          type="text"
          value={usuario}
          onChange={(evento) => setUsuario(evento.target.value)}
          placeholder="Digite seu usuário LDAP"
          required
        />

        <label htmlFor="senha">Senha</label>
        <input
          id="senha"
          type="password"
          value={senha}
          onChange={(evento) => setSenha(evento.target.value)}
          placeholder="Digite sua senha"
          required
        />

        {erro && <div className="login-erro">{erro}</div>}

        <button type="submit" disabled={carregando}>
          {carregando ? 'Entrando...' : 'Entrar'}
        </button>
      </form>
    </main>
  )
}

export default Login
