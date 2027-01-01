#!/usr/bin/env python3
"""cafe.py의 출력(JSON)으로 index.html의 자동 갱신 부분을 고칩니다.

  python3 -I tools/cafe.py > /tmp/cafe.json
  python3 -I tools/sync.py /tmp/cafe.json
  python3 -I tools/sync.py /tmp/cafe.json --live-only   # 실시간 방송(LIVE)만 고침 (cafe.py --only 9GKT 와 함께)

고치는 곳 (index.html 스크립트 안의 한 줄짜리 배열):
  const LIVE=...;  최신 예배 실시간 방송 유튜브 영상 {id, date, name} — 예: {'id':'SXTuEx6XsW8','date':'12월 25일','name':'성탄예배'}
  const S=[...];   최근 주일 말씀 8편 [날짜, 제목, 본문, 영상 id, kind] (kind 'k'=카카오TV 클립, 'y'=유튜브 영상)
                   사천교회 공식 유튜브(@영천사천교회) RSS에서 받아 온다(2026-12-25 지시: 카페 '주일설교' 게시판
                   대신 유튜브). 지금 LIVE로 걸린 영상과 영상 id·날짜가 같은 것은 빼고, 이미 홈페이지에 있던
                   지난 항목은 RSS에 없는 날짜에 한해 뒤에 남긴다. 최신순 8편.
                   RSS를 읽지 못하면 S는 그대로 두고 '경고:'를 출력한다.
  const B=[...];   최근 두 달 주보 [주일 날짜, 파일 경로, 쪽 그림 수(bulletins/날짜/p1.jpg …, 없으면 0)]
  이번 주 교회소식  #news 카드의 날짜·제목(주일 이름)·테마(.theme)와 const N=[...] [분류('알림'|'모임'|'공지'), 내용]
                   가장 최근 주일 정기 주보(build.py의 parse 결과 'news')에서 뽑는다. 지금 홈페이지에 걸린 소식 날짜보다
                   새 주보일 때만 바꾸고, 주보에서 잘 읽지 못하면(특별 주보·양식 변경 등) 기존 소식을 그대로 둔다.
주보 hwp 파일은 bulletins/YYYY-MM-DD.hwp로 내려받아 tools/jubo/build.py로 1단 6쪽 PDF(YYYY-MM-DD.pdf)를 만들고,
홈페이지에서는 PDF를 내려받게 합니다. PDF 변환에 실패하면 그 주는 hwp를 그대로 걸고 "경고: …"를 출력합니다.
두 달보다 오래된 파일은 지웁니다.
바뀐 것이 있으면 "changed"를, 없으면 "unchanged"를 출력합니다.
"""
import ast, datetime as dt, html, json, os, re, shutil, subprocess, sys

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
    """주보 날짜: 제목의 날짜(2026.12.20) → 없고 '성탄'이 들어가면 그해 12월 25일 →
    '송구영신'이 들어가면 그해 12월 31일(송구영신예배; 다음 주일로 잡으면 1월 3일 정기주보와 겹침) → 아니면 올린 날 다음 주일."""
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
    if "송구영신" in a["title"]:
        return dt.date(p.year if p.month == 12 else p.year - 1, 12, 31)
    return next_sunday(p)


def worship_name(title):
    """카페 제목('2026.12.25 성탄예배 실시간 방송')에서 예배 이름만('성탄예배') 뽑는다. 못 찾으면 '예배'."""
    t = re.sub(r"\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}", " ", title)
    t = re.sub(r"실시간|생중계|방송|유튜브|라이브", " ", t, flags=re.I)
    words = re.findall(r"[가-힣A-Za-z0-9]+", t)
    for i, w in enumerate(words):
        if w.endswith("예배"):
            if w == "예배" and i > 0:      # '부활절 예배'처럼 띄어 쓴 제목
                return words[i - 1] + "예배"
            return w
    return "예배"


def by_date(x):
    return tuple(int(n) for n in x[0].split("."))


YT_RSS = "https://www.youtube.com/feeds/videos.xml?channel_id=UCjXFrmQLdjKzXfuDVWoE4QQ"  # 사천교회 공식 유튜브 @영천사천교회
KST = dt.timezone(dt.timedelta(hours=9))


def yt_feed(url=YT_RSS):
    """사천교회 공식 유튜브 채널 RSS에서 최근 영상 목록을 읽는다. 실패하면 None.
    반환: [{'id', 'title', 'desc', 'published'}] (최신순)."""
    import urllib.request, xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "media": "http://search.yahoo.com/mrss/"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (sacheon-church sync)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            root = ET.fromstring(r.read())
    except Exception as ex:
        print(f"유튜브 RSS 읽기 실패: {ex}", file=sys.stderr)
        return None
    out = []
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("yt:videoId", "", ns) or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            continue
        out.append({"id": vid,
                    "title": (e.findtext("a:title", "", ns) or "").strip(),
                    "desc": (e.findtext("media:group/media:description", "", ns) or "").strip(),
                    "published": (e.findtext("a:published", "", ns) or "").strip()})
    return out


def sermon_item(e):
    """유튜브 RSS 영상 하나 → S 항목 [날짜, 제목, 본문, 영상 id, 'y'].

    - 날짜: 제목의 '2026.12.20' → 없으면 영상 올린 날(한국 날짜)
    - 제목: '작은 베들레헴에 임한 큰 소망 | 2026.12.20 주일예배 설교 | 정연태 위임목사' → '|' 앞부분
    - 본문: 설명의 '본문  미가 5:2-5' 줄 → 제목 괄호 안 구절 → '주일예배 설교'
    """
    t = e["title"]
    m = re.search(r"(20\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})", t)
    if m:
        when = f"{int(m.group(1)) % 100}.{int(m.group(2))}.{int(m.group(3))}"
    elif e.get("published"):
        try:
            p = dt.datetime.fromisoformat(e["published"].replace("Z", "+00:00")).astimezone(KST)
        except ValueError:
            return None
        when = f"{p.year % 100}.{p.month}.{p.day}"
    else:
        return None
    head = re.split(r"[|｜]", t)[0].strip()
    title = re.sub(r"^\s*\[[^\]]{1,20}\]\s*", "", head).strip() or head
    ref = ""
    m = re.search(r"본문\s*[:：]?\s*([^\n]+)", e.get("desc") or "")
    if m:
        ref = m.group(1).strip()
    if not ref:
        m = re.search(r"\(\s*([가-힣]{1,4})\s*(\d+\s*[:：]\s*\d+(?:\s*[-–~]\s*\d+)?)\s*\)", t)
        if m:
            ref = f"{BOOKS.get(m.group(1), m.group(1))} {m.group(2)}"
    return [when, title, ref or "주일예배 설교", e["id"], "y"]


def current_sermons(s):
    """index.html의 const S=[...]에 이미 있는 지난 항목(카페에서 받아 둔 설교)을 읽는다."""
    m = re.search(r"const S=(\[.*?\]);\n", s)
    if not m:
        return []
    try:
        v = ast.literal_eval(m.group(1))
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return []
    return [list(x) for x in v if isinstance(x, (list, tuple)) and len(x) == 5 and all(isinstance(y, str) for y in x)]


def weekly_sermons(rss, live, old):
    """주일 말씀(S): 사천교회 공식 유튜브(@영천사천교회) RSS 영상 + 홈페이지에 이미 있던 지난 항목.

    - RSS 영상이 최신순으로 앞에 오고, 제목·본문은 영상 제목과 설명에서 뽑는다(sermon_item).
    - 지금 LIVE로 걸린 영상은 빼고, 영상 id나 날짜가 같은 것은 RSS 쪽을 남긴다
      (새로 올린 설교 영상이 같은 날짜의 옛 실시간 영상 자리를 대신한다).
    - 예전에 보이던 항목(old)은 RSS가 아직 다 채워지기 전까지 날짜순으로 뒤에 남긴다. 최대 8편.
    """
    live_id = (live or {}).get("id")
    fresh = [x for x in (sermon_item(e) for e in rss or []) if x and x[3] != live_id]
    fids = {x[3] for x in fresh}
    fdates = {x[0] for x in fresh}
    kept = [x for x in old if x[3] != live_id and x[3] not in fids and x[0] not in fdates]
    out, seen, seen_date = [], set(), set()
    for x in sorted(fresh + kept, key=by_date, reverse=True):
        if x[3] in seen or x[0] in seen_date:
            continue
        seen.add(x[3])
        seen_date.add(x[0])
        out.append(x)
    return out[:8]


def replace_line(s, name, value):
    new, n = re.subn(rf"const {name}=.*?;\n", lambda _: f"const {name}={value};\n", s, count=1)
    if n != 1:
        sys.exit(f"index.html에서 const {name}= 줄을 찾지 못했습니다")
    return new


# ---------- 이번 주 교회소식 (주일 정기 주보 → #news 카드 · const N) ----------
NEWS_CARD = re.compile(
    r'(<article class="card">\s*<div class="date">)[^<]*(</div>\s*<h3>)[^<]*(</h3>\s*<div class="theme">)[^<]*'
    r'(</div>\s*<ul class="nlist" id="nlist"></ul>)')
NEWS_DATE = re.compile(r'<article class="card">\s*<div class="date">(\d{4})년 (\d{1,2})월 (\d{1,2})일 주일</div>')
GATHER = re.compile(r"(기도회|예배|인사회|모임|총회|수련회|회의|행사|예식)$")


def sunday_title(text):
    """'신년주일, 예배 시 성찬식이 있습니다 …' → '신년주일' (예배 머리글의 주일 이름). 못 뽑으면 None."""
    m = re.match(r"^(.+?)(?:입니다|,|\.|\(|$)", text.strip())
    t = re.sub(r"\s*입니다$", "", (m.group(1) if m else text).strip()).strip()
    if 2 <= len(t) <= 20 and re.fullmatch(r"[가-힣A-Za-z0-9· ]+", t) and ("주일" in t or t.endswith("절") or t.endswith("예배")):
        return t
    return None


def split_label(body):
    """소식 줄의 '이름: 내용'을 ('이름', '내용')으로 나눈다. 괄호 안이나 시각(6:30)의 콜론은 쓰지 않는다."""
    depth = 0
    for i, ch in enumerate(body):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch in ":：" and depth == 0:
            if 0 < i < len(body) - 1 and body[i - 1].isdigit() and body[i + 1].isdigit():
                continue
            lab, rest = body[:i].strip(), body[i + 1:].strip()
            if 1 <= len(lab) <= 20 and rest and not re.search(r'[()“”"\']', lab):
                return lab, rest
            return None
    return None


def bulletin_news(d, sun):
    """build.parse() 결과(d) → {'title','theme','items': [[분류, 내용], …]}.

    주보 6쪽 '환영' 다음의 한 달 주제(*로 시작)가 테마, 그 뒤 ◆예 배/◆알 림/◆모 임 머리글과 ▪ 항목이 소식이다.
    머리글의 '예배/알림'은 '알림', '모임'은 '모임'으로 두고, 항목 이름이 기도회·예배·인사회 등 모이는 일로 끝나면 '모임'으로 한다.
    '이름: 내용' 꼴은 홈페이지 소식에 맞게 '이름 — 내용'으로 쓴다. 줄이 넘어간 항목은 앞 항목에 이어 붙인다.
    주보 날짜가 sun과 다르거나, 테마·주일 이름·항목 중 하나라도 못 얻으면 None(기존 소식을 그대로 둠).
    """
    if d.get("date") != f"{sun.year}.{sun.month}.{sun.day}":
        return None
    lines = [re.sub(r"\s+", " ", x).strip() for x in d.get("news", []) if x and x.strip()]
    ti = next((i for i, x in enumerate(lines) if x.startswith("*")), None)
    if ti is None:
        return None
    theme = re.sub(r"\s*\(월별[^)]*\)\s*$", "", lines[ti][1:].strip()).strip()  # '월별 주제별 내용은 로비 현수막' 안내는 뺀다
    items, title, cur = [], None, "알림"
    for raw in lines[ti + 1:]:
        m = re.match(r"^([^0-9A-Za-z가-힣(“\"'‘\s]+)\s*(.*)$", raw)
        mark, body = (m.group(1), m.group(2).strip()) if m else ("", raw)
        if not body:
            continue
        if "◆" in mark:  # ◆예 배:/◆알 림:/◆모 임: 머리글
            hm = re.match(r"^([가-힣](?:\s*[가-힣]){0,2})\s*[:：]\s*(.*)$", body)
            head = re.sub(r"\s+", "", hm.group(1)) if hm else ""
            if head in ("예배", "알림", "모임", "공지"):
                rest = hm.group(2).strip()
                cur = {"모임": "모임", "공지": "공지"}.get(head, "알림")
                if head == "예배" and rest and title is None:
                    title = sunday_title(rest)
                if not rest:
                    continue
                body = rest
        if not mark:  # 기호 없이 이어지는 줄은 앞 항목에 붙인다
            if items:
                items[-1][1] += " " + body
            continue
        lm = split_label(body)
        cat = "모임" if lm and GATHER.search(re.sub(r"\s+", "", lm[0])) else cur
        items.append([cat, f"{lm[0]} — {lm[1]}" if lm else body])
    if not title:  # 예배 머리글에 주일 이름이 없으면 월중 행사 'N(주):이름'에서 찾는다
        for ev in d.get("events", []):
            em = re.match(rf"^{sun.day}\(주\)\s*[:：]\s*([^,]+)", ev)
            if em:
                title = sunday_title(em.group(1))
                break
    if not (theme and title and items):
        return None
    return {"title": title, "theme": theme, "items": items}


def jsq(v):
    """index.html의 const N처럼 홑따옴표를 쓰는 한 줄짜리 JS 문자열. 홑따옴표와 '<'는 이스케이프해서 안전하게."""
    s = json.dumps(v, ensure_ascii=False)[1:-1].replace('\\"', '"').replace("'", "\\'").replace("<", "\\u003c")
    return "'" + s + "'"


def news_date(s):
    """index.html #news 카드에 지금 걸린 소식 날짜(없으면 None)."""
    m = NEWS_DATE.search(s)
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def apply_news(s, sun, news):
    """#news 카드의 날짜·제목·테마와 const N= 줄을 바꾼다. 카드나 N 줄을 못 찾으면 None."""
    if not NEWS_CARD.search(s):
        return None
    day = html.escape(f"{sun.year}년 {sun.month}월 {sun.day}일 주일")
    s = NEWS_CARD.sub(lambda m: m.group(1) + day + m.group(2) + html.escape(news["title"]) + m.group(3)
                      + html.escape(news["theme"]) + m.group(4), s, count=1)
    nval = "[" + ", ".join("[" + ", ".join(jsq(v) for v in item) + "]" for item in news["items"]) + "]"
    s, n = re.subn(r"const N=\[.*?\];\n", lambda _: f"const N={nval};\n", s, count=1)
    return s if n == 1 else None


def latest_bulletin_news(arts, newest):
    """가장 최근 주일 정기 주보에서 소식을 뽑는다. (날짜, 소식) 또는 (날짜, None, 이유)."""
    sundays = sorted((bulletin_day(a) for a in arts
                      if bulletin_day(a).weekday() == 6 and (newest - bulletin_day(a)).days <= DAYS), reverse=True)
    if not sundays:
        return None, None, ""
    sun = sundays[0]
    hwp = os.path.join(BDIR, f"{sun.isoformat()}.hwp")
    if not os.path.exists(hwp):
        return sun, None, "hwp 파일이 없음"
    try:
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "jubo", "build.py"), hwp, "--news-json"],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            lines = [x for x in r.stderr.strip().splitlines() if x.strip()]
            return sun, None, lines[-1] if lines else f"build.py 종료 코드 {r.returncode}"
        data = json.loads(r.stdout)   # 특별 주보면 null
    except Exception as ex:  # olefile 없음·주보 양식 변경 등 — 기존 소식을 그대로 둔다
        return sun, None, f"{type(ex).__name__}: {ex}"
    if data is None:
        return sun, None, "특별 주보(정기 주보가 아님)"
    news = bulletin_news(data, sun)
    return sun, news, "" if news else "주보에서 주일 이름·테마·소식 항목을 다 얻지 못함"


def main():
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    s0 = s = open(INDEX, encoding="utf-8").read()
    warnings = []

    # 실시간 방송: 카페 제목에서 날짜와 예배 이름(성탄예배·주일예배·송구영신예배 …)을 뽑는다
    live = None
    for a in d["교회영상"]["articles"]:
        if "실시간" in a["title"] and a.get("links"):
            vid = re.search(r"([A-Za-z0-9_-]{11})$", a["links"][0]).group(1)
            m = re.search(r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})", a["title"])
            if m:
                label = f"{int(m.group(2))}월 {int(m.group(3))}일"
            else:
                p = posted(a)
                label = f"{p.month}월 {p.day}일"
            live = {"id": vid, "date": label, "name": worship_name(a["title"])}
            s = replace_line(s, "LIVE", js(live))
            break

    if "--live-only" in sys.argv:
        d = {"교회영상": d["교회영상"]}

    # 주일 말씀: 사천교회 공식 유튜브(@영천사천교회) RSS에서 받아 온다(카페 '주일설교' 게시판 대신)
    if "--live-only" not in sys.argv:
        rss = yt_feed()
        if rss is None:
            warnings.append("유튜브 RSS를 읽지 못해 주일 말씀은 그대로 두었습니다")
        else:
            S = weekly_sermons(rss, live, current_sermons(s))
            if S:
                s = replace_line(s, "S", js(S))

    # 주보
    arts = [a for a in d.get("주보", {}).get("articles", []) if a.get("files") and a["files"][0].get("url")]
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

        # 이번 주 교회소식: 가장 최근 주일 정기 주보에서 읽어 소식 카드에 걸고, 지금 건 소식보다 새 주보일 때만 바꾼다
        sun, news, why = latest_bulletin_news(arts, newest)
        if sun:
            cur = news_date(s)
            if cur is not None and sun <= cur:
                pass
            elif news is None:
                print(f"교회소식: {sun.isoformat()} 주보에서 소식을 읽지 못해 그대로 두었습니다({why})")
            else:
                ns = apply_news(s, sun, news)
                if ns is None:
                    print(f"교회소식: index.html에서 소식 카드나 const N= 줄을 찾지 못해 그대로 두었습니다")
                else:
                    s = ns

    if s != s0:
        open(INDEX, "w", encoding="utf-8").write(s)
        print("changed")
    else:
        print("unchanged")
    for w in warnings:
        print(f"경고: {w}")


if __name__ == "__main__":
    main()
