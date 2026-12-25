// node --test sidebars/tests/states.test.js
// Runs lib.js with a stand-in for cmux's runtime and checks which list each chat lands in.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const LIB = fs.readFileSync(path.join(__dirname, "../src/lib.js"), "utf8");
const READ = 10000;

const signal = (value) => [() => value, (next) => { value = next; }];

// Returns look(tab, agents, now): one chat's state and list. Calls share the sidebar's memory until the next load.
function load(chat) {
  const feed = chat === undefined ? "null" : JSON.stringify({ read: READ, chats: chat ? { TAB: { id: "s1", why: "why", at: 9000, ...chat } } : {} });
  const source = LIB.replace("const FEED = null;", `const FEED = ${feed};`);
  assert.notStrictEqual(chat !== undefined && source === LIB, true, "lib.js lost its FEED line");
  let state = {};
  const data = { workspaces: () => state.workspaces, clock: () => ({ epoch: state.now }) };
  const run = new Function("data", "computed", "signal", "cmux", source + "\nreturn { allChats, buckets, projectList, stops };");
  const lib = run(data, (fn) => fn, signal, () => {});
  return (tab = {}, agents = [{}], now = READ + 60) => {
    state = { now, workspaces: [{ id: "w", directory: "/Users/me/app", selected: true, tabs: [{ id: "TAB", surfaceId: "TAB", title: "t", ...tab }],
      agents: agents.map((a) => ({ id: "s1", kind: "claude", panelId: "TAB", status: "idle", lastActivityAt: 9001, ...a })) }] };
    const [c] = lib.allChats();
    const lists = lib.buckets([c]);
    return { ...c, list: Object.keys(lists).find((k) => lists[k].length) || "", wait: lib.projectList()[0].wait, stops: lib.stops(c) };
  };
}

const list = (chat, ...args) => load(chat)(...args).list;

test("each closing line has its list", () => {
  for (const [kind, want] of Object.entries({ asks: "you", prompt: "you", stopped: "you", stalled: "you", running: "running", done: "done", unknown: "none" })) {
    assert.strictEqual(list({ kind }), want, kind);
  }
  const c = load({ kind: "done" })({ hasUnread: true, ports: [3000] });
  assert.deepStrictEqual([c.why, c.since, c.unread, c.stops, c.wait], ["why", 9000, true, "stops localhost:3000", 0]);
});

test("what cmux sees now comes first", () => {
  assert.strictEqual(list({ kind: "done" }, {}, [{ status: "working" }]), "running");
  assert.strictEqual(list({ kind: "asks" }, {}, [{ status: "working" }]), "running");
  assert.strictEqual(list({ kind: "stalled" }, {}, [{ status: "working" }]), "running");
  const asked = load({ kind: "done" })({}, [{ status: "needs_input", sinceEpoch: 9500 }]);
  assert.deepStrictEqual([asked.list, asked.why], ["you", ""]);
});

test("a prompt read off the screen beats 'working' until the agent moves on", () => {
  assert.strictEqual(list({ kind: "prompt" }, {}, [{ status: "working" }]), "you");
  assert.strictEqual(list({ kind: "prompt" }, {}, [{ status: "working", lastActivityAt: READ + 1 }]), "running");
});

test("a question asked while its agents still run waits for your answer", () => {
  const busy = [{ status: "working", lastActivityAt: READ + 30 }];
  assert.strictEqual(list({ kind: "asked" }, {}, busy), "you");
  assert.strictEqual(list({ kind: "asked" }, { latestAt: READ + 40 }, busy), "running");
});

test("an old line never counts after new work", () => {
  assert.strictEqual(list({ kind: "done" }, { latestAt: READ + 5 }), "none", "a prompt was sent");
  assert.strictEqual(list({ kind: "done" }, { latestAt: 8000 }), "done");
  assert.strictEqual(list({ kind: "done" }, {}, [{ id: "s2" }]), "none", "/clear or another session");
  const look = load({ kind: "done" });
  assert.strictEqual(look().list, "done");
  assert.strictEqual(look({}, [{ status: "working", lastActivityAt: READ + 10 }]).list, "running");
  assert.strictEqual(look({}, [{ lastActivityAt: READ + 20 }]).list, "none", "a background task woke it");
  assert.strictEqual(list({ kind: "done" }, {}, [{ lastActivityAt: READ + 20 }]), "none", "it was already newer when the sidebar loaded");
});

test("cmux touching an idle chat doesn't move it for five minutes", () => {
  const look = load({ kind: "done" });
  look();
  const touched = [{ lastActivityAt: READ + 60 }];
  assert.strictEqual(look({}, touched, READ + 120).list, "done");
  assert.strictEqual(look({}, touched, READ + 480).list, "none");
});

test("shells, closed agents and chats cmux doesn't list", () => {
  assert.strictEqual(load(null)({}, []).state, "shell");
  assert.strictEqual(load({ kind: "done" })({}, [{ status: "ended", lastActivityAt: READ + 1 }]).state, "shell");
  assert.strictEqual(list({ kind: "done" }, {}, []), "done");
  assert.strictEqual(list({ kind: "working", why: "", at: 0 }, {}, []), "running");
  assert.strictEqual(list({ kind: "done" }, { latestAt: READ + 5 }, []), "none");
});

test("child runs in the tab don't decide", () => {
  const codex = { id: "c1", kind: "codex", status: "working", lastActivityAt: READ + 5 };
  assert.strictEqual(list({ kind: "done" }, {}, [{}, codex]), "done");
  assert.strictEqual(list({ kind: "done", id: "c0" }, {}, [{ id: "c0", kind: "codex" }, codex]), "done", "the feed names the tab's own Codex");
  assert.strictEqual(list({ kind: "done" }, {}, [{}, { id: "s2", lastActivityAt: READ + 5 }]), "none", "another Claude took over");
});

test("a tab renamed to a child run's prompt shows the chat's own name", () => {
  const prompt = "Review this build plan once, before it is built. Read-only: change no files.";
  assert.strictEqual(load({ kind: "done", name: "Sidebars" })({ title: prompt }).title, "Sidebars");
  assert.strictEqual(load({ kind: "done", name: "Sidebars" })({ title: "My tab" }).title, "My tab");
  assert.strictEqual(load({ kind: "done", name: "" })({ title: prompt }).title, prompt);
});

test("without a feed the lists go by cmux's states, as before", () => {
  assert.strictEqual(list(undefined, { hasUnread: true }), "you");
  assert.strictEqual(list(undefined), "none");
  assert.strictEqual(list(undefined, {}, [{ status: "working" }]), "running");
  assert.strictEqual(list(undefined, {}, [{ status: "needs_input" }]), "you");
  assert.strictEqual(load(undefined)({}, []).state, "shell");
  assert.strictEqual(list(null, { hasUnread: true }), "none", "with a feed, unread alone isn't 'needs you'");
});

// Two workspaces: "w" has tabs A and B, "x" has C. at(seconds) sets the time; click(tab) presses its X.
function closing(tabs = {}) {
  const calls = [];
  const kinds = { A: "done", B: "done", C: "asks" };
  let now = 20000;
  const feed = { read: READ, chats: Object.fromEntries(Object.entries(kinds).map(([t, kind]) => [t, { id: "s" + t, kind, why: "why", at: 9000 }])) };
  const open = { w: ["A", "B"], x: ["C"] };
  const data = { clock: () => ({ epoch: now }), workspaces: () => Object.entries(open).filter(([, ids]) => ids.length).map(([id, ids]) => ({ id, directory: "/Users/me/" + id, agents: [],
    tabs: ids.map((t) => ({ id: t, surfaceId: "surface-" + t, title: t, ...tabs[t] })) })) };
  const source = LIB.replace("const FEED = null;", `const FEED = ${JSON.stringify(feed)};`);
  const lib = new Function("data", "computed", "signal", "cmux", "Date", source + "\nreturn { allChats, closeChat, askingKey };")(
    data, (fn) => fn, signal, (method, params) => calls.push([method, params.surface_id || params.workspace_id, params.force]), { now: () => now * 1000 });
  const titles = () => lib.allChats().map((c) => c.title).join("");
  return { calls, open, titles, at: (t) => { now = t; }, asks: () => lib.askingKey(), click: (t) => lib.closeChat(lib.allChats().find((c) => c.title === t)) };
}

test("the X closes a chat that is safe to close at once, and the workspace with its last chat", () => {
  const s = closing();
  s.click("A");
  assert.deepStrictEqual([s.calls, s.titles()], [[["surface.close", "surface-A", true]], "BC"]);
  s.at(20001); // cmux still lists A, but it no longer counts as a tab
  s.click("B");
  assert.deepStrictEqual([s.calls[1], s.titles()], [["workspace.close", "w", true], "C"]);
});

test("the X on any other chat asks first, for five seconds", () => {
  const s = closing();
  s.click("C");
  assert.deepStrictEqual([s.calls, s.asks()], [[], "x:C"]);
  s.at(20006);
  assert.strictEqual(s.asks(), "");
  s.click("C");
  assert.deepStrictEqual(s.calls, []);
  s.at(20008);
  s.click("C");
  assert.deepStrictEqual([s.calls, s.titles(), s.asks()], [[["workspace.close", "x", true]], "AB", ""]);
});

test("a chat that is safe to close but runs a server asks first", () => {
  const s = closing({ A: { ports: [3000] } });
  s.click("A");
  assert.deepStrictEqual([s.calls, s.asks()], [[], "w:A"]);
});

test("a double-click neither confirms nor closes the next chat", () => {
  const s = closing();
  s.click("C");
  s.at(20000.2);
  s.click("C");
  assert.deepStrictEqual(s.calls, []);
  s.at(20010);
  s.click("A");
  s.at(20010.2);
  s.click("B");
  assert.strictEqual(s.calls.length, 1);
});

test("a chat cmux did not close comes back after ten seconds", () => {
  const s = closing();
  s.click("A");
  s.at(20009);
  assert.strictEqual(s.titles(), "BC");
  s.at(20011);
  assert.strictEqual(s.titles(), "ABC");
});
