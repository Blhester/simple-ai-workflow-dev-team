/* Read-only viewer. Worker activity comes exclusively from the local state API. */
(function () {
  'use strict';

  const roles = [
    ['dev-team-customer-rep', 'Customer Rep'],
    ['dev-team-domain-specialist', 'Domain Specialist'],
    ['dev-team-architect', 'Architect'],
    ['dev-team-implementer', 'Implementer'],
    ['dev-team-qa', 'QA'],
    ['dev-team-documentation-specialist', 'Documentation Specialist'],
    ['dev-team-process-reviewer', 'Process Reviewer'],
    ['dev-team-evaluation-engineer', 'Evaluation Engineer']
  ];
  const roleNames = new Map(roles);
  const floor = document.getElementById('office-workers');
  const projectName = document.getElementById('project-name');
  const runTitle = document.getElementById('run-title');
  const runPicker = document.getElementById('run-picker');
  const runSelect = document.getElementById('run-select');
  const runTiming = document.getElementById('run-timing');
  const elapsedTime = document.getElementById('elapsed-time');
  const combinedTime = document.getElementById('combined-agent-time');
  const timingNote = document.getElementById('timing-note');
  const runCost = document.getElementById('run-cost');
  const costTotal = document.getElementById('cost-total');
  const costCoverage = document.getElementById('cost-coverage');
  const costNote = document.getElementById('cost-note');
  const costSource = document.getElementById('cost-source');
  const costDetails = document.getElementById('cost-details');
  const costReasons = document.getElementById('cost-reasons');
  const costProvenance = document.getElementById('cost-provenance');
  const runCredits = document.getElementById('run-credits');
  const creditTotal = document.getElementById('credit-total');
  const creditCoverage = document.getElementById('credit-coverage');
  const creditNote = document.getElementById('credit-note');
  const creditRows = document.getElementById('credit-rows');
  const creditReasons = document.getElementById('credit-reasons');
  const creditProvenance = document.getElementById('credit-provenance');
  const creditDetails = document.getElementById('credit-details');
  const runTokens = document.getElementById('run-tokens');
  const tokenTotal = document.getElementById('token-total');
  const tokenInput = document.getElementById('token-input');
  const tokenOutput = document.getElementById('token-output');
  const tokenCached = document.getElementById('token-cached');
  const tokenCoverage = document.getElementById('token-coverage');
  const tokenNote = document.getElementById('token-note');
  const tokenLastSync = document.getElementById('token-last-sync');
  const tokenReview = document.getElementById('token-review');
  const tokenReviewDetail = document.getElementById('token-review-detail');
  const connection = document.getElementById('connection');
  const emptyState = document.getElementById('empty-state');
  const stations = new Map();
  const timestampFormat = new Intl.DateTimeFormat(undefined, {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
  let selectedRun = new URLSearchParams(window.location.search).get('run');
  let snapshot = null;
  let tokenSnapshot = null;
  let tokenInvalid = false;
  let costSnapshot = null;
  let costInvalid = false;
  let creditSnapshot = null;
  let creditInvalid = false;
  let receivedAt = 0;
  let connected = false;
  let hasAttempted = false;
  let generation = 0;
  let pending = null;
  let pollTimer = null;

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function createStation(worker) {
    const station = element('div', 'station');
    station.setAttribute('role', 'listitem');
    const bubbleSpace = element('div', 'bubble-space');
    const bubble = element('div', 'bubble');
    const copy = element('span', 'bubble-copy');
    bubble.append(copy);
    bubbleSpace.append(bubble);
    const actor = element('div', 'actor');
    actor.setAttribute('aria-hidden', 'true');
    for (const part of ['chair', 'desk', 'monitor', 'keyboard', 'body', 'head', 'hand left', 'hand right', 'sleep']) {
      const node = element('span', part, part === 'sleep' ? 'Zz' : undefined);
      if (part === 'monitor') node.append(element('span', 'code'));
      actor.append(node);
    }
    const role = element('div', 'role', roleNames.get(worker.role));
    const name = element('div', 'worker-name');
    const status = element('div', 'worker-status');
    const workTime = element('div', 'work-time');
    workTime.title = 'Reported active time across this worker’s assignments in the selected feature.';
    const reported = element('div', 'report-time');
    const tokens = element('div', 'worker-tokens');
    const cost = element('div', 'worker-cost');
    const credits = element('div', 'worker-credits');
    const execution = element('div', 'worker-execution');
    station.append(bubbleSpace, actor, role, name, execution, credits, cost, status, workTime, tokens, reported);
    return { station, bubble, copy, role, name, status, workTime, tokens, cost, credits, execution, reported, reportedValue: undefined };
  }

  function fallback(role) {
    return { worker_id: null, role, display_name: '', state: 'idle', idle_reason: 'never_started',
      activity: null, started_at: null, updated_at: null, lease_remaining_ms: 0, work_seconds: 0 };
  }

  function workersToDisplay() {
    const workers = snapshot ? snapshot.workers : [];
    return roles.flatMap(([role]) => {
      const matching = workers.filter(worker => worker.role === role);
      return matching.length ? matching : [fallback(role)];
    });
  }

  function reportedTimestamp(view, value) {
    // A poll must never become a worker's report time.
    if (view.reportedValue === value) return;
    view.reportedValue = value;
    view.reported.replaceChildren();
    if (!value) {
      view.reported.textContent = 'No report yet';
      return;
    }
    const time = element('time', '', timestampFormat.format(new Date(value)));
    time.dateTime = value;
    time.title = new Date(value).toLocaleString();
    view.reported.append(document.createTextNode('Reported '), time);
  }

  function render() {
    renderCredits();
    renderCost();
    renderTiming();
    renderTokens();
    const elapsed = Math.max(0, performance.now() - receivedAt);
    const workers = workersToDisplay();
    const present = new Set();
    let expiredCount = 0;
    workers.forEach((worker, index) => {
      const key = worker.worker_id === null ? 'role:' + worker.role : 'worker:' + worker.worker_id;
      present.add(key);
      let view = stations.get(key);
      if (!view) {
        view = createStation(worker);
        stations.set(key, view);
      }
      // Preserve each desk node across polls, including its typing animation.
      if (floor.children[index] !== view.station) floor.insertBefore(view.station, floor.children[index] || null);
      const leaseExpired = worker.state === 'working' && worker.lease_remaining_ms - elapsed <= 0;
      const runWorking = snapshot && snapshot.run && snapshot.run.status === 'working';
      const working = connected && runWorking && worker.state === 'working' && !leaseExpired;
      if (connected && (leaseExpired || worker.idle_reason === 'expired')) expiredCount += 1;
      view.station.dataset.state = working ? 'working' : 'idle';
      view.station.dataset.role = worker.role;
      view.role.textContent = roleNames.get(worker.role);
      if (worker.worker_id !== null) view.station.dataset.workerId = worker.worker_id;
      view.bubble.hidden = !working;
      const activity = working ? worker.activity || 'Working · no activity detail reported' : '';
      // Preserve selection and scrolling when a long report stays unchanged.
      if (view.copy.textContent !== activity) view.copy.textContent = activity;
      if (view.name.textContent !== worker.display_name) view.name.textContent = worker.display_name || '';
      view.name.hidden = !worker.display_name || worker.display_name === roleNames.get(worker.role);
      if (working) {
        view.status.textContent = worker.started_at ? 'Working since ' + timestampFormat.format(new Date(worker.started_at)) : 'Working';
      } else if (!connected && worker.updated_at) {
        view.status.textContent = 'Asleep · disconnected';
      } else if (leaseExpired || worker.idle_reason === 'expired') {
        view.status.textContent = 'Asleep · report expired';
      } else {
        const reasons = { never_started: 'No activity reported', finished: 'Finished', waiting: 'Waiting',
          failed: 'Stopped · failed', run_closed: 'Run finished' };
        view.status.textContent = reasons[worker.idle_reason] || (snapshot && snapshot.run && !runWorking ? 'Run finished' : 'Asleep');
      }
      reportedTimestamp(view, worker.updated_at);
      view.workTime.textContent = 'Agent time: ' + formatDuration(worker.work_seconds);
      renderWorkerTokens(view.tokens, worker.worker_id);
      renderWorkerCost(view.cost, worker.worker_id);
      renderWorkerCredits(view.credits, worker.worker_id);
      renderExecution(view.execution, worker.execution || executionFor(worker.worker_id));
    });
    for (const [key, view] of stations) {
      if (!present.has(key)) { view.station.remove(); stations.delete(key); }
    }
    floor.dataset.count = String(workers.length);
    connection.dataset.connected = String(connected);
    if (!connected) {
      connection.textContent = hasAttempted ? 'Connection lost · all desks asleep · reconnecting…' : 'Connecting to the local workplace…';
    } else if (expiredCount) {
      connection.textContent = 'Connected · ' + expiredCount + (expiredCount === 1 ? ' report expired' : ' reports expired');
    } else {
      connection.textContent = snapshot.run && snapshot.run.status === 'finished' ? 'Connected · run finished' : 'Connected · live reports';
    }
    emptyState.hidden = !connected || snapshot.run !== null;
  }

  function validTimestamp(value) {
    return value === null || (typeof value === 'string' && Number.isFinite(Date.parse(value)));
  }

  function validDuration(value) {
    return value === undefined || value === null || (Number.isFinite(value) && value >= 0);
  }

  function formatDuration(value) {
    if (value === undefined || value === null || !validDuration(value)) return 'Unavailable';
    const seconds = Math.floor(value);
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds % 3600 / 60);
    const remainder = seconds % 60;
    return (hours ? hours + 'h ' : '') + (hours || minutes ? minutes + 'm ' : '') + remainder + 's';
  }

  function renderTiming() {
    const run = snapshot && snapshot.run;
    runTiming.hidden = !run;
    elapsedTime.textContent = formatDuration(run && run.elapsed_seconds);
    combinedTime.textContent = formatDuration(run && run.agent_work_seconds);
    runTiming.dataset.state = connected ? 'current' : 'stale';
    if (!run) { timingNote.textContent = ''; return; }
    const oldServer = run.elapsed_seconds === undefined || run.agent_work_seconds === undefined ||
      snapshot.workers.some(worker => worker.work_seconds === undefined);
    let note = 'Agent time adds reported active work across workers; parallel work counts separately.';
    if (oldServer) note = 'Timing unavailable. Restart the workplace viewer after updating.';
    else if (run.elapsed_seconds === null || run.agent_work_seconds === null ||
      snapshot.workers.some(worker => worker.work_seconds === null)) {
      note = 'Some timing is unavailable because reporting history is incomplete.';
    }
    timingNote.textContent = (!connected ? 'Last confirmed times · disconnected. ' : '') + note;
  }

  const tokenFields = ['input_tokens', 'output_tokens', 'cached_input_tokens', 'total_tokens'];
  const tokenStatuses = ['complete', 'partial', 'pending', 'unavailable'];
  function validCounter(value) { return Number.isSafeInteger(value) && value >= 0; }
  function validTotals(totals) {
    return totals === null || (totals && ['input_tokens', 'output_tokens', 'total_tokens'].every(field => validCounter(totals[field])) &&
      (totals.cached_input_tokens === null || (validCounter(totals.cached_input_tokens) &&
        totals.cached_input_tokens <= totals.input_tokens)) &&
      Number.isSafeInteger(totals.input_tokens + totals.output_tokens) &&
      totals.total_tokens === totals.input_tokens + totals.output_tokens);
  }
  function validReasons(reasons) {
    return Array.isArray(reasons) && reasons.every(reason => typeof reason === 'string');
  }

  function validDecimalText(value) {
    return value === null || (typeof value === 'string' && /^\d+(?:\.\d+)?$/.test(value));
  }
  function validSignedDecimalText(value) {
    return typeof value === 'string' && /^-?\d+(?:\.\d+)?$/.test(value);
  }
  function validExecution(execution) {
    return execution === undefined || (execution && Array.isArray(execution.models) &&
      execution.models.every(value => typeof value === 'string') &&
      Array.isArray(execution.reasoning_efforts) && execution.reasoning_efforts.every(value => typeof value === 'string') &&
      ['observed', 'configured', 'unknown', 'unavailable', 'mixed'].includes(execution.model_source) &&
      ['observed', 'configured', 'unknown', 'unavailable', 'mixed'].includes(execution.reasoning_source) &&
      (execution.configured_model === null || typeof execution.configured_model === 'string') &&
      (execution.configured_reasoning_effort === null || typeof execution.configured_reasoning_effort === 'string') &&
      validReasons(execution.reasons));
  }
  function validCreditEntry(entry) {
    return entry && tokenStatuses.includes(entry.status) && validDecimalText(entry.priced_subtotal_credits) &&
      validReasons(entry.reasons) && entry.coverage && typeof entry.coverage === 'object' &&
      (entry.status !== 'complete' || entry.priced_subtotal_credits !== null) &&
      (entry.status !== 'unavailable' || entry.priced_subtotal_credits === null);
  }
  function validateCredits(usage) {
    if (usage === undefined) return null;
    if (!usage || usage.unit !== 'credits' || usage.basis !== 'codex-standard-credit-equivalent' ||
        !tokenStatuses.includes(usage.status) || !validDecimalText(usage.priced_subtotal_credits) ||
        !validReasons(usage.reasons) || !usage.coverage || !Array.isArray(usage.workers)) {
      throw new Error('Invalid credit usage');
    }
    const quote = usage.quote;
    if (quote !== null && (!safePriceURL(quote.source_url) || !validTimestamp(quote.fetched_at) ||
        typeof quote.stale !== 'boolean' || (quote.pinned_at !== null && !validTimestamp(quote.pinned_at)) ||
        !/^[a-f0-9]{64}$/i.test(quote.source_sha256))) throw new Error('Invalid credit quote');
    for (const worker of usage.workers) {
      if (!validCreditEntry(worker) || typeof worker.worker_id !== 'string' || !worker.worker_id) {
        throw new Error('Invalid worker credit');
      }
    }
    const reconciliation = usage.reconciliation;
    if (reconciliation !== undefined) {
      if (!reconciliation || !Number.isSafeInteger(reconciliation.precision) ||
          !Number.isSafeInteger(reconciliation.precision_usd) ||
          !validDecimalText(reconciliation.displayed_total_credits) ||
          !validDecimalText(reconciliation.displayed_total_usd) ||
          !validSignedDecimalText(reconciliation.displayed_rounding_credits) ||
          !validSignedDecimalText(reconciliation.displayed_rounding_usd) || !Array.isArray(reconciliation.rows) ||
          !validCounter(reconciliation.unknown_credit_contributors) || !validCounter(reconciliation.unknown_usd_contributors)) {
        throw new Error('Invalid credit reconciliation');
      }
      const ids = new Set();
      for (const row of reconciliation.rows) {
        if (!row || !(row.worker_id === null || typeof row.worker_id === 'string') ||
            !['agent', 'coordinator', 'other'].includes(row.kind) || typeof row.label !== 'string' ||
            !tokenStatuses.includes(row.credit_status) || !tokenStatuses.includes(row.usd_status) ||
            !validDecimalText(row.priced_subtotal_credits) || !validDecimalText(row.priced_subtotal_usd) ||
            !validDecimalText(row.displayed_credits) || !validDecimalText(row.displayed_usd) ||
            !(row.total_tokens === null || validCounter(row.total_tokens)) || !validExecution(row.execution)) {
          throw new Error('Invalid reconciled contributor');
        }
        const key = row.worker_id === null ? 'row:' + row.label : 'worker:' + row.worker_id;
        if (ids.has(key)) throw new Error('Duplicate reconciled contributor');
        ids.add(key);
      }
    }
    return usage;
  }
  function executionLabel(execution, field) {
    if (!execution) return 'Unknown';
    const models = field === 'model' ? execution.models : execution.reasoning_efforts;
    const source = field === 'model' ? execution.model_source : execution.reasoning_source;
    const configured = field === 'model' ? execution.configured_model : execution.configured_reasoning_effort;
    let label;
    if (source === 'unavailable' || source === 'unknown') label = 'Unknown';
    else if (source === 'configured') label = 'Configured · ' + (configured || models.join(', ') || 'Unknown');
    else if (source === 'mixed') label = 'Mixed · ' + (models.join(', ') || configured || 'Unknown');
    else label = models.length ? (models.length > 1 ? 'Mixed · ' : '') + models.join(', ') + ' · observed' : 'Unknown';
    return execution.reasons.some(reason => /unknown|unresolved|incomplete|unavailable|missing/i.test(reason)) ?
      label + ' · partial evidence' : label;
  }
  function executionFor(workerId) {
    if (!creditSnapshot || !creditSnapshot.reconciliation || workerId === null) return null;
    const row = creditSnapshot.reconciliation.rows.find(value => value.worker_id === workerId);
    return row && row.execution;
  }
  function formatCreditStatus(status, displayed, subtotal) {
    if (displayed !== null) return status === 'complete' ? displayed : displayed + ' · ' + status + ' subtotal';
    if (subtotal !== null && status !== 'unavailable') return subtotal + ' · ' + status + ' subtotal';
    return status === 'pending' ? 'Pending' : 'Unknown';
  }
  function renderExecution(node, execution) {
    node.textContent = '';
    node.hidden = !execution && !creditSnapshot;
    if (node.hidden) return;
    const model = executionLabel(execution, 'model');
    const reasoning = executionLabel(execution, 'reasoning');
    node.textContent = 'Model: ' + model + ' · Reasoning: ' + reasoning;
    if (execution && execution.reasons.length) node.title = execution.reasons.join(' · ');
  }
  function renderWorkerCredits(node, workerId) {
    node.hidden = workerId === null;
    node.textContent = '';
    if (workerId === null || !creditSnapshot) return;
    const reconciliation = creditSnapshot.reconciliation;
    const row = reconciliation && reconciliation.rows.find(value => value.worker_id === workerId);
    const entry = creditSnapshot.workers.find(value => value.worker_id === workerId);
    if (row) {
      const value = formatCreditStatus(row.credit_status, row.displayed_credits, row.priced_subtotal_credits);
      node.textContent = value === 'Unknown' || value === 'Pending' ? value + ' · credits' : '−' + value + ' est. credits';
      if (row.credit_status !== 'complete') node.textContent += ' · ' + row.credit_status;
    } else if (entry && entry.priced_subtotal_credits !== null) {
      node.textContent = '−' + entry.priced_subtotal_credits + ' est. credits · ' + entry.status + ' subtotal';
    } else node.textContent = entry && entry.status === 'pending' ? 'Pending · credits' : 'Unknown · credits';
    if (creditIsStale()) node.textContent += ' · stale';
  }
  function creditIsStale() {
    return !connected || creditInvalid || Boolean(creditSnapshot && creditSnapshot.quote && creditSnapshot.quote.stale);
  }
  function renderCredits() {
    const run = snapshot && snapshot.run;
    const usage = creditSnapshot;
    runCredits.hidden = !run;
    runCredits.dataset.state = creditIsStale() ? 'stale' : 'current';
    creditTotal.textContent = usage && usage.reconciliation ?
      (usage.reconciliation.displayed_total_credits === null ? 'Unavailable' : usage.reconciliation.displayed_total_credits) :
      usage ? (usage.priced_subtotal_credits === null ? 'Unavailable' : usage.priced_subtotal_credits) : 'Unavailable';
    creditCoverage.textContent = !run ? '' : !usage ? 'Unavailable' :
      (usage.status[0].toUpperCase() + usage.status.slice(1) + ' · priced subtotal' +
      (usage.reconciliation && usage.reconciliation.unknown_credit_contributors ?
        ' · ' + usage.reconciliation.unknown_credit_contributors + ' contributor(s) unresolved' : ''));
    creditNote.textContent = !run ? '' :
      (creditInvalid ? 'Last confirmed credit estimates · invalid update. ' : '') +
      (!connected ? 'Last confirmed credit estimates · disconnected.' : '') +
      (!creditInvalid && connected && usage && usage.quote && usage.quote.stale ? 'Stale rates · using the last validated pricing snapshot.' : '') +
      (!creditInvalid && connected && usage && usage.status === 'partial' ? 'Some contributors are unresolved; see the table and pricing details.' : '') +
      (!creditInvalid && connected && !usage ? 'Credit estimates are unavailable from this viewer. Restart it after updating.' : '');
    creditReasons.textContent = usage ? usage.reasons.join(' · ') : '';
    creditDetails.hidden = !run || !usage || (!usage.reasons.length && !usage.quote);
    creditProvenance.replaceChildren();
    creditRows.replaceChildren();
    if (!run || !usage || !usage.reconciliation) return;
    const reconciliation = usage.reconciliation;
    for (const row of reconciliation.rows) {
      const tr = element('tr');
      const name = element('th', '', row.label);
      name.setAttribute('scope', 'row');
      const execution = row.execution;
      const model = element('td', '', executionLabel(execution, 'model'));
      const reasoning = element('td', '', executionLabel(execution, 'reasoning'));
      const credits = element('td', '', formatCreditStatus(row.credit_status, row.displayed_credits, row.priced_subtotal_credits));
      const usd = element('td', '', formatCreditStatus(row.usd_status, row.displayed_usd, row.priced_subtotal_usd));
      tr.append(name, model, reasoning, credits, usd);
      tr.dataset.kind = row.kind;
      if (execution && execution.reasons.length) { model.title = execution.reasons.join(' · '); reasoning.title = model.title; }
      creditRows.append(tr);
    }
    const adjustment = element('tr', 'rounding-adjustment');
    const label = element('th', '', 'Rounding adjustment');
    label.setAttribute('scope', 'row');
    adjustment.append(label, element('td', '', '—'), element('td', '', '—'),
      element('td', '', reconciliation.displayed_rounding_credits),
      element('td', '', reconciliation.displayed_rounding_usd));
    creditRows.append(adjustment);
    const quote = usage.quote;
    if (!quote) return;
    const link = element('a', '', 'Official credit rates');
    link.href = safePriceURL(quote.source_url);
    link.rel = 'noopener noreferrer';
    const time = element('time', '', timestampFormat.format(new Date(quote.fetched_at)));
    time.dateTime = quote.fetched_at;
    time.title = quote.fetched_at;
    creditProvenance.append(link, document.createTextNode(' · Fetched '), time,
      document.createTextNode(' · SHA256 ' + quote.source_sha256));
    if (quote.pinned_at) creditProvenance.append(document.createTextNode(' · Pinned ' + quote.pinned_at));
    if (quote.stale) creditProvenance.append(document.createTextNode(' · Stale rates'));
  }

  // Amounts and worker aggregates are authoritative server results. No rates or model
  // selection live here, and dollar coverage never changes token/activity evidence.
  function validMoney(value) {
    return value === null || (typeof value === 'string' && /^\d+(?:\.\d+)?$/.test(value) &&
      Number.isFinite(Number(value)) && Number(value) >= 0);
  }
  function validCostEntry(entry) {
    const coverage = entry && entry.coverage;
    return entry && tokenStatuses.includes(entry.status) && validMoney(entry.priced_subtotal_usd) &&
      (entry.status !== 'complete' || entry.priced_subtotal_usd !== null) &&
      (entry.status !== 'unavailable' || entry.priced_subtotal_usd === null) && validReasons(entry.reasons) &&
      coverage && ['observed_responses', 'priced_responses', 'priced_categories', 'total_categories']
        .every(field => validCounter(coverage[field])) &&
      (coverage.unresolved_sources === undefined || validCounter(coverage.unresolved_sources)) &&
      coverage.priced_responses <= coverage.observed_responses && coverage.priced_categories <= coverage.total_categories;
  }
  function safePriceURL(value) {
    if (typeof value !== 'string') return null;
    try {
      const url = new URL(value);
      return url.protocol === 'https:' && !url.username && !url.password && !url.port &&
        (['developers.openai.com', 'openai.com', 'platform.openai.com'].includes(url.hostname) ||
          (url.hostname === 'learn.chatgpt.com' && url.pathname === '/docs/pricing.md' && !url.search && !url.hash)) ? url.href : null;
    } catch (error) { return null; }
  }
  function validateCosts(usage) {
    if (usage === undefined) return null;
    if (!validCostEntry(usage) || usage.currency !== 'USD' || usage.basis !== 'standard-api-equivalent' ||
        !Array.isArray(usage.workers)) throw new Error('Invalid cost usage');
    const ids = new Set();
    for (const entry of usage.workers) {
      if (!validCostEntry(entry) || typeof entry.worker_id !== 'string' || !entry.worker_id || ids.has(entry.worker_id)) {
        throw new Error('Invalid worker cost');
      }
      ids.add(entry.worker_id);
    }
    const quote = usage.quote;
    if (quote !== null && (!quote || !safePriceURL(quote.source_url) || !quote.fetched_at ||
        !validTimestamp(quote.fetched_at) || !/^[a-f0-9]{64}$/i.test(quote.source_sha256) ||
        typeof quote.stale !== 'boolean' ||
        (quote.pinned_at !== undefined && !validTimestamp(quote.pinned_at)) ||
        (quote.refresh_error !== undefined && quote.refresh_error !== null && typeof quote.refresh_error !== 'string'))) {
      throw new Error('Invalid price provenance');
    }
    if (!quote && (usage.priced_subtotal_usd !== null || usage.workers.some(entry => entry.priced_subtotal_usd !== null))) {
      throw new Error('Missing price provenance');
    }
    return usage;
  }
  function formatMoney(value) {
    if (value === null || value === undefined) return 'Unavailable';
    const numeric = Number(value);
    // Retain the decimal text for tiny positives (including underflow), so an
    // observed cost can never become a misleading displayed $0.00.
    if (numeric >= 0.01 && numeric <= Number.MAX_SAFE_INTEGER) {
      return '$' + numeric.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
    const [whole, fraction = ''] = value.split('.');
    const decimal = fraction.replace(/0+$/, '');
    return '$' + whole.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+(?!\d))/g, ',') +
      '.' + (decimal ? decimal.padEnd(2, '0') : '00');
  }
  function formatDisplayedMoney(value) {
    if (value === null || value === undefined) return 'Unavailable';
    const [whole, fraction = ''] = value.split('.');
    return '$' + whole.replace(/^0+(?=\d)/, '').replace(/\B(?=(\d{3})+(?!\d))/g, ',') +
      (fraction ? '.' + fraction : '');
  }
  function costCoverageLabel(entry) {
    const coverage = entry.coverage;
    return { complete: 'Complete', partial: 'Partial · priced subtotal', pending: 'Pending · priced subtotal',
      unavailable: 'Unavailable' }[entry.status] + ' · ' + coverage.priced_responses + '/' +
      coverage.observed_responses + ' responses with priced categories · ' + coverage.priced_categories + '/' +
      coverage.total_categories + ' categories priced' +
      (coverage.unresolved_sources ? ' · ' + coverage.unresolved_sources + ' additional ' +
        (coverage.unresolved_sources === 1 ? 'source unavailable' : 'sources unavailable') : '');
  }
  function costIsStale() { return !connected || costInvalid ||
    Boolean(creditSnapshot && creditSnapshot.reconciliation && creditInvalid) ||
    Boolean(costSnapshot && costSnapshot.quote && costSnapshot.quote.stale); }
  function renderCost() {
    const run = snapshot && snapshot.run;
    const usage = costSnapshot;
    runCost.hidden = !run;
    runCost.dataset.state = costIsStale() ? 'stale' : 'current';
    const reconciliation = creditSnapshot && creditSnapshot.reconciliation;
    costTotal.textContent = reconciliation ? formatDisplayedMoney(reconciliation.displayed_total_usd) :
      formatMoney(usage && usage.priced_subtotal_usd);
    costCoverage.textContent = !run ? '' : reconciliation ?
      (((usage ? usage.status : creditSnapshot.status)[0].toUpperCase() +
        (usage ? usage.status : creditSnapshot.status).slice(1)) + ' · displayed USD subtotal' +
        (reconciliation.unknown_usd_contributors ? ' · ' + reconciliation.unknown_usd_contributors + ' contributor(s) unresolved' : '')) :
      usage ? costCoverageLabel(usage) : 'Unavailable';
    costNote.textContent = '';
    costSource.replaceChildren();
    costReasons.textContent = usage ? usage.reasons.join(' · ') : '';
    costDetails.hidden = !run || !usage || (!usage.reasons.length && !usage.quote);
    costProvenance.replaceChildren();
    if (!run) return;
    const stale = costInvalid ? 'Last confirmed estimate · invalid cost update. ' :
      !connected ? 'Last confirmed estimate · disconnected. ' : '';
    costNote.textContent = stale + (!usage ?
      reconciliation ? 'API USD values use the independent Standard API comparison in the contributor table.' :
        'Dollar estimates are unavailable from this viewer. Restart the workplace viewer after updating.' :
      usage.quote && usage.quote.stale ? 'Stale rates · using the last validated pricing snapshot.' :
      usage.status === 'partial' ? 'Some usage or pricing is unavailable; see pricing details.' :
      usage.status === 'pending' ? 'Waiting for more priced usage.' :
      usage.status === 'unavailable' ? 'No confirmed dollar estimate is available.' : '');
    if (!usage || !usage.quote) return;
    const quote = usage.quote;
    const link = element('a', '', 'Official pricing');
    link.href = safePriceURL(quote.source_url);
    link.rel = 'noopener noreferrer';
    const time = element('time', '', timestampFormat.format(new Date(quote.fetched_at)));
    time.dateTime = quote.fetched_at;
    time.title = quote.fetched_at;
    costProvenance.append(link, document.createTextNode(' · Fetched '), time);
    const sourceLink = element('a', '', 'Official pricing');
    sourceLink.href = link.href;
    sourceLink.rel = link.rel;
    const fetchedDate = element('time', '', new Date(quote.fetched_at).toLocaleDateString());
    fetchedDate.dateTime = quote.fetched_at;
    fetchedDate.title = quote.fetched_at;
    costSource.append(sourceLink, document.createTextNode(' · Fetched '), fetchedDate);
    if (quote.pinned_at) costProvenance.append(document.createTextNode(' · Pinned ' + quote.pinned_at));
    costProvenance.append(document.createTextNode(' · Source SHA256 ' + quote.source_sha256));
    if (quote.stale) costProvenance.append(document.createTextNode(' · Stale rates: using the last validated pricing snapshot.'));
    if (quote.refresh_error) costProvenance.append(document.createTextNode(' · Refresh: ' + quote.refresh_error));
  }
  function renderWorkerCost(node, workerId) {
    node.hidden = workerId === null;
    node.textContent = '';
    node.title = '';
    if (workerId === null) return;
    const reconciled = creditSnapshot && creditSnapshot.reconciliation &&
      creditSnapshot.reconciliation.rows.find(value => value.worker_id === workerId);
    if (reconciled) {
      const value = reconciled.displayed_usd;
      node.textContent = value !== null ? '−' + formatDisplayedMoney(value) + ' est.' +
        (reconciled.usd_status !== 'complete' ? ' · ' + reconciled.usd_status + ' subtotal' : '') :
        reconciled.usd_status === 'pending' ? 'Pending · estimate unavailable' : 'Unavailable';
      if (creditIsStale()) node.textContent += ' · stale';
      node.title = 'Standard API-equivalent USD estimate; minus sign indicates spend, not a subscription charge. ' +
        reconciled.usd_status + (reconciled.execution && reconciled.execution.reasons.length ?
          ' · ' + reconciled.execution.reasons.join(' · ') : '');
      return;
    }
    const entry = costSnapshot && costSnapshot.workers.find(value => value.worker_id === workerId);
    const amount = entry && entry.priced_subtotal_usd;
    node.textContent = amount !== null && amount !== undefined ? '-' + formatMoney(amount) + ' est.' +
      (entry.status !== 'complete' ? ' · ' + entry.status + ' subtotal' : '') :
      entry && entry.status === 'pending' ? 'Pending · estimate unavailable' : 'Unavailable';
    if (costSnapshot && costIsStale()) node.textContent += ' · stale';
    node.title = 'Standard API-equivalent USD estimate; minus sign indicates spend, not a subscription charge. ' +
      (entry ? costCoverageLabel(entry) + (entry.reasons.length ? ' · ' + entry.reasons.join(' · ') : '') :
        'No confirmed priced usage for this worker.');
  }
  function validTokenEntry(entry) {
    return entry && tokenStatuses.includes(entry.status) && validTotals(entry.totals) &&
      (entry.status !== 'complete' || entry.totals !== null) &&
      validTimestamp(entry.last_sync_at) && validReasons(entry.reasons);
  }
  function validateTokens(usage) {
    if (usage === undefined) return null; // Schema-1 viewers may predate token capture.
    if (!validTokenEntry(usage) || !Array.isArray(usage.contributors) || !usage.review ||
        !['none', 'insufficient-evidence', 'review-needed'].includes(usage.review.signal) ||
        !(usage.review.tokens_since_checkpoint === null || validCounter(usage.review.tokens_since_checkpoint))) {
      throw new Error('Invalid token usage');
    }
    const checkpoint = usage.review.checkpoint;
    if (checkpoint !== null && (!checkpoint ||
        !['progress', 'no-progress', 'blocked'].includes(checkpoint.outcome) ||
        typeof checkpoint.evidence !== 'string' || !validCounter(checkpoint.handbacks))) {
      throw new Error('Invalid token review');
    }
    for (const value of [usage.review.observed_tokens_triggering_review, checkpoint && checkpoint.tokens_since_previous]) {
      if (value !== undefined && value !== null && !validCounter(value)) throw new Error('Invalid token review delta');
    }
    const identities = new Map();
    const contributors = [];
    for (const entry of usage.contributors) {
      if (!validTokenEntry(entry) || !(entry.worker_id === null || typeof entry.worker_id === 'string') ||
          !(entry.thread_id === null || typeof entry.thread_id === 'string') ||
          !(entry.turn_id === null || typeof entry.turn_id === 'string') ||
          !(entry.adapter === null || typeof entry.adapter === 'string')) throw new Error('Invalid token contributor');
      // A bound turn is one contribution even if the API repeats it. Never merge by role.
      const key = entry.thread_id && entry.turn_id ? JSON.stringify([entry.thread_id, entry.turn_id]) : null;
      if (key && identities.has(key)) {
        const previous = identities.get(key);
        if (previous.worker_id !== entry.worker_id || previous.status !== entry.status ||
            JSON.stringify(previous.totals) !== JSON.stringify(entry.totals)) throw new Error('Conflicting token contributor');
        continue;
      }
      if (key) identities.set(key, entry);
      contributors.push(entry);
    }
    // Check desk aggregation before accepting a new snapshot; overflow is unknown, never a rounded count.
    for (const id of new Set(contributors.map(entry => entry.worker_id))) {
      workerTokenTotals(contributors.filter(entry => entry.worker_id === id));
    }
    return { ...usage, contributors };
  }
  function workerTokenTotals(entries) {
    const known = entries.filter(entry => entry.totals !== null);
    const totals = Object.fromEntries(tokenFields.map(field => [field,
      field === 'cached_input_tokens' && known.some(entry => entry.totals[field] === null) ? null :
        known.reduce((sum, entry) => sum + entry.totals[field], 0)]));
    if (!validTotals(totals)) throw new Error('Invalid aggregated tokens');
    return known.length ? totals : null;
  }
  function formatTokens(value) { return value === null || value === undefined ? 'Unavailable' : value.toLocaleString(); }
  function coverageLabel(status) {
    return { complete: 'Complete', partial: 'Partial · observed subtotal', pending: 'Pending', unavailable: 'Unavailable' }[status];
  }
  function renderTokens() {
    const run = snapshot && snapshot.run;
    const usage = tokenSnapshot;
    const stale = !connected || tokenInvalid;
    runTokens.hidden = !run;
    runTokens.dataset.state = stale ? 'stale' : 'current';
    const totals = usage && usage.totals;
    tokenTotal.textContent = formatTokens(totals && totals.total_tokens);
    tokenInput.textContent = formatTokens(totals && totals.input_tokens);
    tokenOutput.textContent = formatTokens(totals && totals.output_tokens);
    tokenCached.textContent = formatTokens(totals && totals.cached_input_tokens);
    tokenReview.hidden = !run || !usage || usage.review.signal !== 'review-needed';
    tokenReviewDetail.textContent = '';
    tokenLastSync.textContent = usage && usage.last_sync_at ? timestampFormat.format(new Date(usage.last_sync_at)) : 'Unavailable';
    tokenLastSync.dateTime = usage && usage.last_sync_at || '';
    tokenLastSync.title = usage && usage.last_sync_at || '';
    tokenCoverage.textContent = '';
    tokenNote.textContent = '';
    if (!run) return;
    const staleNote = tokenInvalid ? 'Last confirmed tokens · invalid token update. ' :
      !connected ? 'Last confirmed tokens · disconnected. ' : '';
    if (!usage) {
      tokenCoverage.textContent = 'Unavailable';
      tokenNote.textContent = staleNote + (tokenInvalid ? 'Token evidence could not be read.' :
        'Token usage is unavailable from this viewer. Restart the workplace viewer after updating.');
      return;
    }
    const known = usage.contributors.filter(entry => entry.totals !== null).length;
    tokenCoverage.textContent = coverageLabel(usage.status) + ' · ' + known + '/' + usage.contributors.length +
      ' contributor turns observed';
    tokenNote.textContent = staleNote + (usage.reasons.length ? usage.reasons.join(' · ') :
      'Observed usage for this task, including its coordinator. Cached input is included in input.');
    if (!tokenReview.hidden) {
      const review = usage.review;
      const checkpoint = review.checkpoint;
      const triggeringTokens = review.observed_tokens_triggering_review ?? (checkpoint && checkpoint.tokens_since_previous);
      tokenReviewDetail.textContent = 'Observed tokens triggering review: ' + formatTokens(triggeringTokens) +
        ' · Coverage: ' + coverageLabel(usage.status) +
        (checkpoint ? '\nOutcome: ' + checkpoint.outcome + ' · Handbacks: ' + checkpoint.handbacks +
          '\nEvidence: ' + checkpoint.evidence : '\nCheckpoint evidence unavailable.');
    }
  }
  function renderWorkerTokens(node, workerId) {
    node.hidden = workerId === null;
    if (workerId === null) { node.textContent = ''; return; }
    const entries = tokenSnapshot ? tokenSnapshot.contributors.filter(entry => entry.worker_id === workerId) : [];
    const totals = workerTokenTotals(entries);
    const complete = entries.length && entries.every(entry => entry.status === 'complete');
    const status = complete ? 'complete' : totals ? 'partial' :
      entries.some(entry => entry.status === 'pending') ? 'pending' : 'unavailable';
    node.textContent = 'Tokens: ' + (totals ? formatTokens(totals.total_tokens) : coverageLabel(status)) +
      (totals && !complete ? ' · partial' : '') + ((!connected || tokenInvalid) && tokenSnapshot ? ' · stale' : '');
    node.title = totals ? 'Input: ' + formatTokens(totals.input_tokens) + ' · Output: ' + formatTokens(totals.output_tokens) +
      ' · Cached input (included): ' + formatTokens(totals.cached_input_tokens) : 'No confirmed token total for this worker.';
  }

  function validate(data) {
    if (!data || data.schema_version !== 1 || typeof data.project_name !== 'string' ||
        !Array.isArray(data.runs) || !Array.isArray(data.workers) ||
        !(data.run === null || (data.run && typeof data.run.id === 'string' && typeof data.run.title === 'string' &&
          ['working', 'finished'].includes(data.run.status)))) throw new Error('Invalid workplace state');
    if (data.run && (!validDuration(data.run.elapsed_seconds) || !validDuration(data.run.agent_work_seconds))) {
      throw new Error('Invalid run timing');
    }
    const ids = new Set();
    for (const worker of data.workers) {
      if (!worker || typeof worker.worker_id !== 'string' || !worker.worker_id || ids.has(worker.worker_id) ||
          !roleNames.has(worker.role) || typeof worker.display_name !== 'string' ||
          !['working', 'idle'].includes(worker.state) ||
          ![null, 'never_started', 'finished', 'waiting', 'failed', 'expired', 'run_closed'].includes(worker.idle_reason) ||
          !(worker.activity === null || typeof worker.activity === 'string') ||
          !validTimestamp(worker.started_at) || !validTimestamp(worker.updated_at) ||
          !validDuration(worker.work_seconds) ||
          !Number.isFinite(worker.lease_remaining_ms) || !validExecution(worker.execution)) throw new Error('Invalid worker state');
      ids.add(worker.worker_id);
    }
    for (const run of data.runs) {
      if (!run || typeof run.id !== 'string' || typeof run.title !== 'string' ||
          !['working', 'finished'].includes(run.status)) throw new Error('Invalid run state');
    }
    return data;
  }

  function updateHeading() {
    projectName.textContent = snapshot.project_name;
    document.title = snapshot.project_name + ' · Dev team workplace';
    runTitle.textContent = snapshot.run ? snapshot.run.title : 'Waiting for a run';
    const available = snapshot.runs.map(({ id, title, status }) => ({ id, title, status }));
    if (snapshot.run && !available.some(run => run.id === snapshot.run.id)) {
      const { id, title, status } = snapshot.run;
      available.push({ id, title, status });
    }
    const signature = JSON.stringify(available);
    if (runSelect.dataset.signature !== signature) {
      runSelect.replaceChildren(...available.map(run => {
        const option = element('option', '', run.title + (run.status === 'finished' ? ' · finished' : ''));
        option.value = run.id;
        return option;
      }));
      runSelect.dataset.signature = signature;
    }
    if (selectedRun !== null) runSelect.value = selectedRun;
    runPicker.hidden = available.length <= 1;
  }

  function schedule(delay) {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(poll, delay);
  }

  async function poll() {
    if (pending) return;
    const version = generation;
    const controller = new AbortController();
    const request = { controller };
    pending = request;
    const started = performance.now();
    const timeout = setTimeout(() => controller.abort(), 4000);
    try {
      const query = selectedRun === null ? '' : '?run=' + encodeURIComponent(selectedRun);
      const response = await fetch('/api/state' + query, { signal: controller.signal, cache: 'no-store', credentials: 'same-origin' });
      if (!response.ok) throw new Error('Workplace unavailable');
      const data = validate(await response.json());
      if (version !== generation) return;
      if (selectedRun !== null && (!data.run || data.run.id !== selectedRun)) throw new Error('Run selection mismatch');
      if (selectedRun === null && data.run) selectedRun = data.run.id;
      try {
        tokenSnapshot = data.run ? validateTokens(data.token_usage) : null;
        tokenInvalid = false;
      } catch (error) {
        // Token evidence must not disable valid activity or timing from the same response.
        tokenInvalid = true;
      }
      try {
        costSnapshot = data.run ? validateCosts(data.cost_usage) : null;
        costInvalid = false;
      } catch (error) {
        costInvalid = true;
      }
      try {
        creditSnapshot = data.run ? validateCredits(data.credit_usage) : null;
        creditInvalid = false;
      } catch (error) {
        creditInvalid = true;
      }
      snapshot = data;
      // Include request time conservatively rather than extending a lease by network latency.
      receivedAt = started;
      connected = true;
      hasAttempted = true;
      updateHeading();
      render();
    } catch (error) {
      if (version !== generation) return;
      connected = false;
      hasAttempted = true;
      render();
    } finally {
      clearTimeout(timeout);
      if (pending === request) pending = null;
      schedule(version === generation ? 1000 : 0);
    }
  }

  runSelect.addEventListener('change', () => {
    selectedRun = runSelect.value;
    generation += 1;
    connected = false;
    hasAttempted = false;
    snapshot = null;
    tokenSnapshot = null;
    tokenInvalid = false;
    costSnapshot = null;
    costInvalid = false;
    creditSnapshot = null;
    creditInvalid = false;
    costDetails.open = false;
    creditDetails.open = false;
    runTitle.textContent = 'Loading selected run…';
    render();
    if (pending) pending.controller.abort();
    else schedule(0);
  });
  window.addEventListener('offline', () => {
    connected = false;
    hasAttempted = true;
    render();
    if (pending) pending.controller.abort();
  });
  window.addEventListener('online', () => { if (!pending) schedule(0); });
  // Local expiry keeps desks honest even while a request stalls or a browser resumes.
  setInterval(render, 250);
  document.addEventListener('visibilitychange', render);
  render();
  schedule(0);
}());
