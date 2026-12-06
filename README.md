# ENADE Search — Plataforma Distribuída de Busca

Projeto acadêmico desenvolvido para a disciplina de **Big Data — AP2**, na UniCatólica.

A plataforma permite consultar questões oficiais do ENADE, pesquisar por área e edição, montar simulados e acompanhar o desempenho dos estudantes.

- Link do Video: https://drive.google.com/file/d/1NzBuOpyxEMnatLG-7AlmARsF6hHvLm0O/view?usp=sharing
- Link do Relatório: https://drive.google.com/file/d/1bURfA_hF1xd2hh68Sb9DOVTr5HiEDmmo/view?usp=sharing

**Equipe:** 
Caio Adson Oliveira Pimentel e 
Maria Ingrid Silva Silveira

## 1. Funcionalidades

- Autenticação de usuários por LDAP.
- Identificação automática dos perfis de professor e estudante.
- Consulta e pesquisa de questões do ENADE.
- Filtros por área, ano, tipo de prova e tipo de questão.
- Carrinho de questões com armazenamento no Redis.
- Exportação de simulados em PDF e JSON.
- Acesso ao gabarito conforme as permissões do perfil.
- Registro e consulta do histórico de tentativas.
- Painel do professor com informações sobre os estudantes.
- Busca de questões utilizando Elasticsearch.

## 2. Requisitos

- Docker e Docker Compose v2.
- Node.js e npm para executar o frontend.
- Aproximadamente 4 GB de RAM livres.

No Linux, caso o Elasticsearch não inicie, execute:

```bash
sudo sysctl -w vm.max_map_count=262144
```

## 3. Como iniciar o ambiente

Clone o repositório e entre na pasta do projeto.

```bash
git clone https://github.com/CaioAdson/BigData-tb-final-grupo4.git
cd BigData-tb-final-grupo4
```

Crie o arquivo `.env` a partir do exemplo:

```bash
cp .env.example .env
```

No Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edite o `.env` e configure as senhas necessárias, incluindo a senha do Redis e as senhas dos usuários de demonstração.

Suba os serviços:

```bash
docker compose up -d
```

Para conferir os serviços:

```bash
docker compose ps
```

Para verificar a API:

```bash
curl http://localhost:8001/api/health
```

## 4. Acessar o sistema

### Frontend

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

Acesse:

http://localhost:5173

### API

- Swagger: http://localhost:8001/docs
- ReDoc: http://localhost:8001/redoc
- Health check: http://localhost:8001/api/health

## 5. Usuários de demonstração

O projeto disponibiliza dois usuários de teste, criados no LDAP pelo serviço `ldap-init`.

| Usuário | Perfil | Senha de demonstração |
|---|---|---|
| `prof.demo` | Professor | `admin123` |
| `aluno.demo` | Estudante | `admin123` |

Se os serviços já estiverem em execução, recrie o serviço de inicialização do LDAP para aplicar as credenciais:

```bash
docker compose up -d --build ldap-init
```

Caso o ambiente já tenha usuários cadastrados, verifique se o processo de inicialização atualiza as senhas existentes. Se necessário, recrie o ambiente LDAP de desenvolvimento seguindo as instruções de segurança do projeto.

Essas credenciais são destinadas exclusivamente a testes locais. Não utilize os usuários de demonstração em produção.

### Diferenças entre os perfis

**Professor**
- Consultar questões.
- Adicionar questões ao carrinho.
- Montar e exportar simulados.
- Consultar o gabarito.
- Visualizar informações e desempenho dos estudantes.

**Estudante**
- Consultar questões.
- Adicionar questões ao carrinho.
- Montar e exportar simulados.
- Realizar tentativas.
- Consultar o próprio histórico.

## 6. Serviços e portas

| Serviço | Endereço |
|---|---|
| Frontend | http://localhost:5173 |
| API FastAPI | http://localhost:8001 |
| Swagger | http://localhost:8001/docs |
| Kafka | localhost:29092 |
| Elasticsearch | http://localhost:9200 |
| Kibana | http://localhost:5601 |
| Redis | localhost:6379 |
| Redis Insight | http://localhost:5540 |
| LDAP | localhost:389 |

No Redis Insight, utilize `redis` como host e `6379` como porta quando estiver conectado à rede Docker.

## 7. Pipeline de ingestão

O pipeline utiliza Kafka para o transporte das questões e Elasticsearch para indexação e pesquisa.

### Subir infraestrutura e consumidor

```bash
docker compose up -d
docker compose up -d --build consumidor
```

### Testar com PDFs sintéticos

Os arquivos de demonstração ficam em `data/demo` e não representam dados oficiais do ENADE.

```bash
docker compose run --rm --build produtor --manifest /data/demo/manifest.csv
./scripts/verificar_pipeline.sh
```

Consultar o índice:

```bash
curl "http://localhost:9200/enade-questoes/_search?q=etica&pretty"
```

### Ingestão do acervo real

Coloque os PDFs em `data/raw/` e copie o manifesto de exemplo:

```bash
cp data/manifest.exemplo.csv data/manifest.csv
```

Depois execute:

```bash
docker compose run --rm produtor --manifest /data/manifest.csv
```

### Extração sem Kafka

Para inspecionar e validar os documentos antes da ingestão:

```bash
cd ingestao
pip install -r requirements.txt
python -m enade.produtor --manifest ../data/manifest.csv --dry-run --saida extraidas.jsonl
```

### Testes unitários da ingestão

```bash
cd ingestao
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t .
```

## 8. API e autenticação

A API utiliza FastAPI, Redis e LDAP.

O login é realizado por:

```http
POST /api/auth/login
```

Exemplo de requisição:

```json
{
  "usuario": "prof.demo",
  "senha": "ProfessorDemo2026!"
}
```

Após a autenticação, a API retorna um token de sessão. Nas demais requisições, envie:

```http
Authorization: Bearer <access_token>
```

O perfil é identificado pelo grupo LDAP:

- `cn=professores` → `professor`
- `cn=estudantes` → `estudante`

A sessão fica armazenada no Redis e expira após o período de inatividade configurado em `SESSAO_TTL`.

Documentação complementar:

- [Contrato da API](docs/API.md)
- [Exemplos JSON](api/exemplos/)
- [Documentação de segurança](docs/SEGURANCA.md)
- [Arquitetura do projeto](docs/ARQUITETURA.md)

## 9. Variáveis de ambiente

As principais variáveis utilizadas pela API estão descritas abaixo.

| Variável | Padrão | Descrição |
|---|---|---|
| `ES_URL` | `http://localhost:9200` | URL do Elasticsearch |
| `ES_INDEX` | `enade-questoes` | Índice das questões |
| `ES_TIMEOUT` | `10` | Timeout das consultas |
| `ES_AUTH` | `nenhuma` | Autenticação do Elasticsearch |
| `REDIS_URL` | `redis://localhost:6379/0` | Conexão com Redis |
| `REDIS_PASSWORD` | — | Senha do Redis |
| `CACHE_TTL` | `300` | Validade do cache |
| `SESSAO_TTL` | `3600` | Expiração da sessão |
| `CARRINHO_MAX` | `100` | Limite de questões no carrinho |
| `LDAP_URL` | `ldap://localhost:389` | Servidor LDAP |
| `LDAP_USUARIOS_DN` | `ou=usuarios,dc=enade,dc=local` | Base dos usuários |
| `LDAP_GRUPOS_DN` | `ou=grupos,dc=enade,dc=local` | Base dos grupos |
| `LDAP_ATRIBUTO_USUARIO` | `uid` | Atributo de login |
| `LDAP_TIMEOUT` | `5` | Timeout do LDAP |
| `LOGIN_MAX_FALHAS` | `5` | Tentativas antes do bloqueio |
| `LOGIN_JANELA_BLOQUEIO` | `300` | Duração do bloqueio |
| `CORS_ORIGENS` | `localhost:5173/5174` | Origens autorizadas do frontend |

Outras variáveis utilizadas pelo Docker Compose incluem:

- `LDAP_ADMIN_PASSWORD`
- `LDAP_BIND_PASSWORD`
- `LDAP_SENHA_PROFESSOR_DEMO`
- `LDAP_SENHA_ESTUDANTE_DEMO`
- `KRB5_MASTER_PASSWORD`
- `ELASTIC_PASSWORD`

**Nunca coloque senhas reais, tokens ou outros segredos no Git.** O arquivo `.env` deve permanecer ignorado pelo Git.

## 10. Testes da API

Instale as dependências de desenvolvimento:

```bash
cd api
pip install -r requirements-dev.txt
```

Execute os testes:

```bash
python -m pytest
```

Para regenerar os exemplos utilizados pelo frontend:

```bash
python gerar_exemplos.py
```

Para testes de integração com serviços reais, configure as variáveis de ambiente de teste conforme a documentação dos testes.

O teste ponta a ponta com Kerberos pode ser executado com:

```bash
./scripts/teste_kerberos.sh
```

## 11. Estrutura do projeto

```text
BigData-tb-final-grupo4/
├── api/
│   ├── app/
│   ├── exemplos/
│   └── tests/
├── data/
│   ├── demo/
│   └── raw/
├── docs/
│   └── experimentos/
├── frontend/
│   └── src/
├── infra/
├── ingestao/
├── scripts/
├── docker-compose.yml
└── README.md
```

- `api/`: API REST desenvolvida com FastAPI.
- `frontend/`: interface desenvolvida com React e Vite.
- `data/`: manifestos e documentos utilizados na ingestão.
- `docs/`: documentação, arquitetura e resultados experimentais.
- `infra/`: configuração do LDAP e Kerberos.
- `ingestao/`: extração, produção, consumo e indexação de questões.
- `scripts/`: scripts de inicialização, testes e validação.

---

**ENADE Search — Projeto de Big Data | UniCatólica**
