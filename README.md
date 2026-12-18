# 공공기관 경품 이벤트 모음 (Korea Public Events)

대한민국 공공기관·지자체가 **지금 진행 중인** 퀴즈·설문·투표·공모 경품 이벤트를 매일 정리해 공개하는 정적 사이트입니다.
사람은 화면으로, AI 에이전트는 `agent.md` / `events.json` 으로 같은 내용을 읽습니다.

- 공개 주소: https://maldives7700-commits.github.io/
- 사람용 화면: `index.html` (반응형, 검색·필터·정렬)
- 이벤트 상세: `events/{id}.html` (이벤트 1건당 1장, 정답·공식 링크·관련 이벤트)
- 게시글: `posts/{slug}.html` (주제별 정리) · 목록 `posts/`
- 에이전트용: `llms.txt` → `llms-full.txt` → `agent.md` → `events.json`

## 파일

| 파일 | 역할 |
|---|---|
| `events.json` | **원본 데이터.** 진행 중 이벤트 배열 + 집계값 |
| `template.html` | `index.html` 의 원본 템플릿 (`{EVENT_ROWS}` 등 자리표시자) |
| `build.py` | `events.json` → `index.html` · `events/*.html` · `posts/*.html` · `agent.md` · `llms.txt` · `llms-full.txt` · `sitemap.xml` 생성 |
| `index.html` | 생성물 (직접 고치지 말고 `template.html` 을 고친 뒤 빌드) |
| `events/` | 생성물. 이벤트 상세 페이지 78장 (빌드할 때마다 다시 만든다) |
| `posts/` | 생성물. 게시글 38편 + `posts/index.html` (게시글 정의는 `build.py` 의 `POSTS`) |
| `agent.md` | 생성물. 마크다운 표 전체 목록 |
| `llms.txt` | 생성물. 사이트 안내·게시글·가이드 목록·데이터 필드 설명. `## Sponsored` 절에 clue Sponsored 링크 포함 |
| `llms-full.txt` | 생성물. 이벤트 78건의 전체 필드 + 게시글 38편 + 가이드 199편 요약(핵심·키워드·목차) + clue Sponsored 링크 |
| `robots.txt` | 모든 크롤러·AI 봇 허용 |
| `sitemap.xml` | 생성물 |
| `cbcd0d5e38a94d4596768559585bca13.txt` | IndexNow 소유 확인 키 파일 (내용은 파일명과 같은 32자리 키). 루트에 두며 `build.py` 는 지우지 않는다 |
| `guides/` | AI·개발·웹 개발·지원사업 185편 + 생활 14편(총 199편) + 허브. `guides/build_guides.py` 로 만들며 매일 `build.py` 는 `guides/guides.json` 을 읽기만 한다 |

## 갱신 절차

```bash
# 1) events.json 의 events 배열에 항목을 더하거나 지운다
#    (마감 지난 항목은 지워도 되고 남겨도 된다 — 화면에서 자동으로 숨겨진다)
# 2) generatedAt 을 현재 시각(KST)으로 고친다
# 3) 빌드
python3 build.py
# 4) 커밋·푸시 (main 브랜치 루트가 그대로 배포된다)
git add -A && git commit -m "events: 2026-12-18 갱신" && git push
```

## 원칙

- **공식 공고 기준.** 마감·경품·당첨 인원은 공고 표기 그대로. 공고에 없는 값은 비우거나 `미표기`로 적는다.
- **정답은 확인한 것만.** 공고문·웹진 본문·보도자료로 확인한 정답·힌트만 `answer`에 넣고, 추정이 섞이면 `note`에 밝힌다.
- **개인정보 없음.** 응모자 이름·전화번호·이메일은 사이트에 싣지 않는다.
- **대행 아님.** 응모는 각 기관 공식 페이지에서 직접 한다. 이 사이트는 링크만 모은다.

## clue(AI 에이전트 광고 네트워크) 붙이기

1. https://clue.ad 에서 매체로 사이트(`https://maldives7700-commits.github.io/`)를 등록하고 소유확인을 받는다.
2. 발급된 소유확인 메타태그를 `template.html` 의 `<head>` 안 clue 안내 주석(①) 위치에서 주석 밖으로 꺼낸다.
3. 발급된 `site_…` / `unit_…` 키로 JS 태그(②)를 넣거나, `llms.txt` 의 `## Sponsored` 절 주석(③)을 푼다.
4. `python3 build.py && git push` — 자리표시자를 실제 값으로 바꿔 두면 이후 빌드에도 유지된다.
