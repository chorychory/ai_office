import json, sys, urllib.parse, copy
sys.path.insert(0, '' + __import__('os').path.dirname(__file__) + '')
from rules_sim import apply, can_read, norm, Snap
from playwright.sync_api import sync_playwright

rules = json.load(open('database.rules.json'))
office = json.load(open('tests/sample_office.json'))
DB = {'root': norm({'roles': {'U_OWNER': 'owner', 'U_CLAUDE': 'claude'}, 'office': office})}
DB['root']['office']['tasks']['11'] = {'id': 't-99', 'title': '테스트 업무', 'col': 'todo', 'who': 'claude', 'ts': 1}
USERS = {'owner@x.com': ('pw1', 'U_OWNER'), 'claude@x.com': ('pw2', 'U_CLAUDE')}
LOG = []
CORS = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': 'GET,PUT,PATCH,POST,DELETE,OPTIONS'}

def reply(route, status, body):
    route.fulfill(status=status, headers=dict(CORS, **{'Content-Type': 'application/json'}), body=json.dumps(body, ensure_ascii=False))

def handler(route):
    req = route.request
    u = urllib.parse.urlparse(req.url); q = urllib.parse.parse_qs(u.query)
    if req.method == 'OPTIONS':
        return route.fulfill(status=204, headers=CORS, body='')
    if 'identitytoolkit' in u.netloc:
        b = json.loads(req.post_data); pw, uid = USERS.get(b['email'], (None, None))
        if pw != b['password']: return reply(route, 400, {'error': {'message': 'INVALID_LOGIN_CREDENTIALS'}})
        return reply(route, 200, {'idToken': 'tok-' + uid, 'refreshToken': 'ref-' + uid, 'localId': uid, 'email': b['email'], 'expiresIn': '3600'})
    if 'securetoken' in u.netloc:
        f = urllib.parse.parse_qs(req.post_data); uid = f['refresh_token'][0][4:]
        return reply(route, 200, {'id_token': 'tok-' + uid, 'refresh_token': 'ref-' + uid, 'user_id': uid, 'expires_in': '3600'})
    if 'firebasedatabase.app' in u.netloc:
        if req.headers.get('accept') == 'text/event-stream':
            return route.abort()  # 스트림은 생략 → 폴링으로 동작
        tok = q.get('auth', [''])[0]; uid = tok[4:] if tok.startswith('tok-') else None
        path = [p for p in u.path[:-5].split('/') if p]
        if req.method == 'GET':
            if not can_read(rules, DB['root'], uid, path):
                LOG.append(('GET', uid, '/'.join(path), 'DENIED')); return reply(route, 401, {'error': 'Permission denied'})
            return reply(route, 200, Snap(DB['root'], path)._get())
        if req.method == 'PATCH':
            body = json.loads(req.post_data)
            ups = {'/'.join(path + [k]): v for k, v in body.items()}
            ok, why, new = apply(rules, DB['root'], uid, ups)
            LOG.append(('PATCH', uid, sorted(ups.keys()), 'OK' if ok else 'DENIED ' + why))
            if not ok: return reply(route, 401, {'error': 'Permission denied'})
            DB['root'] = new; return reply(route, 200, body)
        LOG.append((req.method, uid, '/'.join(path), 'UNEXPECTED'))
        return reply(route, 401, {'error': 'Permission denied'})
    route.continue_()

def msgs(): return list(DB['root']['office']['messages'].values())
results = []
def check(name, cond): results.append(('PASS' if cond else 'FAIL', name)); print(results[-1])

with sync_playwright() as p:
    br = p.chromium.launch()
    def session(email, pw):
        ctx = br.new_context(); page = ctx.new_page()
        page.route('**/*', handler)
        page.goto('file://' + __import__('os').path.abspath('index.html') + '')
        page.wait_for_timeout(800)
        pre = page.text_content('#dbStatus')
        page.evaluate("document.querySelector('[data-action=goto-settings]').click()")
        page.fill('#authKey', 'TESTKEY'); page.fill('#authEmail', email); page.fill('#authPw', pw)
        page.click('[data-action=sign-in]'); page.wait_for_timeout(1500)
        return ctx, page, pre

    n0 = len(msgs())
    ctx, page, pre = session('owner@x.com', 'pw1')
    check('로그인 전에는 DB를 읽지 않고 로그인 요구 표시: ' + str(pre), '로그인' in (pre or ''))
    check('대표 로그인 후 역할 표시', '대표' in page.text_content('#authText'))
    check('DB 내용 불러옴(메시지 수 표시)', page.evaluate("document.querySelectorAll('#chatList .msg, #chatList > *').length") > 0)
    # 채팅 보내기
    page.click('[data-tab=chat]')
    page.fill('#chatInput', '대표 테스트 메모'); page.click('[data-action=send-message]'); page.wait_for_timeout(1200)
    new = [m for m in msgs() if m.get('text') == '대표 테스트 메모']
    check('대표 메모가 owner 이름으로 저장', len(new) == 1 and new[0]['author'] == 'owner')
    check('기존 메모 보존(+1만 증가)', len(msgs()) == n0 + 1)
    check('대표 PATCH는 변경 경로만 전송', all(len(e[2]) <= 3 for e in LOG if e[0] == 'PATCH' and e[1] == 'U_OWNER'))
    # 업무 추가
    page.click('[data-tab=board]'); page.fill('#taskTitle', '대표가 만든 업무'); page.click('[data-action=add-task]'); page.wait_for_timeout(1200)
    check('대표 업무 추가 저장', any(t.get('title') == '대표가 만든 업무' for t in DB['root']['office']['tasks'].values()))
    ctx.close()

    ctx, page, _ = session('claude@x.com', 'pw2')
    page.click('[data-tab=chat]')
    authors = page.evaluate("Array.from(document.querySelectorAll('#authorRow .author')).map(b => b.textContent)")
    check('클로드 로그인 시 작성자 선택지는 본인뿐: ' + str(authors), len(authors) == 1 and '클로드' in authors[0])
    page.fill('#chatInput', '클로드 테스트'); page.click('[data-action=send-message]'); page.wait_for_timeout(1200)
    check('클로드 메모 저장(author=claude)', any(m.get('text') == '클로드 테스트' and m['author'] == 'claude' for m in msgs()))
    # 본인 업무 이동 (t-99 todo→doing)
    page.click('[data-tab=board]')
    page.evaluate("document.querySelector('[data-action=task-move][data-id=\"t-99\"][data-dir=\"1\"]').click()"); page.wait_for_timeout(1200)
    check('클로드 본인 업무 상태 변경 허용', DB['root']['office']['tasks']['11']['col'] == 'doing')
    # 남의 업무 삭제 시도
    before = json.dumps(DB['root']['office']['tasks'], sort_keys=True)
    page.evaluate("document.querySelector('[data-action=task-del][data-id=\"t-1\"]').click()"); page.wait_for_timeout(1500)
    check('클로드의 타인 업무 삭제는 DB에서 거부', json.dumps(DB['root']['office']['tasks'], sort_keys=True) == before)
    check('거부 후 화면이 DB 상태로 복구', page.evaluate("!!document.querySelector('[data-action=task-del][data-id=\"t-1\"]')"))
    page.click('[data-tab=settings]'); st = page.text_content('#dbStatus'); check('거부 사유 표시: ' + st, '거부' in st)
    ctx.close()
    br.close()

print('\n'.join(str(l) for l in LOG))
print('FAILURES', sum(r[0] == 'FAIL' for r in results), '/', len(results))
