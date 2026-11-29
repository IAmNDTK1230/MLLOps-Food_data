// Bounded k6 test; never submits orders/reviews or calls cloud clients.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend } from 'k6/metrics';
const base = __ENV.FOODY_TEST_BASE || 'http://127.0.0.1:18000';
if (__ENV.FOODY_TEST_ISOLATED !== 'true') throw new Error('Owner must confirm a separate isolated target');
const mode = __ENV.FOODY_TEST_MODE || 'api';
if (!/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(base)) throw new Error('Local isolated target required');
if (!['api','retrieval','rag'].includes(mode)) throw new Error('Unknown test mode');
if (mode !== 'api' && __ENV.FOODY_ALLOW_MODEL_LOAD !== 'true') throw new Error('Explicit model/resource authorization required');
if (mode !== 'api' && !__ENV.FOODY_TEST_RESTAURANT) throw new Error('Select an isolated test restaurant');
// Current API has no retrieval-only endpoint: do not disguise RAG as retrieval latency.
if (mode === 'retrieval') throw new Error('Use benchmark_readonly.py for actual BM25-only measurements');
export const options = { vus: mode === 'api' ? 2 : 1, duration: '10s',
  thresholds: { http_req_failed: ['rate<0.01'], http_req_duration: [mode === 'api' ? 'p(95)<1000' : 'p(95)<30000'] } };
const e2e = new Trend('foody_e2e_ms', true);
export default function () {
  const response = mode === 'api' ? http.get(base + '/health', { timeout: '3s' }) :
    http.post(base + '/ask-v3', JSON.stringify({ question: 'Khách đánh giá phục vụ thế nào?', restaurant: __ENV.FOODY_TEST_RESTAURANT }),
      { headers: { 'Content-Type': 'application/json' }, timeout: '30s' });
  e2e.add(response.timings.duration);
  check(response, { 'HTTP 200': r => r.status === 200 });
  sleep(1);
}
export function handleSummary(data) { return { stdout: JSON.stringify({ measured: true, mode, sla: options.thresholds,
  metrics: data.metrics, limitation: 'One bounded stage is NOT maximum sustainable capacity; no GPU/resource sampler is attached' }, null, 2) }; }
