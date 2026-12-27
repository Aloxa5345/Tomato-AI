/**
 * Mock data returned when the gateway/control-plane is offline.
 * Lets you demo the full UI without a running backend.
 */

export const MOCK_DASHBOARD = {
  dashboard: [
    { team_name: 'search-team',    total_requests: 542, errors: 3, error_rate_pct: '0.55', p50_latency_ms: 187, p95_latency_ms: 312, total_spend_inr: '18.42310' },
    { team_name: 'support-team',   total_requests: 398, errors: 1, error_rate_pct: '0.25', p50_latency_ms: 210, p95_latency_ms: 298, total_spend_inr: '14.76120' },
    { team_name: 'analytics-team', total_requests: 201, errors: 0, error_rate_pct: '0.00', p50_latency_ms: 145, p95_latency_ms: 201, total_spend_inr: '6.80042'  },
    { team_name: 'refund-agent',   total_requests: 143, errors: 0, error_rate_pct: '0.00', p50_latency_ms: 234, p95_latency_ms: 289, total_spend_inr: '2.20018'  },
  ],
};

export const MOCK_PROVIDERS = {
  circuit_breakers: { openai: 'closed', anthropic: 'closed' },
};

export const MOCK_TEAMS = {
  teams: [
    { id: 'aaa-111', name: 'search-team',    routing_policy: 'cheapest',    budget_inr: 200,  blocked_topics: [],             created_at: new Date().toISOString() },
    { id: 'bbb-222', name: 'support-team',   routing_policy: 'best_quality',budget_inr: 500,  blocked_topics: ['violence'],   created_at: new Date().toISOString() },
    { id: 'ccc-333', name: 'analytics-team', routing_policy: 'fastest',     budget_inr: null, blocked_topics: [],             created_at: new Date().toISOString() },
  ],
};

export const MOCK_TRACES = {
  traces: [
    { id: '1', request_id: 'chatcmpl-abc001', team_id: 'aaa-111', provider: 'openai',    model: 'gpt-4o-mini',           latency_ms: 187, prompt_tokens: 212, completion_tokens: 100, cost_inr: '0.00187', cache_hit: false, fallback_used: false, routing_policy: 'cheapest',    status: 'success', created_at: new Date(Date.now()-120000).toISOString() },
    { id: '2', request_id: 'chatcmpl-abc002', team_id: 'aaa-111', provider: 'cache',     model: 'gpt-4o-mini',           latency_ms: 4,   prompt_tokens: 0,   completion_tokens: 0,   cost_inr: '0.00000', cache_hit: true,  fallback_used: false, routing_policy: 'cheapest',    status: 'success', created_at: new Date(Date.now()-90000).toISOString()  },
    { id: '3', request_id: 'chatcmpl-abc003', team_id: 'bbb-222', provider: 'anthropic', model: 'claude-3-haiku-20240307',latency_ms: 234, prompt_tokens: 198, completion_tokens: 87,  cost_inr: '0.00412', cache_hit: false, fallback_used: true,  routing_policy: 'best_quality', status: 'success', created_at: new Date(Date.now()-60000).toISOString()  },
    { id: '4', request_id: 'chatcmpl-abc004', team_id: 'bbb-222', provider: 'openai',    model: 'gpt-4o-mini',           latency_ms: 201, prompt_tokens: 445, completion_tokens: 150, cost_inr: '0.00267', cache_hit: false, fallback_used: false, routing_policy: 'best_quality', status: 'success', created_at: new Date(Date.now()-30000).toISOString()  },
    { id: '5', request_id: 'chatcmpl-abc005', team_id: 'ccc-333', provider: 'openai',    model: 'gpt-4o-mini',           latency_ms: 145, prompt_tokens: 310, completion_tokens: 95,  cost_inr: '0.00143', cache_hit: false, fallback_used: false, routing_policy: 'fastest',      status: 'success', created_at: new Date(Date.now()-10000).toISOString()  },
  ],
};

export const MOCK_CACHE = {
  platform: {
    total_entries: 38,
    total_hits:    91,
    hit_rate:      0.4211,
  },
  per_team: [
    { team_name: 'search-team',    total_entries: 18, total_hits: 54, hit_rate: 0.5143 },
    { team_name: 'support-team',   total_entries: 12, total_hits: 27, hit_rate: 0.3214 },
    { team_name: 'analytics-team', total_entries: 8,  total_hits: 10, hit_rate: 0.2000 },
    { team_name: 'refund-agent',   total_entries: 0,  total_hits: 0,  hit_rate: 0.0    },
  ],
};

export const MOCK_PROMPTS = {
  prompts: [
    { id: 'p1', name: 'refund-classifier', version: 1, content: 'Classify the refund request: APPROVE, REJECT, or ESCALATE.', variables: [], is_active: false },
    { id: 'p2', name: 'refund-classifier', version: 2, content: 'You are a helpful refund agent. Classify as APPROVE, REJECT, or ESCALATE with a brief reason.', variables: [], is_active: true  },
    { id: 'p3', name: 'order-summary',     version: 1, content: 'Summarise order {{order_id}} for customer {{customer_name}} in one sentence.', variables: ['order_id', 'customer_name'], is_active: true },
  ],
};

export const MOCK_ORDERS = {
  orders: [
    { order_id: 'ORD-001', customer_name: 'Priya Sharma',  item: 'Wireless Headphones', amount_inr: 2999, status: 'delivered',  refund_status: null       },
    { order_id: 'ORD-002', customer_name: 'Rahul Verma',   item: 'Running Shoes',        amount_inr: 4500, status: 'delivered',  refund_status: null       },
    { order_id: 'ORD-003', customer_name: 'Anjali Singh',  item: 'Smartwatch',           amount_inr: 8999, status: 'in_transit', refund_status: null       },
    { order_id: 'ORD-004', customer_name: 'Vikram Patel',  item: 'Laptop Stand',         amount_inr: 1200, status: 'delivered',  refund_status: 'pending'  },
  ],
};
