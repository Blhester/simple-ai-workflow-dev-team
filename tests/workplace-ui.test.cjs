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
    window, document, URLSearchParams, AbortController,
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
