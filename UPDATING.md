# 주간 자동 업데이트 안내

매주 카페(https://cafe.daum.net/dpljh15)의 새 글을 읽어 홈페이지를 고칩니다.

## 1. 자동으로 고치는 부분 (스크립트)

```bash
python3 -I tools/cafe.py --images /tmp/album > /tmp/cafe.json
python3 -I tools/sync.py /tmp/cafe.json
```

`sync.py`가 `index.html`의 다음 세 줄과 `bulletins/` 폴더를 고칩니다. 손으로 고치지 마세요.

- `const LIVE=` — 최신 "예배 실시간 방송" 유튜브 영상 `{id, date, name}` (name은 카페 제목에서 뽑은 예배 이름 — 성탄예배·주일예배·송구영신예배 …, 모달로 재생)
- `const S=` — 최근 주일 말씀 8편 `[날짜, 제목, 본문, 영상 id, kind]` (kind `'k'`=카카오TV 클립, `'y'`=유튜브). 카페 `주일설교` 게시판 글과 `교회영상` 게시판의 지난 실시간 예배 유튜브 영상을 날짜순으로 합칩니다. 지금 `LIVE`로 걸린 영상은 빼고 날짜가 지난 것부터 최신순으로 쌓이며, 같은 날짜에 주일설교 글이 있으면 제목·본문이 있는 그 글을 보여 줍니다(영상 id 중복 제거).
- `const B=` — 최근 두 달 주보. hwp 파일을 `bulletins/YYYY-MM-DD.hwp`로 받고, 두 달이 지난 파일은 지웁니다.
  받은 hwp는 `tools/jubo/build.py`가 1단 6쪽 PDF(가로 150mm × 세로 300mm, `bulletins/YYYY-MM-DD.pdf`)와 쪽 그림(`bulletins/YYYY-MM-DD/p1.jpg … p6.jpg`)으로 바꿉니다. 홈페이지 주보 창에서 날짜를 누르면 쪽 그림을 한 쪽씩 넘겨 보고, PDF ↓로 내려받습니다.

### 주보 PDF (`tools/jubo/`)
- 필요한 것: `pip install olefile`, node의 playwright(크로미움), 글꼴은 Google Fonts(Noto Sans KR)에서 받습니다.
- 쪽 구성(교회에서 정한 순서): 1 표지(교회 사진·표어·섬기는 분들) · 2 주일 낮 예배와 봉사위원 · 3 오후 찬양예배·수요기도회·새벽기도회 · 4 주간 성경공부(+성경공부·목장 전도 현황) · 5 탈무드·월중 행사·예배시간 안내 · 6 교회 소식(알림)과 향기로운 예물(+기도하는 선교지).
- 표지 사진은 `tools/jubo/cover.jpg`(글자를 지운 사진), 교단 마크는 `tools/jubo/emblem.png`입니다. 표지 글자(창립일, 주년·호, 날짜, 표어, 섬기는 분들)는 그 주 hwp에서 읽어 얹습니다.
- 디자인은 `jubo.css`, 쪽 구성과 내용 정리는 `build.py`, PDF 찍기는 `render.js`(쪽에 넘치면 글자를 줄여 맞춤)입니다.
- 주보 틀이 크게 바뀌어 제목을 찾지 못하거나 한 쪽에 들어가지 않으면 변환을 멈춥니다. 그때 `sync.py`는 그 주를 hwp 링크로 두고 `경고: …`를 출력합니다. 이 경고가 나오면 문제로 보고 알립니다.
- 확인: `python3 tools/jubo/build.py bulletins/날짜.hwp /tmp/t.pdf --html /tmp/t.html`

### 실시간 방송만 다시 확인 (일요일 오전 예약작업)
```bash
python3 -I tools/cafe.py --only 9GKT > /tmp/live.json
python3 -I tools/sync.py /tmp/live.json --live-only
```
교회영상 게시판만 읽어 `const LIVE=` 줄만 고칩니다. 설교·주보·소식은 건드리지 않습니다.

## 2. 직접 비교해서 고치는 부분

| 카페 게시판 | index.html에서 고칠 곳 |
|---|---|
| 교회소식(9Fa7) 최신 글 | `#news` 카드의 날짜(`.date`), 제목(`h3`, 예배 항목), 테마(`.theme`, `*`로 시작하는 줄), 스크립트의 `N` 배열(◆모임/◆알림/▪ 항목을 `['모임'|'알림', '내용']`으로 다듬어서) |
| 앨범(9EsJ) 새 행사 | 새 행사 사진 1장을 `img/gN.jpg`(가로 1000px, JPEG 품질 80)로 넣고 `G` 배열 맨 앞에 `['gN','제목','날짜',카페글번호]` 로 추가(4번째 값은 카페 앨범 글 번호 dataid), 7개를 넘으면 가장 오래된 것을 빼고 파일도 지움. 그다음 `python3 -I tools/album.py index.html` 을 실행하면 사진을 눌렀을 때 뜨는 팝업의 사진·동영상 목록(`const AM=`)이 채워짐 |
| 공지사항(9FEw) | 새 공지가 있으면 소식 카드 `N` 배열 맨 앞에 `['공지','…']`로 추가 |

## 규칙
- 홈페이지 주소는 https://4000.podo.ne.kr 입니다. 저장소의 `CNAME`(도메인 연결), `favicon.ico`, `icons/`, `site.webmanifest`, `img/logo.png`, `tools/jubo/cover.jpg`, `tools/jubo/emblem.png`, `js/`(주보 플립북 라이브러리)는 지우거나 고치지 않습니다.
- 카페에 있는 내용만 씁니다. 없는 정보는 지어내지 않습니다.
- 다음 카페로 가는 링크는 새로 만들지 않습니다. 남겨 둔 곳은 "주일설교 동영상 전체 보기"와 주보 창의 "더 지난 주보" 두 곳뿐입니다.
- 섬기는 분들, 주소·전화, 예배 시간, 연혁은 카페 글로 바꾸지 않습니다(교회 쪽에서 직접 알려준 내용).
- 고친 뒤 브라우저로 열어 스크립트 오류가 없는지 확인하고 `main`에 커밋·푸시합니다.
- 바뀐 것이 없으면 아무것도 커밋하지 않습니다.

## 매시간 자동 확인 (GitHub Actions)

`.github/workflows/cafe-sync.yml` 이 매시 17분(한국 시간)에 GitHub 서버에서 `tools/cafe.py` → `tools/sync.py` 를 돌립니다.
일요일 오전 10:30~11:30에는 5분마다 실시간 방송만 확인합니다(`cafe.py --only 9GKT`, `sync.py --live-only`).
Claude 사용량은 들지 않습니다.

- 자동으로 고치는 것: 실시간 방송(LIVE), 주일설교(S), 주보(B, bulletins/의 PDF·쪽 그림).
- 앨범 팝업의 사진·동영상 목록(`AM`)은 매시간 `tools/album.py` 로 다시 읽습니다(카페 글에 사진을 더 올리거나 지우면 반영).
- 고치지 않는 것: 교회소식(N), 앨범(G), 공지. 이것들은 일요일 Claude 예약작업이 맡습니다.
- 새 글이 없으면 커밋하지 않습니다. 바뀌면 "자동 갱신: 카페 새 글 반영 (날짜 시각)" 으로 main에 푸시합니다.
- 카페 게시판을 못 읽으면 그 실행에서는 홈페이지를 고치지 않습니다. 1회 실패는 `::warning::`만 남기고, **2회 연속** 실패했을 때만 실행이 실패로 끝나 GitHub가 저장소 주인에게 이메일을 보냅니다. 연속 실패 횟수는 `.github/cafe-sync-state.json`에 기록하고 성공하면 0으로 되돌립니다(`tools/cafe_state.py`).
- 다음 카페 연결이 끊길 때 다시 시도하는 시간은 합쳐 5분 이내입니다(`tools/cafe.py`: 연결 25초×2회+5초 쉼, `cafe-sync.yml`: 2분 쉬었다 한 번 더).
- 주보 변환에 실패하면(sync.py의 `경고:` 줄) 그 주는 hwp 파일을 그대로 걸고 커밋한 뒤, Actions 로그와 실행 요약에 `::warning::`으로만 남깁니다(워크플로는 실패로 끝내지 않고, 다음 실행에서 다시 변환을 시도합니다).
- 손으로 바로 돌리려면 GitHub 저장소의 Actions 탭 → "카페 자동 확인 (매시간)" → Run workflow.
- Claude 작업에서 푸시할 때는 항상 `git fetch origin main` 후 최신 main 위에서 작업합니다(Actions가 먼저 푸시했을 수 있음).
