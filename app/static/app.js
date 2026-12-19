const STORAGE_KEY = 'incedo-request-desk-v1';
const form = document.querySelector('#request-form');
const requestText = document.querySelector('#request-text');
const charCount = document.querySelector('#char-count');
const resultPanel = document.querySelector('#result-panel');
const toast = document.querySelector('#toast');
let requests = loadRequests();
let toastTimer;

function loadRequests() {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    return Array.isArray(value) ? value : [];
  } catch {
    return [];
  }
}

function persistRequests() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(requests));
  renderAll();
}

function notify(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle('error', isError);
  toast.classList.add('visible');
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => toast.classList.remove('visible'), 3200);
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function appendRequestRow(target, request) {
  const row = document.createElement('tr');
  const details = document.createElement('td');
  const detailWrap = makeElement('div', 'request-cell');
  detailWrap.append(makeElement('strong', '', request.request_id.slice(0, 13).toUpperCase()));
  detailWrap.append(makeElement('small', '', request.text));
  details.append(detailWrap);
  row.append(details);
  row.append(makeElement('td', '', request.request_type));
  const risk = document.createElement('td');
  risk.append(makeElement('span', `risk-badge badge-${request.risk_level}`, request.risk_level));
  row.append(risk);
  const status = document.createElement('td');
  status.append(makeElement('span', `status-badge status-${request.status}`, request.status.replaceAll('_', ' ')));
  row.append(status);
  row.append(makeElement('td', '', request.created_at));
  target.append(row);
}

function renderRecent() {
  const recent = document.querySelector('#recent-rows');
  const activity = document.querySelector('#activity-rows');
  recent.replaceChildren();
  activity.replaceChildren();
  const ordered = [...requests].reverse();
  if (!ordered.length) {
    const row = document.createElement('tr');
    row.className = 'empty-row';
    const cell = makeElement('td', '', 'No requests yet. Submit one above to get started.');
    cell.colSpan = 5;
    row.append(cell);
    recent.append(row);
    document.querySelector('#activity-empty').classList.remove('hidden');
    return;
  }
  document.querySelector('#activity-empty').classList.add('hidden');
  ordered.slice(0, 5).forEach(item => appendRequestRow(recent, item));
  ordered.forEach(item => appendRequestRow(activity, item));
}

function renderApprovals() {
  const list = document.querySelector('#approval-list');
  const pending = requests.filter(item => item.status === 'pending_approval');
  document.querySelector('#approval-count').textContent = String(pending.length);
  list.replaceChildren();
  document.querySelector('#approval-empty').classList.toggle('hidden', pending.length > 0);
  for (const item of pending) {
    const card = makeElement('article', 'approval-card');
    const info = document.createElement('div');
    info.append(makeElement('span', 'risk-badge badge-high', 'HIGH RISK · REVIEW REQUIRED'));
    info.append(makeElement('h3', '', item.request_type.toUpperCase() + ' request'));
    info.append(makeElement('p', '', item.text));
    info.append(makeElement('p', '', `Request ${item.request_id}`));
    const actions = makeElement('div', 'approval-card-actions');
    const approver = document.createElement('input');
    approver.placeholder = 'Approver name';
    approver.setAttribute('aria-label', 'Approver name');
    const comment = document.createElement('input');
    comment.placeholder = 'Review note';
    comment.setAttribute('aria-label', 'Review note');
    const approve = makeElement('button', 'approve-button', 'Approve');
    approve.type = 'button';
    approve.addEventListener('click', () => submitApproval(item, 'approve', approver.value, comment.value));
    const reject = makeElement('button', 'reject-button', 'Reject');
    reject.type = 'button';
    reject.addEventListener('click', () => submitApproval(item, 'reject', approver.value, comment.value));
    actions.append(approver, comment, approve, reject);
    card.append(info, actions);
    list.append(card);
  }
}

function renderAll() {
  renderRecent();
  renderApprovals();
}

function showResult(request) {
  resultPanel.replaceChildren();
  resultPanel.classList.remove('hidden', 'pending');
  if (request.status === 'pending_approval') resultPanel.classList.add('pending');
  const heading = makeElement('div', 'result-title-row');
  const title = document.createElement('div');
    const headingText = request.status === 'pending_approval'
      ? 'Human review required'
      : request.status === 'approved'
        ? 'Approval recorded'
        : request.status === 'rejected'
          ? 'Request rejected'
          : 'Request interpreted';
    title.append(makeElement('h2', '', headingText));
  title.append(makeElement('p', '', `Request ${request.request_id} · ${request.request_type} · ${request.risk_level} risk`));
  heading.append(title);
  heading.append(makeElement('span', `result-badge badge-${request.risk_level}`, `${request.risk_level} risk`));
  resultPanel.append(heading);
  const labels = {
  approve: 'Recommended: approve',
  deny: 'Recommended: deny',
  needs_human_review: 'Needs human review',
  unable_to_decide: 'Unable to decide',
};
if (request.decision) {
  const banner = makeElement('div', `decision-banner decision-${request.decision}`);
  const main = document.createElement('div');
  main.append(makeElement('strong', 'decision-label', labels[request.decision] || request.decision));
  if (request.summary) main.append(makeElement('p', 'decision-summary', request.summary));
  banner.append(main);
  const meta = makeElement('div', 'decision-meta');
  if (typeof request.confidence === 'number') {
    meta.append(makeElement('span', 'meta-chip', `Confidence ${(request.confidence * 100).toFixed(0)}%`));
  }
  if (request.grounded !== undefined) {
    meta.append(makeElement('span', `meta-chip ${request.grounded ? 'chip-ok' : 'chip-warn'}`,
      request.grounded ? 'Citations verified' : 'Grounding failed'));
  }
  banner.append(meta);
  resultPanel.append(banner);
}

  const timeline = makeElement('div', 'result-timeline');
  const timelineItems = [
    ['01', 'Interpreted', `${request.request_type || 'Unknown'} · ${request.risk_level || 'unknown'} risk`],
    ['02', 'Evidence gathered', `${(request.citations || []).length} policy citations · ${(request.tool_evidence || []).length} tool results`],
    ['03', 'Decision prepared', `${request.status === 'pending_approval' ? 'Human review required' : 'Review complete'}`],
  ];
  for (const [number, label, detail] of timelineItems) {
    const item = makeElement('div', 'timeline-item');
    item.append(makeElement('span', 'timeline-number', number));
    item.append(makeElement('span', '', label));
    item.append(makeElement('small', '', detail));
    timeline.append(item);
  }
  resultPanel.append(timeline);

  const evidenceGrid = makeElement('div', 'evidence-grid');
  const policyPanel = makeElement('section', 'evidence-panel');
  policyPanel.append(makeElement('span', 'evidence-label', 'POLICY EVIDENCE'));
  const citations = request.citations || [];
  if (!citations.length) {
    policyPanel.append(makeElement('p', 'evidence-empty', 'No policy citations returned.'));
  } else {
    for (const citation of citations) {
      const citationItem = makeElement('article', 'citation-item');
      citationItem.append(makeElement('strong', '', citation.title || citation.citation_id));
      citationItem.append(makeElement('p', '', citation.quote));
      citationItem.append(makeElement('span', 'citation-meta', `${citation.document_id} · v${citation.document_version}${citation.page ? ` · p.${citation.page}` : ''}`));
      policyPanel.append(citationItem);
    }
  }

  const toolPanel = makeElement('section', 'evidence-panel');
  toolPanel.append(makeElement('span', 'evidence-label', 'TOOL EVIDENCE'));
  const toolEvidence = request.tool_evidence || [];
  if (!toolEvidence.length) {
    toolPanel.append(makeElement('p', 'evidence-empty', 'No tools were called.'));
  } else {
    for (const tool of toolEvidence) {
      const toolItem = makeElement('article', 'tool-item');
      toolItem.append(makeElement('span', `tool-status tool-${tool.status}`, tool.status));
      toolItem.append(makeElement('strong', '', tool.tool_name));
      toolItem.append(makeElement('p', '', tool.summary));
      toolPanel.append(toolItem);
    }
  }
  evidenceGrid.append(policyPanel, toolPanel);
  resultPanel.append(evidenceGrid);

  const plan = document.createElement('ol');
  plan.className = 'plan-list';
  for (const step of request.plan_steps) plan.append(makeElement('li', '', step));
  resultPanel.append(plan);

  if (request.status === 'pending_approval') {
      const queueLink = makeElement('button', 'secondary-button', 'Open approval queue →');
      queueLink.type = 'button';
      queueLink.addEventListener('click', () => document.querySelector('[data-view="approvals"]').click());
      resultPanel.append(queueLink);
  }
  resultPanel.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

async function submitApproval(request, decision, subject, comment) {
  if (!subject.trim()) {
    notify('Enter the approver name or ID to continue.', true);
    return;
  }
  try {
    const response = await fetch(`/v1/requests/${encodeURIComponent(request.request_id)}/${decision}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ subject: subject.trim(), comment: comment.trim() || null }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || 'Approval action failed');
    const item = requests.find(entry => entry.request_id === request.request_id);
    if (item) item.status = decision === 'approve' ? 'approved' : 'rejected';
    persistRequests();
    showResult({ ...request, status: decision === 'approve' ? 'approved' : 'rejected' });
    notify(decision === 'approve' ? 'Approval recorded.' : 'Request rejected. No action will proceed.');
  } catch (error) {
    notify(error.message || 'Could not submit the approval action.', true);
  }
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const button = document.querySelector('#submit-button');
  button.disabled = true;
  button.querySelector('span:first-child').textContent = 'Reviewing…';
  try {
    const response = await fetch('/v1/requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: document.querySelector('#user-id').value.trim(), text: requestText.value.trim() }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail?.[0]?.msg || payload.detail || 'Request could not be submitted');
    const request = {
      request_id: payload.request_id,
      text: requestText.value.trim(),
      request_type: payload.request_type,
      risk_level: payload.risk_level,
      plan_steps: payload.reasoning.plan,
      citations: payload.citations || [],
      tool_evidence: payload.tool_evidence || [],
      confidence: payload.confidence,
      decision: payload.decision,
summary: payload.reasoning?.summary || '',
grounded: payload.grounded,
      status: payload.status,
      created_at: new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date()),
    };
    requests.push(request);
    persistRequests();
    showResult(request);
    form.reset();
    document.querySelector('#user-id').value = 'ops-user';
    charCount.textContent = '0 / 4000';
    notify('Request reviewed and added to your workspace.');
  } catch (error) {
    notify(error.message || 'Could not submit your request.', true);
  } finally {
    button.disabled = false;
    button.querySelector('span:first-child').textContent = 'Review request';
  }
});

requestText.addEventListener('input', () => {
  charCount.textContent = `${requestText.value.length} / 4000`;
});

document.querySelectorAll('[data-view]').forEach(button => {
  button.addEventListener('click', () => {
    const target = button.dataset.view;
    document.querySelectorAll('.view').forEach(view => {
      const isActive = view.id === `${target}-view`;
      view.classList.toggle('active', isActive);
      view.classList.toggle('hidden', !isActive);
    });
    document.querySelectorAll('.nav-item').forEach(nav => nav.classList.toggle('active', nav.dataset.view === target));
    const label = target === 'workbench' ? 'New request' : target === 'approvals' ? 'Approvals' : target === 'evaluation' ? 'Evaluation' : 'Request activity';
    if (target === 'evaluation') loadEvaluationReport();
    document.querySelector('#breadcrumb-current').textContent = label;
  });
});

document.querySelector('#export-button').addEventListener('click', () => {
  if (!requests.length) {
    notify('There are no requests to export.', true);
    return;
  }
  const rows = [['request_id', 'request_type', 'risk_level', 'status', 'text', 'created_at']];
  for (const item of requests) rows.push([item.request_id, item.request_type, item.risk_level, item.status, item.text, item.created_at]);
  const csv = rows.map(row => row.map(value => `"${String(value).replaceAll('"', '""')}"`).join(',')).join('\r\n');
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
  link.download = 'incedo-request-activity.csv';
  link.click();
  URL.revokeObjectURL(link.href);
});

document.querySelector('#today-date').textContent = new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' }).format(new Date());

async function loadEvaluationReport() {
  const summary = document.querySelector('#evaluation-summary');
  const rows = document.querySelector('#evaluation-rows');
  try {
    const response = await fetch('/reports/eval_latest.json');
    if (!response.ok) throw new Error('No evaluation report has been generated');
    const report = await response.json();
    const metrics = report.summary;
    summary.replaceChildren();
    const cards = [
      ['Cases', metrics.case_count],
      ['Retrieval', `${(metrics.retrieval_hit_rate * 100).toFixed(1)}%`],
      ['Groundedness', `${(metrics.groundedness_rate * 100).toFixed(1)}%`],
      ['Task success', `${(metrics.task_success_rate * 100).toFixed(1)}%`],
      ['P95 latency', `${metrics.latency_p95_ms.toFixed(1)} ms`],
      ['Override rate', `${(metrics.approval_override_rate * 100).toFixed(1)}%`],
    ];
    for (const [label, value] of cards) {
      const card = makeElement('article', 'eval-metric');
      card.append(makeElement('span', '', label));
      card.append(makeElement('strong', '', String(value)));
      summary.append(card);
    }
    rows.replaceChildren();
    for (const item of report.cases) {
      const row = document.createElement('tr');
      row.append(makeElement('td', '', item.case_id));
      row.append(makeElement('td', '', item.expected_decision));
      row.append(makeElement('td', '', item.actual_decision));
      const resultCell = document.createElement('td');
      resultCell.append(makeElement('span', `status-badge ${item.pass ? 'status-completed' : 'badge-rejected'}`, item.pass ? 'PASS' : 'FAIL'));
      row.append(resultCell);
      row.append(makeElement('td', '', item.failure_reason || '—'));
      rows.append(row);
    }
  } catch (error) {
    summary.replaceChildren(makeElement('p', 'evidence-empty', error.message));
    rows.replaceChildren();
  }
}

async function updateServiceStatus() {
  const status = document.querySelector('#system-status');
  const title = document.querySelector('#service-status-title');
  const detail = document.querySelector('#service-status-detail');
  try {
    const response = await fetch('/ready');
    if (!response.ok) throw new Error('not ready');
    title.textContent = 'Service online';
    detail.textContent = 'API and policy store connected';
    status.classList.remove('unavailable');
  } catch {
    title.textContent = 'API online';
    detail.textContent = 'Database offline · requests still work';
    status.classList.add('unavailable');
  }
}

updateServiceStatus();
renderAll();
