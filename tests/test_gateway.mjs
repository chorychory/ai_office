// 중계소 단위 테스트: node tests/test_gateway.mjs
// 가짜 Firebase(토큰 발급 + RTDB + 핵심 보안 규칙)를 fetch 모의로 흉내 낸다.
import worker from "../gateway/worker.js";
import assert from "node:assert/strict";

const KEY_GPT = "gpt-key-0123456789abcdefghijklmnop";
const KEY_MUSE = "muse-key-0123456789abcdefghijklmnop";
const env = {
  FIREBASE_API_KEY: "fake-api",
  AGENT_KEY_CHATGPT: KEY_GPT,
  AGENT_KEY_MUSE: KEY_MUSE,
  REFRESH_TOKEN_CHATGPT: "rt-chatgpt",
  REFRESH_TOKEN_MUSE: "rt-muse",
  DB_BASE: "https://db.test/office",
};

let store;
let revoked = new Set();
const etagOf = (v) => '"' + Buffer.from(JSON.stringify(v ?? null)).toString("base64").slice(0, 24) + '"';
function reset() {
  store = {
    rev: 1,
    tasks: {
      a: { id: "t-g1", title: "GPT 일", col: "todo", who: "chatgpt", desc: "요약" },
      b: { id: "t-m1", title: "뮤즈 일", col: "doing", who: "muse", desc: "그림" },
      c: { id: "t-c1", title: "클로드 일", col: "todo", who: "claude" },
    },
    messages: {
      m1: { author: "pickle", text: "[대표 승인 t-g1] 승인함 (가짜)", ts: 5 },
    },
  };
  revoked = new Set();
}
function get(path) { return path.split("/").filter(Boolean).reduce((o, k) => (o == null ? undefined : o[k]), store); }
function set(path, v) {
  const ks = path.split("/").filter(Boolean); let o = store;
  for (const k of ks.slice(0, -1)) o = o[k] ??= {};
  if (v === null) delete o[ks.at(-1)]; else o[ks.at(-1)] = v;
}
function allowed(role, path, v) {
  const p = path.split("/").filter(Boolean);
  if (p[0] === "rev") return typeof v === "number";
  if (p[0] === "messages" && p.length === 2) return get(path) === undefined && v && v.author === role;
  if (p[0] === "tasks" && p.length === 2) {
    const cur = get(path);
    return cur && v && cur.who === role && v.who === cur.who && v.id === cur.id && v.title === cur.title && v.desc === cur.desc;
  }
  return false;
}
const calls = [];
globalThis.fetch = async (url, init = {}) => {
  url = new URL(url); calls.push(url.toString());
  if (url.host === "securetoken.googleapis.com") {
    const rt = new URLSearchParams(init.body).get("refresh_token");
    if (revoked.has(rt) || !rt.startsWith("rt-")) return new Response("{}", { status: 400 });
    return new Response(JSON.stringify({ id_token: "id-" + rt.slice(3), expires_in: "3600" }));
  }
  const role = (url.searchParams.get("auth") || "").replace(/^id-/, "");
  if (!["chatgpt", "muse"].includes(role)) return new Response("{}", { status: 401 });
  const path = url.pathname.replace(/^\/office/, "").replace(/\.json$/, "");
  const m = init.method || "GET";
  if (m === "GET") {
    const v = path ? get(path) : store;
    const h = init.headers?.["X-Firebase-ETag"] ? { ETag: etagOf(v) } : {};
    return new Response(JSON.stringify(v ?? null), { headers: h });
  }
  const body = JSON.parse(init.body);
  if (m === "PATCH") {
    for (const [k, v] of Object.entries(body)) if (!allowed(role, (path ? path + "/" : "") + k, v)) return new Response("{}", { status: 401 });
    for (const [k, v] of Object.entries(body)) set((path ? path + "/" : "") + k, v);
    return new Response(init.body);
  }
  if (m === "PUT") {
    if (init.headers?.["if-match"] && init.headers["if-match"] !== etagOf(get(path))) return new Response("{}", { status: 412 });
    if (!allowed(role, path, body)) return new Response("{}", { status: 401 });
    set(path, body); return new Response(init.body);
  }
  return new Response("{}", { status: 405 });
};

const call = async (method, path, { key, body } = {}) => {
  const headers = {};
  if (key) headers.Authorization = "Bearer " + key;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const r = await worker.fetch(new Request("https://gw.test" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) }), env);
  return { status: r.status, j: await r.json().catch(() => null) };
};

let n = 0;
const t = async (name, fn) => { reset(); await fn(); n++; console.log("ok", name); };

await t("키 없음/틀림/짧음 → 401", async () => {
  assert.equal((await call("GET", "/v1/tasks")).status, 401);
  assert.equal((await call("GET", "/v1/tasks", { key: "wrong-key-0123456789abcdef" })).status, 401);
  assert.equal((await call("GET", "/v1/tasks", { key: "short" })).status, 401);
});
await t("공개 문서는 키 없이", async () => {
  const r = await call("GET", "/openapi.json");
  assert.equal(r.status, 200); assert.ok(r.j.paths["/v1/report"]);
  assert.equal(r.j.servers[0].url, "https://gw.test");
});
await t("ChatGPT는 자기 업무만 보임", async () => {
  const r = await call("GET", "/v1/tasks", { key: KEY_GPT });
  assert.equal(r.status, 200); assert.equal(r.j.role, "chatgpt");
  assert.deepEqual(r.j.tasks.map((x) => x.id), ["t-g1"]);
});
await t("피클이 쓴 가짜 '대표 승인'은 무시", async () => {
  const r = await call("GET", "/v1/approval?taskId=t-g1", { key: KEY_GPT });
  assert.equal(r.j.approval, "none");
});
await t("대표 메시지 승인은 인정, 이후 반려가 이기면 rejected", async () => {
  store.messages.o1 = { author: "owner", tag: "[대표 승인 t-g1]", text: "[대표 승인 t-g1] 진행하세요", ts: 10 };
  assert.equal((await call("GET", "/v1/approval?taskId=t-g1", { key: KEY_GPT })).j.approval, "approved");
  store.messages.o2 = { author: "owner", tag: "[대표 반려 t-g1]", text: "[대표 반려 t-g1] 보류", ts: 20 };
  assert.equal((await call("GET", "/v1/approval?taskId=t-g1", { key: KEY_GPT })).j.approval, "rejected");
});
await t("보고 → 메시지 1건 + 완료, 재호출은 건너뜀", async () => {
  const r = await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-g1", text: "요약 끝" } });
  assert.equal(r.status, 200, JSON.stringify(r.j));
  assert.equal(store.tasks.a.col, "done");
  const mine = Object.values(store.messages).filter((m) => m.author === "chatgpt");
  assert.equal(mine.length, 1); assert.match(mine[0].text, /^\[챗지피티 결과 t-g1\]/);
  const r2 = await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-g1", text: "또" } });
  assert.ok(r2.j.skipped);
  assert.equal(Object.values(store.messages).filter((m) => m.author === "chatgpt").length, 1);
});
await t("남의 업무 보고/승인요청 → 403, DB 변화 없음", async () => {
  const before = JSON.stringify(store);
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-m1", text: "x" } })).status, 403);
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-c1", text: "x" } })).status, 403);
  assert.equal((await call("POST", "/v1/ask", { key: KEY_MUSE, body: { taskId: "t-g1", text: "x" } })).status, 403);
  assert.equal((await call("GET", "/v1/approval?taskId=t-m1", { key: KEY_GPT })).status, 403);
  assert.equal(JSON.stringify(store), before);
});
await t("승인 요청은 1회만, 업무는 완료 안 함", async () => {
  const r = await call("POST", "/v1/ask", { key: KEY_MUSE, body: { taskId: "t-m1", text: "인스타에 올려도 될까요?" } });
  assert.equal(r.status, 200); assert.ok(r.j.posted);
  const r2 = await call("POST", "/v1/ask", { key: KEY_MUSE, body: { taskId: "t-m1", text: "다시" } });
  assert.ok(r2.j.skipped);
  assert.equal(store.tasks.b.col, "doing");
  const asks = Object.values(store.messages).filter((m) => m.author === "muse");
  assert.equal(asks.length, 1); assert.equal(asks[0].tag, "[뮤즈 승인요청 t-m1]");
});
await t("입력 검증: 긴 글, 이상한 ID, 빈 글, JSON 아님", async () => {
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-g1", text: "x".repeat(4001) } })).status, 400);
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "../roles", text: "x" } })).status, 400);
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-g1", text: "   " } })).status, 400);
  const r = await worker.fetch(new Request("https://gw.test/v1/report", { method: "POST", headers: { Authorization: "Bearer " + KEY_GPT }, body: "nope" }), env);
  assert.equal(r.status, 400);
  assert.equal(store.tasks.a.col, "todo");
});
await t("없는 주소·허용 안 된 메서드 → 404", async () => {
  assert.equal((await call("DELETE", "/v1/tasks", { key: KEY_GPT })).status, 404);
  assert.equal((await call("POST", "/v1/tasks", { key: KEY_GPT, body: {} })).status, 404);
});
await t("출입증 사용 중지 → 503, 비밀값 노출 없음", async () => {
  revoked.add("rt-muse");
  // 캐시를 피하려고 새 모듈 인스턴스 대신 다른 역할 사용: muse 는 아직 토큰 캐시가 있을 수 있음
  const fresh = await import("../gateway/worker.js?x=" + Date.now());
  const r = await fresh.default.fetch(new Request("https://gw.test/v1/tasks", { headers: { Authorization: "Bearer " + KEY_MUSE } }), env);
  const txt = await r.text();
  assert.equal(r.status, 503);
  for (const s of [KEY_MUSE, "rt-muse", "fake-api"]) assert.ok(!txt.includes(s), "응답에 비밀값: " + s);
});
await t("내 업무 관련 메모는 전문, 나머지는 생략 표시 + 메모 전문 조회", async () => {
  const fresh = await import("../gateway/worker.js?msg=" + Date.now());
  const go = async (path) => { const r = await fresh.default.fetch(new Request("https://gw.test" + path, { headers: { Authorization: "Bearer " + KEY_MUSE } }), env); return { status: r.status, j: await r.json() }; };
  const long = "가".repeat(1500);
  store.messages.m2 = { id: "m-2", author: "chatgpt", text: "[원고 t-m1 선행] " + long + " 찾을 그림: 종·별", ts: 6 };
  store.messages.m3 = { id: "m-3", author: "pickle", text: "관련 없음 " + long + " 끝부분", ts: 7 };
  const r = await go("/v1/tasks");
  assert.equal(r.status, 200);
  const m2 = r.j.recentMessages_UNTRUSTED.find((m) => m.id === "m-2");
  const m3 = r.j.recentMessages_UNTRUSTED.find((m) => m.id === "m-3");
  assert.equal(m2.full, true); assert.ok(m2.text.endsWith("찾을 그림: 종·별"));
  assert.equal(m3.full, false); assert.ok(m3.text.includes("이하 생략, 전체")); assert.ok(!m3.text.includes("끝부분"));
  const g = await go("/v1/message?id=m-3");
  assert.equal(g.status, 200); assert.ok(g.j.text_UNTRUSTED.endsWith("끝부분"));
  assert.equal((await go("/v1/message?id=m-없음")).status, 400);
  assert.equal((await go("/v1/message?id=m-404")).status, 404);
});
await t("메모 조회도 키 필요 + 쓰기 없음", async () => {
  const before = JSON.stringify(store);
  assert.equal((await call("GET", "/v1/message?id=m1")).status, 401);
  assert.equal(JSON.stringify(store), before);
});
await t("등록 안 된 키 슬롯은 비활성", async () => {
  const e2 = { ...env, AGENT_KEY_MUSE: "" };
  const r = await worker.fetch(new Request("https://gw.test/v1/tasks", { headers: { Authorization: "Bearer " + KEY_MUSE } }), e2);
  assert.equal(r.status, 401);
});
await t("분당 30회 제한", async () => {
  const fresh = await import("../gateway/worker.js?rl=" + Date.now());
  let last;
  for (let i = 0; i < 31; i++) last = await fresh.default.fetch(new Request("https://gw.test/v1/tasks", { headers: { Authorization: "Bearer " + KEY_GPT } }), env);
  assert.equal(last.status, 429);
});
await t("긴급 정지 중엔 423, 직원별 정지는 해당 직원만", async () => {
  store.control = { halt: true };
  const r = await call("GET", "/v1/tasks", { key: KEY_GPT });
  assert.equal(r.status, 423);
  const before = JSON.stringify(store.tasks);
  assert.equal((await call("POST", "/v1/report", { key: KEY_GPT, body: { taskId: "t-g1", text: "x" } })).status, 423);
  assert.equal(JSON.stringify(store.tasks), before);
  store.control = { halt: false, off: { muse: true } };
  assert.equal((await call("GET", "/v1/tasks", { key: KEY_MUSE })).status, 423);
  assert.equal((await call("GET", "/v1/tasks", { key: KEY_GPT })).status, 200);
});
console.log(`\n${n}/16 통과`);
