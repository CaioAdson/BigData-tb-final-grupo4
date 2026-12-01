# Demonstracao RF23-RF25: login LDAP, perfis e negacao 403. Senhas lidas do .env (nunca impressas).
param([string]$Api = "http://localhost:8001")

function Ler-Env($chave) {
    $linha = Get-Content "$PSScriptRoot\..\.env" | Where-Object { $_ -match "^$chave=" } | Select-Object -First 1
    if (-not $linha) { throw "Variavel $chave ausente no .env" }
    ($linha -split '=', 2)[1].Trim().Trim('"')
}

function Login($usuario, $senha) {
    $corpo = @{ usuario = $usuario; senha = $senha } | ConvertTo-Json
    (Invoke-RestMethod "$Api/api/auth/login" -Method Post -ContentType "application/json" -Body $corpo).access_token
}

function Chamar($caminho, $token, $metodo = "Get") {
    try {
        $r = Invoke-RestMethod "$Api$caminho" -Method $metodo -Headers @{ Authorization = "Bearer $token" }
        return @{ status = 200; corpo = $r }
    } catch {
        return @{ status = [int]$_.Exception.Response.StatusCode; corpo = $null }
    }
}

function Mostrar($rotulo, $status, $esperado) {
    $cor = if ($status -eq $esperado) { "Green" } else { "Red" }
    Write-Host ("{0,-52} HTTP {1}  (esperado {2})" -f $rotulo, $status, $esperado) -ForegroundColor $cor
}

function Contar-Gabaritos($resposta) {
    $lista = ($resposta.PSObject.Properties | Where-Object { $_.Value -is [array] } | Select-Object -First 1).Value
    $com = @($lista | Where-Object { $_.gabarito }).Count
    return "$com de $(@($lista).Count) questoes com gabarito"
}

$tokenProf = Login "prof.demo"  (Ler-Env "LDAP_SENHA_PROFESSOR_DEMO")
$tokenAluno = Login "aluno.demo" (Ler-Env "LDAP_SENHA_ESTUDANTE_DEMO")
Write-Host "`n== 1. Login LDAP ==" ; Write-Host "prof.demo e aluno.demo autenticados"

Write-Host "`n== 2. Rotas restritas (RF25) =="
Mostrar "Professor  GET  /api/painel/professor"   (Chamar "/api/painel/professor" $tokenProf).status 200
Mostrar "Estudante  GET  /api/painel/professor"   (Chamar "/api/painel/professor" $tokenAluno).status 403
Mostrar "Estudante  POST /api/cache/invalidar"    (Chamar "/api/cache/invalidar" $tokenAluno "Post").status 403
Mostrar "Professor  POST /api/cache/invalidar"    (Chamar "/api/cache/invalidar" $tokenProf "Post").status 200
Mostrar "Sem token  GET  /api/painel/professor"   (Chamar "/api/painel/professor" "invalido").status 401

Write-Host "`n== 3. Gabarito por perfil (RF24) =="
Write-Host ("Professor: " + (Contar-Gabaritos (Chamar "/api/questoes?tamanho=50" $tokenProf).corpo))
Write-Host ("Estudante: " + (Contar-Gabaritos (Chamar "/api/questoes?tamanho=50" $tokenAluno).corpo))

Write-Host "`n== 4. Cache Redis (RF18) =="
$a = Measure-Command { $r1 = Chamar "/api/questoes?q=desigualdade+social" $tokenProf }
$b = Measure-Command { $r2 = Chamar "/api/questoes?q=desigualdade+social" $tokenProf }
Write-Host ("1a chamada: {0:N0} ms  cache={1}" -f $a.TotalMilliseconds, $r1.corpo.cache)
Write-Host ("2a chamada: {0:N0} ms  cache={1}" -f $b.TotalMilliseconds, $r2.corpo.cache)
(Chamar "/api/cache/metricas" $tokenProf).corpo | ConvertTo-Json