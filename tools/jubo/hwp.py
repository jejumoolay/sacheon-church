"""한글(HWP 5.0) 주보 파일에서 글자를 읽어 문단·표 단위로 돌려줍니다.

extract(path) -> [블록, ...] (문서 순서)
  {"t": "p", "box": "G3", "text": "..."}         문단 (box: 글상자 번호, 본문이면 "")
  {"t": "tbl", "rows": n, "cols": m, "cells": [{"r","c","rs","cs","lines":[...]}]}
필요한 라이브러리: olefile (pip install olefile)
"""
import struct, zlib
import olefile

_SKIP16 = {1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23}


def _text(p):
    s, j = [], 0
    while j + 1 < len(p):
        c = struct.unpack("<H", p[j:j + 2])[0]
        if c < 32:
            if c in _SKIP16:
                j += 16
                continue
            if c == 9:
                s.append(" ")
                j += 16
                continue
            if c in (10,):
                s.append("\n")
            j += 2
            continue
        s.append(chr(c))
        j += 2
    return "".join(s).strip()


def _records(path):
    f = olefile.OleFileIO(path)
    comp = f.openstream("FileHeader").read()[36] & 1
    out = []
    n = 0
    while f.exists(f"BodyText/Section{n}"):
        d = f.openstream(f"BodyText/Section{n}").read()
        if comp:
            d = zlib.decompress(d, -15)
        i = 0
        while i < len(d):
            h = struct.unpack("<I", d[i:i + 4])[0]
            i += 4
            sz = h >> 20
            if sz == 0xFFF:
                sz = struct.unpack("<I", d[i:i + 4])[0]
                i += 4
            out.append((h & 0x3FF, (h >> 10) & 0x3FF, d[i:i + sz]))
            i += sz
        n += 1
    return out


def extract(path):
    blocks, stack, gid = [], [], 0  # stack: [level, kind, obj]
    for tag, lvl, p in _records(path):
        while stack:
            L, kind, _ = stack[-1]
            if L > lvl or (L == lvl and (kind != "cell" or tag in (71, 72))):
                stack.pop()
            else:
                break
        if tag == 71:  # CTRL_HEADER
            cid = p[:4][::-1].decode("latin1")
            if cid == "tbl ":
                t = {"t": "tbl", "rows": 0, "cols": 0, "cells": []}
                blocks.append(t)
                stack.append([lvl, "tbl", t])
            elif cid == "gso ":
                gid += 1
                stack.append([lvl, "box", f"G{gid}"])
            else:
                stack.append([lvl, "ctrl", None])
        elif tag == 77 and stack and stack[-1][1] == "tbl":  # TABLE
            t = stack[-1][2]
            t["rows"], t["cols"] = struct.unpack("<HH", p[4:8])
        elif tag == 72 and stack and stack[-1][1] == "tbl" and stack[-1][0] == lvl - 1:  # 표 칸
            c, r, cs, rs = struct.unpack("<HHHH", p[8:16])
            cell = {"r": r, "c": c, "rs": rs, "cs": cs, "lines": []}
            stack[-1][2]["cells"].append(cell)
            stack.append([lvl, "cell", cell])
        elif tag == 67:  # 문단 글자
            t = _text(p)
            if not t:
                continue
            cell = next((s[2] for s in reversed(stack) if s[1] == "cell"), None)
            if cell is not None:
                cell["lines"].extend(x.strip() for x in t.split("\n") if x.strip())
            else:
                box = next((s[2] for s in reversed(stack) if s[1] == "box"), "")
                for x in t.split("\n"):
                    if x.strip():
                        blocks.append({"t": "p", "box": box, "text": x.strip()})
    return blocks


if __name__ == "__main__":
    import json, sys
    print(json.dumps(extract(sys.argv[1]), ensure_ascii=False, indent=1))
