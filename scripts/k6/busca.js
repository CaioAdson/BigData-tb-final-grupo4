// Teste de carga da busca (RNF01): fase sem cache e fase com cache.
import http from 'k6/http';
import { check } from 'k6';

const API = __ENV.API || 'http://host.docker.internal:8001';
const TERMOS = ['desigualdade social', 'etica', 'sustentabilidade', 'algoritmo', 'saneamento',
  'democracia', 'tecnologia', 'educacao', 'saude', 'meio ambiente', 'violencia', 'direitos humanos',
  'inovacao', 'pobreza', 'urbanizacao', 'funcao', 'derivada', 'probabilidade', 'redes', 'banco de dados'];
const FIXAS = TERMOS.slice(0, 5);

export const options = {
  scenarios: {
    sem_cache: {
      executor: 'constant-arrival-rate', rate: 20, timeUnit: '1s', duration: '30s',
      preAllocatedVUs: 20, maxVUs: 50, exec: 'semCache', tags: { tipo: 'sem_cache' },
    },
    com_cache: {
      executor: 'constant-arrival-rate', rate: 100, timeUnit: '1s', duration: '30s',
      preAllocatedVUs: 20, maxVUs: 100, exec: 'comCache', startTime: '35s', tags: { tipo: 'com_cache' },
    },
  },
  thresholds: {
    'http_req_duration{tipo:sem_cache}': ['p(95)<500'],
    'http_req_duration{tipo:com_cache}': ['p(95)<50'],
    http_req_failed: ['rate<0.01'],
  },
  summaryTrendStats: ['avg', 'p(50)', 'p(95)', 'p(99)', 'max'],
};

export function setup() {
  const r = http.post(`${API}/api/auth/login`,
    JSON.stringify({ usuario: 'prof.demo', senha: __ENV.SENHA }),
    { headers: { 'Content-Type': 'application/json' } });
  if (r.status !== 200) throw new Error(`login falhou: ${r.status}`);
    const token = r.json('access_token');
  http.post(`${API}/api/cache/invalidar`, null, { headers: { Authorization: `Bearer ${token}` } });
  const m = http.get(`${API}/api/cache/metricas`, { headers: { Authorization: `Bearer ${token}` } });
  console.log(`metricas ANTES: ${m.body}`);
  return { token };
}

function buscar(token, termo, pagina, tamanho) {
  const url = `${API}/api/questoes?q=${encodeURIComponent(termo)}&pagina=${pagina}&tamanho=${tamanho}`;
  const res = http.get(url, { headers: { Authorization: `Bearer ${token}` } });
  check(res, { 'status 200': (r) => r.status === 200 });
}

// combinacoes variadas de termo x pagina x tamanho -> quase sempre cache miss
export function semCache(data) {
  const termo = TERMOS[Math.floor(Math.random() * TERMOS.length)];
  buscar(data.token, termo, 1 + Math.floor(Math.random() * 5), 5 + Math.floor(Math.random() * 46));
}

// mesmas 5 consultas repetidas -> cache hit (apos a primeira de cada)
export function comCache(data) {
  buscar(data.token, FIXAS[Math.floor(Math.random() * FIXAS.length)], 1, 10);
}

export function teardown(data) {
  const r = http.get(`${API}/api/cache/metricas`, { headers: { Authorization: `Bearer ${data.token}` } });
  console.log(`metricas do cache: ${r.body}`);
}