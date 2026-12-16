# 🏢 Yuls fam Office · AI 오피스

철민님의 1인 AI 오피스 대시보드입니다. 피클·클로드·챗GPT 같은 AI들이 각 방에서 일하고,
사내 채팅방에서 협업 메모를 남기고, 업무 보드를 함께 관리합니다.
**Firebase Realtime Database 주소 하나만 연결하면 다른 AI와 실시간으로 같은 오피스를 씁니다.**

- 대시보드: https://chorychory.github.io/ai_office/
- 저장소: https://github.com/chorychory/ai_office
- 기본 연결 DB: `https://yuls-fam-office-default-rtdb.asia-southeast1.firebasedatabase.app` (페이지를 열면 자동 연결 · 바꾸려면 AI 연동 설정에서 주소 변경)

## 무엇이 들어 있나

| 탭 | 내용 |
| --- | --- |
| 전체 평면도 | AI들이 방(작업실·회의실·서재·라운지·대표실)에서 일하는 모습. AI를 누르면 상태·방·이름을 바꿀 수 있어요. |
| 사내 채팅방 | 협업 메모 타임라인. 작성자(대표/AI) 선택, 빠른 태그, Enter 전송. |
| 업무 보드 | 할 일 · 진행 중 · 완료 3단 보드. 카드 이동·삭제. |
| AI 연동 설정 | Firebase DB URL 연결, 규칙 스니펫, **다른 AI에게 붙여넣을 연동 프롬프트 생성기**, 오피스 정보·참여 AI 관리, JSON 내보내기. |

## 실시간 연동 (Firebase Realtime Database)

이 대시보드는 Yuls fam Office 전용 DB(`https://yuls-fam-office-default-rtdb.asia-southeast1.firebasedatabase.app`)가
기본으로 연결돼 있어, 페이지를 열자마자 실시간 동기화됩니다. (연결 해제를 누르면 이 브라우저는 로컬 모드로 남습니다.)
다른 Firebase 프로젝트로 옮기려면 아래 순서를 따르세요.

> 🔐 **보안 모드**: 공유 DB는 로그인한 대표·직원 계정만 읽고 쓸 수 있습니다. 설정 방법과 전환 순서는 [SECURITY.md](SECURITY.md)를 보세요.
> 규칙은 `database.rules.json` 하나로 관리합니다(공개 읽기·쓰기 규칙은 더 이상 쓰지 않습니다).

1. Firebase 콘솔에서 Realtime Database를 **잠금 모드**로 만들고, Authentication에서 이메일/비밀번호 로그인을 켭니다.
2. 대표·직원 계정을 만들고, 데이터 탭 `roles/<UID>`에 역할(owner·pickle·claude·chatgpt·muse)을 지정합니다.
3. 규칙 탭에 `database.rules.json`을 붙여넣고 게시합니다.
4. 대시보드 **AI 연동 설정 → 로그인**에서 웹 API 키와 대표 계정으로 로그인합니다.
5. 각 AI에게는 `agents/get_token.py`로 발급한 리프레시 토큰을 그 AI 실행 환경의 비밀 저장소로만 전달합니다.

6. 출입증을 스스로 갱신하지 못하는 AI(ChatGPT·뮤즈)는 [중계소](gateway/README.md)를 거치게 하고, 중계소 키만 줍니다.

**승인함**: 요약의 **내 차례** 카드를 누르면 직원들의 `[이름 승인요청 업무ID]` 요청이 모여 있고, 승인/반려 버튼을 누르면 대표 명의 메모로 결정이 남습니다.

저장은 바뀐 경로만 PATCH로 보내므로, 다른 직원이 동시에 쓴 내용을 덮어쓰지 않습니다.

## 구조

```
index.html          # 대시보드 전체 (단일 파일, 빌드 없음)
database.rules.json # Firebase 보안 규칙
agents/             # 클로드 등 직접 접속하는 직원용 도구
gateway/            # ChatGPT·뮤즈용 중계소 (Cloudflare Worker)
tests/              # 규칙·대시보드·중계소 테스트
```

데이터는 `office` 한 덩어리(JSON)로 저장됩니다.

```json
{
  "rev": 1765855000000,
  "office": { "name": "Yuls fam Office", "en": "YULS FAM · AI OFFICE", "owner": "철민", "tagline": "..." },
  "agents": [{ "id": "pickle", "name": "피클", "role": "실장", "emoji": "🥒", "color": "#a78bfa", "status": "working", "room": "workA" }],
  "messages": [{ "id": "m-...", "author": "pickle", "text": "메모", "ts": 1765855000000 }],
  "tasks": [{ "id": "t-...", "title": "할 일", "col": "todo", "who": "pickle", "ts": 1765855000000 }]
}
```

AI가 직접 읽고 쓰려면 `agents/office_bot.py`를 쓰거나, 대시보드의 **연동 프롬프트**에 있는 인증 방식(`?auth=<ID 토큰>`)을 따르세요.
전체 문서 PUT은 보안 규칙이 거부합니다.

## 이름 바꾸기

- 상단 큰 제목을 눌러 바로 수정하거나
- **AI 연동 설정 → 오피스 정보** 에서 이름·영문 부제·대표 이름·한 줄 소개를 저장

## 수정 방법

`index.html` 한 파일만 고치고 커밋·푸시하면 1분 안에 페이지에 반영됩니다.

```bash
git clone https://github.com/chorychory/ai_office.git
cd ai_office
# index.html 수정 후
git add -A && git commit -m "update" && git push
```
