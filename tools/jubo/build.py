#!/usr/bin/env python3
"""카페에 올라온 한글(hwp) 주보를 1단 6쪽 PDF(가로 150mm x 세로 300mm)로 만듭니다.

  python3 tools/jubo/build.py bulletins/2026-12-13.hwp            # → bulletins/2026-12-13.pdf
  python3 tools/jubo/build.py 주보.hwp 결과.pdf --html 확인.html  # HTML도 함께 저장
  python3 tools/jubo/build.py 주보.hwp 결과.pdf --pages 폴더      # 홈페이지에서 넘겨 보는 쪽 그림 p1.jpg … p6.jpg

쪽 구성
  1 표지 (사진, 표어, 섬기는 분들)       2 주일 낮 예배 + 예배 봉사위원
  3 오후 찬양예배, 수요기도회, 새벽기도회 4 주간 성경공부 (+ 성경공부·목장 전도 현황)
  5 탈무드(목회 칼럼), 월중 행사, 예배시간 안내   6 교회 소식·알림, 향기로운 예물 (+ 기도하는 선교지)
주보 틀(제목 글자)을 찾지 못하면 오류로 멈춥니다(종료 코드 2). 그때는 PDF를 만들지 않습니다.
필요한 것: olefile, node + playwright(크로미움)
"""
import html, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hwp import extract  # noqa: E402


class JuboError(Exception):
    pass


# ---------- 글자 다듬기 ----------
PUA = re.compile("[\ue000-\uf8ff\u2671]")  # 사용자 정의 글자와 ♱(글꼴에 없음)


def norm(s):
    return re.sub(r"\s+", "", PUA.sub("", s))


def clean(s):
    s = PUA.sub("", s).strip()
    s = re.sub(r"^[-─—–_~]+|[-─—–_~]+$", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    star = s.startswith("*")
    core = s[1:].strip() if star else s
    toks = core.split(" ")
    if len(toks) > 1 and all(len(t) == 1 for t in toks):  # "기   도" → "기도"
        core = "".join(toks)
    return ("*" if star else "") + core


def e(s):
    return html.escape(s or "")


# ---------- 내용 정리 ----------
def find(blocks, key, start=0):
    for i in range(start, len(blocks)):
        b = blocks[i]
        if b["t"] == "p" and key in norm(b["text"]):
            return i
    raise JuboError(f"주보에서 '{key}' 제목을 찾지 못했습니다")


def next_tbl(blocks, i):
    for j in range(i + 1, len(blocks)):
        if blocks[j]["t"] == "tbl":
            return j, blocks[j]
    raise JuboError("표를 찾지 못했습니다")


def grid(t):
    rows = {}
    for c in t["cells"]:
        rows.setdefault(c["r"], {})[c["c"]] = c
    return rows


def order(t):
    """예배 순서 표 → (시간들, 인도, [[순서, 내용, 맡은이], ...], 꼬리말)"""
    rows = grid(t)
    times, leader, items, notes = [], "", [], []
    for r in sorted(rows):
        cells = rows[r]
        txt = {c: " ".join(clean(x) for x in cells[c]["lines"]).strip() for c in cells}
        if r == 0:
            for c in sorted(cells):
                for ln in cells[c]["lines"]:
                    ln = clean(ln)
                    if ln.startswith("인도"):
                        leader = re.sub(r"^인도\s*[:：]\s*", "", ln)
                    elif ln:
                        times.append(ln)
            continue
        cols = sorted(c for c in txt if txt[c])
        if not cols:
            continue
        name = txt.get(0, "")
        last = max(rows[r]) if rows[r] else 0
        who = txt.get(last, "") if last > 1 else ""
        mid = " ".join(txt[c] for c in cols if c not in (0, last) or (c == last and last <= 1 and c != 0))
        if name and not mid and not who and len(cols) == 1 and name.startswith("*") and len(name) > 6:
            notes.append(name.lstrip("*").strip())
            continue
        if not name and items:  # "(신. 17 쪽)" 같은 덧붙임
            items[-1][1] = (items[-1][1] + " " + mid + (" " + who if who else "")).strip()
            continue
        items.append([name, mid, who])
    return times, leader, items, notes


def table_html(t, cls=""):
    rows = grid(t)
    nr = max(rows) + 1 if rows else 0
    out = [f'<table class="grid {cls}">']
    for r in range(nr):
        out.append("<tr>")
        for c in sorted(rows.get(r, {})):
            cell = rows[r][c]
            attrs = (f' rowspan="{cell["rs"]}"' if cell["rs"] > 1 else "") + (f' colspan="{cell["cs"]}"' if cell["cs"] > 1 else "")
            out.append(f"<td{attrs}>" + "<br>".join(e(clean(x)) for x in cell["lines"]) + "</td>")
        out.append("</tr>")
    out.append("</table>")
    return "".join(out)


def parse(blocks):
    d = {}
    # 표지
    i = find(blocks, "교회창립")
    m = re.search(r"창립\s*[:：]\s*([\d.]+?)\.?\s+제\s*(\d+)\s*주년\s*(\d+)\s*호\s+(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", PUA.sub("", blocks[i]["text"]))
    if not m:
        raise JuboError("표지의 '교회창립 … 제 N 주년 N호 날짜' 줄을 읽지 못했습니다")
    d["founded"], d["anniv"], d["issue"] = m.group(1).rstrip(".") + ".", m.group(2), m.group(3)
    d["date"] = f"{m.group(4)}.{int(m.group(5))}.{int(m.group(6))}"
    j = find(blocks, "교회표어")
    d["motto_year"] = clean(blocks[j]["text"])
    motto, ref = [], ""
    for b in blocks[j + 1:j + 6]:
        if b["t"] != "p":
            break
        tx = clean(b["text"])
        if tx.startswith("("):
            ref = tx
            break
        motto.append(tx)
    d["motto"] = re.sub(r"^[“\"']|[”\"']$", "", " ".join(motto)).strip()
    d["motto_ref"] = ref
    _, st = next_tbl(blocks, j)
    staff_txt = " ".join(" ".join(c["lines"]) for c in st["cells"])
    labels = ["원로목사", "은퇴목사", "협동목사", "부목사", "전도사", "원로장로", "은퇴장로", "협동장로", "시무장로",
              "찬양대지휘", "피아노반주", "오르간반주"]
    pat = "|".join(r"\s*".join(lab) for lab in labels)
    parts = re.split(rf"({pat})\s*[:：]", staff_txt)
    staff = {}
    for k in range(1, len(parts) - 1, 2):
        staff[norm(parts[k])] = " ".join(parts[k + 1].split())
    if len(staff) < 5:
        raise JuboError("섬기는 분들 표를 읽지 못했습니다")
    d["staff"] = [(lab, staff[lab]) for lab in labels if staff.get(lab)]

    # 예배
    i = find(blocks, "주일낮예배")
    _, t = next_tbl(blocks, i)
    d["main"] = order(t)
    i = find(blocks, "봉사위원")
    d["volunteer_title"] = clean(blocks[i]["text"])
    _, t = next_tbl(blocks, i)
    d["volunteer"] = table_html(t, "vol")
    i = find(blocks, "오후찬양예배")
    k, t = next_tbl(blocks, i)
    d["pm"] = order(t)
    d["pm_next"] = ""
    if blocks[k + 1]["t"] == "p" and "다음" in blocks[k + 1]["text"]:
        d["pm_next"] = clean(blocks[k + 1]["text"]).strip("()")
    i = find(blocks, "수요기도회")
    _, t = next_tbl(blocks, i)
    d["wed"] = order(t)
    i = find(blocks, "새벽기도회")
    k, t = next_tbl(blocks, i)
    dawn = [clean(x) for c in sorted(t["cells"], key=lambda c: c["c"]) for x in c["lines"]]
    d["dawn"] = dawn
    q = find(blocks, "주간성경공부")
    d["quiz_range"] = " ".join(clean(b["text"]) for b in blocks[k + 1:q] if b["t"] == "p")
    # 성경공부 문제
    _, t6 = next_tbl(blocks, q)
    k7, t7 = next_tbl(blocks, blocks.index(t6))
    qs = " ".join(PUA.sub("", x) for x in t7["cells"][0]["lines"])
    qs = re.sub(r"\s+", " ", qs)
    items = re.split(r"(?:(?<=\s)|^)(?=\d{1,2}\.\s)", qs)
    quiz = []
    for it in items:
        it = it.strip()
        mm = re.match(r"(\d{1,2})\.\s*(.*?)\s*(①.*)$", it)
        if not mm:
            continue
        ch = [c.strip() for c in re.split(r"[①②③④]", mm.group(3)) if c.strip()]
        quiz.append([mm.group(1), mm.group(2), ch])
    if len(quiz) < 5:
        raise JuboError("주간 성경공부 문제를 읽지 못했습니다")
    d["quiz"] = quiz
    # 목회 칼럼
    i = find(blocks, "탈무드")
    d["col_title"] = clean(blocks[i]["text"])
    sub = blocks[i + 1]
    d["col_sub"] = clean(sub["text"]) if sub["t"] == "p" else ""
    _, t = next_tbl(blocks, i)
    lines = [PUA.sub("", x).strip() for x in t["cells"][0]["lines"]]
    sign = [x for x in lines if re.match(r"^\d{4}\s*\.", x) or "목자" in x or x.endswith("목사")]
    d["col_body"] = [x for x in lines if x not in sign]
    d["col_sign"] = [x for x in sign]
    # 월중 행사
    i = find(blocks, "월중행사")
    d["events_title"] = clean(blocks[i]["text"])
    k, t = next_tbl(blocks, i)
    ev = " ".join(PUA.sub("", x) for x in t["cells"][0]["lines"])
    ev = re.sub(r"\s+", " ", ev)
    evs = [x.strip(" ,") for x in re.split(r"(?=(?<!\d)\d{1,2}\([월화수목금토주일]\)\s*[:：])", ev) if x.strip(" ,")]
    def day(x):
        mm = re.match(r"(\d{1,2})\(", x)
        return int(mm.group(1)) if mm else 99
    d["events"] = sorted(evs, key=day)
    # 성경공부·전도 현황, 선교지
    k2, t = next_tbl(blocks, k)
    d["stats"] = table_html(t, "stats")
    k3, t = next_tbl(blocks, k2)
    mis = " ".join(" ".join(c["lines"]) for c in t["cells"])
    d["missions"] = [x.strip() for x in re.split(r",", re.sub(r"\s+", " ", PUA.sub("", mis))) if x.strip()]
    i = find(blocks, "예배시간안내")
    _, t = next_tbl(blocks, i)
    d["times"] = table_html(t, "times")
    # 교회 소식, 향기로운 예물
    s = find(blocks, "환영")
    g = find(blocks, "향기로운예물")
    news = []
    for b in blocks[s:g]:
        if b["t"] != "p":
            continue
        tx = PUA.sub("", b["text"]).strip()
        if not news or not re.match(r"^[0-9A-Za-z가-힣(“\"'‘]", tx):  # 기호로 시작하면 새 항목
            news.append(tx)
        else:
            news[-1] += " " + tx
    d["news"] = news
    off = []
    for b in blocks[g + 1:g + 12]:
        if b["t"] != "p" or not b["box"]:
            break
        mm = re.match(r"^☉\s*(.+?)\s*☉\s*(.*)$", b["text"])
        if mm:
            off.append([clean(mm.group(1)), mm.group(2).strip()])
        elif off:
            off[-1][1] += " " + b["text"].strip()
    if not off:
        raise JuboError("향기로운 예물을 읽지 못했습니다")
    d["offerings"] = off
    return d


# ---------- HTML ----------
def order_html(o, extra_head=""):
    times, leader, items, notes = o
    h = ['<div class="meta">', f'<span>{" · ".join(e(x) for x in times)}</span>', f'<span>인도 {e(leader)}</span>' if leader else "", "</div>"]
    h.append('<table class="order">')
    for name, mid, who in items:
        star = name.startswith("*")
        nm = name.lstrip("*")
        h.append(f'<tr><th>{"<i>*</i>" if star else ""}{e(nm)}</th><td>{e(mid)}</td><td class="who">{e(who)}</td></tr>')
    h.append("</table>")
    for n in notes:
        h.append(f'<p class="note">* {e(n)}</p>')
    return "".join(h)


def news_html(news):
    out = ['<ul class="news">']
    for n in news:
        mm = re.match(r"^([^0-9A-Za-z가-힣(“\"'‘\s]+)\s*(.*?)\s*[⏹■□]?$", n)
        mark, body = (mm.group(1), mm.group(2)) if mm else ("", n)
        m = re.match(r"^([^:：]{1,6}?)\s*[:：]\s*(.*)$", body)
        if mark[:1] in "◎◆" and len(norm(body)) <= 4:
            out.append(f'<li class="head"><b>{e(clean(body))}</b></li>')
        elif mark[:1] in "◎◆" and m:
            out.append(f'<li class="head"><b>{e(clean(m.group(1)))}</b>{e(m.group(2))}</li>')
        elif mark[:1] in "⏹■□":
            out.append(f'<li class="box">{e(body)}</li>')
        elif mark[:1] == "*":
            out.append(f'<li class="star">{e(body)}</li>')
        else:
            out.append(f"<li>{e(re.sub(r'\s+', ' ', body))}</li>")
    out.append("</ul>")
    return "".join(out)


def page(n, title, body, d, cls=""):
    return f'''<section class="pg {cls}"><header class="ph"><span class="pt">{e(title)}</span><span class="pd">사천교회 주보 · {e(d["date"])}</span></header>
<div class="body">{body}</div><footer class="pf">{n} / 6</footer></section>'''


def render(d):
    css = open(os.path.join(HERE, "jubo.css"), encoding="utf-8").read()
    names = {"부목사": "부 목 사", "전도사": "전 도 사"}
    staff, first3 = [], True
    for lab, who in d["staff"]:
        pill = "p1" if lab.endswith("목사") or lab == "전도사" else "p2" if lab.endswith("장로") else "p3"
        gap = ""
        if pill == "p3" and first3:
            gap, first3 = " gap", False
        staff.append(f'<div class="srow{gap}"><span class="pill {pill}">{e(names.get(lab, lab))}</span><span>{e(who)}</span></div>')
    y, mo, dd = d["date"].split(".")
    cover = f'''<section class="pg cover">
<div class="photo"><img src="cover.jpg" alt="">
<div class="founded">교회창립 : {e(d["founded"])}</div>
<div class="issue"><span>제 {e(d["anniv"])} 주년 {e(d["issue"])}호</span><span>{e(y)}. {e(mo)}. {e(dd)}</span></div>
<div class="mottoy">{e(d["motto_year"])}</div>
<div class="motto">{e(d["motto"])}</div>
<div class="mref">{e(d["motto_ref"])}</div></div>
<div class="band"><img class="emb" src="emblem.png" alt=""><div class="den">대한예수교<span class="jang"><span>장</span><span>로</span><span>회</span></span></div><div class="nm">사천교회</div>
<div class="pastor">위임목사 <b>정연태</b></div></div>
<div class="staff">{"".join(staff)}</div></section>'''
    p2 = order_html(d["main"]) + f'<h3>{e(d["volunteer_title"])}</h3>' + d["volunteer"]
    p3 = (order_html(d["pm"]) + (f'<p class="note">다음 주 찬양 : {e(d["pm_next"].split(":", 1)[-1].strip())}</p>' if d["pm_next"] else "")
          + '<h2>수요 기도회</h2>' + order_html(d["wed"])
          + '<h2>새벽 기도회</h2><div class="dawn">' + " · ".join(e(x) for x in d["dawn"]) + "</div>")
    events = f'<h2>{e(d["events_title"])}</h2><ul class="events">' + "".join(
        f'<li><b>{e(m.group(1))}</b>{e(m.group(2))}</li>' if (m := re.match(r"^(\d{1,2}\([^)]*\))\s*[:：]\s*(.*)$", x)) else f"<li>{e(x)}</li>"
        for x in d["events"]) + "</ul>"
    quiz = "".join(f'<li><p class="q"><b>{e(n)}.</b> {e(q)}</p><ol class="ch">' + "".join(f"<li>{e(c)}</li>" for c in ch) + "</ol></li>" for n, q, ch in d["quiz"])
    # 4 주간 성경공부
    p4 = (f'<div class="meta"><span>{e(d["quiz_range"])}</span><span>목장 ______ 성명 ______ 점수 ____</span></div><ol class="quiz">{quiz}</ol>'
          + '<h2>성경공부 · 목장 전도</h2>' + d["stats"])
    # 5 탈무드, 월중 행사, 예배시간 안내
    p5 = ((f'<h3 class="ctitle">{e(d["col_sub"])}</h3>' if d["col_sub"] else "")
          + "".join(f"<p class=\"col\">{e(x)}</p>" for x in d["col_body"])
          + '<p class="sign">' + "<br>".join(e(x) for x in d["col_sign"]) + "</p>"
          + events + '<h2>예배시간 안내</h2>' + d["times"])
    # 6 알림, 향기로운 예물
    p6 = (news_html(d["news"])
          + '<h2>향기로운 예물</h2><div class="offer">' + "".join(f'<div class="ofr"><span class="pill p3">{e(k)}</span><p>{e(v)}</p></div>' for k, v in d["offerings"]) + "</div>"
          + '<h2>기도하는 선교지</h2><p class="missions">' + " · ".join(e(x) for x in d["missions"]) + "</p>")
    pages = [cover, page(2, "주일 낮 예배", p2, d), page(3, "오후 찬양 예배", p3, d), page(4, "주간 성경공부", p4, d),
             page(5, d["col_title"], p5, d), page(6, "교회 소식과 알림", p6, d)]
    return f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>사천교회 주보 {e(d["date"])}</title>
<link href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@700&family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<style>{css}</style></head><body>{"".join(pages)}</body></html>'''


def main():
    args = sys.argv[1:]
    hp = None
    if "--html" in args:
        k = args.index("--html")
        hp = args[k + 1]
        del args[k:k + 2]
    pages = None
    if "--pages" in args:  # 쪽 그림(p1.jpg …)을 저장할 폴더
        k = args.index("--pages")
        pages = os.path.abspath(args[k + 1])
        del args[k:k + 2]
    src = args[0]
    pdf = args[1] if len(args) > 1 else os.path.splitext(src)[0] + ".pdf"
    try:
        d = parse(extract(src))
    except JuboError as ex:
        print(f"주보 변환 실패({os.path.basename(src)}): {ex}", file=sys.stderr)
        sys.exit(2)
    tmp = os.path.join(HERE, f".tmp-{os.getpid()}.html")  # cover.jpg 등을 상대경로로 읽도록 같은 폴더에 둠
    open(tmp, "w", encoding="utf-8").write(render(d))
    try:
        r = subprocess.run(["node", os.path.join(HERE, "render.js"), tmp, os.path.abspath(pdf)] + ([pages] if pages else []),
                           capture_output=True, text=True)
        if hp:
            os.replace(tmp, hp)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if r.returncode != 0:
        print(f"주보 변환 실패({os.path.basename(src)}): {r.stderr.strip() or r.stdout.strip()}", file=sys.stderr)
        if os.path.exists(pdf):
            os.remove(pdf)
        sys.exit(2)
    print(pdf)


if __name__ == "__main__":
    main()
