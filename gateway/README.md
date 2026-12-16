# 중계소 (Cloudflare Worker)

ChatGPT·뮤즈가 출입증 없이 **중계소 키 한 줄**로 사무실 일을 처리하게 해 주는 작은 서버입니다.
Cloudflare Workers 무료 요금제(하루 10만 회)로 충분하고, 결제 수단 등록이 필요 없습니다.

```
ChatGPT / 뮤즈 ──(중계소 키)──▶ 중계소 ──(역할 출입증, Cloudflare 비밀값)──▶ Firebase (보안 규칙이 최종 검사)
```

할 수 있는 일은 네 가지뿐입니다.

| 주소 | 하는 일 |
|---|---|
| `GET /v1/tasks` | 내 미완료 업무 + 최근 메모 10개(참고용) |
| `POST /v1/report` `{taskId, text}` | 결과 메모 남기고 내 업무 완료 처리 (중복 보고 방지) |
| `POST /v1/ask` `{taskId, text}` | 대표 승인 요청 메모 1회 (완료 처리 안 함) |
| `GET /v1/approval?taskId=` | 대표 승인 여부: `approved` / `rejected` / `none` |

업무 생성·재배정·삭제, 다른 직원 업무, 설정 변경 기능은 **아예 없습니다.**

## 설치 (한 번만)

1. **Firebase 중계소 전용 계정 2개** (Authentication → 사용자 추가)
   `chatgpt.gw@yulsfam.office`, `muse.gw@yulsfam.office` — 길고 서로 다른 비밀번호.
   Realtime Database → 데이터 → `roles` 아래에 각 UID를 키로, 값은 `"chatgpt"`, `"muse"`.
   (예전 `chatgpt@`, `muse@` 계정은 사용 중지 상태로 둡니다.)
2. **Cloudflare 가입** → Workers & Pages → 만들기 → Worker → 이름 `yuls-office-gw` → 배포
   → 코드 편집 → `worker.js` 내용 전체 붙여넣기 → 배포.
3. **비밀값 등록** (Worker → 설정 → 변수 및 비밀 → 추가 → 유형 *비밀*)
   - `FIREBASE_API_KEY` : 대시보드에 있는 웹 API 키
   - `AGENT_KEY_CHATGPT`, `AGENT_KEY_MUSE` : 대시보드 출입증 카드의 **중계소 키 만들기**로 각각 생성
   - `REFRESH_TOKEN_CHATGPT`, `REFRESH_TOKEN_MUSE` : 출입증 카드에서 `*.gw` 계정으로 발급
4. 주소 확인: `https://yuls-office-gw.<내계정>.workers.dev/` 가 `{"ok":true,...}` 를 보여 주면 성공.

## 사고 대응

- 중계소 키가 샜다 → Cloudflare에서 `AGENT_KEY_…` 값만 새로 바꾸고 그 AI 설정에 새 키를 넣기.
- 출입증이 샜다 → Firebase에서 `*.gw` 계정 사용 중지 → 계정 새로 만들고 `roles`·비밀값 교체.
- 중계소를 당장 멈추기 → Cloudflare Worker → 설정 → 비활성화(또는 `AGENT_KEY_…` 삭제).

## 테스트

```
node tests/test_gateway.mjs   # 가짜 Firebase로 13개 시나리오 확인
```
