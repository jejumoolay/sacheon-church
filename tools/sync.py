#!/usr/bin/env python3
"""cafe.py의 출력(JSON)으로 index.html의 자동 갱신 부분을 고칩니다.

  python3 -I tools/cafe.py > /tmp/cafe.json
  python3 -I tools/sync.py /tmp/cafe.json
  python3 -I tools/sync.py /tmp/cafe.json --live-only   # 실시간 방송(LIVE)만 고침 (cafe.py --only 9GKT 와 함께)

고치는 곳 (index.html 스크립트 안의 한 줄짜리 배열):
  const LIVE=...;  최신 "주일예배 실시간 방송" 유튜브 영상 id와 날짜
  const S=[...];   최근 주일설교 8편 [날짜, 제목, 성경 본문, 카카오TV 클립 id]
  const B=[...];   최근 두 달 주보 [주일 날짜, 파일 경로, 쪽 그림 수(bulletins/날짜/p1.jpg …, 없으면 0)]
주보 hwp 파일은 bulletins/YYYY-MM-DD.hwp로 내려받아 tools/jubo/build.py로 1단 6쪽 PDF(YYYY-MM-DD.pdf)를 만들고,
홈페이지에서는 PDF를 내려받게 합니다. PDF 변환에 실패하면 그 주는 hwp를 그대로 걸고 "경고: …"를 출력합니다.
두 달보다 오래된 파일은 지웁니다.
바뀐 것이 있으면 "changed"를, 없으면 "unchanged"를 출력합니다.
"""
import datetime as dt, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "index.html")
BDIR = os.path.join(ROOT, "bulletins")
DAYS = 62  # 최근 두 달

BOOKS = {"창": "창세기", "출": "출애굽기", "레": "레위기", "민": "민수기", "신": "신명기", "수": "여호수아",
         "삿": "사사기", "룻": "룻기", "삼상": "사무엘상", "삼하": "사무엘하", "왕상": "열왕기상", "왕하": "열왕기하",
         "대상": "역대상", "대하": "역대하", "스": "에스라", "느": "느헤미야", "에": "에스더", "욥": "욥기",
         "시": "시편", "잠": "잠언", "전": "전도서", "아": "아가", "사": "이사야", "렘": "예레미야",
         "애": "예레미야애가", "겔": "에스겔", "단": "다니엘", "호": "호세아", "욜": "요엘", "암": "아모스",
         "옵": "오바댜", "욘": "요나", "미": "미가", "나": "나훔", "합": "하박국", "습": "스바냐", "학": "학개",
         "슥": "스가랴", "말": "말라기", "마": "마태복음", "막": "마가복음", "눅": "누가복음", "요": "요한복음",
         "행": "사도행전", "롬": "로마서", "고전": "고린도전서", "고후": "고린도후서", "갈": "갈라디아서",
         "엡": "에베소서", "빌": "빌립보서", "골": "골로새서", "살전": "데살로니가전서", "살후": "데살로니가후서",
         "딤전": "디모데전서", "딤후": "디모데후서", "딛": "디도서", "몬": "빌레몬서", "히": "히브리서",
         "약": "야고보서", "벧전": "베드로전서", "벧후": "베드로후서", "요일": "요한일서", "요이": "요한이서",
         "요삼": "요한삼서", "유": "유다서", "계": "요한계시록"}


def js(v):
    return json.dumps(v, ensure_ascii=False).replace('"', "'")


def posted(a):  # '26.12.09' -> date
    y, m, d = (int(x) for x in a["date"].split("."))
    return dt.date(2000 + y, m, d)


def next_sunday(d):
    return d + dt.timedelta(days=(6 - d.weekday()) % 7)


def bulletin_day(a):
    """주보 날짜: 제목의 날짜(2026.12.20) → 없고 '성탄'이 들어가면 그해 12월 25일 → 아니면 올린 날 다음 주일.
    (성탄 주보를 다음 주일로 잡으면 같은 날짜의 송년주일 주보와 겹쳐 내려받지 못하게 됨)"""
    m = re.search(r"(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", a["title"])
    p = posted(a)
    if m:
        try:
            t = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if -3 <= (t - p).days <= 10:   # 제목 날짜 오타(엉뚱한 해·달)는 쓰지 않음
                return t
        except ValueError:
            pass
    if "성탄" in a["title"]:
        y = re.search(r"(\d{4})\s*년", a["title"])
        return dt.date(int(y.group(1)) if y else p.year, 12, 25)
    return next_sunday(p)


def sermon(a):
    t = a["title"]
    m = re.match(r"\s*(.*?)\s*\(\s*([가-힣]+)\s*([0-9][0-9:\-,~ ]*)\)\s*([0-9]{4})\.\s*([0-9]{1,2})\.?\s*([0-9]{1,2})?", t)
    if not m or not a.get("kakao"):
        return None
    title, book, ref, y, mo, d = m.groups()
    if d is None:  # '2025.928' 같은 오타
        mo, d = mo[:-2] or mo, mo[-2:]
    when = f"{y[2:]}.{int(mo)}.{int(d)}"
    return [when, title.strip(), f"{BOOKS.get(book, book)} {ref.strip()}", a["kakao"][0]]


def replace_line(s, name, value):
    new, n = re.subn(rf"const {name}=.*?;\n", lambda _: f"const {name}={value};\n", s, count=1)
    if n != 1:
        sys.exit(f"index.html에서 const {name}= 줄을 찾지 못했습니다")
    return new


def main():
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    s0 = s = open(INDEX, encoding="utf-8").read()

    # 실시간 방송
    for a in d["교회영상"]["articles"]:
        if "실시간" in a["title"] and a.get("links"):
            vid = re.search(r"([A-Za-z0-9_-]{11})$", a["links"][0]).group(1)
            m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", a["title"])
            label = f"{int(m.group(2))}월 {int(m.group(3))}일" if m else ""
            s = replace_line(s, "LIVE", js({"id": vid, "date": label}))
            break

    if "--live-only" in sys.argv:
        d = {"교회영상": d["교회영상"]}

    # 주일설교
    S = [x for x in (sermon(a) for a in d.get("주일설교", {}).get("articles", [])) if x][:8]
    if S:
        s = replace_line(s, "S", js(S))

    # 주보
    arts = [a for a in d.get("주보", {}).get("articles", []) if a.get("files") and a["files"][0].get("url")]
    warnings = []
    if arts:
        newest = max(bulletin_day(a) for a in arts[:3])
        os.makedirs(BDIR, exist_ok=True)
        B, keep = [], set()
        for a in arts:
            sun = bulletin_day(a)
            if (newest - sun).days > DAYS:
                break
            f = a["files"][0]
            ext = os.path.splitext(f["name"])[1].lower() or ".hwp"
            name = f"{sun.isoformat()}{ext}"
            path = os.path.join(BDIR, name)
            if not os.path.exists(path):
                subprocess.run(["curl", "-sfL", "--max-time", "60", "-o", path, f["url"]], check=True)
            keep.add(name)
            link, npages = name, 0
            if ext == ".hwp":  # 1단 6쪽 PDF와 쪽 그림(bulletins/날짜/p1.jpg …)을 만들어 홈페이지에서 보고 내려받게 함
                pdf = f"{sun.isoformat()}.pdf"
                pp = os.path.join(BDIR, pdf)
                pdir = os.path.join(BDIR, sun.isoformat())
                if not os.path.exists(pp) or not os.path.exists(os.path.join(pdir, "p1.jpg")):
                    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "jubo", "build.py"), path, pp,
                                        "--pages", pdir], capture_output=True, text=True)
                    if r.returncode != 0:
                        warnings.append(r.stderr.strip() or f"{name} PDF 변환 실패")
                if os.path.exists(pp):
                    keep.add(pdf)
                    link = pdf
                if os.path.isdir(pdir):
                    npages = len([x for x in os.listdir(pdir) if re.fullmatch(r"p\d+\.jpg", x)])
                    if npages:
                        keep.add(sun.isoformat())
            B.append([f"{sun.year}.{sun.month}.{sun.day}", f"bulletins/{link}", npages])
        for old in os.listdir(BDIR):
            if old not in keep:
                full = os.path.join(BDIR, old)
                shutil.rmtree(full) if os.path.isdir(full) else os.remove(full)
        s = replace_line(s, "B", js(B))

    if s != s0:
        open(INDEX, "w", encoding="utf-8").write(s)
        print("changed")
    else:
        print("unchanged")
    for w in warnings:
        print(f"경고: {w}")


if __name__ == "__main__":
    main()
