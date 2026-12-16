#!/usr/bin/env python3
"""대표님 전용: 직원 계정의 리프레시 토큰을 발급받는 도구 (대표님 컴퓨터에서만 실행)

  python3 get_token.py
  → 웹 API 키, 직원 계정 이메일, 비밀번호를 입력하면 UID와 리프레시 토큰을 화면에만 출력합니다.

출력된 리프레시 토큰은 그 직원의 실행 환경 비밀 저장소(환경변수 OFFICE_REFRESH_TOKEN)에만 넣으세요.
채팅·DB·GitHub·메모에 붙여넣지 마세요. 유출이 의심되면 콘솔에서 그 계정 비밀번호를 바꾸면 토큰이 무효가 됩니다.
"""
import getpass, json, urllib.request, urllib.error

key = input("Firebase 웹 API 키: ").strip()
email = input("직원 계정 이메일: ").strip()
pw = getpass.getpass("비밀번호(화면에 안 보임): ")
req = urllib.request.Request(
    f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={key}",
    data=json.dumps({"email": email, "password": pw, "returnSecureToken": True}).encode(),
    headers={"Content-Type": "application/json"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read())
except urllib.error.HTTPError as e:
    raise SystemExit("로그인 실패: " + e.read().decode(errors="replace")[:200])
print("\nUID (roles 노드에 쓸 값):", j["localId"])
print("리프레시 토큰 (비밀!):", j["refreshToken"])
