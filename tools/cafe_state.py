#!/usr/bin/env python3
"""카페 자동 확인(cafe-sync.yml)이 연속으로 몇 번 실패했는지 세는 상태 파일을 고칩니다.

  python3 -I tools/cafe_state.py fail   # 실패 1회 더하기 → 바뀐 fail_streak 출력
  python3 -I tools/cafe_state.py ok     # 성공: fail_streak를 0으로 되돌리기(이미 0이면 파일을 그대로 둠)

상태 파일: .github/cafe-sync-state.json
  {"fail_streak": 0, "last_ok": "2026-12-25T12:15:00+09:00", "last_fail": null}

이유(2026-12-25): GitHub 서버에서 다음 카페 접속이 30초간 멈추는 일이 하루에 몇 번씩 있는데,
한 번 실패할 때마다 워크플로를 실패로 끝내면 저장소 주인에게 실패 메일이 쏟아진다.
1회 실패는 경고만 남기고, 2회 연속 실패했을 때만 워크플로를 실패로 끝내 알린다.
"""
import datetime, json, pathlib, sys

PATH = pathlib.Path(__file__).resolve().parent.parent / ".github" / "cafe-sync-state.json"


def now():
    """한국 시간 ISO 시각."""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def load():
    try:
        st = json.loads(PATH.read_text(encoding="utf-8"))
        return st if isinstance(st, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def save(st):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(st, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("fail", "ok"):
        sys.exit("사용법: python3 -I tools/cafe_state.py fail|ok")
    action = sys.argv[1]
    st = load()
    if action == "fail":
        st["fail_streak"] = int(st.get("fail_streak") or 0) + 1
        st["last_fail"] = now()
        save(st)
    else:
        if int(st.get("fail_streak") or 0) != 0 or "fail_streak" not in st:
            st["fail_streak"] = 0
            st["last_ok"] = now()
            st.setdefault("last_fail", None)
            save(st)
    print(st.get("fail_streak", 0))


if __name__ == "__main__":
    main()
