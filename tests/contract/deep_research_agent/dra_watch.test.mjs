// Contract tests of deep-research-agent, Seam 6: createResearchWatch of conversation.js (slice tester).
// Written from the contract, not the code. fetch, setInterval and clearInterval are doubles driven by the test:
// a tick is the interval's callback called by the test. The watch is started by createResearchWatch itself, or,
// when it returns an object with start(), by that start().
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const { createResearchWatch } = require(path.resolve(here, "../../../src/thinkhow/web/static/conversation.js"));

const URL_ = "/topics/alice-1/t-0123456789ab/research";
const realSetTimeout = globalThis.setTimeout;
async function flush(n = 30) {
  for (let i = 0; i < n; i++) await new Promise((r) => realSetTimeout(r, 0));
}

function harness({ answers = [], idle = true, hang = false } = {}) {
  const h = { fetches: [], reloads: 0, hides: 0, intervals: [], cleared: [], idle, answers: [...answers] };
  h.fetch = (url, opts) => {
    h.fetches.push(url);
    if (hang) return new Promise(() => {});
    const body = h.answers.length > 1 ? h.answers.shift() : h.answers[0];
    return Promise.resolve({ ok: true, status: 200, json: async () => body });
  };
  h.setInterval = (fn, ms) => {
    h.intervals.push({ fn, ms });
    return 41;
  };
  h.clearInterval = (id) => h.cleared.push(id);
  h.deps = {
    fetch: (...a) => h.fetch(...a),
    url: URL_,
    idle: () => h.idle,
    reload: () => {
      h.reloads += 1;
    },
    hide: () => {
      h.hides += 1;
    },
    setInterval: (...a) => h.setInterval(...a),
    clearInterval: (...a) => h.clearInterval(...a),
  };
  h.start = async () => {
    const w = createResearchWatch(h.deps);
    if (h.fetches.length === 0 && w && typeof w.start === "function") w.start();
    await flush();
  };
  h.tick = async () => {
    assert.equal(h.intervals.length, 1, "one interval");
    h.intervals[0].fn();
    await flush();
  };
  h.stopped = () => h.cleared.includes(41);
  return h;
}

test("start: one GET of the url at once, then an interval of 20 s", async () => {
  const h = harness({ answers: [{ running: true, delivered: 0 }] });
  await h.start();
  assert.equal(h.fetches.length, 1);
  assert.equal(h.fetches[0], URL_);
  assert.equal(h.intervals.length, 1);
  assert.equal(h.intervals[0].ms, 20000);
  await h.tick();
  await h.tick();
  assert.deepEqual(h.fetches, [URL_, URL_, URL_]);
  assert.equal(h.reloads, 0);
  assert.equal(h.hides, 0);
  assert.equal(h.stopped(), false);
});

test("delivered and idle: reload", async () => {
  const h = harness({ answers: [{ running: true, delivered: 1 }] });
  await h.start();
  assert.equal(h.reloads, 1);
  assert.equal(h.hides, 0);
});

test("delivered and not idle: nothing, the watch goes on", async () => {
  const h = harness({ answers: [{ running: true, delivered: 2 }, { running: true, delivered: 0 }], idle: false });
  await h.start();
  assert.equal(h.reloads, 0);
  assert.equal(h.hides, 0);
  assert.equal(h.stopped(), false);
  await h.tick();
  assert.equal(h.fetches.length, 2);
});

test("not running, nothing delivered: hide and stop", async () => {
  const h = harness({ answers: [{ running: true, delivered: 0 }, { running: false, delivered: 0 }], idle: false });
  await h.start();
  assert.equal(h.hides, 0);
  await h.tick();
  assert.equal(h.hides, 1);
  assert.equal(h.reloads, 0);
  assert.equal(h.stopped(), true);
});

test("not running, delivered, idle: reload, hide and stop", async () => {
  const h = harness({ answers: [{ running: false, delivered: 1 }] });
  await h.start();
  assert.equal(h.reloads, 1);
  assert.equal(h.hides, 1);
  assert.equal(h.stopped(), true);
});

test("not running, delivered, not idle: stop only, no hide, no reload", async () => {
  const h = harness({ answers: [{ running: false, delivered: 1 }], idle: false });
  await h.start();
  assert.equal(h.reloads, 0);
  assert.equal(h.hides, 0);
  assert.equal(h.stopped(), true);
});

test("a GET still on the way: the next tick sends no new one", async () => {
  const h = harness({ hang: true });
  await h.start();
  assert.equal(h.fetches.length, 1);
  await h.tick();
  await h.tick();
  assert.equal(h.fetches.length, 1);
});
