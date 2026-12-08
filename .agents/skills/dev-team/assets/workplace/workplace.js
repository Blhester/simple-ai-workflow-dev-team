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
  const connection = document.getElementById('connection');
  const emptyState = document.getElementById('empty-state');
  const stations = new Map();
  const timestampFormat = new Intl.DateTimeFormat(undefined, {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
  let selectedRun = new URLSearchParams(window.location.search).get('run');
  let snapshot = null;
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
    station.append(bubbleSpace, actor, role, name, status, workTime, reported);
    return { station, bubble, copy, role, name, status, workTime, reported, reportedValue: undefined };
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
    renderTiming();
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
          !Number.isFinite(worker.lease_remaining_ms)) throw new Error('Invalid worker state');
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
