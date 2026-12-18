#!/usr/bin/env python3
"""홈페이지 앨범(const G)의 각 사진이 가리키는 다음 카페 앨범 글에서
사진·동영상 목록을 읽어 index.html 의 한 줄 `const AM=` 를 고칩니다.

사용법:  python3 -I tools/album.py [index.html]

- const G 의 항목은 [사진파일, 제목, 날짜, 카페 앨범 글 번호] 입니다.
- 사진은 다음 이미지 서버(img1.daumcdn.net) 주소로 바로 띄우므로 내려받지 않습니다.
- 글을 읽지 못하면 그 글은 예전 목록을 그대로 둡니다(홈페이지가 비지 않게).
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cafe  # noqa: E402

FLD = "9EsJ"


def media(body):
    """글 본문에서 사진·동영상을 나온 차례대로 [["i",해시] | ["k",카카오클립] | ["y",유튜브id]] 로."""
    pat = re.compile(
        r"cafeattach/1YgRS/(?P<i>[0-9a-f]{40})"
        r"|kakaotv\.daum\.net/embed/player/cliplink/(?P<k>[A-Za-z0-9]+)"
        r"|(?:youtube\.com/(?:live/|watch\?v=|embed/)|youtu\.be/)(?P<y>[A-Za-z0-9_-]{11})")
    out, seen = [], set()
    for m in pat.finditer(body):
        kind = m.lastgroup
        v = m.group(kind)
        if (kind, v) in seen:
            continue
        seen.add((kind, v))
        out.append([kind, v])
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "index.html"
    s = open(path, encoding="utf-8").read()
    g = re.search(r"^const G=(\[.*\]);$", s, re.M)
    a = re.search(r"^const AM=(\{.*\});$", s, re.M)
    if not g or not a:
        sys.exit("경고: index.html 에서 const G 또는 const AM 줄을 찾지 못했습니다")
    ids = [str(x[3]) for x in json.loads(g.group(1).replace("'", '"')) if len(x) > 3]
    old = json.loads(a.group(1))
    arts = {x["id"]: x for x in cafe.articles(FLD)}
    new = {}
    for i in ids:
        art = arts.get(i)
        page = cafe.get(f"{cafe.BASE}/album_read?grpid={cafe.GRP}&fldid={FLD}"
                        f"&contentval={art['depth']}&datanum={i}") if art else ""
        m = re.search(r'<xmp id="template_xmp"[^>]*>(.*?)</xmp>', page, re.S)
        items = media(m.group(1)) if m else []
        if items:
            new[i] = items
        elif i in old:
            new[i] = old[i]
            print(f"알림: 앨범 글 {i} 을 읽지 못해 예전 목록을 둡니다")
    line = "const AM=" + json.dumps(new, ensure_ascii=False, separators=(",", ":")) + ";"
    if line != a.group(0):
        s = s[:a.start()] + line + s[a.end():]
        open(path, "w", encoding="utf-8").write(s)
        print("앨범 사진 목록 갱신:", {k: len(v) for k, v in new.items()})
    else:
        print("앨범 사진 목록 변화 없음")


if __name__ == "__main__":
    main()
