// 중계소 ChatGPT 로그인(OAuth) + MCP 테스트: node tests/test_gateway_oauth.mjs
import worker from "../gateway/worker.js";
import assert from "node:assert/strict";
import crypto from "node:crypto";

const env = {
  FIREBASE_API_KEY: "fake-api", AGENT_KEY_CHATGPT: "gpt-key-0123456789abcdefghijklmnop",
  AGENT_KEY_MUSE: "muse-key-0123456789abcdefghijklmnop", REFRESH_TOKEN_CHATGPT: "rt-chatgpt", REFRESH_TOKEN_MUSE: "rt-muse",
  DB_BASE: "https://db.test/office",
};
const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
const OWNER_TOK = "h." + b64({ user_id: "OWNERuid000001" }) + ".sig";
const PICKLE_TOK = "h." + b64({ user_id: "PICKLEuid00001" }) + ".sig";
const FORGED = "h." + b64({ user_id: "OWNERuid000001" }) + ".forged";
let store;
function reset() {
  store = { rev: 1, tasks: { a: { id: "t-g1", title: "GPT 일", col: "todo", who: "chatgpt", desc: "요약" }, b: { id: "t-m1", title: "뮤즈 일", col: "todo", who: "muse" } }, messages: {} };
}
const get = (p) => p.split("/").filter(Boolean).reduce((o, k) => (o == null ? undefined : o[k]), store);
function set(p, v) { const ks = p.split("/").filter(Boolean); let o = store; for (const k of ks.slice(0, -1)) o = o[k] ??= {}; o[ks.at(-1)] = v; }
globalThis.fetch = async (url, init = {}) => {
  url = new URL(url);
  if (url.host === "securetoken.googleapis.com") return new Response(JSON.stringify({ id_token: "id-" + new URLSearchParams(init.body).get("refresh_token").slice(3), expires_in: "3600" }));
  const auth = url.searchParams.get("auth");
  if (url.pathname.startsWith("/roles/")) {
    if (auth === OWNER_TOK && url.pathname === "/roles/OWNERuid000001.json") return new Response('"owner"');
    if (auth === PICKLE_TOK && url.pathname === "/roles/PICKLEuid00001.json") return new Response('"pickle"');
    return new Response("{}", { status: 401 });
  }
  const role = (auth || "").replace(/^id-/, "");
  if (role !== "chatgpt" && role !== "muse") return new Response("{}", { status: 401 });
  const path = url.pathname.replace(/^\/office/, "").replace(/\.json$/, "");
  const m = init.method || "GET";
  if (m === "GET") return new Response(JSON.stringify((path ? get(path) : store) ?? null), { headers: init.headers?.["X-Firebase-ETag"] ? { ETag: '"e"' } : {} });
  const body = JSON.parse(init.body);
  if (m === "PATCH") { for (const [k, v] of Object.entries(body)) { if (k.startsWith("messages/") && v.author !== role) return new Response("{}", { status: 401 }); set(k, v); } return new Response("{}"); }
  if (m === "PUT") { if (get(path)?.who !== role) return new Response("{}", { status: 401 }); set(path, body); return new Response("{}"); }
  return new Response("{}", { status: 405 });
};
const O = "https://gw.test";
const call = (method, path, { headers = {}, body, raw } = {}) => worker.fetch(new Request(O + path, { method, headers, body: raw ?? (body === undefined ? undefined : JSON.stringify(body)) }), env);
const REDIR = "https://chatgpt.com/connector_platform_oauth_redirect";
const verifier = crypto.randomBytes(40).toString("base64url");
const challenge = crypto.createHash("sha256").update(verifier).digest("base64url");

async function fullLogin(idTok = OWNER_TOK, v = verifier) {
  const reg = await (await call("POST", "/oauth/register", { headers: { "Content-Type": "application/json" }, body: { redirect_uris: [REDIR], client_name: "ChatGPT" } })).json();
  const ap = await call("POST", "/oauth/approve", { headers: { "Content-Type": "application/json" }, body: { idToken: idTok, client_id: reg.client_id, redirect_uri: REDIR, code_challenge: challenge, code_challenge_method: "S256", state: "xyz" } });
  if (ap.status !== 200) return { reg, ap };
  const red = new URL((await ap.json()).redirect);
  const tok = await call("POST", "/oauth/token", { headers: { "Content-Type": "application/x-www-form-urlencoded" }, raw: new URLSearchParams({ grant_type: "authorization_code", code: red.searchParams.get("code"), redirect_uri: REDIR, client_id: reg.client_id, code_verifier: v }).toString() });
  return { reg, ap, red, tok, tj: await tok.json() };
}
const rpc = (at, method, params, id = 1) => call("POST", "/mcp", { headers: { "Content-Type": "application/json", Authorization: "Bearer " + at }, body: { jsonrpc: "2.0", id, method, params } });

let n = 0; const t = async (name, fn) => { reset(); await fn(); n++; console.log("ok", name); };

await t("메타데이터 공개", async () => {
  const a = await (await call("GET", "/.well-known/oauth-authorization-server")).json();
  assert.equal(a.token_endpoint, O + "/oauth/token"); assert.deepEqual(a.code_challenge_methods_supported, ["S256"]);
  const r = await (await call("GET", "/.well-known/oauth-protected-resource")).json();
  assert.equal(r.resource, O + "/mcp");
});
await t("토큰 없이 /mcp → 401 + 안내 헤더", async () => {
  const r = await call("POST", "/mcp", { body: { jsonrpc: "2.0", id: 1, method: "tools/list" } });
  assert.equal(r.status, 401); assert.match(r.headers.get("WWW-Authenticate"), /resource_metadata=/);
});
await t("중계소 키(번호표)로는 /mcp 못 들어감", async () => {
  assert.equal((await rpc(env.AGENT_KEY_CHATGPT, "tools/list")).status, 401);
});
await t("ChatGPT 외 주소 등록 거부", async () => {
  const r = await call("POST", "/oauth/register", { headers: { "Content-Type": "application/json" }, body: { redirect_uris: ["https://evil.example/cb"] } });
  assert.equal(r.status, 400);
});
await t("승인 화면 표시, 잘못된 요청은 오류 화면", async () => {
  const reg = await (await call("POST", "/oauth/register", { headers: { "Content-Type": "application/json" }, body: { redirect_uris: [REDIR] } })).json();
  const ok = await call("GET", "/oauth/authorize?" + new URLSearchParams({ response_type: "code", client_id: reg.client_id, redirect_uri: REDIR, code_challenge: challenge, code_challenge_method: "S256", state: "s" }));
  assert.equal(ok.status, 200); const html = await ok.text();
  assert.match(html, /ChatGPT 연결 허락/); assert.match(ok.headers.get("Content-Security-Policy"), /frame-ancestors 'none'/);
  assert.ok(!html.includes(env.AGENT_KEY_CHATGPT) && !html.includes("rt-chatgpt"));
  const bad = await call("GET", "/oauth/authorize?" + new URLSearchParams({ client_id: reg.client_id, redirect_uri: "https://chatgpt.com/other", code_challenge: challenge, code_challenge_method: "S256" }));
  assert.equal(bad.status, 400);
  const noPkce = await call("GET", "/oauth/authorize?" + new URLSearchParams({ client_id: reg.client_id, redirect_uri: REDIR }));
  assert.equal(noPkce.status, 400);
});
await t("피클 계정·위조 토큰으로는 허락 불가", async () => {
  assert.equal((await fullLogin(PICKLE_TOK)).ap.status, 403);
  assert.equal((await fullLogin(FORGED)).ap.status, 403);
});
await t("PKCE 값이 다르면 토큰 발급 거부", async () => {
  const r = await fullLogin(OWNER_TOK, "wrong-verifier-wrong-verifier-wrong-verifier-123");
  assert.equal(r.tok.status, 400); assert.equal(r.tj.error, "invalid_grant");
});
await t("대표 로그인 → 토큰 → MCP 초기화·도구 목록", async () => {
  const { red, tj } = await fullLogin();
  assert.equal(red.searchParams.get("state"), "xyz"); assert.ok(tj.access_token && tj.refresh_token);
  const init = await (await rpc(tj.access_token, "initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "x", version: "1" } })).json();
  assert.equal(init.result.serverInfo.name, "yuls-fam-office");
  const note = await call("POST", "/mcp", { headers: { "Content-Type": "application/json", Authorization: "Bearer " + tj.access_token }, body: { jsonrpc: "2.0", method: "notifications/initialized" } });
  assert.equal(note.status, 202);
  const tl = await (await rpc(tj.access_token, "tools/list", {})).json();
  assert.deepEqual(tl.result.tools.map((x) => x.name), ["list_my_tasks", "report_result", "request_approval", "get_message", "check_approval"]);
});
await t("MCP로 업무 보기·보고 (챗GPT 역할로만)", async () => {
  const { tj } = await fullLogin();
  const l = await (await rpc(tj.access_token, "tools/call", { name: "list_my_tasks", arguments: {} })).json();
  assert.deepEqual(l.result.structuredContent.tasks.map((x) => x.id), ["t-g1"]);
  const r = await (await rpc(tj.access_token, "tools/call", { name: "report_result", arguments: { taskId: "t-g1", text: "요약 끝" } })).json();
  assert.equal(r.result.isError, false); assert.equal(store.tasks.a.col, "done");
  const other = await (await rpc(tj.access_token, "tools/call", { name: "report_result", arguments: { taskId: "t-m1", text: "x" } })).json();
  assert.equal(other.result.isError, true); assert.equal(store.tasks.b.col, "todo");
  const unknown = await (await rpc(tj.access_token, "tools/call", { name: "delete_task", arguments: {} })).json();
  assert.ok(unknown.error);
});
await t("갱신권으로 재발급, 통행권을 갱신권 자리에 못 씀", async () => {
  const { tj } = await fullLogin();
  const r = await call("POST", "/oauth/token", { headers: { "Content-Type": "application/x-www-form-urlencoded" }, raw: new URLSearchParams({ grant_type: "refresh_token", refresh_token: tj.refresh_token }).toString() });
  assert.equal(r.status, 200);
  const bad = await call("POST", "/oauth/token", { headers: { "Content-Type": "application/x-www-form-urlencoded" }, raw: new URLSearchParams({ grant_type: "refresh_token", refresh_token: tj.access_token }).toString() });
  assert.equal(bad.status, 400);
  assert.equal((await rpc(tj.refresh_token, "tools/list")).status, 401);
});
await t("변조된 통행권 거부, 열쇠 교체 시 전부 무효", async () => {
  const { tj } = await fullLogin();
  const [p, s] = tj.access_token.split(".");
  const evil = Buffer.from(JSON.stringify({ typ: "at", role: "owner", exp: 9999999999 })).toString("base64url") + "." + s;
  assert.equal((await rpc(evil, "tools/list")).status, 401);
  const env2 = { ...env, AGENT_KEY_CHATGPT: "rotated-key-0123456789abcdefghijkl" };
  const r = await worker.fetch(new Request(O + "/mcp", { method: "POST", headers: { Authorization: "Bearer " + tj.access_token, "Content-Type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" }) }), env2);
  assert.equal(r.status, 401);
});
await t("긴급 정지 중엔 MCP 도구도 멈춤", async () => {
  const { tj } = await fullLogin();
  store.control = { halt: true };
  const r = await (await rpc(tj.access_token, "tools/call", { name: "list_my_tasks", arguments: {} })).json();
  assert.equal(r.result.isError, true); assert.match(r.result.content[0].text, /긴급 정지/);
});
console.log(`\n${n}/12 통과`);
