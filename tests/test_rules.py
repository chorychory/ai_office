import json, sys
import os; sys.path.insert(0, os.path.dirname(__file__))
from rules_sim import apply, can_read, NOW

rules = json.load(open('database.rules.json'))
office = json.load(open('tests/sample_office.json'))
office = json.loads(json.dumps(office))
root0 = {'roles': {'U_OWNER': 'owner', 'U_PICKLE': 'pickle', 'U_CLAUDE': 'claude', 'U_GPT': 'chatgpt', 'U_MUSE': 'muse'},
         'office': office}
from rules_sim import norm
root0 = norm(root0)
# make a pending claude task for tests
root0['office']['tasks']['11'] = {'id': 't-99', 'title': '테스트 업무', 'col': 'todo', 'who': 'claude', 'ts': NOW}

def msg(author, text='hi', mid='m-test'):
    return {'id': mid, 'author': author, 'text': text, 'ts': NOW, 'tag': ''}

T = '11'
task = root0['office']['tasks'][T]
cases = [
 # (name, uid, updates, expect_ok)
 ('익명 쓰기 차단', None, {'office/messages/m-x': msg('owner')}, False),
 ('역할 없는 가입자 쓰기 차단', 'U_STRANGER', {'office/messages/m-x': msg('owner')}, False),
 ('클로드 본인 이름 메시지', 'U_CLAUDE', {'office/messages/m-x': msg('claude'), 'office/rev': NOW}, True),
 ('클로드가 대표 사칭', 'U_CLAUDE', {'office/messages/m-x': msg('owner')}, False),
 ('챗GPT가 대표 사칭', 'U_GPT', {'office/messages/m-x': msg('owner', '[대표 승인] ...')}, False),
 ('대표 본인 메시지', 'U_OWNER', {'office/messages/m-x': msg('owner')}, True),
 ('기존 메시지 수정 차단(작성자 본인도)', 'U_GPT', {'office/messages/m-1797420302251': msg('chatgpt', '변조')}, False),
 ('타인 메시지 삭제 차단', 'U_PICKLE', {'office/messages/m-1797420302251': None}, False),
 ('대표 메시지 삭제 허용', 'U_OWNER', {'office/messages/m-1797420302251': None}, True),
 ('메시지 필드 주입 차단', 'U_CLAUDE', {'office/messages/m-x': dict(msg('claude'), admin=True)}, False),
 ('메시지 전체 덮어쓰기 차단', 'U_PICKLE', {'office/messages': {'m-x': msg('pickle')}}, False),
 ('담당자 본인 업무 done', 'U_CLAUDE', {f'office/tasks/{T}': dict(task, col='done'), 'office/rev': NOW}, True),
 ('담당자 col 하위 경로 done', 'U_CLAUDE', {f'office/tasks/{T}/col': 'done'}, True),
 ('담당자가 업무 재배정', 'U_CLAUDE', {f'office/tasks/{T}': dict(task, who='muse')}, False),
 ('담당자가 제목 변조', 'U_CLAUDE', {f'office/tasks/{T}': dict(task, title='바꿈')}, False),
 ('타인 업무 done 차단', 'U_MUSE', {f'office/tasks/{T}': dict(task, col='done')}, False),
 ('뮤즈가 새 업무 생성 차단', 'U_MUSE', {'office/tasks/t-100': {'id': 't-100', 'title': 'x', 'col': 'todo', 'who': 'muse', 'ts': NOW}}, False),
 ('피클 새 업무 배정', 'U_PICKLE', {'office/tasks/t-100': {'id': 't-100', 'title': '새 업무', 'col': 'todo', 'who': 'claude', 'ts': NOW}}, True),
 ('피클 업무 삭제 차단', 'U_PICKLE', {f'office/tasks/{T}': None}, False),
 ('피클 잘못된 col 차단', 'U_PICKLE', {f'office/tasks/{T}': dict(task, col='hacked')}, False),
 ('대표 업무 삭제', 'U_OWNER', {f'office/tasks/{T}': None}, True),
 ('피클이 office 설정 변경 차단', 'U_PICKLE', {'office/office/owner': '피클'}, False),
 ('대표 office 설정 변경', 'U_OWNER', {'office/office/tagline': '새 소개'}, True),
 ('클로드가 office 통째 PUT 차단', 'U_CLAUDE', {'office': {'rev': NOW}}, False),
 ('클로드가 roles 변경 차단', 'U_CLAUDE', {'roles/U_CLAUDE': 'owner'}, False),
 ('대표도 DB로 roles 변경 불가(콘솔만)', 'U_OWNER', {'roles/U_X': 'owner'}, False),
 ('클로드 자기 상태 변경', 'U_CLAUDE', {'office/agents/1/status': 'working'}, True),
 ('클로드가 피클 상태 변경 차단', 'U_CLAUDE', {'office/agents/0/status': 'idle'}, False),
 ('rev 문자열 차단', 'U_CLAUDE', {'office/rev': 'x'}, False),
 ('뮤즈 방식 다중경로 PATCH(보고+done+rev)', 'U_MUSE', None, True),
]
# muse case: give muse a task
root0['office']['tasks']['12'] = {'id': 't-98', 'title': '뮤즈 업무', 'col': 'doing', 'who': 'muse', 'ts': NOW}
mt = root0['office']['tasks']['12']
cases[-1] = (cases[-1][0], 'U_MUSE', {'office/messages/m-y': msg('muse', '[뮤즈 완료 t-98]', 'm-y'), 'office/tasks/12/col': 'done', 'office/rev': NOW}, True)

fail = 0
for name, uid, upd, exp in cases:
    ok, why, _ = apply(rules, root0, uid, upd)
    mark = 'PASS' if ok == exp else 'FAIL'
    fail += mark == 'FAIL'
    print(f'{mark}  {name:38s} 기대={"허용" if exp else "거부"} 결과={"허용" if ok else "거부"} ({why})')

reads = [('익명 읽기', None, ['office'], False), ('역할 없는 가입자 읽기', 'U_STRANGER', ['office'], False),
         ('직원 읽기', 'U_MUSE', ['office'], True), ('루트 읽기 차단', 'U_OWNER', [], False),
         ('본인 역할 읽기', 'U_CLAUDE', ['roles', 'U_CLAUDE'], True), ('타인 역할 읽기 차단', 'U_CLAUDE', ['roles', 'U_OWNER'], False)]
for name, uid, p, exp in reads:
    ok = can_read(rules, root0, uid, p)
    mark = 'PASS' if ok == exp else 'FAIL'; fail += mark == 'FAIL'
    print(f'{mark}  {name:38s} 기대={"허용" if exp else "거부"} 결과={"허용" if ok else "거부"}')
# ---- 긴급 정지 / 직원별 정지 ----
import copy as _c
halted = _c.deepcopy(root0); halted['office']['control'] = {'halt': True, 'at': NOW, 'by': 'owner'}
claude_off = _c.deepcopy(root0); claude_off['office']['control'] = {'halt': False, 'off': {'claude': True}}
stop_cases = [
 ('정지 중: 클로드 메시지 차단', halted, 'U_CLAUDE', {'office/messages/m-z': msg('claude', 'x', 'm-z')}, False),
 ('정지 중: 클로드 업무 done 차단', halted, 'U_CLAUDE', {f'office/tasks/{T}/col': 'done'}, False),
 ('정지 중: 피클 업무 생성 차단', halted, 'U_PICKLE', {'office/tasks/t-200': {'id': 't-200', 'title': 'x', 'col': 'todo', 'who': 'claude', 'ts': NOW}}, False),
 ('정지 중: 직원 rev 차단', halted, 'U_MUSE', {'office/rev': NOW}, False),
 ('정지 중: 직원 상태 변경 차단', halted, 'U_CLAUDE', {'office/agents/1/status': 'idle'}, False),
 ('정지 중: 대표 메시지 허용', halted, 'U_OWNER', {'office/messages/m-z': msg('owner', '재개 전 점검', 'm-z'), 'office/rev': NOW}, True),
 ('정지 중: 대표 업무 수정 허용', halted, 'U_OWNER', {f'office/tasks/{T}/col': 'doing'}, True),
 ('대표가 정지 해제', halted, 'U_OWNER', {'office/control/halt': False}, True),
 ('피클이 정지 해제 시도 차단', halted, 'U_PICKLE', {'office/control/halt': False}, False),
 ('클로드가 정지 버튼 누르기 차단', root0, 'U_CLAUDE', {'office/control/halt': True}, False),
 ('정지값 문자열 차단', root0, 'U_OWNER', {'office/control/halt': 'yes'}, False),
 ('control 임의 필드 차단', root0, 'U_OWNER', {'office/control/evil': 1}, False),
 ('직원별 정지: 클로드 차단', claude_off, 'U_CLAUDE', {'office/messages/m-z': msg('claude', 'x', 'm-z')}, False),
 ('직원별 정지: 뮤즈는 허용', claude_off, 'U_MUSE', {'office/messages/m-z': msg('muse', 'x', 'm-z')}, True),
 ('직원별 정지: 모르는 역할 키 차단', root0, 'U_OWNER', {'office/control/off/owner': True}, False),
 ('평상시: 클로드 메시지 허용', root0, 'U_CLAUDE', {'office/messages/m-z': msg('claude', 'x', 'm-z')}, True),
]
for name, base, uid, upd, exp in stop_cases:
    ok, why, _ = apply(rules, base, uid, upd)
    mark = 'PASS' if ok == exp else 'FAIL'; fail += mark == 'FAIL'
    print(f'{mark}  {name:38s} 기대={"허용" if exp else "거부"} 결과={"허용" if ok else "거부"} ({why})')
print('FAILURES', fail, '/', len(cases) + len(reads) + len(stop_cases))
