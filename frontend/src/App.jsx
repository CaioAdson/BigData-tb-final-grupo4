import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useState } from 'react'

import Login from './pages/Login'
import Aluno from './pages/Aluno'
import Professor from './pages/Professor'
import Questoes from './pages/Questoes'
import Carrinho from './pages/Carrinho'
import './App.css'

function App() {
  const [usuario, setUsuario] = useState(() => {
    const salvo = sessionStorage.getItem('usuario')
    return salvo ? JSON.parse(salvo) : null
  })

  const usuarioAutenticado = ['estudante', 'professor'].includes(usuario?.perfil)

  return (
    <BrowserRouter>
      <Routes>
        <Route
          path="/login"
          element={<Login aoEntrar={setUsuario} />}
        />

        <Route
          path="/aluno"
          element={
            usuario?.perfil === 'estudante'
              ? <Aluno />
              : <Navigate to="/login" />
          }
        />

        <Route
          path="/professor"
          element={
            usuario?.perfil === 'professor'
              ? <Professor />
              : <Navigate to="/login" />
          }
        />

        <Route
          path="/questoes"
          element={
            usuarioAutenticado
              ? <Questoes />
              : <Navigate to="/login" />
          }
        />

        <Route
          path="/carrinho"
          element={
            usuarioAutenticado
              ? <Carrinho />
              : <Navigate to="/login" />
          }
        />

        <Route path="/" element={<Navigate to="/login" />} />
        <Route path="*" element={<Navigate to="/login" />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
