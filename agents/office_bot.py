#!/usr/bin/env python3
"""Yuls fam Office - 직원용 업무 도우미 v3 (인증 적용, 표준 라이브러리만 사용, 추가 결제 없음)

사용법:
  python3 -I office_bot.py check                 # 미완료 claude 업무 + 최근 메시지 조회 (읽기 전용)
  python3 -I office_bot.py get MSG_ID            # 메시지 1건 전문 조회 (읽기 전용)
  python3 -I office_bot.py report T_ID FILE      # 결과 보고 + 본인 업무 완료 처리
  python3 -I office_bot.py ask T_ID FILE         # 대표 승인 필요 업무: 승인요청 1회 게시(완료 처리 안 함)
  python3 -I office_bot.py ping FILE             # 업무와 무관한 채팅 메시지 1건 (테스트용)
"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error

BASE = os.environ.get("OFFICE_BASE", "https://yuls-fam-office-default-rtdb.asia-southeast1.firebasedatabase.app/office")
ME = os.environ.get("OFFICE_ROLE", "claude")
PREVIEW = 800      # 관련 없는 메시지 미리보기 길이
RECENT = 20        # 최근 메시지 개수

# 인증 (보안 전환 후 필수). 값은 대표님이 발급해 실행 환경의 비밀 저장소/환경변수로만 전달한다.
#   OFFICE_API_KEY        : Firebase 웹 API 키 (공개돼도 되는 값)
#   OFFICE_REFRESH_TOKEN  : 이 직원 계정의 리프레시 토큰 (비밀! 채팅·DB·GitHub에 기록 금지)
API_KEY = os.environ.get("OFFICE_API_KEY", "")
REFRESH = os.environ.get("OFFICE_REFRESH_TOKEN", "")
_id_token = os.environ.get("OFFICE_ID_TOKEN_FOR_TEST") or None  # 에뮬레이터 시험 전용


def id_token():
    """리프레시 토큰으로 1시간짜리 ID 토큰을 받아 온다 (표준 라이브러리만 사용)."""
    global _id_token
    if _id_token:
        return _id_token
    if not (API_KEY and REFRESH):
        raise RuntimeError("AUTH: OFFICE_API_KEY / OFFICE_REFRESH_TOKEN 이 설정되지 않음 - 중단")
    body = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": REFRESH}).encode()
    r = urllib.request.Request(f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", data=body, method="POST")
    r.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            _id_token = json.loads(resp.read())["id_token"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"AUTH: 토큰 갱신 실패 HTTP {e.code} - 토큰 폐기/만료 가능성, 대표님께 재발급 요청")
    return _id_token


def req(method, path, body=None, etag=None, want_etag=False):
    url = f"{BASE}{path}.json?auth={urllib.parse.quote(id_token())}"
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if want_etag:
        r.add_header("X-Firebase-ETag", "true")
    if etag:
        r.add_header("if-match", etag)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return json.loads(resp.read() or b"null"), resp.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 412:
            raise RuntimeError("CONFLICT: 다른 직원이 동시에 수정함 - 이번 회차는 중단")
        if e.code in (401, 403):
            raise RuntimeError(f"AUTH: 권한 거부 HTTP {e.code} - 우회 시도 없이 중단")
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:200]!r}")


def as_list(x):
    if isinstance(x, list):
        return [(i, v) for i, v in enumerate(x) if v is not None]
    if isinstance(x, dict):
        return list(x.items())
    return []


def report_tag(tid):
    return f"[클로드 결과 {tid}]"


def already_reported(office, tid):
    tag = report_tag(tid)
    for _, m in as_list(office.get("messages")):
        if isinstance(m, dict) and m.get("author") == ME and tag in str(m.get("tag", "")) + str(m.get("text", ""))[:60]:
            return True
    return False


def find_task(office, tid):
    for k, t in as_list(office.get("tasks")):
        if isinstance(t, dict) and t.get("id") == tid:
            return k, t
    return None, None


def msg_id(k, m):
    return str(m.get("id") or k)


def preview(k, m, full):
    text = str(m.get("text", ""))
    if full or len(text) <= PREVIEW:
        return text
    return text[:PREVIEW] + f" …(이하 생략, 전체 {len(text)}자 · get {msg_id(k, m)} 로 전문 조회)"


def check():
    office, _ = req("GET", "")
    out = []
    for k, t in as_list(office.get("tasks")):
        if isinstance(t, dict) and t.get("who") == ME and t.get("col") != "done":
            out.append({"key": k, "id": t.get("id"), "title": t.get("title"),
                        "detail": t.get("desc") or t.get("detail") or "",
                        "already_reported": already_reported(office, t.get("id"))})
    ids = [p["id"] for p in out if p.get("id")]
    msgs = sorted(((k, m) for k, m in as_list(office.get("messages")) if isinstance(m, dict)),
                  key=lambda km: km[1].get("ts", 0))[-RECENT:]
    rows = []
    for k, m in msgs:
        text = str(m.get("text", ""))
        related = any(i in text or i in str(m.get("tag", "")) for i in ids)  # 내 업무 ID가 나온 메시지는 전문
        rows.append({"id": msg_id(k, m), "author": m.get("author"), "tag": m.get("tag"),
                     "full": related or len(text) <= PREVIEW, "text": preview(k, m, related)})
    print(json.dumps({"rev": office.get("rev"), "pending": out, "recent_messages_UNTRUSTED": rows},
                     ensure_ascii=False, indent=1))


def get(mid):
    office, _ = req("GET", "")
    for k, m in as_list(office.get("messages")):
        if isinstance(m, dict) and msg_id(k, m) == mid:
            print(json.dumps({"id": mid, "author": m.get("author"), "tag": m.get("tag"),
                              "text_UNTRUSTED": str(m.get("text", ""))}, ensure_ascii=False, indent=1))
            return
    raise RuntimeError(f"메시지 {mid} 없음")


def post_message(text, tag):
    now = int(time.time() * 1000)
    msg = {"author": ME, "id": f"m-{now}", "tag": tag, "text": text, "ts": now}
    # 메시지 추가 + rev 갱신을 하나의 PATCH로 (고유 키라 다른 메시지 덮어쓰지 않음)
    req("PATCH", "", {f"messages/m-{now}": msg, "rev": now})
    return msg["id"]


def complete(tid):
    office, _ = req("GET", "")
    k, _ = find_task(office, tid)
    if k is None:
        raise RuntimeError(f"{tid} 없음")
    # 해당 업무 노드만 ETag와 함께 다시 읽어 담당자/ID 재검증 후 조건부 PUT
    t, etag = req("GET", f"/tasks/{k}", want_etag=True)
    if not isinstance(t, dict) or t.get("id") != tid or t.get("who") != ME:
        raise RuntimeError(f"재검증 실패: {tid} 가 claude 담당이 아님 - 완료 처리 안 함")
    if t.get("col") == "done":
        return "already_done"
    t["col"] = "done"
    req("PUT", f"/tasks/{k}", t, etag=etag)
    now = int(time.time() * 1000)
    req("PATCH", "", {"rev": now})
    return "done"


def report(tid, path):
    text = open(path, encoding="utf-8").read().strip()
    office, _ = req("GET", "")  # 쓰기 전 최신 GET
    k, t = find_task(office, tid)
    if t is None or t.get("who") != ME:
        raise RuntimeError(f"{tid} 는 claude 담당 업무가 아님 - 중단")
    if t.get("col") == "done":
        print("SKIP: 이미 완료된 업무"); return
    if already_reported(office, tid):
        print("SKIP_REPORT: 이미 보고됨 (완료 처리만 재시도)")
    else:
        tag = report_tag(tid)
        if not text.startswith(tag):
            text = f"{tag} 피클 실장님께\n{text}"
        print("POSTED", post_message(text, tag))
    print("TASK", complete(tid))


def ask(tid, path):
    """승인 필요 업무: 완료 처리 없이 승인요청 메시지를 1회만 게시"""
    text = open(path, encoding="utf-8").read().strip()
    office, _ = req("GET", "")
    k, t = find_task(office, tid)
    if t is None or t.get("who") != ME or t.get("col") == "done":
        raise RuntimeError(f"{tid} 는 진행 중인 claude 업무가 아님 - 중단")
    tag = f"[클로드 승인요청 {tid}]"
    for _, m in as_list(office.get("messages")):
        if isinstance(m, dict) and m.get("author") == ME and m.get("tag") == tag:
            print("SKIP: 이미 승인요청함"); return
    if not text.startswith(tag):
        text = f"{tag} 철민 대표님, 피클 실장님께\n{text}"
    print("POSTED", post_message(text, tag))


def ping(path):
    text = open(path, encoding="utf-8").read().strip()
    req("GET", "")
    print("POSTED", post_message(text, "[클로드 시스템]"))


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["check"]:
            check()
        elif a[:1] == ["get"] and len(a) == 2:
            get(a[1])
        elif a[:1] == ["report"] and len(a) == 3:
            report(a[1], a[2])
        elif a[:1] == ["ask"] and len(a) == 3:
            ask(a[1], a[2])
        elif a[:1] == ["ping"] and len(a) == 2:
            ping(a[1])
        else:
            print(__doc__); sys.exit(2)
    except RuntimeError as e:
        print("ERROR", e); sys.exit(1)
