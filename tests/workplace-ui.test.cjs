'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const viewerSource = fs.readFileSync(path.join(__dirname,
  '../.agents/skills/dev-team/assets/workplace/workplace.js'), 'utf8');
const expectedRoleNames = ['Customer Rep', 'Domain Specialist', 'Architect', 'Implementer', 'QA',
  'Documentation Specialist', 'Process Reviewer', 'Evaluation Engineer'];

// These DOM methods are the small subset used by the viewer. CSS appearance,
// animation and actual browser networking remain covered by browser QA.
class FakeNode {
  constructor(tagName = null, text = '') {
    this.tagName = tagName;
    this.childNodes = [];
    this.parentNode = null;
    this.dataset = {};
    this.attributes = {};
    this.listeners = new Map();
    this.className = '';
    this.hidden = false;
    this.value = '';
    this.text = text;
  }

  get children() { return this.childNodes.filter(node => node.tagName !== null); }
  get textContent() { return this.text + this.childNodes.map(node => node.textContent).join(''); }
  set textContent(value) {
    for (const node of this.childNodes) node.parentNode = null;
    this.childNodes = [];
    this.text = String(value);
  }

  append(...nodes) {
    for (const node of nodes) {
      node.remove();
      node.parentNode = this;
      this.childNodes.push(node);
    }
  }

  insertBefore(node, reference) {
    if (node === reference) return;
    node.remove();
    const index = reference === null ? this.childNodes.length : this.childNodes.indexOf(reference);
    assert.ok(index >= 0, 'insertBefore reference belongs to its parent');
    node.parentNode = this;
    this.childNodes.splice(index, 0, node);
  }

  remove() {
    if (!this.parentNode) return;
    const siblings = this.parentNode.childNodes;
    siblings.splice(siblings.indexOf(this), 1);
    this.parentNode = null;
  }

  replaceChildren(...nodes) {
    this.textContent = '';
    this.append(...nodes);
  }

  setAttribute(name, value) { this.attributes[name] = String(value); }
  addEventListener(name, callback) { this.listeners.set(name, callback); }
  dispatch(name) { this.listeners.get(name)?.(); }
}

function descendants(node) {
  return node.children.flatMap(child => [child, ...descendants(child)]);
}

function part(node, className) {
  const match = descendants(node).find(child => child.className.split(' ').includes(className));
  assert.ok(match, 'desk contains ' + className);
  return match;
}

function reportTime(desk) {
  return descendants(desk).find(node => node.tagName === 'time');
}

function createViewer(search = '') {
  const nodes = new Map();
  const get = id => {
    if (!nodes.has(id)) nodes.set(id, new FakeNode('div'));
    return nodes.get(id);
  };
  const window = new FakeNode();
  window.location = { search };
  const document = new FakeNode();
  document.getElementById = get;
  document.createElement = tag => new FakeNode(tag);
  document.createTextNode = text => new FakeNode(null, text);
  const timeouts = new Map();
  const intervals = [];
  const replies = [];
  const requests = [];
  let now = 0;
  let timerId = 0;
  let unexpectedRequests = 0;

  const context = {
    window, document, URL, URLSearchParams, AbortController,
    performance: { now: () => now },
    setTimeout(callback, delay) {
      const id = ++timerId;
      timeouts.set(id, { callback, due: now + delay });
      return id;
    },
    clearTimeout: id => timeouts.delete(id),
    setInterval: callback => intervals.push(callback),
    async fetch(url, options) {
      requests.push({ url, options });
      if (!replies.length) {
        unexpectedRequests += 1;
        throw new Error('Test did not supply a response');
      }
      const reply = replies.shift();
      if (reply instanceof Error) throw reply;
      return { ok: true, json: async () => structuredClone(reply) };
    }
  };
  vm.runInNewContext(viewerSource, context, { filename: 'workplace.js' });

  return {
    get,
    requests,
    get desks() { return get('office-workers').children; },
    desk(id) {
      const desk = this.desks.find(node => node.dataset.workerId === id);
      assert.ok(desk, 'worker has its own desk: ' + id);
      return desk;
    },
    async poll(reply) {
      replies.push(reply);
      const next = [...timeouts.entries()].sort((a, b) => a[1].due - b[1].due)[0];
      assert.ok(next, 'viewer scheduled its next request');
      timeouts.delete(next[0]);
      now = Math.max(now, next[1].due);
      await next[1].callback();
      assert.equal(unexpectedRequests, 0);
      assert.equal(replies.length, 0, 'scheduled callback fetched the supplied response');
    },
    advanceLocalClock(milliseconds) {
      // Deliberately leave request timers pending, as with stalled polling.
      now += milliseconds;
      for (const callback of intervals) callback();
    },
    goOffline() { window.dispatch('offline'); }
  };
}

const timestamp = '2026-12-08T16:00:00Z';
const nextTimestamp = '2026-12-08T16:01:00Z';
const currentRun = { id: 'run-one', title: 'Actual task', status: 'working' };

function timedRun(overrides = {}) {
  return { ...currentRun, created_at: timestamp, finished_at: null,
    elapsed_seconds: 600, agent_work_seconds: 420, ...overrides };
}

function worker(id = 'worker-one', overrides = {}) {
  return {
    worker_id: id, role: 'dev-team-qa', display_name: id,
    state: 'working', idle_reason: null, activity: 'Checking the agreed examples',
    started_at: timestamp, updated_at: timestamp, lease_remaining_ms: 120000,
    ...overrides
  };
}

function state(workers = [], overrides = {}) {
  return {
    schema_version: 1, project_id: 'project-one', project_name: 'Actual project',
    server_time: timestamp, lease_seconds: 120,
    run: currentRun, runs: [currentRun], workers,
    ...overrides
  };
}

function assertAsleep(desk) {
  assert.equal(desk.dataset.state, 'idle');
  assert.equal(part(desk, 'bubble').hidden, true);
  assert.equal(part(desk, 'bubble').textContent, '');
}

test('all role desks sleep before reports and when there are no runs', async () => {
  const viewer = createViewer();
  assert.equal(viewer.desks.length, expectedRoleNames.length);
  assert.deepEqual(viewer.desks.map(desk => part(desk, 'role').textContent), expectedRoleNames);
  viewer.desks.forEach(assertAsleep);
  await viewer.poll(state([], { run: null, runs: [] }));
  assert.equal(viewer.desks.length, expectedRoleNames.length);
  viewer.desks.forEach(desk => {
    assertAsleep(desk);
    assert.equal(reportTime(desk), undefined);
    assert.equal(part(desk, 'report-time').textContent, 'No report yet');
  });
  assert.equal(viewer.get('empty-state').hidden, false);
});

test('the documentation specialist displays real activity and sleeps without a bubble after completion', async () => {
  const viewer = createViewer();
  const activity = 'Updating the removed-option migration guide';
  await viewer.poll(state([worker('docs-one', { role: 'dev-team-documentation-specialist', activity })]));
  const desk = viewer.desk('docs-one');
  assert.equal(part(desk, 'role').textContent, 'Documentation Specialist');
  assert.equal(desk.dataset.state, 'working');
  assert.equal(part(desk, 'bubble').hidden, false);
  assert.equal(part(desk, 'bubble-copy').textContent, activity);
  assert.equal(viewer.desks.length, expectedRoleNames.length);
  await viewer.poll(state([worker('docs-one', {
    role: 'dev-team-documentation-specialist', state: 'idle', idle_reason: 'finished',
    activity: null, lease_remaining_ms: 0
  })]));
  assert.equal(viewer.desk('docs-one'), desk);
  assertAsleep(desk);
});

test('working activity is literal text and polling preserves desk and report time', async () => {
  const viewer = createViewer();
  const activity = 'Checking <script>alert(1)</script> and <b>literal</b> text';
  await viewer.poll(state([worker('worker-one', { activity })]));
  const desk = viewer.desk('worker-one');
  const time = reportTime(desk);
  assert.equal(desk.dataset.state, 'working');
  assert.equal(part(desk, 'bubble').hidden, false);
  assert.equal(part(desk, 'bubble-copy').textContent, activity);
  assert.equal(part(desk, 'bubble-copy').children.length, 0);
  assert.equal(time.dateTime, timestamp);
  await viewer.poll(state([worker('worker-one', { activity })], { server_time: nextTimestamp }));
  assert.equal(viewer.desk('worker-one'), desk);
  assert.equal(reportTime(desk), time);
  assert.equal(time.dateTime, timestamp);
  assert.equal(viewer.requests[0].url, '/api/state');
  assert.equal(viewer.requests[1].url, '/api/state?run=run-one');
});

test('every reported idle reason removes the previously visible activity bubble', async t => {
  for (const reason of ['never_started', 'finished', 'waiting', 'failed', 'expired', 'run_closed']) {
    await t.test(reason, async () => {
      const viewer = createViewer();
      await viewer.poll(state([worker()]));
      const desk = viewer.desk('worker-one');
      await viewer.poll(state([worker('worker-one', {
        state: 'idle', idle_reason: reason, activity: null, lease_remaining_ms: 0
      })]));
      assert.equal(viewer.desk('worker-one'), desk);
      assertAsleep(desk);
      assert.equal(reportTime(desk).dateTime, timestamp);
    });
  }
});

test('a fresh assignment changing QA to Architect updates the reused desk label', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker()]));
  const desk = viewer.desk('worker-one');
  assert.equal(part(desk, 'role').textContent, 'QA');
  await viewer.poll(state([worker('worker-one', {
    role: 'dev-team-architect', activity: 'Planning the new assignment',
    started_at: nextTimestamp, updated_at: nextTimestamp
  })]));
  assert.equal(viewer.desk('worker-one'), desk);
  assert.equal(part(desk, 'role').textContent, 'Architect');
  assert.equal(desk.dataset.state, 'working');
  assert.equal(part(desk, 'bubble-copy').textContent, 'Planning the new assignment');
  assert.equal(reportTime(desk).dateTime, nextTimestamp);
  assert.equal(viewer.desks.length, expectedRoleNames.length);
  const qaDesks = viewer.desks.filter(node => part(node, 'role').textContent === 'QA');
  assert.equal(qaDesks.length, 1);
  assertAsleep(qaDesks[0]);
});

test('two workers sharing a role retain distinct desks and independent states', async () => {
  const viewer = createViewer();
  await viewer.poll(state([
    worker('qa-one', { activity: 'Testing the normal case' }),
    worker('qa-two', { activity: 'Testing the boundary case' })
  ]));
  const first = viewer.desk('qa-one');
  const second = viewer.desk('qa-two');
  assert.notEqual(first, second);
  assert.equal(viewer.desks.length, expectedRoleNames.length + 1);
  assert.equal(part(first, 'role').textContent, 'QA');
  assert.equal(part(second, 'role').textContent, 'QA');
  assert.equal(part(first, 'bubble-copy').textContent, 'Testing the normal case');
  assert.equal(part(second, 'bubble-copy').textContent, 'Testing the boundary case');
  await viewer.poll(state([
    worker('qa-one', { state: 'idle', idle_reason: 'finished', activity: null, lease_remaining_ms: 0 }),
    worker('qa-two', { activity: 'Still checking boundaries' })
  ]));
  assert.equal(viewer.desk('qa-one'), first);
  assert.equal(viewer.desk('qa-two'), second);
  assertAsleep(first);
  assert.equal(second.dataset.state, 'working');
  assert.equal(part(second, 'bubble').hidden, false);
});

test('a lease expires locally without receiving another server response', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('worker-one', { lease_remaining_ms: 1000 })]));
  const desk = viewer.desk('worker-one');
  viewer.advanceLocalClock(1001);
  assertAsleep(desk);
  assert.match(viewer.get('connection').textContent, /report expired/);
  assert.equal(reportTime(desk).dateTime, timestamp);
});

test('network failures sleep desks, preserve timestamps and reconnect automatically', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker()]));
  const desk = viewer.desk('worker-one');
  const time = reportTime(desk);
  await viewer.poll(new Error('Connection refused'));
  assertAsleep(desk);
  assert.match(viewer.get('connection').textContent, /Connection lost/);
  assert.equal(reportTime(desk), time);
  assert.equal(time.dateTime, timestamp);
  await viewer.poll(state([worker()]));
  assert.equal(viewer.desk('worker-one'), desk);
  assert.equal(desk.dataset.state, 'working');
  assert.equal(part(desk, 'bubble').hidden, false);
  viewer.goOffline();
  assertAsleep(desk);
});

test('an explicitly selected run rejects null and mismatched responses', async t => {
  for (const run of [null, { id: 'different', title: 'Different task', status: 'working' }]) {
    await t.test(run === null ? 'missing selected run' : 'wrong selected run', async () => {
      const viewer = createViewer('?run=run-one');
      await viewer.poll(state([worker()], { run, runs: run ? [run] : [] }));
      viewer.desks.forEach(assertAsleep);
      assert.match(viewer.get('connection').textContent, /Connection lost/);
      assert.equal(viewer.get('connection').dataset.connected, 'false');
      assert.equal(viewer.get('empty-state').hidden, true);
      assert.equal(viewer.requests[0].url, '/api/state?run=run-one');
    });
  }
  await t.test('matching selected run is accepted', async () => {
    const viewer = createViewer('?run=run-one');
    await viewer.poll(state([worker()]));
    assert.equal(viewer.desk('worker-one').dataset.state, 'working');
    assert.equal(viewer.get('connection').dataset.connected, 'true');
  });
});

test('a missing pinned run sleeps the previously active desk instead of switching runs', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker()]));
  const desk = viewer.desk('worker-one');
  await viewer.poll(state([], { run: null, runs: [] }));
  assert.equal(viewer.desk('worker-one'), desk);
  assertAsleep(desk);
  assert.match(viewer.get('connection').textContent, /Connection lost/);
  assert.equal(reportTime(desk).dateTime, timestamp);
});

test('duplicate worker identities fail closed instead of merging desks', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker()]));
  const desk = viewer.desk('worker-one');
  await viewer.poll(state([worker(), worker('worker-one', { role: 'dev-team-architect' })]));
  assertAsleep(desk);
  assert.equal(viewer.get('connection').dataset.connected, 'false');
  assert.equal(viewer.desks.filter(node => node.dataset.workerId === 'worker-one').length, 1);
});

test('feature totals and separate same-role worker times show authoritative reported durations', async () => {
  const viewer = createViewer();
  await viewer.poll(state([
    worker('qa-one', { work_seconds: 180 }),
    worker('qa-two', { work_seconds: 240 })
  ], { run: timedRun() }));
  assert.equal(viewer.get('run-timing').hidden, false);
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(viewer.get('combined-agent-time').textContent, '7m 0s');
  assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 3m 0s');
  assert.equal(part(viewer.desk('qa-two'), 'work-time').textContent, 'Agent time: 4m 0s');
  assert.match(viewer.get('timing-note').textContent, /parallel work counts separately/);
  viewer.advanceLocalClock(10000);
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 3m 0s');
  const pickerOption = viewer.get('run-select').children[0];
  await viewer.poll(state([worker('qa-one', { work_seconds: 181 })], {
    run: timedRun({ elapsed_seconds: 601, agent_work_seconds: 421 })
  }));
  assert.equal(viewer.get('elapsed-time').textContent, '10m 1s');
  assert.equal(viewer.get('combined-agent-time').textContent, '7m 1s');
  assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 3m 1s');
  assert.equal(viewer.get('run-select').children[0], pickerOption);
});

test('completed timing stays visible and unchanged through local time, polling and a page reload', async () => {
  const run = timedRun({ status: 'finished', finished_at: nextTimestamp,
    elapsed_seconds: 3607.9, agent_work_seconds: 7212.2 });
  const data = state([worker('qa-one', { state: 'idle', idle_reason: 'finished',
    activity: null, lease_remaining_ms: 0, work_seconds: 7212.2 })], { run });
  const viewer = createViewer();
  await viewer.poll(data);
  assert.equal(viewer.get('elapsed-time').textContent, '1h 0m 7s');
  assert.equal(viewer.get('combined-agent-time').textContent, '2h 0m 12s');
  assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 2h 0m 12s');
  assertAsleep(viewer.desk('qa-one'));
  viewer.advanceLocalClock(7200000);
  await viewer.poll(data);
  assert.equal(viewer.get('elapsed-time').textContent, '1h 0m 7s');
  const reloaded = createViewer('?run=run-one');
  await reloaded.poll(data);
  assert.equal(reloaded.get('run-timing').hidden, false);
  assert.equal(reloaded.get('combined-agent-time').textContent, '2h 0m 12s');
  assert.equal(part(reloaded.desk('qa-one'), 'work-time').textContent, 'Agent time: 2h 0m 12s');
});

test('disconnection freezes all confirmed timing and identifies it as stale until a fresh response', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one', { work_seconds: 120 })], { run: timedRun() }));
  await viewer.poll(new Error('Offline'));
  viewer.advanceLocalClock(60000);
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(viewer.get('combined-agent-time').textContent, '7m 0s');
  assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 2m 0s');
  assert.equal(viewer.get('run-timing').dataset.state, 'stale');
  assert.match(viewer.get('timing-note').textContent, /Last confirmed times · disconnected/);
  assertAsleep(viewer.desk('qa-one'));
  await viewer.poll(state([worker('qa-one', { work_seconds: 180 })], {
    run: timedRun({ elapsed_seconds: 660, agent_work_seconds: 480 })
  }));
  assert.equal(viewer.get('elapsed-time').textContent, '11m 0s');
  assert.equal(viewer.get('run-timing').dataset.state, 'current');
  assert.doesNotMatch(viewer.get('timing-note').textContent, /disconnected/);
  viewer.goOffline();
  assert.equal(viewer.get('elapsed-time').textContent, '11m 0s');
  assert.match(viewer.get('timing-note').textContent, /Last confirmed/);
});

test('changing selected runs clears old totals and worker times before loading independent values', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('shared-worker', { work_seconds: 180 })], { run: timedRun() }));
  const select = viewer.get('run-select');
  select.value = 'run-two';
  select.dispatch('change');
  assert.equal(viewer.get('run-timing').hidden, true);
  assert.equal(viewer.get('elapsed-time').textContent, 'Unavailable');
  assert.equal(viewer.get('combined-agent-time').textContent, 'Unavailable');
  assert.equal(viewer.desks.some(desk => desk.dataset.workerId === 'shared-worker'), false);
  await viewer.poll(state([worker('shared-worker', { work_seconds: 2 })], {
    run: timedRun({ id: 'run-two', title: 'Different feature', elapsed_seconds: 3, agent_work_seconds: 2 })
  }));
  assert.equal(viewer.get('elapsed-time').textContent, '3s');
  assert.equal(viewer.get('combined-agent-time').textContent, '2s');
  assert.equal(part(viewer.desk('shared-worker'), 'work-time').textContent, 'Agent time: 2s');
  assert.equal(viewer.requests.at(-1).url, '/api/state?run=run-two');
});

test('old servers and incomplete histories show unavailable timing without hiding real activity', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker()]));
  assert.equal(viewer.get('elapsed-time').textContent, 'Unavailable');
  assert.equal(viewer.get('combined-agent-time').textContent, 'Unavailable');
  assert.equal(part(viewer.desk('worker-one'), 'work-time').textContent, 'Agent time: Unavailable');
  assert.match(viewer.get('timing-note').textContent, /Restart the workplace viewer/);
  assert.equal(viewer.desk('worker-one').dataset.state, 'working');
  await viewer.poll(state([worker('worker-one', { work_seconds: null })], {
    run: timedRun({ agent_work_seconds: null })
  }));
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(viewer.get('combined-agent-time').textContent, 'Unavailable');
  assert.equal(part(viewer.desk('worker-one'), 'work-time').textContent, 'Agent time: Unavailable');
  assert.match(viewer.get('timing-note').textContent, /history is incomplete/);
  assert.equal(viewer.desk('worker-one').dataset.state, 'working');
});

test('no runs hide feature totals and unused role stations report zero agent time', async () => {
  const viewer = createViewer();
  await viewer.poll(state([], { run: null, runs: [] }));
  assert.equal(viewer.get('run-timing').hidden, true);
  viewer.desks.forEach(desk => {
    assert.equal(part(desk, 'work-time').textContent, 'Agent time: 0s');
    assertAsleep(desk);
  });
});

test('duration formatting handles seconds, minutes, hours and multi-day elapsed time', async () => {
  const viewer = createViewer();
  for (const [seconds, expected] of [[0, '0s'], [59.99, '59s'], [60, '1m 0s'],
    [3599, '59m 59s'], [3600, '1h 0m 0s'], [90061, '25h 1m 1s']]) {
    await viewer.poll(state([worker('qa-one', { work_seconds: seconds })], {
      run: timedRun({ elapsed_seconds: seconds, agent_work_seconds: seconds })
    }));
    assert.equal(viewer.get('elapsed-time').textContent, expected);
    assert.equal(viewer.get('combined-agent-time').textContent, expected);
    assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: ' + expected);
  }
});

test('invalid duration counters never replace confirmed timing', async t => {
  const invalidCases = [
    ['elapsed negative', 'elapsed_seconds', -1], ['elapsed infinite', 'elapsed_seconds', Infinity],
    ['combined NaN', 'agent_work_seconds', NaN], ['combined string', 'agent_work_seconds', '60'],
    ['worker negative', 'work_seconds', -1], ['worker infinite', 'work_seconds', Infinity],
    ['worker string', 'work_seconds', '20'], ['worker NaN', 'work_seconds', NaN]
  ];
  for (const [name, field, value] of invalidCases) {
    await t.test(name, async () => {
      const viewer = createViewer();
      await viewer.poll(state([worker('qa-one', { work_seconds: 120 })], { run: timedRun() }));
      const run = timedRun(field === 'work_seconds' ? {} : { [field]: value });
      const values = field === 'work_seconds' ? { work_seconds: value } : { work_seconds: 120 };
      await viewer.poll(state([worker('qa-one', values)], { run }));
      assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
      assert.equal(viewer.get('combined-agent-time').textContent, '7m 0s');
      assert.equal(part(viewer.desk('qa-one'), 'work-time').textContent, 'Agent time: 2m 0s');
      assert.match(viewer.get('timing-note').textContent, /Last confirmed/);
      assertAsleep(viewer.desk('qa-one'));
    });
  }
});

function tokenTotals(input = 1000, output = 300, cached = 400) {
  return { input_tokens: input, output_tokens: output, cached_input_tokens: cached, total_tokens: input + output };
}

function contributor(id = 'qa-one', overrides = {}) {
  return { worker_id: id, thread_id: 'thread-' + id, turn_id: 'turn-one', adapter: 'structured',
    status: 'complete', totals: tokenTotals(), last_sync_at: timestamp, reasons: [], ...overrides };
}

function tokenUsage(overrides = {}) {
  return { status: 'complete', totals: tokenTotals(), last_sync_at: timestamp, reasons: [],
    contributors: [contributor()], review: { signal: 'none', tokens_since_checkpoint: null, checkpoint: null },
    ...overrides };
}

test('task token summary displays exact observed counters and cached input is a subset', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one', { work_seconds: 180 })], {
    run: timedRun(), token_usage: tokenUsage()
  }));
  assert.equal(viewer.get('run-tokens').hidden, false);
  assert.equal(viewer.get('token-total').textContent, '1,300');
  assert.equal(viewer.get('token-input').textContent, '1,000');
  assert.equal(viewer.get('token-output').textContent, '300');
  assert.equal(viewer.get('token-cached').textContent, '400');
  assert.match(viewer.get('token-coverage').textContent, /Complete · 1\/1 contributor turns observed/);
  assert.equal(viewer.get('token-last-sync').dateTime, timestamp);
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').textContent, 'Tokens: 1,300');
  assert.match(part(viewer.desk('qa-one'), 'worker-tokens').title, /Cached input \(included\): 400/);
  assert.equal(viewer.get('token-review').hidden, true);
  viewer.advanceLocalClock(60000);
  assert.equal(viewer.get('token-total').textContent, '1,300');
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
});

test('partial coverage labels the known subtotal and pending, unavailable and absent API evidence stay unknown', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage({ status: 'partial',
    reasons: ['Final response pending', '<b>literal evidence</b>'], contributors: [contributor(),
      contributor('unbound', { status: 'pending', totals: null })]
  }) }));
  assert.equal(viewer.get('token-total').textContent, '1,300');
  assert.match(viewer.get('token-coverage').textContent, /Partial · observed subtotal · 1\/2/);
  assert.equal(viewer.get('token-note').textContent, 'Final response pending · <b>literal evidence</b>');
  assert.equal(viewer.get('token-note').children.length, 0);
  for (const status of ['pending', 'unavailable']) {
    await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage({ status, totals: null,
      last_sync_at: null, contributors: [contributor('qa-one', { status, totals: null, reasons: ['No final record'] })],
      reasons: ['No final record'] }) }));
    for (const id of ['token-total', 'token-input', 'token-output', 'token-cached', 'token-last-sync']) {
      assert.equal(viewer.get(id).textContent, 'Unavailable');
    }
    assert.match(viewer.get('token-coverage').textContent, new RegExp(status === 'pending' ? 'Pending' : 'Unavailable'));
    assert.match(part(viewer.desk('qa-one'), 'worker-tokens').textContent, new RegExp(status === 'pending' ? 'Pending' : 'Unavailable'));
    assert.equal(viewer.desk('qa-one').dataset.state, 'working');
  }
  await viewer.poll(state([worker('qa-one', { work_seconds: 180 })], { run: timedRun() }));
  assert.equal(viewer.get('token-total').textContent, 'Unavailable');
  assert.match(viewer.get('token-note').textContent, /Restart the workplace viewer/);
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(viewer.desk('qa-one').dataset.state, 'working');
});

test('desk tokens use worker identities, sum distinct turns once and include coordinator only in task summary', async () => {
  const viewer = createViewer();
  const first = contributor();
  await viewer.poll(state([worker('qa-one'), worker('qa-two')], { token_usage: tokenUsage({
    status: 'partial', totals: tokenTotals(1500, 500, 400), contributors: [first, { ...first },
      contributor('qa-one', { turn_id: 'turn-two', totals: tokenTotals(200, 100, 0) }),
      contributor('qa-one', { turn_id: 'turn-three', status: 'pending', totals: null }),
      contributor('qa-two', { totals: tokenTotals(0, 0, 0) }),
      contributor('coordinator', { totals: tokenTotals(300, 100, 0) })]
  }) }));
  assert.equal(viewer.get('token-total').textContent, '2,000');
  assert.match(viewer.get('token-coverage').textContent, /4\/5 contributor turns observed/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').textContent, 'Tokens: 1,600 · partial');
  assert.match(part(viewer.desk('qa-one'), 'worker-tokens').title, /Input: 1,200 · Output: 400/);
  assert.equal(part(viewer.desk('qa-two'), 'worker-tokens').textContent, 'Tokens: 0');
  assert.equal(viewer.desks.some(desk => desk.dataset.workerId === 'coordinator'), false);
  for (const desk of viewer.desks.filter(desk => !desk.dataset.workerId)) {
    assert.equal(part(desk, 'worker-tokens').hidden, true);
    assert.equal(part(desk, 'worker-tokens').textContent, '');
  }
});

test('unknown cached input remains unavailable across contributor turns while confirmed totals stay visible', async () => {
  const viewer = createViewer();
  const unknownCached = contributor('qa-one', { status: 'partial', totals: tokenTotals(1000, 300, null),
    reasons: ['Cached input was not reported'] });
  await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage({ status: 'partial',
    totals: tokenTotals(1200, 400, null), reasons: ['qa-one: Cached input was not reported'],
    contributors: [unknownCached, contributor('qa-one', { turn_id: 'turn-two', totals: tokenTotals(200, 100, 50) })]
  }) }));
  assert.equal(viewer.get('token-total').textContent, '1,600');
  assert.equal(viewer.get('token-input').textContent, '1,200');
  assert.equal(viewer.get('token-output').textContent, '400');
  assert.equal(viewer.get('token-cached').textContent, 'Unavailable');
  assert.match(viewer.get('token-coverage').textContent, /Partial · observed subtotal/);
  assert.match(viewer.get('token-note').textContent, /Cached input was not reported/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').textContent, 'Tokens: 1,600 · partial');
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').title,
    'Input: 1,200 · Output: 400 · Cached input (included): Unavailable');
  assert.equal(viewer.desk('qa-one').dataset.state, 'working');
  await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage({ totals: tokenTotals(1200, 400, 0),
    contributors: [contributor('qa-one', { totals: tokenTotals(1000, 300, 0) }),
      contributor('qa-one', { turn_id: 'turn-two', totals: tokenTotals(200, 100, 0) })]
  }) }));
  assert.equal(viewer.get('token-cached').textContent, '0');
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').title,
    'Input: 1,200 · Output: 400 · Cached input (included): 0');
});

test('only an API review-needed signal shows a review with known delta, coverage and checkpoint evidence', async () => {
  const viewer = createViewer();
  const review = { signal: 'review-needed', tokens_since_checkpoint: 0, observed_tokens_triggering_review: 1300,
    checkpoint: { outcome: 'no-progress', evidence: 'QA still fails <case-one>', handbacks: 2, created_at: timestamp } };
  await viewer.poll(state([], { token_usage: tokenUsage({ status: 'partial', review }) }));
  assert.equal(viewer.get('token-review').hidden, false);
  assert.match(viewer.get('token-review-detail').textContent, /Observed tokens triggering review: 1,300/);
  assert.match(viewer.get('token-review-detail').textContent, /Coverage: Partial · observed subtotal/);
  assert.match(viewer.get('token-review-detail').textContent, /Handbacks: 2/);
  assert.match(viewer.get('token-review-detail').textContent, /Evidence: QA still fails <case-one>/);
  assert.equal(viewer.get('token-review-detail').children.length, 0);
  for (const signal of ['none', 'insufficient-evidence']) {
    await viewer.poll(state([], { token_usage: tokenUsage({ review: { ...review, signal } }) }));
    assert.equal(viewer.get('token-review').hidden, true);
    assert.equal(viewer.get('token-review-detail').textContent, '');
  }
  await viewer.poll(state([], { token_usage: tokenUsage({ review: { ...review, observed_tokens_triggering_review: null } }) }));
  assert.match(viewer.get('token-review-detail').textContent, /Observed tokens triggering review: Unavailable/);
});

test('review alert uses the checkpoint triggering delta after the current checkpoint counter resets', async () => {
  const viewer = createViewer();
  const checkpoint = { outcome: 'no-progress', evidence: 'No verified result after correction', handbacks: 2,
    created_at: timestamp, totals: tokenTotals(), tokens_since_previous: 900 };
  const review = { signal: 'review-needed', tokens_since_checkpoint: 0,
    observed_tokens_triggering_review: 1300, checkpoint };
  await viewer.poll(state([], { token_usage: tokenUsage({ review }) }));
  assert.equal(viewer.get('token-review').hidden, false);
  assert.match(viewer.get('token-review-detail').textContent, /Observed tokens triggering review: 1,300/);
  await viewer.poll(state([], { token_usage: tokenUsage({ review: { ...review, observed_tokens_triggering_review: null } }) }));
  assert.match(viewer.get('token-review-detail').textContent, /Observed tokens triggering review: 900/);
  const legacyReview = { ...review };
  delete legacyReview.observed_tokens_triggering_review;
  await viewer.poll(state([], { token_usage: tokenUsage({ review: legacyReview }) }));
  assert.match(viewer.get('token-review-detail').textContent, /Observed tokens triggering review: 900/);
});

test('invalid token counters preserve confirmed tokens without corrupting valid timing and activity', async t => {
  const invalid = [
    { input_tokens: -1 }, { input_tokens: '1000' }, { output_tokens: Infinity },
    { output_tokens: NaN }, { cached_input_tokens: 1001 }, { cached_input_tokens: -1 },
    { total_tokens: 1700 }, { total_tokens: Number.MAX_SAFE_INTEGER + 1 }, { input_tokens: 0.5 }
  ];
  for (const values of invalid) {
    await t.test(JSON.stringify(values), async () => {
      const viewer = createViewer();
      await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage() }));
      await viewer.poll(state([worker('qa-one', { work_seconds: 181, activity: 'Checking current activity' })], {
        run: timedRun({ elapsed_seconds: 601 }), token_usage: tokenUsage({ totals: { ...tokenTotals(), ...values } })
      }));
      assert.equal(viewer.get('token-total').textContent, '1,300');
      assert.equal(viewer.get('run-tokens').dataset.state, 'stale');
      assert.match(viewer.get('token-note').textContent, /invalid token update/);
      assert.equal(viewer.get('elapsed-time').textContent, '10m 1s');
      assert.equal(part(viewer.desk('qa-one'), 'bubble-copy').textContent, 'Checking current activity');
      assert.equal(viewer.desk('qa-one').dataset.state, 'working');
    });
  }
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage({ contributors: [
    contributor('qa-one', { totals: { ...tokenTotals(), total_tokens: 99 } })] }) }));
  assert.equal(viewer.get('token-total').textContent, 'Unavailable');
  assert.equal(viewer.desk('qa-one').dataset.state, 'working');
});

test('token values freeze offline, clear on run changes and persist for completed tasks', async () => {
  const viewer = createViewer();
  const data = state([worker('qa-one')], { token_usage: tokenUsage() });
  await viewer.poll(data);
  await viewer.poll(new Error('Offline'));
  viewer.advanceLocalClock(3600000);
  assert.equal(viewer.get('token-total').textContent, '1,300');
  assert.equal(viewer.get('token-last-sync').dateTime, timestamp);
  assert.match(viewer.get('token-note').textContent, /Last confirmed tokens · disconnected/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-tokens').textContent, 'Tokens: 1,300 · stale');
  assertAsleep(viewer.desk('qa-one'));
  viewer.get('run-select').value = 'run-two';
  viewer.get('run-select').dispatch('change');
  assert.equal(viewer.get('run-tokens').hidden, true);
  assert.equal(viewer.get('token-total').textContent, 'Unavailable');
  assert.equal(viewer.get('token-last-sync').dateTime, '');
  const completed = state([worker('qa-one', { state: 'idle', idle_reason: 'finished', activity: null,
    lease_remaining_ms: 0 })], { run: timedRun({ id: 'run-two', status: 'finished', finished_at: nextTimestamp }),
    token_usage: tokenUsage({ totals: tokenTotals(2, 1, 1), contributors: [contributor('qa-one', { totals: tokenTotals(2, 1, 1) })] }) });
  await viewer.poll(completed);
  assert.equal(viewer.get('token-total').textContent, '3');
  viewer.advanceLocalClock(7200000);
  await viewer.poll(completed);
  assert.equal(viewer.get('token-total').textContent, '3');
  assertAsleep(viewer.desk('qa-one'));
  const reloaded = createViewer('?run=run-two');
  await reloaded.poll(completed);
  assert.equal(reloaded.get('token-total').textContent, '3');
  reloaded.goOffline();
  assert.equal(reloaded.get('token-total').textContent, '3');
  assert.equal(reloaded.get('run-tokens').dataset.state, 'stale');
});

test('no selected task hides token summary and leaves unused desks without invented token zeros', async () => {
  const viewer = createViewer();
  await viewer.poll(state([], { run: null, runs: [] }));
  assert.equal(viewer.get('run-tokens').hidden, true);
  viewer.desks.forEach(desk => assert.equal(part(desk, 'worker-tokens').textContent, ''));
});

function costEntry(overrides = {}) {
  return { status: 'complete', priced_subtotal_usd: '0.12', reasons: [],
    coverage: { observed_responses: 2, priced_responses: 2, priced_categories: 6, total_categories: 6 }, ...overrides };
}

function costUsage(overrides = {}) {
  return { ...costEntry(), currency: 'USD', basis: 'standard-api-equivalent',
    workers: [{ worker_id: 'qa-one', ...costEntry() }],
    quote: { source_url: 'https://developers.openai.com/api/docs/pricing.md', fetched_at: timestamp,
      source_sha256: 'a'.repeat(64), pinned_at: nextTimestamp, stale: false }, ...overrides };
}

function execution(overrides = {}) {
  return { models: ['gpt-6-luna'], reasoning_efforts: ['high'], model_source: 'observed',
    reasoning_source: 'observed', configured_model: null, configured_reasoning_effort: null, reasons: [], ...overrides };
}

function creditRow(workerId, label, overrides = {}) {
  return { worker_id: workerId, label, kind: 'agent', credit_status: 'complete', usd_status: 'complete',
    priced_subtotal_credits: '0.1', priced_subtotal_usd: '0.02', displayed_credits: '0.1', displayed_usd: '0.02',
    total_tokens: 100, execution: execution(), ...overrides };
}

function creditUsage(overrides = {}) {
  const rows = [
    creditRow('qa-one', 'qa-one', { execution: execution({ model_source: 'configured', reasoning_source: 'configured',
      models: [], reasoning_efforts: [], configured_model: 'gpt-6-luna', configured_reasoning_effort: 'high' }) }),
    creditRow('main-chat', 'Coordinator · main chat', { kind: 'coordinator', priced_subtotal_credits: '0.2',
      priced_subtotal_usd: '0.12', displayed_credits: '0.2', displayed_usd: '0.12',
      execution: execution({ models: ['gpt-6-sol'], configured_model: 'gpt-6-luna' }) }),
    creditRow('ledger-only', 'Ledger-only contributor', { kind: 'other', priced_subtotal_credits: '0.05',
      priced_subtotal_usd: '0.005', displayed_credits: '0.05', displayed_usd: '0.005',
      execution: execution({ models: ['gpt-6-luna', 'gpt-6-sol'], reasoning_efforts: ['high', 'medium'],
        model_source: 'mixed', reasoning_source: 'mixed' }) })
  ];
  return { unit: 'credits', basis: 'codex-standard-credit-equivalent', status: 'complete',
    priced_subtotal_credits: '0.350001', reasons: [], coverage: { observed_responses: 3, priced_responses: 3 },
    workers: [{ worker_id: 'qa-one', status: 'complete', priced_subtotal_credits: '0.1', reasons: [], coverage: {} }],
    quote: { source_url: 'https://learn.chatgpt.com/docs/pricing.md',
      fetched_at: timestamp, pinned_at: nextTimestamp, source_sha256: 'b'.repeat(64), stale: false },
    reconciliation: { precision: 6, precision_usd: 6, displayed_total_credits: '0.350001', displayed_total_usd: '0.145833',
      displayed_rounding_credits: '0.000001', displayed_rounding_usd: '0.000833', rows,
      unknown_credit_contributors: 0, unknown_usd_contributors: 0 }, ...overrides };
}

test('credits are primary, API dollars stay secondary, and worker desks use server aggregates', async () => {
  const html = fs.readFileSync(path.join(__dirname,
    '../.agents/skills/dev-team/assets/workplace/index.html'), 'utf8');
  const css = fs.readFileSync(path.join(__dirname,
    '../.agents/skills/dev-team/assets/workplace/workplace.css'), 'utf8');
  assert.ok(html.indexOf('id="run-cost"') < html.indexOf('id="run-timing"'));
  assert.ok(html.indexOf('id="run-cost"') < html.indexOf('id="run-tokens"'));
  assert.match(html, /Estimated credits · Standard rates <strong>ESTIMATE/);
  assert.match(html, /not an actual account debit/);
  assert.match(html, /Secondary · Standard API-equivalent USD estimate/);
  assert.match(html, /Cached input is reused context, already included in input tokens/);
  assert.match(css, /\.cost-total[^}]*font-size: 30px/);
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one'), worker('qa-two')], { run: timedRun(), token_usage: tokenUsage(),
    cost_usage: costUsage({ priced_subtotal_usd: '1.25', workers: [
      { worker_id: 'qa-one', ...costEntry({ priced_subtotal_usd: '0.12' }) },
      { worker_id: 'qa-two', ...costEntry({ priced_subtotal_usd: '0.34' }) }
    ] }) }));
  assert.equal(viewer.get('cost-total').textContent, '$1.25', 'task total is not a sum recalculated from visible workers');
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.12 est.');
  assert.equal(part(viewer.desk('qa-two'), 'worker-cost').textContent, '-$0.34 est.');
  assert.match(viewer.get('cost-coverage').textContent, /Complete · 2\/2 responses with priced categories · 6\/6 categories/);
  assert.equal(viewer.get('token-total').textContent, '1,300');
  viewer.desks.filter(desk => !desk.dataset.workerId).forEach(desk => {
    assert.equal(part(desk, 'worker-cost').hidden, true);
    assert.equal(part(desk, 'worker-cost').textContent, '');
  });
});

test('reconciliation includes hidden coordinator and ledger contributors, metadata evidence, and signed precision adjustment', async () => {
  const viewer = createViewer();
  const credits = creditUsage();
  await viewer.poll(state([worker('qa-one', { state: 'idle', idle_reason: 'finished', activity: null,
    lease_remaining_ms: 0 })], { credit_usage: credits,
    cost_usage: costUsage({ priced_subtotal_usd: '0.145833', workers: [
      { worker_id: 'qa-one', ...costEntry({ priced_subtotal_usd: '0.02' }) },
      { worker_id: 'main-chat', ...costEntry({ priced_subtotal_usd: '0.12' }) }
    ] }) }));
  assert.equal(viewer.get('credit-total').textContent, '0.350001');
  assert.equal(viewer.get('credit-provenance').children[0].href, 'https://learn.chatgpt.com/docs/pricing.md');
  assert.equal(viewer.get('cost-total').textContent, '$0.145833');
  assert.equal(viewer.get('credit-rows').children.length, 4);
  const labels = viewer.get('credit-rows').children.map(row => row.children[0].textContent);
  assert.deepEqual(labels, ['qa-one', 'Coordinator · main chat', 'Ledger-only contributor', 'Rounding adjustment']);
  const coordinator = viewer.get('credit-rows').children[1];
  assert.equal(coordinator.children[1].textContent, 'gpt-6-sol · observed', 'actual Sol stays distinct from configured Luna');
  assert.match(coordinator.children[2].textContent, /high · observed/);
  assert.equal(viewer.get('credit-rows').children[2].children[1].textContent,
    'Mixed · gpt-6-luna, gpt-6-sol');
  assert.equal(viewer.get('credit-rows').children[3].children[3].textContent, '0.000001');
  assert.equal(viewer.get('credit-rows').children[3].children[4].textContent, '0.000833');
  assert.match(part(viewer.desk('qa-one'), 'worker-execution').textContent, /Configured · gpt-6-luna/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-credits').textContent, '−0.1 est. credits');
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '−$0.02 est.');
  assert.equal(viewer.desks.length, expectedRoleNames.length);
  viewer.desks.forEach(assertAsleep);
});

test('unknown credit contributors remain unknown and credit and USD coverage are independent', async () => {
  const viewer = createViewer();
  const unknown = creditRow('unresolved', 'Unresolved contributor', { kind: 'other', credit_status: 'partial',
    usd_status: 'unavailable', priced_subtotal_credits: null, priced_subtotal_usd: null,
    displayed_credits: null, displayed_usd: null, total_tokens: null,
    execution: execution({ models: [], reasoning_efforts: [], model_source: 'unavailable',
      reasoning_source: 'unavailable', reasons: ['No execution metadata'] }) });
  const knownPartial = creditRow('partial-one', 'Partially priced contributor', { credit_status: 'partial',
    usd_status: 'partial', priced_subtotal_credits: '0.003', priced_subtotal_usd: '0.0005',
    displayed_credits: '0.003', displayed_usd: '0.0005' });
  const knownWithUnknownWork = execution({ models: ['gpt-6-luna'], reasoning_efforts: ['high'],
    reasons: ['Model unknown for some recorded work'] });
  const baseReconciliation = creditUsage().reconciliation;
  baseReconciliation.rows[0].execution = knownWithUnknownWork;
  const credits = creditUsage({ status: 'partial', priced_subtotal_credits: '0.353001',
    reconciliation: { ...baseReconciliation, displayed_total_credits: '0.353001',
      rows: [...baseReconciliation.rows, knownPartial, unknown],
      unknown_credit_contributors: 1, unknown_usd_contributors: 1 } });
  const partialUSD = costUsage({ status: 'partial', priced_subtotal_usd: '0.145833', workers: [
    { worker_id: 'qa-one', ...costEntry({ priced_subtotal_usd: '0.02' }) },
    { worker_id: 'main-chat', ...costEntry({ priced_subtotal_usd: '0.12' }) }
  ] });
  await viewer.poll(state([worker('qa-one', { execution: knownWithUnknownWork })], { credit_usage: credits, cost_usage: partialUSD }));
  assert.equal(viewer.get('credit-total').textContent, '0.353001');
  assert.match(viewer.get('credit-coverage').textContent, /1 contributor\(s\) unresolved/);
  assert.match(viewer.get('cost-coverage').textContent, /^Partial · displayed USD subtotal/);
  assert.equal(viewer.get('credit-rows').children[3].children[3].textContent, '0.003 · partial subtotal');
  assert.equal(viewer.get('credit-rows').children[3].children[4].textContent, '0.0005 · partial subtotal');
  assert.match(viewer.get('credit-rows').children[4].children[3].textContent, /Unknown/);
  assert.match(viewer.get('credit-rows').children[4].children[4].textContent, /Unknown/);
  assert.match(viewer.get('credit-rows').children[0].children[1].textContent, /partial evidence/);
  assert.match(part(viewer.desk('qa-one'), 'worker-execution').textContent, /partial evidence/);
  assert.doesNotMatch(viewer.get('credit-rows').textContent, /NaN|undefined/);
});

test('confirmed credits survive invalid updates and disconnection, then clear on run selection', async () => {
  const viewer = createViewer();
  const confirmed = creditUsage();
  await viewer.poll(state([worker('qa-one')], { credit_usage: confirmed, cost_usage: costUsage() }));
  const invalid = creditUsage({ reconciliation: { ...creditUsage().reconciliation,
    displayed_total_credits: '-0.1' } });
  await viewer.poll(state([worker('qa-one', { activity: 'Still active' })], { credit_usage: invalid,
    cost_usage: costUsage({ priced_subtotal_usd: '9.99' }) }));
  assert.equal(viewer.get('credit-total').textContent, '0.350001');
  assert.match(viewer.get('credit-note').textContent, /invalid update/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-credits').textContent, '−0.1 est. credits · stale');
  viewer.goOffline();
  assert.equal(viewer.get('credit-total').textContent, '0.350001');
  assert.match(viewer.get('credit-note').textContent, /disconnected/);
  viewer.get('run-select').value = 'run-two';
  viewer.get('run-select').dispatch('change');
  assert.equal(viewer.get('run-credits').hidden, true);
  assert.equal(viewer.get('credit-total').textContent, 'Unavailable');
  const second = state([worker('qa-one')], { run: timedRun({ id: 'run-two', status: 'finished' }),
    credit_usage: creditUsage({ reconciliation: { ...creditUsage().reconciliation, displayed_total_credits: '7.89' } }),
    cost_usage: costUsage({ priced_subtotal_usd: '1.23' }) });
  await viewer.poll(second);
  assert.equal(viewer.get('credit-total').textContent, '7.89');
});

test('partial dollars are a priced subtotal, unknown workers never get fake zero dollars, and tiny costs remain positive', async () => {
  const viewer = createViewer();
  const partial = costEntry({ status: 'partial', priced_subtotal_usd: '0.0000000000123',
    coverage: { observed_responses: 3, priced_responses: 1, priced_categories: 2, total_categories: 9 },
    reasons: ['Unknown model <literal>'] });
  await viewer.poll(state([worker('qa-one'), worker('qa-two'), worker('qa-three')], {
    cost_usage: costUsage({ ...partial, workers: [{ worker_id: 'qa-one', ...partial },
      { worker_id: 'qa-two', ...costEntry({ status: 'unavailable', priced_subtotal_usd: null }) }] })
  }));
  assert.equal(viewer.get('cost-total').textContent, '$0.0000000000123');
  assert.match(viewer.get('cost-coverage').textContent, /Partial · priced subtotal · 1\/3/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.0000000000123 est. · partial subtotal');
  assert.equal(part(viewer.desk('qa-two'), 'worker-cost').textContent, 'Unavailable');
  assert.equal(part(viewer.desk('qa-three'), 'worker-cost').textContent, 'Unavailable');
  assert.equal(viewer.get('cost-reasons').textContent, 'Unknown model <literal>');
  assert.equal(viewer.get('cost-reasons').children.length, 0);
  assert.doesNotMatch(viewer.get('cost-note').textContent, /Unknown model/);
  await viewer.poll(state([worker('qa-one')], { cost_usage: costUsage({ priced_subtotal_usd: '0',
    workers: [{ worker_id: 'qa-one', ...costEntry({ priced_subtotal_usd: '0' }) }] }) }));
  assert.equal(viewer.get('cost-total').textContent, '$0.00', 'confirmed zero remains distinct from unavailable');
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.00 est.');
});

test('pricing provenance, pinned time and stale validated cache are visible with safe literal text', async () => {
  const html = fs.readFileSync(path.join(__dirname,
    '../.agents/skills/dev-team/assets/workplace/index.html'), 'utf8');
  const details = html.match(/<details\b[^>]*id="cost-details"[^>]*>([\s\S]*?)<\/details>/);
  assert.ok(details, 'pricing details use native accessible disclosure');
  assert.doesNotMatch(details[0].split('>')[0], /\bopen\b/, 'pricing details start collapsed');
  assert.match(details[1], /<summary>Pricing details<\/summary>/);
  assert.match(details[1], /id="cost-reasons"/);
  assert.match(details[1], /id="cost-provenance"/);
  const viewer = createViewer();
  const usage = costUsage();
  usage.quote.stale = true;
  usage.quote.refresh_error = 'Network <offline>';
  await viewer.poll(state([worker('qa-one')], { cost_usage: usage }));
  const provenance = viewer.get('cost-provenance');
  const link = provenance.children.find(node => node.tagName === 'a');
  assert.equal(link.href, usage.quote.source_url);
  assert.equal(link.rel, 'noopener noreferrer');
  assert.equal(provenance.children.find(node => node.tagName === 'time').dateTime, timestamp);
  assert.match(provenance.textContent, /Pinned 2026-12-08T16:01:00Z/);
  assert.ok(provenance.textContent.includes(usage.quote.source_sha256));
  assert.match(provenance.textContent, /Stale rates: using the last validated pricing snapshot/);
  assert.match(provenance.textContent, /Refresh: Network <offline>/);
  assert.equal(provenance.children.length, 2);
  assert.equal(viewer.get('cost-details').hidden, false);
  assert.equal(viewer.get('cost-source').children.find(node => node.tagName === 'a').href, usage.quote.source_url);
  assert.equal(viewer.get('cost-source').children.find(node => node.tagName === 'time').dateTime, timestamp);
  assert.doesNotMatch(viewer.get('cost-source').textContent, /Pinned|SHA256|Network/);
  assert.doesNotMatch(viewer.get('cost-note').textContent, /SHA256|Network <offline>/);
  assert.equal(viewer.get('run-cost').dataset.state, 'stale');
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.12 est. · stale');
});

test('missing cache-write TTL retains its partial subtotal without claiming a fully priced response', async () => {
  const viewer = createViewer();
  const missingTTL = costEntry({ status: 'partial', priced_subtotal_usd: '0.0034',
    coverage: { observed_responses: 1, priced_responses: 1, priced_categories: 3, total_categories: 5 },
    reasons: ['cache_write_tokens_details: missing ttl_30m_tokens and ttl_12h_tokens'] });
  const usage = costUsage({ ...missingTTL, workers: [{ worker_id: 'qa-one', ...missingTTL }] });
  await viewer.poll(state([worker('qa-one')], { cost_usage: usage }));
  assert.equal(viewer.get('cost-total').textContent, '$0.0034');
  assert.equal(viewer.get('cost-coverage').textContent,
    'Partial · priced subtotal · 1/1 responses with priced categories · 3/5 categories priced');
  assert.doesNotMatch(viewer.get('cost-coverage').textContent, /fully priced/);
  assert.doesNotMatch(part(viewer.desk('qa-one'), 'worker-cost').title, /fully priced/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.0034 est. · partial subtotal');
  assert.doesNotMatch(viewer.get('cost-note').textContent, /cache_write_tokens_details|ttl_/);
  assert.match(viewer.get('cost-reasons').textContent, /cache_write_tokens_details/);
  await viewer.poll(state([worker('qa-one')], { cost_usage: { ...usage,
    coverage: { ...missingTTL.coverage, unresolved_sources: 2 } } }));
  assert.equal(viewer.get('cost-coverage').textContent,
    'Partial · priced subtotal · 1/1 responses with priced categories · 3/5 categories priced · 2 additional sources unavailable');
  assert.equal(viewer.get('cost-total').textContent, '$0.0034');
  await viewer.poll(state([worker('qa-one')], { cost_usage: { ...usage,
    coverage: { ...missingTTL.coverage, unresolved_sources: 1 } } }));
  assert.match(viewer.get('cost-coverage').textContent, /1 additional source unavailable$/);
});

test('pending and old API costs stay unknown without deriving prices from models or token totals', async () => {
  const viewer = createViewer();
  for (const status of ['pending', 'unavailable']) {
    const unknown = costEntry({ status, priced_subtotal_usd: null,
      coverage: { observed_responses: 0, priced_responses: 0, priced_categories: 0, total_categories: 0 } });
    await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage(), cost_usage: costUsage({ ...unknown,
      quote: null, workers: [{ worker_id: 'qa-one', ...unknown }] }) }));
    assert.equal(viewer.get('cost-total').textContent, 'Unavailable');
    assert.match(viewer.get('cost-coverage').textContent, new RegExp(status === 'pending' ? 'Pending' : 'Unavailable'));
    assert.equal(viewer.get('cost-provenance').textContent, '');
  }
  await viewer.poll(state([worker('qa-one')], { run: timedRun(), token_usage: tokenUsage({
    model: 'gpt-6.2-sol', contributors: [contributor('qa-one', { model: 'gpt-6.2-sol' })]
  }) }));
  assert.equal(viewer.get('cost-total').textContent, 'Unavailable');
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, 'Unavailable');
  assert.equal(viewer.get('elapsed-time').textContent, '10m 0s');
  assert.equal(viewer.get('token-total').textContent, '1,300');
  assert.doesNotMatch(viewer.get('run-cost').textContent, /undefined|NaN/);
});

test('invalid cost payloads preserve confirmed dollars and do not corrupt timing, tokens or activity', async t => {
  const cases = [
    ...['-1', 'NaN', 'Infinity', '1e2', '', ' 0.12', '0x12', '1' + '0'.repeat(400), 0.12, NaN, Infinity]
      .map(value => ({ priced_subtotal_usd: value })),
    { currency: 'EUR' }, { basis: 'subscription-charge' },
    { coverage: { ...costEntry().coverage, unresolved_sources: -1 } },
    { quote: { ...costUsage().quote, source_url: 'javascript:alert(1)' } },
    { quote: { ...costUsage().quote, source_url: 'https://developers.openai.com.evil.test/pricing' } },
    { quote: { ...costUsage().quote, source_url: 'https://user:secret@developers.openai.com/pricing' } },
    { quote: { ...costUsage().quote, source_sha256: 'unverified' } },
    { quote: null }, { workers: [{ worker_id: 'qa-one', ...costEntry({ priced_subtotal_usd: '-0.1' }) }] }
  ];
  for (const [index, invalid] of cases.entries()) {
    await t.test('invalid cost ' + index, async () => {
      const viewer = createViewer();
      await viewer.poll(state([worker('qa-one')], { cost_usage: costUsage() }));
      await viewer.poll(state([worker('qa-one', { work_seconds: 181, activity: 'Current observed work' })], {
        run: timedRun({ elapsed_seconds: 601 }), token_usage: tokenUsage(), cost_usage: costUsage(invalid)
      }));
      assert.equal(viewer.get('cost-total').textContent, '$0.12');
      assert.equal(viewer.get('run-cost').dataset.state, 'stale');
      assert.match(viewer.get('cost-note').textContent, /invalid cost update/);
      assert.equal(viewer.get('token-total').textContent, '1,300');
      assert.equal(viewer.get('elapsed-time').textContent, '10m 1s');
      assert.equal(part(viewer.desk('qa-one'), 'bubble-copy').textContent, 'Current observed work');
      assert.equal(viewer.desk('qa-one').dataset.state, 'working');
    });
  }
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one')], { token_usage: tokenUsage(), cost_usage: costUsage({ currency: 'EUR' }) }));
  assert.equal(viewer.get('cost-total').textContent, 'Unavailable');
  assert.equal(viewer.get('token-total').textContent, '1,300');
});

test('confirmed dollars freeze offline, clear on selection and survive completed-run polling and reload', async () => {
  const viewer = createViewer();
  await viewer.poll(state([worker('qa-one')], { cost_usage: costUsage() }));
  viewer.goOffline();
  viewer.advanceLocalClock(3600000);
  assert.equal(viewer.get('cost-total').textContent, '$0.12');
  assert.match(viewer.get('cost-note').textContent, /Last confirmed estimate · disconnected/);
  assert.equal(part(viewer.desk('qa-one'), 'worker-cost').textContent, '-$0.12 est. · stale');
  viewer.get('run-select').value = 'run-two';
  viewer.get('run-select').dispatch('change');
  assert.equal(viewer.get('run-cost').hidden, true);
  assert.equal(viewer.get('cost-total').textContent, 'Unavailable');
  assert.equal(viewer.get('cost-provenance').textContent, '');
  assert.equal(viewer.get('cost-source').textContent, '');
  assert.equal(viewer.get('cost-reasons').textContent, '');
  assert.equal(viewer.get('cost-details').open, false);
  const completed = state([worker('qa-one', { state: 'idle', idle_reason: 'finished', activity: null,
    lease_remaining_ms: 0 })], { run: timedRun({ id: 'run-two', status: 'finished' }), cost_usage: costUsage({ priced_subtotal_usd: '7.89' }) });
  await viewer.poll(completed);
  viewer.advanceLocalClock(7200000);
  await viewer.poll(completed);
  assert.equal(viewer.get('cost-total').textContent, '$7.89');
  assertAsleep(viewer.desk('qa-one'));
  const reloaded = createViewer('?run=run-two');
  await reloaded.poll(completed);
  assert.equal(reloaded.get('cost-total').textContent, '$7.89');
  await reloaded.poll(new Error('Offline'));
  assert.equal(reloaded.get('cost-total').textContent, '$7.89');
  assert.equal(reloaded.get('run-cost').dataset.state, 'stale');
});
