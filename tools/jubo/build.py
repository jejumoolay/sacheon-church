#!/usr/bin/env python3
"""카페에 올라온 한글(hwp) 주보를 1단 6쪽 PDF(가로 150mm x 세로 300mm)로 만듭니다.
성탄절처럼 주일 낮 예배 틀이 없는 2쪽 2단 낱장 주보는 표지 + 예배마다 한 쪽 + 교회 소식 쪽으로 만듭니다.

  python3 tools/jubo/build.py bulletins/2026-12-13.hwp            # → bulletins/2026-12-13.pdf
  python3 tools/jubo/build.py 주보.hwp 결과.pdf --html 확인.html  # HTML도 함께 저장
  python3 tools/jubo/build.py 주보.hwp 결과.pdf --pages 폴더      # 홈페이지에서 넘겨 보는 쪽 그림 p1.jpg … p6.jpg

쪽 구성
  1 표지 (사진, 표어, 섬기는 분들)       2 주일 낮 예배 + 예배 봉사위원
  3 오후 찬양예배, 수요기도회(없는 주보는 생략), 새벽기도회
  4 주간 성경공부(없는 주보는 그 자리의 특별 예식) (+ 성경공부·목장 전도 현황)
  5 탈무드(목회 칼럼), 월중 행사, 예배시간 안내   6 교회 소식·알림, 향기로운 예물 (+ 기도하는 선교지)
송년주일처럼 수요기도회·주간 성경공부 칸이 없는 양식은 빈 값으로 보고 그 칸만 생략합니다
(그 자리에 송구영신·은퇴예식 같은 상자가 들어오면 그 내용을 대신 그립니다).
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


def find_opt(blocks, key, start=0):
    """주보 양식에 따라 아예 없는 제목(수요기도회·주간 성경공부 등)은 None을 돌려준다."""
    for i in range(start, len(blocks)):
        b = blocks[i]
        if b["t"] == "p" and key in norm(b["text"]):
            return i
    return None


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
    kpm, t = next_tbl(blocks, i)
    d["pm"] = order(t)
    d["pm_sub"] = " ".join(clean(b["text"]) for b in blocks[i + 1:kpm] if b["t"] == "p" and not b["box"])
    d["pm_next"] = ""
    if blocks[kpm + 1]["t"] == "p" and "다음" in blocks[kpm + 1]["text"]:
        d["pm_next"] = clean(blocks[kpm + 1]["text"]).strip("()")
    # 수요기도회 — 송년주일처럼 이 칸이 없는 주보도 있어 빈 값으로 둔다
    iw = find_opt(blocks, "수요기도회")
    d["wed"] = order(next_tbl(blocks, iw)[1]) if iw is not None else None
    i = find(blocks, "새벽기도회")
    k, t = next_tbl(blocks, i)
    dawn = [clean(x) for c in sorted(t["cells"], key=lambda c: c["c"]) for x in c["lines"]]
    d["dawn"] = dawn
    # 수요기도회 자리에 다른 예배 안내 상자(예: 송구영신)가 대신 들어온 경우
    d["extra_service"] = None
    for bi in range(kpm + 1, i):
        b = blocks[bi]
        if b["t"] == "p" and b["box"].startswith("G") and "수요기도회" not in norm(b["text"]):
            lines = [clean(nb["text"]) for nb in blocks[bi + 1:i] if nb["t"] == "p" and not nb["box"]]
            d["extra_service"] = {"title": clean(b["text"]), "lines": [x for x in lines if x]}
            break
    # 주간 성경공부 — 이 칸이 없는 주보도 있어 빈 값으로 둔다
    q = find_opt(blocks, "주간성경공부", k + 1)
    d["quiz_range"], d["quiz"] = "", []
    d["p4_extra"] = None
    if q is not None:
        d["quiz_range"] = " ".join(clean(b["text"]) for b in blocks[k + 1:q] if b["t"] == "p" and not b["box"])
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
    else:
        # 주간 성경공부 자리에 다른 상자(예: 은퇴예식)가 대신 들어온 경우
        for bi in range(k + 1, len(blocks)):
            b = blocks[bi]
            if b["t"] == "p" and "탈무드" in norm(b["text"]):
                break
            if b["t"] == "p" and b["box"].startswith("G"):
                _, tt = next_tbl(blocks, bi)
                d["p4_extra"] = {"title": clean(b["text"]), "lines": [clean(x) for x in tt["cells"][0]["lines"]]}
                break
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


def svcbox_html(x):
    """수요기도회 자리에 대신 온 예배 안내(송구영신): 제목 상자 + 설명 줄들."""
    sub, dates, notes = "", [], []
    for ln in x["lines"]:
        if re.search(r"\d{1,2}월\s*\d|\d{1,2}:\d{2}|오전|오후", ln):
            dates.append(ln)
        elif ln.startswith("(") and ln.endswith(")"):
            notes.append(ln.strip("()"))
        elif not sub:
            sub = ln
        else:
            notes.append(ln)
    h = [f'<h2>{e(x["title"])}</h2><div class="svcbox">']
    if sub:
        h.append(f'<div class="sbt">{e(sub)}</div>')
    for x1 in dates:
        h.append(f'<div class="sbd">{e(x1)}</div>')
    for x1 in notes:
        h.append(f'<div class="sbn">{e(x1)}</div>')
    h.append("</div>")
    return "".join(h)


def rite_html(x, with_title=True):
    """주간 성경공부 자리에 대신 온 예식 순서(은퇴예식): '▶ 순서 / 맡은이' 줄과 긴 선포문."""
    h = [(f'<h2>{e(x["title"])}</h2>' if with_title else "") + '<div class="rite">']
    for ln in x["lines"]:
        if ln.startswith("▶"):
            tx = ln.lstrip("▶").strip()
            if "/" in tx:
                lab, who = tx.split("/", 1)
                lab, who = clean(lab), clean(who).strip("()")
            else:
                lab, who = clean(tx), ""
            h.append(f'<div class="rr"><b>{e(lab)}</b><span>{e(who)}</span></div>')
        elif ln:
            h.append(f'<p class="rt">{e(ln)}</p>')
    h.append("</div>")
    return "".join(h)


def page(n, title, body, d, cls="", total=6, label="사천교회 주보", fs=None):
    fsa = f' data-fs="{fs}"' if fs else ""
    return f'''<section class="pg {cls}"><header class="ph"><span class="pt">{e(title)}</span><span class="pd">{e(label)} · {e(d["date"])}</span></header>
<div class="body"{fsa}>{body}</div><footer class="pf">{n} / {total}</footer></section>'''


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
    pm_sub = d.get("pm_sub", "").strip("()").strip()
    p3 = (order_html(d["pm"]) + (f'<p class="note">{e(pm_sub)}</p>' if pm_sub else "")
          + (f'<p class="note">다음 주 찬양 : {e(d["pm_next"].split(":", 1)[-1].strip())}</p>' if d["pm_next"] else "")
          + (svcbox_html(d["extra_service"]) if d.get("extra_service") else "")
          + ('<h2>수요 기도회</h2>' + order_html(d["wed"]) if d.get("wed") else "")
          + '<h2>새벽 기도회</h2><div class="dawn">' + " · ".join(e(x) for x in d["dawn"]) + "</div>")
    events = f'<h2>{e(d["events_title"])}</h2><ul class="events">' + "".join(
        f'<li><b>{e(m.group(1))}</b>{e(m.group(2))}</li>' if (m := re.match(r"^(\d{1,2}\([^)]*\))\s*[:：]\s*(.*)$", x)) else f"<li>{e(x)}</li>"
        for x in d["events"]) + "</ul>"
    quiz = "".join(f'<li><p class="q"><b>{e(n)}.</b> {e(q)}</p><ol class="ch">' + "".join(f"<li>{e(c)}</li>" for c in ch) + "</ol></li>" for n, q, ch in d["quiz"])
    # 4 주간 성경공부 (없는 주보는 칸을 비우고, 그 자리의 특별 예식이 있으면 그 이름을 쪽 제목으로)
    p4 = (f'<div class="meta"><span>{e(d["quiz_range"])}</span><span>목장 ______ 성명 ______ 점수 ____</span></div><ol class="quiz">{quiz}</ol>' if d["quiz"] else "")
    if d.get("p4_extra"):
        p4 += rite_html(d["p4_extra"], with_title=bool(d["quiz"]))   # 쪽 제목과 겹치지 않게 제목은 한 번만
    p4 += '<h2>성경공부 · 목장 전도</h2>' + d["stats"]
    p4_title = "주간 성경공부" if d["quiz"] else (spaced(d["p4_extra"]["title"]) if d.get("p4_extra") else "성경공부 · 목장 전도")
    # 5 탈무드, 월중 행사, 예배시간 안내
    p5 = ((f'<h3 class="ctitle">{e(d["col_sub"])}</h3>' if d["col_sub"] else "")
          + "".join(f"<p class=\"col\">{e(x)}</p>" for x in d["col_body"])
          + '<p class="sign">' + "<br>".join(e(x) for x in d["col_sign"]) + "</p>"
          + events + '<h2>예배시간 안내</h2>' + d["times"])
    # 6 알림, 향기로운 예물
    p6 = (news_html(d["news"])
          + '<h2>향기로운 예물</h2><div class="offer">' + "".join(f'<div class="ofr"><span class="pill p3">{e(k)}</span><p>{e(v)}</p></div>' for k, v in d["offerings"]) + "</div>"
          + '<h2>기도하는 선교지</h2><p class="missions">' + " · ".join(e(x) for x in d["missions"]) + "</p>")
    pages = [cover, page(2, "주일 낮 예배", p2, d), page(3, "오후 찬양 예배", p3, d), page(4, p4_title, p4, d),
             page(5, d["col_title"], p5, d), page(6, "교회 소식과 알림", p6, d)]
    return f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>사천교회 주보 {e(d["date"])}</title>
<link href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@700&family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<style>{css}</style></head><body>{"".join(pages)}</body></html>'''


# ---------- 특별 주보 (성탄절처럼 2쪽 2단으로 된 낱장 주보) ----------
STAFF_LABELS = ["담임목사", "위임목사", "원로목사", "은퇴목사", "협동목사", "부목사", "전도사", "원로장로", "은퇴장로",
                "협동장로", "시무장로", "찬양대지휘", "피아노반주", "오르간반주"]


def is_special(blocks):
    """주일 낮 예배 틀이 없고, 제목 상자(G…) 아래 예배 순서 표가 있으면 특별 주보로 본다."""
    keys = [norm(b["text"]) for b in blocks if b["t"] == "p"]
    if any("주일낮예배" in k for k in keys):
        return False
    return any(b["t"] == "p" and b["box"].startswith("G") and "예배" in norm(b["text"]) for b in blocks)


def nice_time(x):
    x = clean(x)
    x = re.sub(r"(\d)\s*\.\s*(\d{2})\b", r"\1시 \2분", x)   # 5. 30 → 5시 30분
    x = re.sub(r"(\d)\s+시", r"\1시", x)                     # 11 시 → 11시
    return x


def parse_special(blocks):
    d = {"services": [], "quotes": [], "news": [], "staff": [], "title": ""}
    txt = [PUA.sub("", b["text"]) if b["t"] == "p" else "" for b in blocks]
    for t in txt:
        m = re.search(r"제\s*(\d+)\s*주년.*?(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", t)
        if m and "date" not in d:
            d["anniv"], d["date"] = m.group(1), f"{m.group(2)}.{int(m.group(3))}.{int(m.group(4))}"
        m = re.search(r"창립\s*[:：]\s*([\d.\s]+\d)", t)
        if m and "founded" not in d:
            d["founded"] = re.sub(r"\s+", "", m.group(1)) + "."
        m = re.match(r"^\s*축\s*\)\s*(.+)$", t)
        if m:
            d["title"] = "축 " + re.sub(r"\s+", "", m.group(1))
    if "date" not in d:
        raise JuboError("특별 주보에서 '제 N 주년 … 날짜' 줄을 읽지 못했습니다")
    i, n = 0, len(blocks)
    while i < n:
        b = blocks[i]
        if b["t"] == "p" and b["box"].startswith("G"):
            title = clean(b["text"])
            key = norm(title)
            if "섬기는" in key:
                j, t = next_tbl(blocks, i)
                lines = [PUA.sub("", x) for c in t["cells"] for x in c["lines"] if not re.search(r"[A-Za-z]{3,}", x)]
                staff_txt = " ".join(lines)
                pat = "|".join(r"\s*".join(lab) for lab in STAFF_LABELS)
                parts = re.split(rf"({pat})\s*[:：]", staff_txt)
                for k in range(1, len(parts) - 1, 2):
                    who = " ".join(parts[k + 1].split())
                    if norm(parts[k]) in ("담임목사", "위임목사"):
                        who = who.replace(" ", "") if all(len(w) == 1 for w in who.split()) else who
                    d["staff"].append((norm(parts[k]), who))
                i = j + 1
                continue
            if "소식" in key:
                i += 1
                while i < n and blocks[i]["t"] == "p" and not blocks[i]["box"]:
                    tx = PUA.sub("", blocks[i]["text"]).strip()
                    if re.search(r"제\s*\d+\s*주년|창립\s*[:：]|^\s*축\s*\)", tx):
                        break
                    if re.match(r"^[◈◆◎■□▪•·※-]", tx) or not d["news"]:
                        d["news"].append(re.sub(r"^[◈◆◎■□▪•·※-]\s*", "", tx))
                    else:
                        d["news"][-1] += " " + tx
                    i += 1
                continue
            if "예배" in key:
                j, t = next_tbl(blocks, i)
                times, leader, items, notes = order(t)
                svc = {"title": title.replace(" ", ""), "times": [nice_time(x) for x in times], "leader": leader,
                       "items": items, "notes": notes}
                k = j + 1
                while k < n and blocks[k]["t"] == "p" and not blocks[k]["box"]:
                    tx = clean(blocks[k]["text"])
                    if tx.startswith("*") and tx.endswith("*") and len(tx) > 2:   # * 목자의 외침 * 같은 글
                        head, body = tx.strip("* ").strip(), []
                        k += 1
                        while k < n and blocks[k]["t"] == "p" and not blocks[k]["box"]:
                            body.append(clean(blocks[k]["text"]))
                            k += 1
                        d["quotes"].append((head, body))
                        continue
                    if tx.startswith("*"):
                        svc["notes"].append(tx.lstrip("*").strip())
                    k += 1
                d["services"].append(svc)
                i = k
                continue
        i += 1
    if not d["services"]:
        raise JuboError("특별 주보에서 예배 순서를 찾지 못했습니다")
    return d


def spaced(t):
    """'성탄축하예배' → '성탄 축하 예배' (흔한 낱말만)."""
    for w in ("축하", "새벽", "감사", "찬양", "송구영신", "기념", "은퇴"):
        t = t.replace(w, f" {w} ")
    t = re.sub(r"예배$", " 예배", t)
    return re.sub(r"\s+", " ", t).strip()


def render_special(d):
    css = open(os.path.join(HERE, "jubo.css"), encoding="utf-8").read()
    y, mo, dd = d["date"].split(".")
    import datetime
    wd = "월화수목금토일"[datetime.date(int(y), int(mo), int(dd)).weekday()]
    label = "사천교회 " + (d["title"].replace("축 ", "") + " 주보" if d["title"] else "주보")
    svc_rows = "".join(
        f'<div class="xsv"><span class="pill p1">{e(spaced(s["title"]))}</span><span>{e(" · ".join(s["times"]))}</span></div>'
        for s in d["services"])
    quote = ""
    if d["quotes"]:
        h, body = d["quotes"][0]
        quote = f'<div class="xq"><div class="xqh">{e(h)}</div><p>{"<br>".join(e(x) for x in body)}</p></div>'
    cover = f'''<section class="pg cover xmas">
<div class="photo"><img src="cover.jpg" alt=""><div class="xshade"></div>
<div class="founded">교회창립 : {e(d.get("founded", ""))}</div>
<div class="issue"><span>제 {e(d.get("anniv", ""))} 주년</span><span>{e(y)}. {e(mo)}. {e(dd)} ({wd})</span></div>
<div class="xtitle">{e(d["title"] or spaced(d["services"][0]["title"]))}</div>
{quote}</div>
<div class="band"><img class="emb" src="emblem.png" alt=""><div class="den">대한예수교<span class="jang"><span>장</span><span>로</span><span>회</span></span></div><div class="nm">사천교회</div>
<div class="pastor">위임목사 <b>정연태</b></div></div>
<div class="xsvs">{svc_rows}</div></section>'''
    total = 1 + len(d["services"]) + 1
    pages = [cover]
    for k, s in enumerate(d["services"]):
        body = order_html((s["times"], s["leader"], s["items"], s["notes"]))
        if k == len(d["services"]) - 1 and len(d["quotes"]) > 1:
            h, b = d["quotes"][1]
            body += f'<div class="xq in"><div class="xqh">{e(h)}</div><p>{"<br>".join(e(x) for x in b)}</p></div>'
        elif k == len(d["services"]) - 1 and d["quotes"]:
            h, b = d["quotes"][0]
            body += f'<div class="xq in"><div class="xqh">{e(h)}</div><p>{"<br>".join(e(x) for x in b)}</p></div>'
        pages.append(page(k + 2, spaced(s["title"]), body, d, total=total, label=label, fs=13))
    names = {"담임목사": "담임목사", "부목사": "부 목 사"}
    staff = "".join(
        f'<div class="ofr"><span class="pill {"p1" if lab.endswith("목사") else "p2" if lab.endswith("장로") else "p3"}">{e(names.get(lab, lab))}</span><p>{e(who)}</p></div>'
        for lab, who in d["staff"])
    last = (news_html(["◆" + x if False else x for x in d["news"]]).replace('<ul class="news">', '<ul class="news xnews">')
            + ('<h2>교회를 섬기는 분들</h2><div class="offer xstaff">' + staff + "</div>" if staff else ""))
    pages.append(page(total, "교회 소식", last, d, total=total, label=label, fs=12.5))
    xcss = """
.xmas .xshade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(20,8,12,.55) 0%,rgba(20,8,12,.15) 38%,rgba(20,8,12,0) 55%,rgba(20,8,12,.55) 100%)}
.xmas .issue{background:#9b1c2c}
.xtitle{position:absolute;left:0;right:0;top:17mm;text-align:center;font-family:'Gowun Batang',serif;font-weight:700;font-size:44pt;letter-spacing:6px;color:#ffe9a8;text-shadow:0 0 8px rgba(0,0,0,.45),0 0 26px rgba(255,214,120,.55)}
.xtitle:before,.xtitle:after{content:"✦";font-size:.38em;vertical-align:middle;margin:0 4mm;color:#ffd77a}
.xq{position:absolute;left:12mm;right:12mm;bottom:9mm;text-align:center;color:#fff;text-shadow:0 1px 4px rgba(0,0,0,.6)}
.xqh{display:inline-block;font-size:9.5pt;font-weight:700;letter-spacing:2px;color:#ffe9a8;border:.3mm solid rgba(255,233,168,.7);border-radius:3mm;padding:.6mm 3.2mm;margin-bottom:2.4mm}
.xq p{margin:0;font-family:'Gowun Batang',serif;font-weight:700;font-size:14pt;line-height:1.6}
.xq.in{position:static;margin:2.2em 0 0;padding:1.2em 1em 1.3em;border-radius:3mm;background:#6f3527;text-shadow:none}
.xq.in p{font-size:1.05em}
.xsvs{position:absolute;left:9.7mm;right:8mm;top:236.5mm;bottom:8mm;display:flex;flex-direction:column;justify-content:center;gap:5mm}
.xsv{display:flex;align-items:center;gap:3mm;font-size:16pt;font-weight:700;color:#3b2219;white-space:nowrap}
.xsv .pill{font-size:11pt;height:8mm;border-radius:4mm;min-width:38mm;letter-spacing:1px;background:#9b1c2c}
.xnews li{padding:.55em 0 .55em 1.2em;line-height:1.6}
.xnews li:before{background:#9b1c2c;top:1.2em}
.xstaff .ofr{display:flex;gap:.8em;align-items:flex-start;margin-bottom:.7em}
.xstaff .pill{min-width:6.6em;font-size:.82em}
.xstaff p{margin:0;line-height:1.55}
"""
    return f'''<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><title>{e(label)} {e(d["date"])}</title>
<link href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@700&family=Noto+Sans+KR:wght@400;500;700;900&display=swap" rel="stylesheet">
<style>{css}{xcss}</style></head><body>{"".join(pages)}</body></html>'''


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
        blocks = extract(src)
        if is_special(blocks):   # 성탄절 등 2쪽 2단 낱장 주보 → 표지 + 예배마다 한 쪽 + 소식
            doc = render_special(parse_special(blocks))
        else:
            doc = render(parse(blocks))
    except JuboError as ex:
        print(f"주보 변환 실패({os.path.basename(src)}): {ex}", file=sys.stderr)
        sys.exit(2)
    tmp = os.path.join(HERE, f".tmp-{os.getpid()}.html")  # cover.jpg 등을 상대경로로 읽도록 같은 폴더에 둠
    open(tmp, "w", encoding="utf-8").write(doc)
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
