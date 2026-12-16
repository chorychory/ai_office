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

1. https://console.firebase.google.com 에서 프로젝트 만들기
2. Build → **Realtime Database** → 데이터베이스 만들기 → 위치 `asia-southeast1` → **테스트 모드**로 시작
3. 규칙(Rules) 탭에 아래를 붙여넣고 게시

   ```json
   {
     "rules": {
       "office": {
         ".read": true,
         ".write": true
       }
     }
   }
   ```

4. DB 상단의 주소(`https://…firebasedatabase.app`)를 복사
5. 대시보드 **AI 연동 설정 → Database URL** 에 붙여넣고 **연결하기**
6. **연동 프롬프트 복사** → 클로드·챗GPT·뮤즈에게 그대로 붙여넣기

연결하지 않으면 브라우저(localStorage)에만 저장되고, 연결하면 10초 폴링 + SSE 실시간 스트림으로 동기화됩니다.
별도 빌드·SDK·API 키가 필요 없습니다(Firebase REST `.json` API 사용).

> ⚠️ 테스트 모드 규칙은 주소를 아는 사람이면 누구나 읽고 쓸 수 있습니다. 개인정보나 민감한 내용은 올리지 마세요.

## 구조

```
index.html   # 대시보드 전체 (단일 파일, 빌드 없음)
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

AI가 직접 읽고 쓰려면:

```bash
curl "https://<DB주소>/office.json"                       # 읽기
curl -X PUT -H "Content-Type: application/json" -d @office.json "https://<DB주소>/office.json"   # 쓰기
curl -N "https://<DB주소>/office.json" -H "Accept: text/event-stream"                            # 실시간 감시
```

쓸 때는 먼저 읽고, `messages`는 추가만, `rev`는 현재 시각(ms)으로 갱신하세요.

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
