#!/usr/bin/env python3
"""사천교회 다음 카페(cafe.daum.net/dpljh15)의 최신 글을 읽어 JSON으로 출력합니다.

사용법:
  python3 -I tools/cafe.py > /tmp/cafe.json
  python3 -I tools/cafe.py --images img_dir   # 최신 앨범 글의 사진도 내려받기
  python3 -I tools/cafe.py --only 9GKT        # 고른 게시판만(쉼표로 여러 개) 읽기, 예: 실시간 방송만

게시판(fldid):
  9Fa7 교회소식, 9FAy 주보, 9GKT 교회영상(실시간 방송), 9Ig3 주일설교 동영상,
  9EsJ 앨범, 9FEw 공지사항

출력에서 주일설교 글의 "kakao"는 카카오TV 클립 id(설교 영상), 교회영상 글의 "links"는 유튜브 주소,
주보 글의 "files"는 {name, url} (url에서 로그인 없이 hwp 파일을 받을 수 있음)입니다.
"""
import html, json, re, subprocess, sys, os, time

GRP = "1YgRS"
BASE = "https://cafe.daum.net/_c21_"

# 통신 설정: GitHub 서버(미국)에서 카페 접속이 30초간 멈춘 채 끝나는 일이 하루에 몇 번 있어,
# 한 번 더 시도해 보고 왜 실패했는지(접속·TLS·응답 어느 단계에서 얼마나 걸렸는지, curl 종료 코드,
# HTTP 코드, 상대 IP)를 로그에 남긴다.
# (2026-12-25) 실패해도 금방 다음 실행(매시)에서 다시 받으므로, 재시도 예산을 5분 이내로 줄였다.
#   연결 타임아웃: 25초 × 2회(+5초 쉼) = 55초, cafe-sync.yml이 2분 쉬고 한 번 더 = 약 4분.
#   응답이 멈춘 경우까지 합쳐도 40+5+40+120+40+5+40 = 290초(4.8분)로 5분을 넘지 않는다.
UA = "Mozilla/5.0"
ATTEMPTS = 2               # 한 주소를 시도하는 횟수(1회 재시도)
CONNECT_TIMEOUT = 25       # 접속(TLS 포함)까지 기다리는 최대 초
READ_TIMEOUT = 40          # 한 번의 요청 전체를 기다리는 최대 초
RETRY_WAIT = (5,)          # 실패 후 다시 시도하기 전에 쉬는 초
STATS = {"n": 0, "retries": 0, "max": 0.0}
BOARDS = {"9Fa7": "교회소식", "9FAy": "주보", "9GKT": "교회영상", "9Ig3": "주일설교",
          "9EsJ": "앨범", "9FEw": "공지사항"}
READ_TOP = {"9Fa7": 2, "9GKT": 12, "9Ig3": 10, "9EsJ": 3, "9FEw": 1, "9FAy": 12}
# 교회영상(9GKT)은 최근 12개 글까지 본문을 읽습니다. 지난 실시간 예배 영상의 유튜브 주소가 본문에 있어서,
# sync.py가 그 영상을 '주일 말씀'에 올리기 때문입니다.


def _fetch(url):
    """curl로 한 번 요청. (본문, 성공 여부, 걸린 초, 진단 문자열)을 돌려준다."""
    meta_fmt = ("__CURL_META__ http=%{http_code} dns=%{time_namelookup} conn=%{time_connect}"
                " tls=%{time_appconnect} first=%{time_starttransfer} total=%{time_total} ip=%{remote_ip}")
    r = subprocess.run(["curl", "-sS", "-L", "--connect-timeout", str(CONNECT_TIMEOUT),
                        "--max-time", str(READ_TIMEOUT), "-A", UA, "-w", "\n" + meta_fmt, url],
                       capture_output=True)
    out = r.stdout.decode("utf-8", "ignore")
    err = r.stderr.decode("utf-8", "replace").strip()
    body, _, meta = out.rpartition("__CURL_META__")
    meta = meta.strip()
    m = re.search(r"http=(\d+)", meta)
    code = int(m.group(1)) if m else 0
    m = re.search(r"total=([\d.]+)", meta)
    total = float(m.group(1)) if m else 0.0
    ok = r.returncode == 0 and code == 200 and body.strip() != ""
    detail = f"curl exit={r.returncode}, {meta}"
    if err:
        detail += f", stderr={err}"
    return body, ok, total, detail


def get(url, need=None):
    """페이지를 읽는다. 실패(통신 오류·HTTP 200 아님·need 조건 미충족)면 잠깐 쉬었다 다시 시도."""
    for attempt in range(1, ATTEMPTS + 1):
        body, ok, total, detail = _fetch(url)
        STATS["n"] += 1
        STATS["max"] = max(STATS["max"], total)
        if ok and need and not need(body):
            m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
            title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip() if m else ""
            ok = False
            detail += f", 기대한 내용 없음(title={title!r}, 길이={len(body)})"
        if ok:
            if attempt > 1:
                STATS["retries"] += 1
            if total > 10:
                print(f"[카페 읽기] 느린 응답 {total:.1f}초: {url}", file=sys.stderr, flush=True)
            return body
        print(f"[카페 읽기] 실패 {attempt}/{ATTEMPTS}: {url} ({detail})", file=sys.stderr, flush=True)
        if attempt < ATTEMPTS:
            time.sleep(RETRY_WAIT[attempt - 1])
    raise RuntimeError(f"카페 페이지를 {ATTEMPTS}번 시도했지만 읽지 못했습니다: {url}\n  마지막 결과: {detail}")


def today():
    """한국 시간 오늘 날짜를 카페 목록과 같은 꼴(26.12.18)로."""
    import datetime
    k = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    return k.strftime("%y.%m.%d")


def articles(fld):
    s = get(f"{BASE}/bbs_list?grpid={GRP}&fldid={fld}&listnum=20", need=lambda b: "articles.push" in b)
    out = []
    for m in re.finditer(r"articles\.push\(\{(.*?)\}\);", s, re.S):
        b = m.group(1)
        def g(k):
            x = re.search(k + r":\s*'((?:[^'\\]|\\.)*)'", b)
            return x.group(1).encode().decode("unicode_escape") if x else ""
        date = g("created")
        if re.fullmatch(r"\d{1,2}:\d{2}", date):  # 오늘 올린 글은 날짜 대신 시각(예: 11:54)만 나옴
            date = today()
        out.append({"id": g("dataid"), "depth": g("bbsdepth"), "title": g("title"),
                    "date": date, "author": g("author")})
    return out


def read(fld, a):
    kind = "album_read" if fld == "9EsJ" else "bbs_read"
    s = get(f"{BASE}/{kind}?grpid={GRP}&fldid={fld}&contentval={a['depth']}&datanum={a['id']}")
    m = re.search(r'<xmp id="template_xmp"[^>]*>(.*?)</xmp>', s, re.S)
    b = m.group(1) if m else ""
    imgs = list(dict.fromkeys(re.findall(r"cafeattach/1YgRS/([0-9a-f]{40})", b)))
    links = list(dict.fromkeys(re.findall(
        r"https?://(?:www\.|m\.)?(?:youtube\.com/(?:live/|watch\?v=|embed/)|youtu\.be/)[A-Za-z0-9_-]{11}", b)))
    kakao = list(dict.fromkeys(re.findall(r"kakaotv\.daum\.net/embed/player/cliplink/([A-Za-z0-9]+)", b)))
    filesrc = [{"name": html.unescape(n), "url": html.unescape(u).replace("?download", "")}
               for u, n in re.findall(r'data-file-src="([^"]+)"[^>]*?data-file-name="([^"]+)"', b)]
    files = re.findall(r"([^\s>]+\.(?:hwp|hwpx|pdf|docx?))\s*\(", html.unescape(re.sub(r"<[^>]+>", " ", s)))
    t = html.unescape(re.sub(r"<br\s*/?>|</p>|</div>|</tr>", "\n", b))
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[ \t\xa0]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    return {"text": t, "images": imgs, "links": links, "kakao": kakao, "files": filesrc or [{"name": f} for f in dict.fromkeys(files)]}


def _tmp_sermon_fetch():
    """임시 도우미(2026-12-25): yout.com Internet DVR로 12-20 설교 구간(0:56:27~1:23:21) MP4 요청 — 사용 직후 삭제."""
    import subprocess, sys, os, json, re, time, base64, urllib.request, urllib.parse, http.cookiejar

    def log(*a):
        print("[sermon-fetch]", *a, file=sys.stderr, flush=True)

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    vid = "zLYllNM3fW0"
    page = "https://yout.com/video/?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DzLYllNM3fW0"
    start, end, quality = 3387, 5001, "1080"
    if not os.environ.get("GITHUB_ACTIONS") or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        return
    log("start", start, end, quality)

    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", ua), ("Accept-Language", "ko-KR,ko;q=0.9")]
    for attempt in range(3):
        try:
            h = op.open(urllib.request.Request(page), timeout=40).read().decode("utf-8", "ignore")
            m = re.search(r'window\.csrftoken\s*=\s*"([^"]+)"', h)
            csrf = m.group(1) if m else ""
            m2 = re.search(r'var tok = "([^"]+)"', h)
            tok = m2.group(1) if m2 else ""
        except Exception as e:
            log("page err", repr(e)); return
        body = json.dumps({"video_url": "https://www.youtube.com/watch?v=" + vid, "format": "mp4"}).encode()
        rq = urllib.request.Request("https://yout.com/api/accounts/rate_limit/", data=body,
            headers={"Content-Type": "application/json", "X-CSRFToken": csrf, "Origin": "https://yout.com",
                     "Referer": page, "Accept": "application/json"})
        try:
            r2 = op.open(rq, timeout=40); txt = r2.read().decode()
        except Exception as e:
            log("rate_limit err", repr(e)); return
        log("attempt", attempt, "rate_limit", txt[:200])
        try:
            rl = json.loads(txt)
        except Exception:
            rl = {}
        if not rl.get("status"):
            log("no quota:", rl); return
        dvr = rl.get("dvr", "dvr")
        form = {"video_id": vid, "remove_silence": "false", "normalize": "false", "discover_metadata": "false",
                "video_url": base64.b64encode(("https://www.youtube.com/watch?v=" + vid).encode()).decode(),
                "format": "mp4", "video_quality": quality, "title": "사천교회 2026-12-20 주일예배 설교", "artist": "",
                "start_time": str(start), "end_time": str(end), "thingy": tok, "return_url": page}
        endpoint = "https://%s.yout.com/mp4" % dvr
        rq3 = urllib.request.Request(endpoint, data=urllib.parse.urlencode(form).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded", "Origin": "https://yout.com", "Referer": page})
        t0 = time.time()
        try:
            r3 = op.open(rq3, timeout=600)
            url_after = r3.geturl(); b3 = r3.read()
        except Exception as e:
            log("dvr err after %.0fs: %r" % (time.time() - t0, e)); time.sleep(8); continue
        log("dvr done in %.0fs status=%s url=%s len=%d" % (time.time() - t0, r3.status, url_after[:200], len(b3)))
        html = b3.decode("utf-8", "ignore")
        if "download_failed" in url_after:
            log("FAILED attempt", attempt); time.sleep(8); continue
        # 성공 응답: 링크나 파일 정보 찾기
        log("RESPONSE HEAD:", html[:600].replace("\n", " "))
        links = re.findall(r'https?://[^"\'<> ]+', html)
        links = [l for l in dict.fromkeys(links) if ("mp4" in l or "download" in l or "cdn" in l or "media" in l)]
        log("LINKS:", links[:10])
        try:
            open(os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "dvr_ok.html"), "w").write(html)
            subprocess.run(["python3", "-c", "import sys;print(sys.argv[1], file=sys.stderr)" , str(links[:3])])
        except Exception:
            pass
        return
    log("gave up")


def main():
    try:
        _tmp_sermon_fetch()
    except Exception as e:  # noqa
        print("[sermon-fetch] hook failed: %r" % (e,), file=sys.stderr)
    img_dir = sys.argv[sys.argv.index("--images") + 1] if "--images" in sys.argv else None
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    res = {}
    for fld, name in BOARDS.items():
        if only and fld not in only:
            continue
        arts = articles(fld)
        for a in arts[:READ_TOP.get(fld, 0)]:
            a.update(read(fld, a))
        res[name] = {"fldid": fld, "url": f"https://cafe.daum.net/dpljh15/{fld}", "articles": arts}
        if img_dir and fld == "9EsJ":
            os.makedirs(img_dir, exist_ok=True)
            for a in arts[:READ_TOP[fld]]:
                for k, h in enumerate(a.get("images", [])[:3]):
                    subprocess.run(["curl", "-s", "-o", f"{img_dir}/a{a['id']}_{k}.jpg",
                                    f"https://img1.daumcdn.net/thumb/R1200x0/?fname=https%3A%2F%2Ft1.daumcdn.net%2Fcafeattach%2F1YgRS%2F{h}"])
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
    print(f"[카페 읽기] 요청 {STATS['n']}건(재시도 성공 {STATS['retries']}건), 가장 느린 응답 {STATS['max']:.1f}초",
          file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
