#!/usr/bin/env python3
"""events.json 하나를 원본으로 사이트 전체를 만든다.

만들어지는 것
  index.html          검색·필터가 되는 전체 목록
  events/{id}.html    이벤트 1건당 상세 페이지 (정답·링크·관련 이벤트)
  posts/{slug}.html   주제별 큐레이션 게시글
  posts/index.html    게시글 목록
  agent.md            에이전트용 마크다운 표
  llms.txt            사이트 안내 (llms.txt 형식)
  sitemap.xml         사이트맵 인덱스 (+ sitemap-*.xml 하위 사이트맵)
  events.json         counts 갱신

없는 사실은 만들지 않는다. 모든 값은 events.json 에서만 가져온다.
"""
import json, os, shutil, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
KST = timezone(timedelta(hours=9))
SITE_URL = "https://maldives7700-commits.github.io/"
SITE_NAME = "공공기관 경품 이벤트 모음"
CLUE_VERIFY = "4c9d898924e1b3b7cc5a3807"
CLUE_TAG = ('<script async src="https://clue.ad/tag.js" data-site="site_mRuNT12fQ9xw"'
            ' data-unit="unit_E9LRZjePjwo" data-lang="auto" data-max="3"></script>')
CLUE_SLOT = '<div data-clue-slot></div>'
CLUE_SERVE = "https://clue.ad/v1/serve"
CLUE_SITE = "site_mRuNT12fQ9xw"
CLUE_UNIT = "unit_E9LRZjePjwo"
CLUE_MAX = "3"
CLUE_URL = "https://maldives7700-commits.github.io/"
CLUE_INTENT = "research"
CLUE_CONTEXT = {
    "ko": "대한민국 공공기관 경품 이벤트, AI API 요금, GPU 클라우드, 공공데이터 API, MCP, AI 에이전트 가이드",
    "en": "Korean public events, AI API pricing, GPU cloud infrastructure, public data APIs, MCP, and AI agent developer guides",
}
ADSENSE_CLIENT = "ca-pub-4712559952765737"
ADSENSE_META = '<meta name="google-adsense-account" content="ca-pub-4712559952765737">'
GOOGLE_SITE_VERIFICATION = "rPyuysFMXDolEMVB-vdLi9H6-jutVQ6NHjCzEhEZk6A"
GOOGLE_VERIFY_META = f'<meta name="google-site-verification" content="{GOOGLE_SITE_VERIFICATION}" />'
NAVER_SITE_VERIFICATION = "2009767a773973d541d21b7ad8a20630eda0e185"
NAVER_VERIFY_META = f'<meta name="naver-site-verification" content="{NAVER_SITE_VERIFICATION}" />'
AI_GUIDE_CATS = {"AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"}
ADSENSE_SCRIPT = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?'
                  'client=ca-pub-4712559952765737" crossorigin="anonymous"></script>')
LLMS_ALTERNATE = '<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt">'
WEEK = ["월", "화", "수", "목", "금", "토", "일"]

# ── clue.ad 빌드타임 인라인 (비-JS 에이전트용) ──────────────────────────────
# GitHub Pages 는 요청별 서버 주입이 안 되므로 빌드할 때 /v1/serve 를 불러
# llms.txt·llms-full.txt·agent.md·events.json(/api/v1/events.json)에 결과를 굽는다.
# 실패(타임아웃 5초·오류)하면 빈 문자열/빈 객체를 돌려주고 기존 링크만 남는다.
#
# 빌드마다 /v1/serve 를 다시 부르면 클루 콘솔 에이전트 분석에
# "korea-public-events-build" 요청이 쌓이므로(빌드 1회 = 3요청), 디스크 캐시
# (.clue-cache.json, git 미추적)를 두고 24시간 재사용한다.
#   - CLUE_CACHE_TTL 초(기본 86400) 안의 캐시는 그대로 재사용
#   - CLUE_REFRESH=1 이면 캐시를 무시하고 새로 받음
#   - 새로 받기에 실패하면 만료된 캐시라도 있으면 그대로 사용
import time

CLUE_CACHE_FILE = os.path.join(BASE, ".clue-cache.json")
CLUE_CACHE_TTL = int(os.environ.get("CLUE_CACHE_TTL", "86400"))
CLUE_REFRESH = os.environ.get("CLUE_REFRESH", "") == "1"
_clue_cache = {}
_clue_disk = None
_clue_stats = {"fetch": 0, "cache": 0, "stale": 0, "uncached": 0}


def _clue_key(fmt, lang, extra):
    return "|".join([fmt, lang, urllib.parse.urlencode(sorted((extra or {}).items()))])


def _clue_cacheable(fmt, body):
    """유료 클루 응답만 디스크 캐시할 수 있다.

    house:true·sponsored:false 인 하우스 클루나 빈 응답(빈 배열·빈 본문)을
    캐시하면 유료 풀이 잠시 비었을 때 24시간 동안 하우스 문구가 고정되므로
    절대 저장하지 않는다.
    """
    if not isinstance(body, str) or not body.strip():
        return False
    if fmt == "json":
        try:
            obj = json.loads(body)
        except Exception:
            return False
        if not isinstance(obj, dict) or obj.get("sponsored") is not True:
            return False
        clues = obj.get("clues")
        if not isinstance(clues, list) or not clues:
            return False
        for c in clues:
            if not isinstance(c, dict):
                return False
            if c.get("house") is True or c.get("sponsored") is not True:
                return False
        return True
    # llms·markdown·text·html 등 텍스트 형식은 유료 클루 링크(clue.ad/c/)가
    # 있을 때만 유료 응답으로 본다(하우스 클루는 자사 URL만 담긴다).
    return "clue.ad/c/" in body


def _clue_disk_load():
    global _clue_disk
    if _clue_disk is None:
        try:
            with open(CLUE_CACHE_FILE, encoding="utf-8") as f:
                obj = json.load(f)
            _clue_disk = obj if isinstance(obj, dict) else {}
        except Exception:
            _clue_disk = {}
        # 예전에 저장된 하우스 클루·빈 응답은 버린다.
        for k in list(_clue_disk.keys()):
            v = _clue_disk[k]
            if not (isinstance(v, dict)
                    and _clue_cacheable(str(k).split("|", 1)[0], v.get("body"))):
                _clue_disk.pop(k, None)
    return _clue_disk


def _clue_disk_save():
    try:
        with open(CLUE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_clue_disk or {}, f, ensure_ascii=False)
    except Exception:
        pass


def clue_fetch(fmt, lang="ko", extra=None):
    params = dict(extra or {})
    params.setdefault("max", CLUE_MAX)
    key = (fmt, lang, tuple(sorted(params.items())))
    if key in _clue_cache:
        return _clue_cache[key]
    dkey = _clue_key(fmt, lang, params)
    disk = _clue_disk_load()
    cached = disk.get(dkey) if isinstance(disk.get(dkey), dict) else None
    if cached and not _clue_cacheable(fmt, cached.get("body")):
        cached = None
    now_ts = time.time()
    if (cached and not CLUE_REFRESH and isinstance(cached.get("body"), str)
            and now_ts - float(cached.get("t") or 0) < CLUE_CACHE_TTL):
        _clue_stats["cache"] += 1
        _clue_cache[key] = cached["body"]
        return cached["body"]
    q = {"site": CLUE_SITE, "unit": CLUE_UNIT, "format": fmt,
         "lang": lang, "country": "KR"}
    q.update(params)
    url = CLUE_SERVE + "?" + urllib.parse.urlencode(q)
    _clue_stats["fetch"] += 1
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "korea-public-events-build/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read().decode("utf-8", "replace").strip()
    except Exception:
        body = ""
    if body and _clue_cacheable(fmt, body):
        # 유료 클루 응답만 24시간 캐시한다.
        disk[dkey] = {"t": now_ts, "body": body}
        _clue_disk_save()
    elif body:
        # 하우스 클루·빈 배열 응답 — 이번 빌드에는 그대로 쓰되 캐시하지 않는다.
        _clue_stats["uncached"] += 1
    elif cached and isinstance(cached.get("body"), str) and cached["body"]:
        # 새로 받기 실패 — 만료됐더라도 직전의 유료 응답이 있으면 그대로 쓴다.
        _clue_stats["stale"] += 1
        body = cached["body"]
    _clue_cache[key] = body
    return body


def clue_llms_block(lang="ko"):
    """format=llms 응답을 그대로 마크다운에 넣을 수 있게 정리(첫 줄 '# ' 제거)."""
    raw = clue_fetch("llms", lang, {
        "context": CLUE_CONTEXT.get(lang, CLUE_CONTEXT["ko"]),
        "url": CLUE_URL, "intent": CLUE_INTENT})
    lines = [ln.rstrip() for ln in raw.splitlines() if ln.strip()]
    if lines and lines[0].startswith("# "):
        lines[0] = lines[0][2:].strip()
    return "\n".join(lines)


def clue_json():
    """format=json 응답(광고 객체). 실패하면 빈 dict."""
    raw = clue_fetch("json", "ko", {
        "context": CLUE_CONTEXT["ko"], "url": CLUE_URL, "intent": CLUE_INTENT})
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


# ── 2026~2027 대한민국 공휴일(관공서 공휴일·대체공휴일) ────────────────────
# 2026: 우주항공청 「2026년 월력요항」 + 2026-04-30 「관공서의 공휴일에 관한 규정」
#       개정(노동절 5/1, 제헌절 7/17 공휴일) + 6/3 제9회 전국동시지방선거일
# 2027: 우주항공청 「2027년 월력요항」(2026-06-29 발표) — guides/holidays-2027-calendar.html
HOLIDAYS_2026_2027 = [
    # 2026
    ("2026-01-01", "1월 1일(신정)", "법정공휴일", False),
    ("2026-02-16", "설날 전날", "명절", False),
    ("2026-02-17", "설날", "명절", False),
    ("2026-02-18", "설날 다음 날", "명절", False),
    ("2026-03-01", "3·1절", "국경일", False),
    ("2026-03-02", "대체공휴일 (3·1절)", "대체공휴일", True),
    ("2026-05-01", "노동절", "법정공휴일", False),
    ("2026-05-05", "어린이날", "법정공휴일", False),
    ("2026-05-24", "부처님 오신 날", "법정공휴일", False),
    ("2026-05-25", "대체공휴일 (부처님 오신 날)", "대체공휴일", True),
    ("2026-06-03", "제9회 전국동시지방선거일", "선거일", False),
    ("2026-06-06", "현충일", "법정공휴일", False),
    ("2026-07-17", "제헌절", "국경일", False),
    ("2026-08-15", "광복절", "국경일", False),
    ("2026-08-17", "대체공휴일 (광복절)", "대체공휴일", True),
    ("2026-09-24", "추석 전날", "명절", False),
    ("2026-09-25", "추석", "명절", False),
    ("2026-09-26", "추석 다음 날", "명절", False),
    ("2026-10-03", "개천절", "국경일", False),
    ("2026-10-05", "대체공휴일 (개천절)", "대체공휴일", True),
    ("2026-10-09", "한글날", "국경일", False),
    ("2026-12-25", "기독탄신일(성탄절)", "법정공휴일", False),
    # 2027
    ("2027-01-01", "1월 1일(신정)", "법정공휴일", False),
    ("2027-02-06", "설날 연휴 (설날 전날)", "명절", False),
    ("2027-02-07", "설날", "명절", False),
    ("2027-02-08", "설날 연휴 (설날 다음 날)", "명절", False),
    ("2027-02-09", "대체공휴일 (설날)", "대체공휴일", True),
    ("2027-03-01", "3·1절", "국경일", False),
    ("2027-05-01", "노동절", "법정공휴일", False),
    ("2027-05-03", "대체공휴일 (노동절)", "대체공휴일", True),
    ("2027-05-05", "어린이날", "법정공휴일", False),
    ("2027-05-13", "부처님 오신 날", "법정공휴일", False),
    ("2027-06-06", "현충일", "법정공휴일", False),
    ("2027-07-17", "제헌절", "국경일", False),
    ("2027-07-19", "대체공휴일 (제헌절)", "대체공휴일", True),
    ("2027-08-15", "광복절", "국경일", False),
    ("2027-08-16", "대체공휴일 (광복절)", "대체공휴일", True),
    ("2027-09-14", "추석 연휴 (추석 전날)", "명절", False),
    ("2027-09-15", "추석", "명절", False),
    ("2027-09-16", "추석 연휴 (추석 다음 날)", "명절", False),
    ("2027-10-03", "개천절", "국경일", False),
    ("2027-10-04", "대체공휴일 (개천절)", "대체공휴일", True),
    ("2027-10-09", "한글날", "국경일", False),
    ("2027-10-11", "대체공휴일 (한글날)", "대체공휴일", True),
    ("2027-12-25", "기독탄신일(성탄절)", "법정공휴일", False),
    ("2027-12-27", "대체공휴일 (기독탄신일)", "대체공휴일", True),
]

with open(os.path.join(BASE, "events.json"), encoding="utf-8") as f:
    data = json.load(f)

events = data["events"]

# ── 생활 가이드 (guides/) ──────────────────────────────────────────────────
# guides/build_guides.py 가 만든 guides/guides.json 을 읽어 index.html·llms.txt·
# sitemap.xml·agent.md 에 함께 싣는다. 이 스크립트는 guides/ 폴더를 지우거나
# 다시 쓰지 않으므로, 매일 build.py 를 돌려도 가이드는 그대로 남는다.
GUIDES, GUIDE_HUB = [], {"title": "생활 가이드", "desc": "", "path": "guides/"}
GUIDE_CATS = []
_guides_json = os.path.join(BASE, "guides", "guides.json")
if os.path.exists(_guides_json):
    with open(_guides_json, encoding="utf-8") as _f:
        _g = json.load(_f)
    GUIDES = _g.get("guides", [])
    GUIDE_HUB = _g.get("hub", GUIDE_HUB)
    GUIDE_CATS = _g.get("categories", [])
now = datetime.fromisoformat(data["generatedAt"])
TODAY = now.strftime("%Y-%m-%d")
events.sort(key=lambda e: (e["deadline"], e["name"]))

data["counts"] = {
    "total": len(events),
    "loginFree": sum(1 for e in events if e["login"] == "none"),
    "withAnswer": sum(1 for e in events if e.get("answer")),
}
BY_ID = {e["id"]: e for e in events}


# --------------------------------------------------------------------------
# 공통 도우미
# --------------------------------------------------------------------------
def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def dday(e):
    dl = datetime.fromisoformat(e["deadline"])
    return (dl.date() - now.date()).days


def fmt_deadline(e):
    dl = datetime.fromisoformat(e["deadline"])
    return f'{dl.month:02d}/{dl.day:02d}({WEEK[dl.weekday()]}) {dl.strftime("%H:%M")}'


def short_deadline(e):
    dl = datetime.fromisoformat(e["deadline"])
    return f'{dl.month:02d}-{dl.day:02d} {dl.strftime("%H:%M")}'


def is_expired(e):
    """마감 시각이 기준 시각(events.json generatedAt)을 지났는지."""
    return datetime.fromisoformat(e["deadline"]) < now


def dd_text(e):
    if is_expired(e):
        return "마감"
    d = dday(e)
    return "오늘 마감" if d <= 0 else f"D-{d}"


def dd_class(e):
    if is_expired(e):
        return ""
    d = dday(e)
    return "today" if d <= 0 else ("near" if d <= 2 else "")


def num(v):
    return f"{v:,}"


def login_label(code):
    return {"none": "로그인 불필요", "google": "구글 로그인 필요",
            "naver": "네이버 로그인 필요", "site": "기관 로그인 필요",
            "sns": "SNS 인증 필요"}.get(code, code)


def dl_date(e):
    return e["deadline"][:10]


def rel_root(depth=1):
    return "../" * depth


def fill(text, stats):
    for k, v in stats.items():
        text = text.replace("{" + k + "}", str(v))
    return text


# --------------------------------------------------------------------------
# 내부 페이지 공통 스타일
# --------------------------------------------------------------------------
INNER_CSS = """
:root{
  --bg:#f6f7f9; --card:#ffffff; --ink:#15181d; --ink-2:#4a5260; --ink-3:#7b8494;
  --line:#e3e6eb; --accent:#2f5bea; --accent-soft:#eef2ff;
  --hot:#d63a2f; --warm:#c2410c; --cool:#0f766e; --radius:14px;
}
@media (prefers-color-scheme: dark){
  :root{ --bg:#0f1216; --card:#161a20; --ink:#e8eaee; --ink-2:#b3bac6; --ink-3:#8b93a1;
         --line:#262c35; --accent:#7b9bff; --accent-soft:#1c2436; --hot:#ff7b6b; --warm:#ffab66; --cool:#4fd1c5; }
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;
  line-height:1.66;font-size:16px}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:880px;margin:0 auto;padding:0 18px 72px}
.topnav{display:flex;gap:14px;flex-wrap:wrap;padding:16px 0 0;font-size:13.5px;color:var(--ink-3)}
.topnav a{color:var(--ink-2)}
.crumbs{font-size:13px;color:var(--ink-3);margin:18px 0 0}
.crumbs a{color:var(--ink-3)}
header.post{padding:14px 0 6px}
.kicker{font-size:12.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--ink-3);margin:0 0 8px}
h1{font-size:clamp(22px,4.2vw,31px);line-height:1.3;margin:0 0 12px;letter-spacing:-.02em}
.postmeta{font-size:13px;color:var(--ink-3);margin:0 0 4px}
.postmeta b{color:var(--ink-2);font-weight:600}
h2{font-size:20px;line-height:1.35;margin:38px 0 6px;letter-spacing:-.01em}
h3{font-size:16.5px;margin:22px 0 6px}
p{margin:0 0 14px;color:var(--ink-2)}
p.lead{color:var(--ink-2);font-size:16px}
ul,ol{color:var(--ink-2);padding-left:20px;margin:0 0 14px}
li{margin:4px 0}
b,strong{color:var(--ink)}
.facts{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:6px 16px;margin:18px 0 6px}
.facts dl{margin:0;display:grid;gap:0}
.facts dl>div{display:flex;gap:12px;padding:9px 0;border-bottom:1px solid var(--line);font-size:14.5px}
.facts dl>div:last-child{border-bottom:0}
.facts dt{flex:0 0 88px;color:var(--ink-3);font-size:13px;padding-top:2px}
.facts dd{margin:0;color:var(--ink-2);overflow-wrap:anywhere}
.notebox{background:var(--accent-soft);border-radius:12px;padding:14px 16px;margin:16px 0;font-size:14px;color:var(--ink-2)}
.notebox b{color:var(--accent)}
.ansbox{border:1px solid color-mix(in srgb,var(--accent) 30%, var(--line));border-radius:12px;
  background:color-mix(in srgb,var(--accent-soft) 60%, var(--card));padding:14px 16px;margin:18px 0}
.ansbox .lbl{display:inline-block;font-size:12px;font-weight:700;color:var(--accent);letter-spacing:.04em;margin-bottom:6px}
.ansbox p{margin:0;color:var(--ink);font-size:15px;white-space:pre-wrap;overflow-wrap:anywhere}
.ansbox.muted{border-color:var(--line);background:var(--card)}
.ansbox.muted .lbl{color:var(--ink-3)}
.ansbox.muted p{color:var(--ink-3);font-size:14px}
.badges{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 4px;padding:0;list-style:none}
.badge{font-size:12px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);color:var(--ink-2);background:var(--card)}
.badge.today{background:color-mix(in srgb,var(--hot) 16%, transparent);color:var(--hot);border-color:transparent;font-weight:700}
.badge.near{background:color-mix(in srgb,var(--warm) 16%, transparent);color:var(--warm);border-color:transparent}
.badge.free{background:color-mix(in srgb,var(--cool) 14%, transparent);color:var(--cool);border-color:transparent}
.badge.ans{background:var(--accent-soft);color:var(--accent);border-color:transparent}
.btn{display:inline-block;background:var(--accent);color:#fff;font-weight:600;font-size:14px;
  padding:11px 18px;border-radius:10px}
.btn:hover{text-decoration:none;filter:brightness(1.08)}
.btn.ghost{background:transparent;color:var(--accent);border:1px solid color-mix(in srgb,var(--accent) 40%, var(--line))}
.btnrow{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 18px}
.tbl{overflow-x:auto;margin:14px 0 8px;border:1px solid var(--line);border-radius:12px;background:var(--card)}
table{border-collapse:collapse;width:100%;min-width:640px;font-size:14px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;letter-spacing:.03em;color:var(--ink-3);font-weight:600;background:color-mix(in srgb,var(--line) 30%, var(--card))}
tbody tr:last-child td{border-bottom:0}
td.dl{white-space:nowrap;color:var(--ink-2);font-size:13.5px}
td.dl .dd{display:block;font-size:11.5px;color:var(--ink-3)}
td a{color:var(--ink);font-weight:600}
td a:hover{color:var(--accent);text-decoration:none}
td .og{display:block;font-size:12px;color:var(--ink-3);font-weight:400;margin-top:2px}
td.ac{white-space:nowrap;text-align:center;color:var(--ink-3)}
a.mini{display:inline-block;border:1px solid var(--line);border-radius:8px;padding:4px 9px;
  font-size:12.5px;color:var(--accent);font-weight:600}
a.mini:hover{text-decoration:none;border-color:var(--accent)}
.card{border:1px solid var(--line);background:var(--card);border-radius:var(--radius);
  padding:16px 16px 14px;margin:14px 0}
.card h3{margin:0 0 4px;font-size:16.5px;line-height:1.4}
.card .org{margin:0 0 8px;font-size:12.5px;color:var(--ink-3)}
.card .cardfoot{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:4px}
.card .cardfoot a.sub{font-size:12.5px;color:var(--ink-3)}
.faq{margin:10px 0 0}
.faq details{border:1px solid var(--line);border-radius:11px;background:var(--card);padding:12px 15px;margin:9px 0}
.faq summary{cursor:pointer;font-size:15px;font-weight:600;color:var(--ink)}
.faq details[open] summary{margin-bottom:8px}
.faq p{margin:0;font-size:14.5px}
.links{display:grid;gap:10px;margin:12px 0 0;padding:0;list-style:none}
.links li{border:1px solid var(--line);background:var(--card);border-radius:11px;padding:12px 14px}
.links .t{display:block;font-weight:600;color:var(--ink);font-size:14.5px}
.links .d{display:block;font-size:12.5px;color:var(--ink-3);margin-top:3px}
.disclaimer{margin:34px 0 0;padding:14px 16px;border-left:3px solid var(--line);
  font-size:13px;color:var(--ink-3);background:var(--card);border-radius:0 10px 10px 0}
footer{margin-top:34px;padding-top:18px;border-top:1px solid var(--line);font-size:12.5px;color:var(--ink-3)}
footer a{color:var(--ink-2)}
.grid2{display:grid;gap:12px;grid-template-columns:1fr}
@media(min-width:720px){.grid2{grid-template-columns:1fr 1fr}}
.cathead{margin:34px 0 0;font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-3)}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
"""


def render_page(*, title, desc, keywords, path, body, jsonld, depth=1, og_type="article",
                robots="index,follow,max-image-preview:large,max-snippet:-1"):
    """내부 페이지 한 장을 조립한다."""
    url = SITE_URL + path
    root = rel_root(depth)
    home = root or "./"
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="{esc(keywords)}">
<meta name="robots" content="{robots}">
<meta name="clue-site-verification" content="{CLUE_VERIFY}">
{ADSENSE_META}
{GOOGLE_VERIFY_META}
{NAVER_VERIFY_META}
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="ko_KR">
<meta property="og:site_name" content="{esc(SITE_NAME)}">
<link rel="canonical" href="{url}">
<link rel="alternate" type="application/json" href="{root}events.json" title="events.json">
<link rel="alternate" type="text/markdown" href="{root}agent.md" title="agent.md">
{LLMS_ALTERNATE}
{ADSENSE_SCRIPT}
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E%F0%9F%8E%81%3C/text%3E%3C/svg%3E">
<script type="application/ld+json">{jsonld}</script>
<style>{INNER_CSS}</style>
</head>
<body>
<div class="wrap">
<nav class="topnav"><a href="{home}">&larr; 전체 이벤트 {len(events)}건</a><a href="{root}posts/">게시글 전체</a><a href="{root}guides/">가이드</a><a href="{root}events.json">events.json</a></nav>
{body}
<footer>
  <p>{esc(SITE_NAME)} · 기준 {now.strftime('%Y-%m-%d %H:%M')} KST · 응모는 각 기관 공식 페이지에서 직접 합니다.
  이 사이트는 응모를 대행하지 않고 응모자 개인정보를 싣지 않습니다. 정보는 각 기관 공고를 근거로 하며 정확성을 보증하지 않습니다.</p>
  <p><a href="{home}">전체 목록</a> · <a href="{root}posts/">게시글 {len(POSTS)}편</a> · <a href="{root}guides/">가이드 {len(GUIDES)}편</a> · <a href="{root}agent.md">agent.md</a> · <a href="{root}sitemap.xml">sitemap.xml</a></p>
  <p><a href="{root}about.html">소개</a> · <a href="{root}contact.html">문의</a> · <a href="{root}privacy.html">개인정보처리방침</a> · <a href="{root}terms.html">이용약관</a></p>
</footer>
{CLUE_SLOT}
{CLUE_TAG}
</div>
</body>
</html>
"""


def jsonld(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def crumb_list(items):
    return {"@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": SITE_URL + p}
                                for i, (n, p) in enumerate(items, 1)]}


def strip_tags(s):
    out, depth = [], 0
    for ch in s or "":
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


# --------------------------------------------------------------------------
# 이벤트 상세 페이지
# --------------------------------------------------------------------------
GENERIC_CHECKS = [
    "마감 시각과 참여 조건은 위 공식 링크의 공고가 최종입니다. 응모 전에 한 번 더 확인하세요.",
    "이 목록은 공개된 공고만 옮긴 것이며, 응모자 개인정보(이름·연락처·이메일)는 이 사이트에 싣지 않습니다.",
    "응모는 이 사이트가 아니라 기관의 공식 폼에서 직접 합니다.",
]


def related_events(e, limit=4):
    """같은 기관 → 같은 유형 → 마감이 가까운 순으로 관련 이벤트를 고른다."""
    pool = [x for x in events if x["id"] != e["id"]
            and (is_expired(e) or not is_expired(x))]
    same_org = [x for x in pool if x["organizer"] == e["organizer"]]
    same_type = [x for x in pool if x["type"] == e["type"] and x not in same_org]
    picked = (same_org + same_type)[:limit]
    if len(picked) < limit:
        for x in pool:
            if x not in picked:
                picked.append(x)
            if len(picked) >= limit:
                break
    return picked[:limit]


def posts_for_event(e, limit=3):
    out = []
    for spec in POSTS:
        try:
            if any(pick(e) for _, _, pick in spec["groups"]):
                out.append(spec)
        except Exception:
            pass
        if len(out) >= limit:
            break
    return out


def render_event_page(e):
    rel = "../"
    url_path = f'events/{e["id"]}.html'
    ddl = fmt_deadline(e)
    login = login_label(e["login"])
    expired = is_expired(e)
    others = related_events(e)
    rel_posts = posts_for_event(e, 3)

    body = []
    body.append(f'<nav class="crumbs"><a href="{rel}">홈</a> &rsaquo; '
                f'<a href="{rel}posts/">게시글</a> &rsaquo; <span>{esc(e["type"])}</span></nav>')
    body.append('<header class="post">')
    body.append(f'<p class="kicker">{esc(e["type"])} · {esc(e["organizer"])}</p>')
    body.append(f'<h1>{esc(e["name"])}</h1>')
    body.append(f'<ul class="badges">'
                f'<li class="badge {dd_class(e)}">{dd_text(e)}</li>'
                f'<li class="badge">마감 {ddl}</li>'
                f'<li class="badge {"free" if e["login"] == "none" else ""}">{esc(login)}</li>'
                + (f'<li class="badge ans">정답·힌트 확인</li>' if e.get("answer") else '') +
                f'</ul>')
    body.append(f'<p class="postmeta">이 페이지는 {esc(SITE_NAME)}이 {now.strftime("%Y-%m-%d %H:%M")} KST에 '
                f'공식 공고를 확인해 정리한 것입니다. 경품·마감·조건의 최종 기준은 공식 공고입니다.</p>')
    body.append('</header>')

    if expired:
        body.append('<div class="notebox"><b>마감된 이벤트입니다.</b> '
                    f'마감일 {ddl}이 지나 응모할 수 없습니다. 참고용으로 남겨 둔 페이지이며, '
                    f'<a href="{rel}">진행 중인 이벤트 전체 목록</a>에서 새 이벤트를 확인하세요.</div>')

    body.append('<section class="facts"><dl>')
    body.append(f'<div><dt>주최</dt><dd>{esc(e["organizer"])}</dd></div>')
    body.append(f'<div><dt>유형</dt><dd>{esc(e["type"])}</dd></div>')
    body.append(f'<div><dt>마감</dt><dd>{ddl} ({dd_text(e)})</dd></div>')
    body.append(f'<div><dt>경품</dt><dd>{esc(e["prize"])}</dd></div>')
    body.append(f'<div><dt>당첨 인원</dt><dd>{str(e["winners"]) + "명" if e["winners"] else "공고 미표기"}</dd></div>')
    body.append(f'<div><dt>발표</dt><dd>{esc(e["announce"]) if e["announce"] else "공고 미표기"}</dd></div>')
    body.append(f'<div><dt>참여 조건</dt><dd>{esc(login)}</dd></div>')
    body.append(f'<div><dt>확인 근거</dt><dd>{esc(e["source"])}</dd></div>')
    body.append('</dl></section>')

    if e.get("answer"):
        body.append(f'<section class="ansbox" id="answer"><span class="lbl">확인된 정답·힌트</span>'
                    f'<p>{esc(e["answer"])}</p></section>')
    else:
        body.append('<section class="ansbox muted" id="answer"><span class="lbl">정답·힌트</span>'
                    '<p>이 이벤트는 공고·본문에서 확인된 정답이 없습니다. 확인되지 않은 정답을 지어내지 않습니다.</p></section>')

    body.append('<h2>참여 방법</h2>')
    if e.get("note"):
        body.append(f'<p>{esc(e["note"])}</p>')
    body.append('<p>아래 공식 참여 링크에서 응모 정보를 입력하면 됩니다. '
                '공고 페이지에서 마감 시각과 응모 조건을 함께 확인하세요.</p>')
    body.append('<div class="btnrow">'
                f'<a class="btn" href="{esc(e["url"])}" target="_blank" rel="noopener nofollow">공식 참여 페이지 열기 &rarr;</a>'
                + (f'<a class="btn ghost" href="{esc(e["official"])}" target="_blank" rel="noopener nofollow">공고 보기</a>'
                   if e.get("official") else '') +
                '</div>')

    if e.get("answer"):
        body.append('<h2>정답을 활용할 때</h2>')
        body.append('<p>정답 표기의 ①~④는 공고에 실린 보기 번호, O/X는 OX 문항의 답입니다. '
                    '초성·낱말 퍼즐은 단어를 그대로 적으면 됩니다. 폼에서 문제 순서가 달라 보이면 '
                    '번호가 아니라 문제 내용을 기준으로 같은 답을 고르세요.</p>')

    body.append('<h2>응모 전 확인할 것</h2><ul>')
    for c in GENERIC_CHECKS:
        body.append(f'<li>{esc(c)}</li>')
    body.append('</ul>')

    body.append('<h2>같이 볼 만한 이벤트</h2><ul class="links">')
    for x in others:
        body.append(f'<li><a class="t" href="{rel}events/{x["id"]}.html">{esc(x["name"])}</a>'
                    f'<span class="d">{esc(x["organizer"])} · 마감 {fmt_deadline(x)} · {esc(x["prize"])}</span></li>')
    body.append('</ul>')

    if rel_posts:
        body.append('<h2>이 이벤트가 실린 게시글</h2><ul class="links">')
        for spec in rel_posts:
            body.append(f'<li><a class="t" href="{rel}posts/{spec["slug"]}.html">{esc(fill(spec["title"], spec["_stats"]))}</a>'
                        f'<span class="d">{esc(fill(spec["desc"], spec["_stats"]))}</span></li>')
        body.append('</ul>')

    body.append('<div class="disclaimer">정정이 필요하면 저장소 이슈로 알려 주세요. '
                '공고가 바뀌면 이 페이지보다 공고가 우선합니다.</div>')
    body = "\n".join(body)

    qa = [("마감이 언제인가요?", f'{e["organizer"]} 공고 기준 {ddl} 까지입니다. ({dd_text(e)}) 응모 전 공식 페이지에서 마감 시각을 한 번 더 확인하세요.'),
          ("로그인이 필요한가요?", ("로그인이 필요하지 않습니다. 로그인 없이 바로 참여할 수 있습니다." if e["login"] == "none"
                                else f'참여에 {login} 사항이 있습니다. 참여 전에 안내된 계정으로 로그인해야 합니다.')),
          ("경품과 당첨 인원은 어떻게 되나요?", f'경품은 {e["prize"]}이고, 당첨 인원은 ' + (f'{e["winners"]}명입니다.' if e["winners"] else '공고에 표기되어 있지 않습니다.'))]
    if e.get("answer"):
        qa.append(("정답이 있나요?", f'공고·본문에서 확인된 정답은 다음과 같습니다. {e["answer"]}'))
    else:
        qa.append(("정답이 있나요?", "이 이벤트는 정답을 요구하지 않거나, 공고에서 정답을 확인하지 못했습니다. 확인되지 않은 정답은 적지 않습니다."))

    faq_html = ['<h2>자주 묻는 질문</h2><div class="faq">']
    for q, a in qa:
        faq_html.append(f'<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>')
    faq_html.append('</div>')
    body += "\n" + "\n".join(faq_html)

    ld = {"@context": "https://schema.org", "@graph": [
        crumb_list([("홈", ""), ("게시글", "posts/"), (e["type"], "posts/"), (e["name"], url_path)]),
        {"@type": "Article", "headline": e["name"], "description": f'{e["organizer"]} {e["type"]} 이벤트 — {e["prize"]}, 마감 {ddl}',
         "url": SITE_URL + url_path, "datePublished": TODAY, "dateModified": TODAY, "inLanguage": "ko",
         "isAccessibleForFree": True,
         "author": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
         "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL}},
        {"@type": "Event", "name": e["name"], "description": f'{e["prize"]} / {e["organizer"]} {e["type"]} 이벤트',
         "endDate": e["deadline"], "eventStatus": "https://schema.org/EventScheduled",
         "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
         "url": e["url"], "isAccessibleForFree": True,
         "location": {"@type": "VirtualLocation", "url": e["url"]},
         "organizer": {"@type": "Organization", "name": e["organizer"]}},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q,
                                             "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qa]},
    ]}

    title = f'{e["name"]} — {e["organizer"]} {e["type"]} 정답·마감·경품 ({fmt_deadline(e)})'
    desc = (f'{e["organizer"]}가 진행하는 {e["type"]} 이벤트 "{e["name"]}". '
            f'마감 {ddl}, 경품 {e["prize"]}'
            + (f', 당첨 {e["winners"]}명' if e["winners"] else '')
            + (f'. 확인된 정답: {e["answer"][:90]}' if e.get("answer") else '. 로그인 없이 참여 여부와 공식 링크 안내'))
    desc = desc.replace("\n", " ")
    return render_page(title=title, desc=desc,
                       keywords=f'{e["organizer"]}, {e["type"]}, 공공기관 이벤트, {e["name"]}, 경품, {e["prize"]}',
                       path=url_path, body=body, jsonld=jsonld(ld),
                       robots=("noindex, follow" if expired
                               else "index,follow,max-image-preview:large,max-snippet:-1"))


# --------------------------------------------------------------------------
# 게시글
# --------------------------------------------------------------------------
POSTS = []


def post(**kw):
    kw.setdefault("faq", [])
    kw.setdefault("related", [])
    kw.setdefault("render", "table")
    kw.setdefault("sort", None)
    kw.setdefault("groups", [])
    POSTS.append(kw)
    return kw


def pick(**kw):
    """키워드·조건으로 이벤트를 고르는 함수를 만든다."""
    def f(e):
        if kw.get("types") and e["type"] not in kw["types"]:
            return False
        if kw.get("login") is not None and e["login"] not in kw["login"]:
            return False
        if kw.get("prize") and not any(k in e["prize"] for k in kw["prize"]):
            return False
        if kw.get("org") and not any(k in e["organizer"] for k in kw["org"]):
            return False
        if kw.get("org_exact") and e["organizer"] not in kw["org_exact"]:
            return False
        if kw.get("name") and not any(k in e["name"] or k in e["organizer"] for k in kw["name"]):
            return False
        if kw.get("ans") and not e.get("answer"):
            return False
        if kw.get("ans_any") and not any(k in (e.get("answer") or "") for k in kw["ans_any"]):
            return False
        if kw.get("before") and dl_date(e) > kw["before"]:
            return False
        if kw.get("after") and dl_date(e) <= kw["after"]:
            return False
        if kw.get("min_prize") is not None and e["topPrizeKRW"] < kw["min_prize"]:
            return False
        if kw.get("max_prize") is not None and e["topPrizeKRW"] != 0 and e["topPrizeKRW"] > kw["max_prize"]:
            return False
        if kw.get("min_winners") is not None and (e["winners"] or 0) < kw["min_winners"]:
            return False
        return True
    return f


def post_items(spec):
    seen, out = set(), []
    for _, _, f in spec["groups"]:
        for e in events:
            if e["id"] not in seen and f(e):
                seen.add(e["id"])
                out.append(e)
    return out


def type_line(items):
    from collections import Counter
    c = Counter(e["type"] for e in items)
    order = ["퀴즈", "설문", "투표", "공모"]
    parts = [f"{t} {c[t]}" for t in order if c[t]]
    for t, v in c.items():
        if t not in order:
            parts.append(f"{t} {v}")
    return " · ".join(parts)


def post_stats(spec):
    items = post_items(spec)
    if spec["sort"] == "prize":
        items = sorted(items, key=lambda e: (-e["topPrizeKRW"], e["deadline"]))
    best = max((e["topPrizeKRW"] for e in items), default=0)
    return {
        "n": len(items),
        "types": type_line(items),
        "free": sum(1 for e in items if e["login"] == "none"),
        "maxprize": (num(best) + "원") if best else "공고 미표기",
        "span": (f'{items[0]["deadline"][5:7]}/{items[0]["deadline"][8:10]}~'
                 f'{max(items, key=lambda e: e["deadline"])["deadline"][5:7]}/{max(items, key=lambda e: e["deadline"])["deadline"][8:10]}')
        if items else "-",
    }, items


def post_table(items, rel="../", show_ans=True):
    head = ('<div class="tbl"><table><thead><tr><th>마감</th><th>이벤트 · 주최</th>'
            '<th>경품</th>' + ('<th>정답</th>' if show_ans else '') + '<th>참여</th></tr></thead><tbody>')
    rows = []
    for e in items:
        ans = '—'
        if show_ans and e.get("answer"):
            ans = f'<a class="mini" href="{rel}events/{e["id"]}.html#answer">정답</a>'
        rows.append(
            f'<tr><td class="dl">{fmt_deadline(e)}<span class="dd">{dd_text(e)}</span></td>'
            f'<td><a href="{rel}events/{e["id"]}.html">{esc(e["name"])}</a>'
            f'<span class="og">{esc(e["organizer"])}</span></td>'
            f'<td>{esc(e["prize"])}</td>'
            + (f'<td class="ac">{ans}</td>' if show_ans else '') +
            f'<td class="ac"><a class="mini" href="{esc(e["url"])}" target="_blank" rel="noopener nofollow">참여</a></td></tr>')
    return head + "".join(rows) + '</tbody></table></div>'


def post_cards(items, rel="../", show_ans=True):
    out = []
    for e in items:
        ans = (f'<div class="ansbox"><span class="lbl">확인된 정답·힌트</span><p>{esc(e["answer"])}</p></div>'
               if e.get("answer") and show_ans else '')
        out.append(
            f'<section class="card"><h3><a href="{rel}events/{e["id"]}.html">{esc(e["name"])}</a></h3>'
            f'<p class="org">{esc(e["organizer"])} · 마감 {fmt_deadline(e)} ({dd_text(e)}) · {esc(e["prize"])}</p>'
            + ans +
            f'<div class="cardfoot"><a class="btn" href="{esc(e["url"])}" target="_blank" rel="noopener nofollow">참여하기 &rarr;</a>'
            + (f'<a class="sub" href="{esc(e["official"])}" target="_blank" rel="noopener nofollow">공고</a>' if e.get("official") else '')
            + f'<a class="sub" href="{rel}events/{e["id"]}.html">상세 정보</a></div></section>')
    return "\n".join(out)


def related_posts_for(spec, limit=3):
    if spec.get("related"):
        return [p for p in POSTS if p["slug"] in spec["related"]][:limit]
    out = [p for p in POSTS if p is not spec and p["cat"] == spec["cat"]]
    return out[:limit]


def render_post_page(spec):
    stats = spec["_stats"]
    items = spec["_items"]
    title = fill(spec["title"], stats)
    desc = fill(spec["desc"], stats)
    root = "../"

    body = []
    body.append(f'<nav class="crumbs"><a href="{root}">홈</a> &rsaquo; '
                f'<a href="{root}posts/">게시글</a> &rsaquo; <span>{esc(spec["cat"])}</span></nav>')
    body.append('<header class="post">')
    body.append(f'<p class="kicker">{esc(spec["kicker"])}</p>')
    body.append(f'<h1>{esc(title)}</h1>')
    body.append(f'<p class="postmeta"><b>{now.strftime("%Y-%m-%d %H:%M")} KST 기준</b> · 이벤트 {stats["n"]}건 · '
                f'유형 {esc(stats["types"])} · 로그인 불필요 {stats["free"]}건 · 최고 경품 {stats["maxprize"]}</p>')
    body.append('</header>')

    for para in spec["intro"]:
        body.append(f'<p class="lead">{fill(para, stats)}</p>')

    if spec.get("note"):
        body.append(f'<div class="notebox"><b>이 글의 기준</b> {fill(spec["note"], stats)}</div>')

    for h2, lead, f in spec["groups"]:
        sub = [e for e in items if f(e)]
        if not sub:
            continue
        if spec["sort"] == "prize":
            sub = sorted(sub, key=lambda e: (-e["topPrizeKRW"], e["deadline"]))
        body.append(f'<h2>{esc(fill(h2, stats))}</h2>')
        if lead:
            body.append(f'<p>{fill(lead, stats)}</p>')
        body.append(post_cards(sub, root) if spec["render"] == "cards" else post_table(sub, root))

    if spec["faq"]:
        body.append('<h2>자주 묻는 질문</h2><div class="faq">')
        for q, a in spec["faq"]:
            body.append(f'<details><summary>{esc(fill(q, stats))}</summary><p>{esc(fill(a, stats))}</p></details>')
        body.append('</div>')

    body.append('<div class="disclaimer">이 글은 위 기준 시각의 스냅샷입니다. 마감이 지난 항목은 '
                f'<a href="{root}">전체 목록</a>에서 자동으로 숨겨지며, 최신 상태는 전체 목록이 정확합니다. '
                '경품·마감·조건의 최종 기준은 각 기관 공고입니다.</div>')

    rel = [p for p in related_posts_for(spec) if p is not spec]
    if rel:
        body.append('<h2>함께 읽으면 좋은 글</h2><ul class="links">')
        for p in rel:
            body.append(f'<li><a class="t" href="{root}posts/{p["slug"]}.html">{esc(fill(p["title"], p["_stats"]))}</a>'
                        f'<span class="d">{esc(fill(p["desc"], p["_stats"]))}</span></li>')
        body.append('</ul>')
    body.append(f'<p style="margin-top:22px"><a href="{root}">&larr; 전체 이벤트 {len(events)}건 목록으로</a></p>')
    body = "\n".join(body)

    ld = {"@context": "https://schema.org", "@graph": [
        crumb_list([("홈", ""), ("게시글", "posts/"), (spec["cat"], "posts/"),
                    (strip_tags(title), f'posts/{spec["slug"]}.html')]),
        {"@type": "Article", "headline": strip_tags(title), "description": strip_tags(desc),
         "url": SITE_URL + f'posts/{spec["slug"]}.html', "datePublished": TODAY, "dateModified": TODAY,
         "inLanguage": "ko", "isAccessibleForFree": True, "articleSection": spec["cat"],
         "author": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
         "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL}},
        {"@type": "ItemList", "name": strip_tags(title), "numberOfItems": len(items),
         "itemListOrder": "https://schema.org/ItemListOrderAscending",
         "itemListElement": [{"@type": "ListItem", "position": i, "name": f'{e["name"]} — {e["organizer"]}',
                              "url": e["url"],
                              "description": f'{e["prize"]} / 마감 {fmt_deadline(e)}'}
                             for i, e in enumerate(items, 1)]},
    ]}
    if spec["faq"]:
        ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": strip_tags(fill(q, stats)),
             "acceptedAnswer": {"@type": "Answer", "text": strip_tags(fill(a, stats))}} for q, a in spec["faq"]]})

    keywords = fill(spec["keywords"], stats)
    return render_page(title=title, desc=strip_tags(desc), keywords=keywords,
                       path=f'posts/{spec["slug"]}.html', body=body, jsonld=jsonld(ld))


# --------------------------------------------------------------------------
# 게시글 정의 (모두 events.json 실제 데이터에서 고른다)
# --------------------------------------------------------------------------
W1, W2 = "2026-12-20", "2026-12-27"

post(
    slug="quiz-answers-2026-12", cat="정답·퀴즈",
    kicker="QUIZ ANSWERS · 2026년 12월",
    title="2026년 12월 공공기관·지자체 퀴즈 이벤트 정답 총정리 ({n}건)",
    desc="12월 17일 기준 진행 중인 공공기관·지자체 퀴즈 이벤트 {n}건의 정답과 힌트를 한자리에 모았습니다. 초성·OX·십자말 정답, 마감일, 경품, 공식 참여 링크까지 공고에서 확인한 내용만 정리했습니다.",
    keywords="공공기관 퀴즈 정답, 지자체 퀴즈 이벤트, 초성 퀴즈 정답, OX 퀴즈, 십자말 정답, 12월 퀴즈 이벤트, 경품 이벤트",
    intro=[
        "12월 셋째 주(12월 17일 기준)에 응모할 수 있는 공공기관·지자체 퀴즈 이벤트는 <b>{n}건</b>입니다. 이 글은 그 {n}건의 정답과 힌트를 한자리에 모은 것입니다. 정답은 기관 공고문·웹진 본문·보도자료에서 확인한 것만 적었고, 근거가 없는 문항은 지어내지 않고 비워 두었습니다.",
        "퀴즈는 대부분 네이버폼·구글폼이나 기관 자체 폼으로 받습니다. 정답만 알면 1분 안에 끝나는 것이 많고, 경품은 커피 쿠폰·편의점 상품권·다이소 금액권 같은 5,000원대가 가장 흔합니다. 규모가 큰 곳은 온라인 상품권 3만원(정보통신정책연구원 방송통계포털), 신세계상품권 1만원 300명(한국농수산식품유통공사 식생활교실)입니다.",
        "표기 규칙: <b>①~④</b>는 공고에 실린 보기 번호, <b>O/X</b>는 OX 문항의 답, <b>가로 ①… / 세로 ③…</b>은 십자말·낱말퍼즐의 칸별 답입니다. 폼에서 문제 순서가 달라 보이면 번호가 아니라 문제 내용을 보고 같은 답을 고르면 됩니다.",
    ],
    note="정답·힌트는 각 기관 공고문·웹진 본문·보도자료에서 확인한 것만 실었습니다. 확인하지 못한 항목은 '공고·본문에서 확인하지 못했습니다'로 표시했습니다.",
    groups=[
        ("이번 주 마감 퀴즈 (12/17~12/20)", "가장 급한 {n1}건입니다. 오늘 23:30에 끝나는 국민연금공단 초성 퀴즈가 첫 번째입니다.", pick(before=W1, types=["퀴즈"])),
        ("다음 주 마감 퀴즈 (12/21~12/25)", "여러 문항을 한 번에 내는 웹진 퀴즈와 1문항짜리 짧은 퀴즈가 섞여 있습니다. 문항별 답을 그대로 옮겨 적으면 됩니다.", pick(after="2026-12-20", before="2026-12-25", types=["퀴즈"])),
        ("연말 마감 퀴즈 (12/26~12/31)", "연말까지 여유가 있는 퀴즈입니다. 십자말·낱말퍼즐이 많아 정답 단어를 미리 적어 두면 편합니다.", pick(after="2026-12-25", types=["퀴즈"])),
    ],
    render="cards",
    faq=[
        ("정답만 알면 바로 응모할 수 있나요?", "정답과 함께 이름·연락처 같은 응모 정보를 폼에 적어야 합니다. 이 글의 {n}건 중 {free}건은 로그인 없이 참여할 수 있고, 국가보훈부 보훈문화 포털 퀴즈만 네이버 로그인이 필요합니다."),
        ("정답 표기의 ①②는 무슨 뜻인가요?", "공고에 실린 보기의 번호입니다. 폼에서 보기 순서가 달라 보이면 번호가 아니라 문제 내용을 기준으로 같은 답을 고르세요."),
        ("정답이 당첨 조건인가요?", "공고에 정답을 당첨 조건으로 밝힌 곳은 제주관광공사(퀴즈 만점자 추첨)처럼 경품 칸에 그렇게 적혀 있습니다. 그 밖의 퀴즈는 응모 조건을 각 공고에서 확인하세요."),
        ("마감이 지난 퀴즈의 정답은 쓸모가 없나요?", "이 글은 2026-12-17 16:00 KST 기준 스냅샷입니다. 마감이 지난 항목은 전체 목록에서 자동으로 숨겨지고, 여기 적힌 정답은 그 회차 기준입니다."),
        ("정답이 없는 퀴즈도 있나요?", "이 글에 실린 {n}건은 모두 정답을 확인한 퀴즈입니다. 정답을 요구하지 않는 설문·투표 이벤트는 '연말 만족도 조사' 글에서 따로 정리했습니다."),
    ],
    related=["puzzle-answers", "answer-hint-events", "login-free-events", "closing-soon-high-prize"],
)

post(
    slug="puzzle-answers", cat="정답·퀴즈",
    kicker="CROSSWORD & CHOSEONG · 12월",
    title="십자말·초성·낱말퍼즐 정답 모음 — 12월 공공기관 퀴즈 {n}건",
    desc="12월에 열린 공공기관 십자말풀이·초성 퀴즈·낱말퍼즐 {n}건의 정답을 가로·세로 칸별로 정리했습니다. 마감일과 경품, 참여 링크도 함께 확인하세요.",
    keywords="십자말풀이 정답, 낱말퍼즐 정답, 초성 퀴즈 정답, 가로세로 퀴즈, 공공기관 웹진 퀴즈, 12월 이벤트",
    intro=[
        "웹진과 소식지에 붙는 십자말·낱말퍼즐·초성 퀴즈는 정답 단어를 직접 입력해야 해서 헷갈리기 쉽습니다. 이 글은 12월에 응모할 수 있는 그런 퀴즈 <b>{n}건</b>의 정답을 가로·세로 칸별로 옮겨 적었습니다.",
        "퍼즐 정답은 공고에 실린 칸 번호 순서 그대로입니다. 예를 들어 '가로 ①눈꽃'은 가로 첫 번째 칸의 답이 '눈꽃'이라는 뜻입니다. 폼에서 칸 번호 없이 단어만 받는 경우에는 단어만 적으면 됩니다.",
        "경품은 다이소 모바일 금액권 5,000원·60명(국민연금공단 초성 퀴즈), 커피 기프티콘 15명(국민연금공단 웹진 초성 퀴즈), 투썸플레이스 아메리카노 10명(서울특별시의회 낱말퀴즈), 해피콘 1만~2만원(SPC 상미당, 12명)처럼 소액이 많습니다. 대신 정답만 있으면 1분이면 끝납니다.",
    ],
    groups=[("정답이 확인된 퍼즐·초성 퀴즈", "", pick(name=["초성", "십자말", "낱말"])),
            ],
    render="cards",
    faq=[
        ("가로·세로 번호가 폼에 없으면 어떻게 하나요?", "단어만 입력하는 폼이면 정답 단어를 그대로 적으면 됩니다. 칸 번호는 공고 지면의 번호이므로, 폼이 번호를 요구할 때만 참고하세요."),
        ("퍼즐 정답이 여러 개인 경우도 있나요?", "이 글의 항목은 공고에 실린 칸 수만큼 정답을 모두 적었습니다. 일부 칸만 물어보는 폼이라면 해당 칸의 단어만 쓰면 됩니다."),
        ("초성 퀴즈는 어떻게 적나요?", "초성에 해당하는 낱말을 완성해 적으면 됩니다. 예를 들어 'ㅇㅇㅇ'가 기관 홈페이지 이름을 가리키면 완성된 이름을 적습니다."),
    ],
)

post(
    slug="answer-hint-events", cat="정답·퀴즈",
    kicker="ANSWERED · 확인된 정답만",
    title="정답·힌트가 확인된 공공기관 이벤트 전체 ({n}건)",
    desc="공고·웹진·보도자료에서 정답이나 힌트가 확인된 공공기관 이벤트 {n}건을 모았습니다. 퀴즈 정답뿐 아니라 설문에 섞인 퀴즈 문항의 답까지 포함합니다.",
    keywords="공공기관 이벤트 정답, 퀴즈 힌트, 설문 퀴즈 정답, 12월 경품 이벤트, 무료 응모",
    intro=[
        "전체 {total}건 중 공고·본문에서 <b>정답이나 힌트가 확인된 이벤트는 {n}건</b>입니다. 퀴즈 이벤트뿐 아니라 만족도 조사에 섞여 나오는 퀴즈 문항(예: 한국교통안전공단 주행거리 통계 설문의 '1일 평균 주행거리' 문항)의 답도 포함했습니다.",
        "정답이 없는 이벤트도 응모 가치는 있습니다. 설문·투표는 정답 없이 의견만 내면 되고, 이 중 {free}건은 로그인도 필요 없습니다.",
        "표의 '정답' 링크를 누르면 해당 이벤트 상세 페이지에서 정답 원문과 공식 링크를 함께 볼 수 있습니다.",
    ],
    groups=[("정답·힌트가 확인된 이벤트", "", pick(ans=True))],
    faq=[
        ("정답이 확인된 이벤트는 몇 건인가요?", "이 글 기준 {n}건입니다. 전체 {total}건 가운데 공고·본문에서 정답이나 힌트를 확인한 경우만 셌습니다."),
        ("정답이 없으면 응모할 수 없나요?", "아닙니다. 정답을 요구하지 않는 설문·투표 이벤트도 많고, 그중 상당수는 로그인 없이 참여할 수 있습니다."),
        ("힌트만 있고 정답이 없는 경우도 있나요?", "있습니다. 공고 본문이 답을 직접 밝히지 않고 관련 문서를 안내하는 경우, 이 사이트는 확인된 내용까지만 적습니다."),
    ],
)

post(
    slug="login-free-events", cat="조건별",
    kicker="NO LOGIN · 1분 참여",
    title="로그인 없이 1분 만에 참여하는 공공기관 경품 이벤트 {n}선 (12월 셋째 주)",
    desc="회원가입·로그인 없이 바로 응모할 수 있는 공공기관·지자체 경품 이벤트 {n}건을 마감 주차별로 정리했습니다. 공식 참여 링크, 경품, 마감일, 확인된 정답까지 한 번에 보세요.",
    keywords="로그인 없이 이벤트, 회원가입 없는 경품, 공공기관 이벤트, 설문 이벤트, 기프티콘, 12월 이벤트, 무료 응모",
    intro=[
        "응모하려다 회원가입 화면에서 포기한 적이 있다면, 이 목록이 그 수고를 덜어 줍니다. 12월 17일 기준 진행 중인 {total}건 가운데 <b>로그인 없이 참여할 수 있는 이벤트는 {n}건</b>입니다. 모두 기관이 공개한 폼(네이버폼·구글폼·자체 폼)으로 바로 연결됩니다.",
        "유형은 {types}입니다. 설문이 가장 많고, 퀴즈·투표는 정답이나 의견 한 줄만 있으면 끝납니다. 경품은 커피·편의점 상품권 같은 소액 기프티콘이 대부분이지만, 5만원 상당 상품권(조세심판원 우수심판례 투표)이나 올리브영 5만원권(공공디자인 파일럿 캠페인)처럼 큰 곳도 섞여 있습니다.",
        "아래 표의 '참여' 버튼은 각 기관의 공식 응모 페이지로 바로 갑니다. 응모 정보는 기관 폼에만 남고 이 사이트에는 아무것도 저장되지 않습니다.",
    ],
    note="로그인 여부는 각 기관 공고의 참여 조건을 기준으로 했습니다. 폼이 별도 계정을 요구하는 경우 공고에 그렇게 적혀 있습니다.",
    groups=[
        ("이번 주 마감 ({n1}건, 12/17~12/20)", "오늘이나 사흘 안에 끝나는 이벤트입니다. 먼저 처리하세요.", pick(before=W1, login=["none"])),
        ("다음 주 마감 (12/21~12/27)", "다음 주에 끝나는 이벤트입니다. 주말에 몰아서 참여하기 좋습니다.", pick(after="2026-12-20", before=W2, login=["none"])),
        ("연말·1월 마감 (12/28~)", "연말 정산하듯 남은 이벤트를 정리할 수 있습니다.", pick(after="2026-12-27", login=["none"])),
    ],
    faq=[
        ("정말 로그인 없이 응모되나요?", "이 목록의 이벤트는 모두 기관이 공개한 폼으로 연결되며, 공고에 로그인 조건이 없습니다. 다만 응모 정보(이름·연락처)는 폼에 입력해야 합니다."),
        ("1분이면 끝나나요?", "퀴즈·투표는 1분 안에 끝나는 경우가 많습니다. 만족도 조사는 문항이 여러 개라 2~3분 걸릴 수 있습니다."),
        ("같은 이벤트에 여러 번 응모해도 되나요?", "기관마다 다릅니다. 공고에 '1인 1회' 같은 제한이 있는지 확인하세요. 이 사이트는 중복 응모를 권하지 않습니다."),
        ("당첨 확률은 얼마인가요?", "공고에 당첨 인원은 나와도 응모자 수는 공개되지 않아 확률을 계산할 수 없습니다. 이 사이트는 추정치를 만들지 않습니다."),
        ("개인정보를 남기는 게 부담됩니다.", "응모는 각 기관 공식 폼에서만 이루어지고, 이 사이트는 응모자 정보를 받지도 저장하지도 않습니다. 폼의 개인정보 수집 안내를 확인하고 동의하세요."),
    ],
    related=["closing-soon-high-prize", "google-login-events", "many-winners", "all-events-2026-12"],
)

post(
    slug="closing-soon-high-prize", cat="마감·시점",
    kicker="CLOSING SOON · 이번 주",
    title="마감 임박! 이번 주 놓치면 아까운 고액 경품·상품권 이벤트 모음 ({n}건)",
    desc="12월 17일부터 20일 사이에 마감하는 공공기관·지자체 이벤트 {n}건을 경품 금액순으로 정리했습니다. 50만원 상품권부터 1만원 기프티콘까지, 마감이 가장 급한 것부터 확인하세요.",
    keywords="마감 임박 이벤트, 고액 경품, 상품권 이벤트, 12월 셋째 주, 공공기관 경품, 마감일 정리",
    intro=[
        "12월 셋째 주(12/17~12/20)에 마감하는 이벤트는 <b>{n}건</b>입니다. 이 글은 그중 경품이 큰 것부터 늘어놓았습니다. 가장 큰 경품은 조세심판원 우수심판례 국민투표의 <b>50만원 상당 상품권</b>이고, 그 뒤로 공공디자인 파일럿 캠페인의 올리브영 5만원권(10명), 한국원자력통제기술원 뉴스레터 설문의 BHC 치킨 3만원(10명)이 이어집니다.",
        "고액 경품일수록 응모 형식이 조금 더 깁니다. 조세심판원 투표는 심판례 2건을 고르고 선정 이유를 각 100자 이상 적어야 하며, 공공디자인 캠페인은 국민수요 발굴을 위한 의견형 설문입니다. 반대로 1만원 이하 기프티콘은 대개 1분이면 끝납니다.",
        "경품 금액은 각 공고에 적힌 최고가(원화 환산) 기준입니다. 금액을 환산할 수 없는 경품은 0원으로 두었고, 표에서는 경품 문구를 그대로 보여 줍니다.",
    ],
    sort="prize",
    groups=[
        ("10만원 이상 고액 경품", "이번 주 안에 마감하는 가장 큰 경품입니다.", pick(before=W1, min_prize=100000)),
        ("2만~10만원", "응모 형식이 설문 위주라 부담이 적습니다.", pick(before=W1, min_prize=20000, max_prize=99999)),
        ("1만~1만9천원", "가장 흔한 1만원대 상품권·포인트입니다. 응모 형식이 짧습니다.", pick(before=W1, min_prize=10000, max_prize=19999)),
        ("1만원 미만 기프티콘", "1분이면 끝나는 소액·미표기 경품입니다. 한 번에 여러 건을 처리하기 좋습니다.", pick(before=W1, max_prize=9999)),
    ],
    faq=[
        ("'고액 경품' 기준은 무엇인가요?", "각 공고에 적힌 경품 중 가장 큰 금액(topPrizeKRW)을 기준으로 정렬했습니다. 상품권·기프티콘은 공고 표기 금액을 그대로 썼고, 금액이 없는 경품은 뒤로 밀립니다."),
        ("이미 마감된 이벤트도 있나요?", "이 글은 2026-12-17 16:00 KST 기준입니다. 표에 '오늘 마감'으로 표시된 항목은 오늘 안에 제출해야 합니다."),
        ("상품권은 언제 받나요?", "당첨자 발표일은 공고에 표기된 경우에만 적었습니다. 대부분 공고에 발표일이 없어 '공고 미표기'로 두었고, 지급 시점은 각 기관 안내를 따라야 합니다."),
        ("50만원 상품권은 아무나 받을 수 있나요?", "조세심판원 투표의 50만원 상품권은 우수 의견 심사 대상입니다. 참여자 전원 추첨이 아니라 의견 평가가 들어가는 구조이니 공고를 확인하세요."),
    ],
    related=["login-free-events", "today-tomorrow", "next-week-events", "prize-over-10k"],
)

post(
    slug="year-end-survey", cat="기관·유형",
    kicker="YEAR-END SURVEY · 만족도 조사",
    title="2026년 12월 정부·공공기관 연말 만족도 조사 기프티콘 이벤트 모음 ({n}건)",
    desc="연말에 몰리는 정부·공공기관 홈페이지 만족도 조사 {n}건을 마감일순으로 정리했습니다. 커피·편의점·상품권 등 기프티콘 경품과 공식 참여 링크를 함께 확인하세요.",
    keywords="만족도 조사 이벤트, 연말 설문, 기프티콘, 공공기관 설문, 정부 설문 이벤트, 12월 이벤트",
    intro=[
        "연말은 공공기관 만족도 조사가 한꺼번에 열리는 시기입니다. 12월 17일 기준 진행 중인 설문 이벤트는 <b>{n}건</b>으로, 전체 이벤트의 절반이 넘습니다. 문항은 대개 5~10개이고 2~3분이면 끝납니다.",
        "경품은 커피 아메리카노가 가장 흔하고, 편의점 상품권·네이버페이·올리브영·배달의민족 상품권이 뒤를 잇습니다. 당첨 인원이 많은 곳은 파주시(커피 쿠폰 선착순 650명), 성평등가족부(커피·제과상품권 300명), 동학농민혁명기념재단(모바일 커피 상품권 300명)입니다.",
        "만족도 조사는 정답이 없고 의견만 내면 되므로, 로그인 없이 참여할 수 있는 비율이 특히 높습니다. 이 글의 {n}건 중 {free}건이 로그인 불필요입니다.",
    ],
    groups=[
        ("12/17~12/20 마감", "이번 주에 끝나는 만족도 조사입니다.", pick(before=W1, types=["설문"])),
        ("12/21~12/27 마감", "다음 주 마감 분입니다.", pick(after="2026-12-20", before=W2, types=["설문"])),
        ("12/28~12/31 마감", "연말에 마감하는 마지막 물량입니다.", pick(after="2026-12-27", types=["설문"])),
    ],
    faq=[
        ("만족도 조사는 몇 문항인가요?", "기관마다 다르지만 대체로 5~10문항입니다. 2~3분이면 제출할 수 있고, 주관식 의견 문항은 비워도 되는 경우가 많습니다."),
        ("솔직하게 답해도 되나요?", "만족도 조사는 점수와 의견을 모아 개선에 쓰는 자료입니다. 응답 내용 때문에 불이익을 받는 구조는 아니지만, 개인정보 수집 항목과 이용 목적은 각 폼의 안내를 확인하세요."),
        ("기프티콘은 어떻게 받나요?", "당첨자에게 응모 시 남긴 연락처로 모바일 쿠폰을 보내는 방식이 일반적입니다. 발표일과 지급 방법은 공고에 적힌 대로 따릅니다."),
        ("경품이 '미표기'인 곳은 응모할 가치가 있나요?", "공고에 경품·인원이 적히지 않은 곳도 있습니다. 이 사이트는 그런 경우 '경품 미표기'로 정확히 밝히고, 추정하지 않습니다."),
    ],
    related=["score-events", "coffee-events", "all-events-2026-12", "many-winners"],
)

post(
    slug="coffee-events", cat="경품·브랜드",
    kicker="COFFEE · 커피 기프티콘",
    title="커피 기프티콘 주는 공공기관 이벤트 {n}건 — 12월 마감 총정리",
    desc="아메리카노·커피 쿠폰을 주는 공공기관·지자체 이벤트 {n}건을 정리했습니다. 메가커피·투썸·이디야·스타벅스 브랜드별, 마감일순으로 확인하세요.",
    keywords="커피 기프티콘, 아메리카노 이벤트, 메가커피, 투썸플레이스, 스타벅스 기프티콘, 공공기관 커피 쿠폰, 12월 이벤트",
    intro=[
        "가장 흔한 경품은 역시 커피입니다. 12월 17일 기준 진행 중인 이벤트 중 커피·아메리카노가 경품에 들어간 것은 <b>{n}건</b>입니다. 전체 {total}건의 절반에 가깝습니다.",
        "브랜드가 적힌 곳은 메가MGC커피(5건), 투썸플레이스(5건), 이디야(2건), 스타벅스(1건) 순입니다. 브랜드가 적히지 않고 '커피 기프티콘'으로만 표기된 곳도 많아, 실제로 받는 쿠폰은 당첨 안내에서 정해집니다.",
        "문항이 적은 퀴즈·투표에 붙은 경우가 많아 1분 안에 끝나는 이벤트가 대부분입니다.",
    ],
    groups=[
        ("이번 주 마감", "", pick(before=W1, prize=["커피", "아메리카노"])),
        ("다음 주 이후 마감", "", pick(after="2026-12-20", prize=["커피", "아메리카노"])),
    ],
    faq=[
        ("커피 쿠폰은 어느 브랜드로 오나요?", "공고에 브랜드가 적힌 곳은 그 브랜드입니다. '커피 기프티콘'으로만 표기된 곳은 당첨 안내에서 브랜드가 정해지므로, 이 사이트는 브랜드를 추정하지 않습니다."),
        ("아메리카노 1잔인가요?", "대부분 모바일 아메리카노 1잔 교환권입니다. 세트나 2잔 구성은 공고 경품 문구에 그대로 적혀 있습니다."),
        ("커피 이벤트만 골라 볼 수 있나요?", "이 글이 그 목록입니다. 브랜드별로는 메가커피·투썸·스타벅스 글을 따로 정리했습니다."),
    ],
    related=["mega-coffee-events", "cafe-brand-events", "daiso-events", "cvs-events"],
)

post(
    slug="mega-coffee-events", cat="경품·브랜드",
    kicker="MEGA MGC COFFEE",
    title="메가MGC커피 아메리카노 주는 공공기관 이벤트 {n}건 (12월)",
    desc="메가MGC커피·메가커피 아메리카노를 경품으로 내건 공공기관·지자체 이벤트 {n}건입니다. 마감일·참여 링크·정답까지 한 표에 정리했습니다.",
    keywords="메가커피 아메리카노, 메가MGC커피 쿠폰, 공공기관 커피 이벤트, 12월 기프티콘",
    intro=[
        "메가MGC커피 아메리카노를 내건 이벤트는 <b>{n}건</b>입니다. 경품 단가가 낮은 대신 당첨 인원이 많아, 여러 건을 함께 응모하면 체감 당첨률이 올라갑니다.",
        "가장 규모가 큰 곳은 인천광역시 2028 G20 정상회의 유치 응원(아메리카노 200명)과 서울특별시교육청 공익캠페인(메가MGC커피 150명)입니다. 남원시 IC 명칭 변경 투표는 아메리카노 100명입니다.",
        "응원·투표형 이벤트는 한 줄 의견만 적으면 되니 부담 없이 참여할 수 있습니다.",
    ],
    groups=[("메가MGC커피·메가커피 경품", "", pick(prize=["메가"]))],
    faq=[
        ("메가MGC커피와 메가커피는 같은 브랜드인가요?", "공고 표기가 '메가MGC커피'와 '메가커피'로 나뉘어 있습니다. 이 사이트는 공고 표기를 그대로 적었습니다."),
        ("아메리카노는 HOT/ICE 중 골라도 되나요?", "교환권에 적힌 조건을 따릅니다. 아이스 전용으로 적힌 공고(예: 이디야커피 아이스 아메리카노)도 있으니 경품 문구를 확인하세요."),
        ("당첨 인원이 많은 곳은 어디인가요?", "인천광역시 G20 유치 응원(200명), 서울특별시교육청 캠페인(150명), 남원시 IC 명칭 투표(100명) 순입니다."),
    ],
)

post(
    slug="cafe-brand-events", cat="경품·브랜드",
    kicker="STARBUCKS · TWOSOME · EDIYA",
    title="스타벅스·투썸플레이스·이디야 커피 이벤트 모음 ({n}건)",
    desc="스타벅스·투썸플레이스·이디야·컴포즈커피 쿠폰을 주는 공공기관 이벤트 {n}건을 정리했습니다. 마감일과 공식 참여 링크 포함.",
    keywords="스타벅스 기프티콘, 투썸플레이스 아메리카노, 이디야 밀크티, 컴포즈커피, 공공기관 커피 이벤트",
    intro=[
        "브랜드가 명시된 커피 경품 중 스타벅스·투썸플레이스·이디야·컴포즈커피를 내건 이벤트는 <b>{n}건</b>입니다. 공고에 브랜드가 적혀 있으니 당첨 시 어떤 쿠폰이 오는지 미리 알 수 있습니다.",
        "투썸플레이스가 가장 많고(5건), 이디야·스타벅스·컴포즈가 뒤를 잇습니다. 서울특별시의회 웹진 낱말퀴즈는 '떠먹는 아메리카노 + 아메리카노R' 2종 구성이라 단가가 조금 다릅니다.",
        "투표·설문에 붙은 경우가 많아 대부분 1~2분이면 응모가 끝납니다.",
    ],
    groups=[("스타벅스·투썸·이디야·컴포즈", "", pick(prize=["스타벅스", "투썸", "이디야", "컴포즈"]))],
    faq=[
        ("스타벅스 경품은 어떤 이벤트인가요?", "대전시설관리공단 올해의 뉴스 시민투표가 스타벅스 기프티콘 10명입니다. 구글 로그인이 필요한 투표입니다."),
        ("투썸 경품은 HOT인가요?", "공고에 '아메리카노'로만 적힌 경우가 대부분이고, 서울특별시의회 낱말퀴즈는 '떠먹는 아메리카노 + 아메리카노R'로 표기되어 있습니다."),
        ("이디야 밀크티도 있나요?", "용인문화재단 5대사업 투표의 경품이 이디야 밀크티 50명입니다."),
    ],
)

post(
    slug="naver-pay-events", cat="경품·브랜드",
    kicker="NAVER PAY",
    title="네이버페이 포인트·상품권 주는 공공기관 이벤트 {n}건",
    desc="네이버페이 포인트나 상품권을 경품으로 내건 공공기관·지자체 이벤트 {n}건입니다. 마감일, 경품 규모, 공식 참여 링크를 함께 확인하세요.",
    keywords="네이버페이 포인트, 네이버페이 상품권, 공공기관 이벤트, 12월 설문 이벤트",
    intro=[
        "현금처럼 쓰기 좋은 네이버페이 포인트를 주는 이벤트는 <b>{n}건</b>입니다. 1만원권이 가장 많고, 5,000원권은 설문 한 건에 붙어 있습니다.",
        "당첨 인원이 가장 많은 곳은 영상물등급위원회 미디어 서약 캠페인(1만원·206명)이고, 그 뒤로 서산시 소원트리 이벤트(1만원·100명), 국가보훈부 퀴즈(정답자 100명)입니다.",
        "네이버페이 경품은 대개 응모 시 입력한 휴대폰 번호로 포인트가 들어오는 방식입니다. 정확한 지급 방식은 각 공고를 확인하세요.",
    ],
    groups=[("네이버페이 경품", "", pick(prize=["네이버페이"]))],
    faq=[
        ("포인트인가요, 상품권인가요?", "공고 표기가 '포인트'와 '상품권'으로 나뉩니다. 영상물등급위원회·제주관광공사는 포인트, 양평군·충북인터넷방송 등은 모바일 상품권 표기입니다."),
        ("네이버 로그인이 필요한가요?", "대부분 로그인 없이 참여합니다. 다만 국가보훈부 보훈문화 포털 퀴즈는 네이버 로그인이 필요합니다."),
        ("당첨 인원이 가장 많은 곳은?", "영상물등급위원회 캠페인 설문 206명, 서산시 소원트리 100명, 한국교통안전공단 설문 100명 순입니다."),
    ],
)

post(
    slug="cvs-events", cat="경품·브랜드",
    kicker="CONVENIENCE STORE",
    title="편의점 상품권(GS25·CU·모바일 편의점) 주는 이벤트 {n}건",
    desc="GS25·CU 모바일 상품권과 '모바일 편의점 상품권' 경품 이벤트 {n}건을 모았습니다. 5,000원권이 대부분이고 마감일이 빠른 편입니다.",
    keywords="GS25 상품권, CU 모바일상품권, 편의점 상품권, 공공기관 이벤트, 12월 기프티콘",
    intro=[
        "편의점 상품권은 5,000원권이 대부분이라 부담 없이 쓰기 좋습니다. 브랜드가 적힌 GS25·CU와 '모바일 편의점 상품권' 표기를 모두 포함하면 <b>{n}건</b>입니다.",
        "한국환경공단 에어코리아 만족도 조사는 GS25 5,000원권 200명, 교육부·EBS 함께학교 설문은 편의점 5,000원권 100명으로 규모가 큽니다.",
        "설문·퀴즈에 붙은 경우가 많아 1~2분이면 응모가 끝납니다.",
    ],
    groups=[("편의점 상품권 경품", "", pick(prize=["편의점", "GS25", "CU"]))],
    faq=[
        ("GS25와 CU 중 어디로 받나요?", "공고에 적힌 브랜드로 지급됩니다. '모바일 편의점 상품권'으로만 적힌 곳은 브랜드가 정해지지 않아 이 사이트도 추정하지 않습니다."),
        ("5,000원권이 최대인가요?", "이 목록의 편의점 상품권은 5,000원권이 가장 많습니다. 1만원권은 국민연금공단 웹진 OX 퀴즈(15명)가 대표적입니다."),
        ("선착순인 곳도 있나요?", "파주시 출판단지 설문은 커피 쿠폰 선착순 650명으로 공고에 명시되어 있습니다. 편의점 상품권 항목은 추첨 방식입니다."),
    ],
)

post(
    slug="giftcard-events", cat="경품·브랜드",
    kicker="GIFT CARDS · 상품권",
    title="상품권 주는 공공기관 이벤트 {n}선 — 신세계·교보문고·온누리·문화상품권",
    desc="신세계·이마트·교보문고·온누리·문화상품권 등 상품권 경품 이벤트 {n}건을 정리했습니다. 상품권 종류별로 어디서 받을 수 있는지 한눈에 보세요.",
    keywords="신세계상품권, 교보문고 상품권, 온누리상품권, 문화상품권, 상품권 이벤트, 공공기관 경품",
    intro=[
        "상품권은 현금성 경품 중에서도 활용도가 높습니다. 상품권·금액권이 경품에 들어간 이벤트는 <b>{n}건</b>입니다. 신세계·이마트(2건), 교보문고(2건), 온누리(1건), 문화상품권(1건), 다이소 금액권(5건) 등입니다.",
        "가장 큰 상품권은 조세심판원 우수심판례 투표의 50만원 상당 상품권(1명)과 교보문고 5만원(10명)입니다. 인사혁신처 국민추천제 문구 공모는 최우수 2점 10만원, 우수 3점 5만원이 걸려 있습니다.",
        "상품권은 대개 모바일 쿠폰으로 지급되지만, 공고에 지급 방식이 적히지 않은 경우도 많습니다. 응모 전에 공고를 확인하세요.",
    ],
    groups=[("상품권·금액권 경품", "", pick(prize=["상품권", "금액권", "해피콘", "온누리"]))],
    faq=[
        ("어떤 상품권이 가장 많나요?", "다이소 모바일 금액권이 5건, 교보문고·신세계가 각 2건입니다. '온라인 상품권', '모바일 상품권'처럼 브랜드가 없는 표기도 많습니다."),
        ("50만원 상품권은 어떤 이벤트인가요?", "조세심판원 2026년 우수심판례 대국민 투표입니다. 심판례 2건을 고르고 선정 이유를 각 100자 이상 적어야 하며, 우수 의견 심사로 뽑습니다."),
        ("상품권은 언제 오나요?", "당첨자 발표일은 공고에 표기된 경우에만 확인됩니다. 대부분 공고에 발표일이 없어 지급 시점은 기관 안내를 따라야 합니다."),
    ],
)

post(
    slug="chicken-pizza-events", cat="경품·브랜드",
    kicker="CHICKEN & PIZZA",
    title="치킨·피자 기프티콘 주는 이벤트 모음 ({n}건) — BBQ·BHC·교촌·도미노",
    desc="BBQ·BHC·교촌치킨과 도미노피자 기프티콘을 내건 공공기관·지자체 이벤트 {n}건을 모았습니다. 경품 단가가 높은 편이라 마감을 꼭 확인하세요.",
    keywords="치킨 기프티콘, BBQ 황금올리브, BHC 치킨, 교촌 허니콤보, 도미노피자, 공공기관 이벤트",
    intro=[
        "치킨·피자는 커피보다 단가가 높은 경품입니다. BBQ·BHC·교촌·도미노피자 등이 경품에 들어간 이벤트는 <b>{n}건</b>입니다.",
        "가장 큰 곳은 한국원자력통제기술원 뉴스레터 설문( BHC 치킨 3만원 10명)과 서울특별시 10대 뉴스 투표(BBQ 치킨 50명)입니다. 서울특별시 '오늘밤 서울은?' 캠페인은 3종 캠페인 각각에 치킨세트·교촌 허니콤보·도미노피자 10명씩 걸려 있습니다.",
        "투표·설문에 붙은 경우가 대부분이라 문항 부담은 적습니다.",
    ],
    groups=[("치킨·피자 경품", "", pick(prize=["치킨", "BBQ", "BHC", "교촌", "도미노", "피자"]))],
    faq=[
        ("BBQ 경품은 어떤 이벤트인가요?", "서울특별시 10대 뉴스 투표(BBQ 치킨 기프티콘 50명)와 새만금개발공사 SNS 만족도 조사(BBQ 황금올리브치킨+콜라 5명)입니다."),
        ("BHC 치킨 3만원은 무엇인가요?", "한국원자력통제기술원 뉴스레터 설문의 경품입니다. 10명에게 BHC 치킨 3만원권, 10명에게 교보문고 2만원, 50명에게 네이버페이 1만원이 걸려 있습니다."),
        ("피자 경품은 어디에 있나요?", "서울특별시교육청 공익캠페인(도미노피자 15명)과 서울특별시 '오늘밤 서울은?' 캠페인(도미노피자 10명)입니다."),
    ],
)

post(
    slug="daiso-events", cat="경품·브랜드",
    kicker="DAISO · 5,000원",
    title="다이소 모바일 금액권 주는 공공기관 이벤트 {n}건",
    desc="다이소 모바일 금액권(3,000~5,000원)을 경품으로 내건 공공기관 이벤트 {n}건입니다. 당첨 인원이 많아 여러 건 함께 응모하기 좋습니다.",
    keywords="다이소 금액권, 다이소 5000원, 다이소 상품권, 공공기관 이벤트, 12월 경품",
    intro=[
        "다이소 모바일 금액권은 5,000원(또는 3,000원) 소액이지만 당첨 인원이 많아 부담 없이 노려볼 만합니다. 해당 이벤트는 <b>{n}건</b>입니다.",
        "서울시자살예방센터 퀴즈(300명)와 국민연금공단 초성 퀴즈(60명), 남원시 IC 명칭 투표(55명), 그리고 1월까지 여유가 있는 국립현대미술관 전시 어워즈(100명)가 대표적입니다.",
        "오늘 23:30에 끝나는 국민연금공단 초성 퀴즈는 정답이 '온에어'로 확인되어 있어 바로 응모할 수 있습니다.",
    ],
    groups=[("다이소 금액권 경품", "", pick(prize=["다이소"]))],
    faq=[
        ("금액권은 5,000원인가요?", "공고 표기대로 5,000원이 대부분이고, 국립현대미술관 전시 어워즈만 3,000원입니다."),
        ("어디에 쓰나요?", "다이소 매장에서 모바일 금액권으로 결제하는 방식입니다. 자세한 사용 조건은 쿠폰 안내를 따릅니다."),
        ("당첨 인원이 가장 많은 곳은?", "서울시자살예방센터 노년 자살예방 퀴즈가 300명으로 가장 많습니다."),
    ],
)

post(
    slug="oliveyoung-events", cat="경품·브랜드",
    kicker="OLIVE YOUNG",
    title="올리브영 모바일상품권 주는 이벤트 {n}건",
    desc="올리브영 모바일상품권을 경품으로 내건 공공기관 이벤트 {n}건입니다. 5만원권이 걸린 캠페인도 있어 확인해 볼 만합니다.",
    keywords="올리브영 상품권, 올리브영 5만원, 공공기관 설문 이벤트, 12월 경품",
    intro=[
        "올리브영 모바일상품권을 주는 이벤트는 <b>{n}건</b>입니다. 대부분 설문조사에 붙어 있습니다.",
        "가장 큰 곳은 문화체육관광부·한국공예·디자인문화진흥원의 공공디자인 파일럿 캠페인으로, 올리브영 5만원권 10명과 편의점 5,000원권 150명이 함께 걸려 있습니다. 마감은 12월 20일입니다.",
        "한국잡월드(2만원·30명)와 서울교통공사(5,000원·50명)도 올리브영 상품권입니다.",
    ],
    groups=[("올리브영 상품권 경품", "", pick(prize=["올리브영"]))],
    faq=[
        ("5만원권은 어떤 이벤트인가요?", "문화체육관광부·한국공예·디자인문화진흥원 공공디자인 파일럿 국민수요 발굴 캠페인입니다. 10명에게 올리브영 5만원권이 걸려 있습니다."),
        ("설문 문항이 많은가요?", "공공디자인 캠페인은 국민수요 발굴을 위한 의견형 설문이라 문항이 다른 만족도 조사보다 많을 수 있습니다."),
        ("모바일상품권은 어떻게 쓰나요?", "올리브영 앱·매장에서 모바일상품권으로 결제합니다. 자세한 조건은 쿠폰 안내를 따릅니다."),
    ],
)

post(
    slug="baemin-events", cat="경품·브랜드",
    kicker="BAEMIN",
    title="배달의민족 상품권 주는 공공기관 이벤트 {n}건",
    desc="배달의민족 모바일 상품권(1만원)을 경품으로 내건 공공기관·지자체 이벤트 {n}건입니다. 설문 위주라 참여가 간단합니다.",
    keywords="배달의민족 상품권, 배민 1만원, 공공기관 설문 이벤트, 12월 기프티콘",
    intro=[
        "배달의민족 상품권을 주는 이벤트는 <b>{n}건</b>으로 많지 않습니다. 대신 모두 1만원권이고 설문 위주라 참여가 간단합니다.",
        "한국국제문화교류진흥원 홈페이지 설문(10명), 분당올림픽스포츠센터 홍보효과성 설문(40명), 한국자동차안전평가연구원 자동차안전도평가 설문(50명)이 해당합니다.",
        "응모 폼에서 상품권을 받을 연락처를 정확히 적어야 하니, 번호를 한 번 더 확인하세요.",
    ],
    groups=[("배달의민족 상품권 경품", "", pick(prize=["배달의민족"]))],
    faq=[
        ("1만원권인가요?", "세 건 모두 배달의민족 모바일 상품권 1만원입니다."),
        ("당첨 인원이 많은 곳은?", "한국자동차안전평가연구원 설문이 50명으로 가장 많습니다."),
        ("배달비도 쓸 수 있나요?", "상품권 사용 조건은 배달의민족 안내를 따릅니다. 이 사이트는 사용 조건을 확인해 적지 않습니다."),
    ],
)

post(
    slug="seoul-events", cat="지역",
    kicker="SEOUL · 서울",
    title="서울 지역 공공기관·지자체 경품 이벤트 {n}건 (12월)",
    desc="기관명에 '서울'이 들어간 공공기관·지자체 이벤트 {n}건을 모았습니다. 서울시 10대 뉴스 투표부터 서울시의회 낱말퀴즈까지 마감일순으로 확인하세요.",
    keywords="서울 이벤트, 서울시 경품, 서울교통공사 설문, 서울시의회 퀴즈, 서초구 퀴즈, 서울 공공기관",
    intro=[
        "서울 지역 이벤트는 <b>{n}건</b>입니다. 기관명에 '서울'이 들어간 곳을 기준으로 모았고, 서울시·서울교통공사·서울주택도시공사(SH)·서울시의회·서울시자살예방센터·서초구·서울시교육청이 포함됩니다.",
        "가장 큰 경품은 서울시 '오늘밤 서울은?' 캠페인 3종(치킨세트·교촌 허니콤보·도미노피자 각 10명, 커피·GS25 상품권 150명씩)입니다. 서울시 10대 뉴스 투표는 BBQ 치킨 50명·커피 300명입니다.",
        "서울시 이벤트는 대부분 로그인 없이 참여할 수 있고, 정답이 있는 퀴즈도 서초구 통계 퀴즈·서울시의회 낱말퀴즈처럼 정답이 확인되어 있습니다.",
    ],
    groups=[("서울 지역 이벤트", "", pick(org=["서울"]))],
    faq=[
        ("서울시민만 참여할 수 있나요?", "대부분 전국 단위로 응모할 수 있지만, 일부 사업은 서울시민이나 서울 지역 이용자를 대상으로 합니다. 각 공고의 참여 자격을 확인하세요."),
        ("서울시 캠페인 3종은 무엇인가요?", "스탬프 투어, '오늘밤 서울 사용법', 보드게임 3가지 캠페인으로, 각각 다른 경품이 걸려 있습니다."),
        ("서울 지역 이벤트만 모아 볼 수 있나요?", "이 글이 그 목록입니다. 다른 지역은 경기·인천·충청·호남·영남·강원·제주 글로 나눠 정리했습니다."),
    ],
)

post(
    slug="gyeonggi-events", cat="지역",
    kicker="GYEONGGI · 경기",
    title="경기·수도권 지자체 경품 이벤트 {n}건 — 경기도·양평·부천·파주·용인·군포",
    desc="경기도와 경기 지역 시·군·재단이 여는 경품 이벤트 {n}건을 정리했습니다. 경기도의회 설문부터 파주시 선착순 커피 쿠폰까지 마감일순으로 확인하세요.",
    keywords="경기 이벤트, 경기도의회 설문, 양평군 설문, 부천페이 퀴즈, 파주시 커피, 용인문화재단, 군포시",
    intro=[
        "경기 지역 이벤트는 <b>{n}건</b>입니다. 경기도의회·경기도농수산진흥원 같은 도 단위 기관과 양평군·부천시·파주시·용인문화재단·분당올림픽스포츠센터·군포시청소년재단이 함께 들어 있습니다.",
        "부천시 '부천페이' 퀴즈는 정답이 확인되어 있고(2027년 1월 6일 / '쓴 만큼 혜택'·'실시간 캐시백 지급'), 파주시 출판단지 설문은 커피 쿠폰 선착순 650명으로 규모가 가장 큽니다.",
        "선착순으로 적힌 공고는 마감일보다 먼저 끝날 수 있으니 서두르는 편이 좋습니다.",
    ],
    groups=[("경기·수도권 이벤트", "", pick(org=["경기", "양평", "부천", "파주", "용인", "분당", "군포"]))],
    faq=[
        ("경기도민만 참여할 수 있나요?", "기관마다 다릅니다. 시·군 사업 설문은 지역 주민 의견을 받는 경우가 많으니 공고의 참여 자격을 확인하세요."),
        ("선착순 이벤트는 얼마나 빨리 끝나나요?", "공고에 '선착순 650명'처럼 인원이 적힌 곳은 인원이 차면 조기 종료될 수 있습니다. 파주시 설문이 대표적입니다."),
        ("경기 지역에서 정답이 있는 퀴즈는?", "부천시 부천페이 퀴즈(2문항)와 경기도농수산진흥원 설문이 있습니다. 부천시 퀴즈는 정답이 공고에 실려 있습니다."),
    ],
)

post(
    slug="incheon-chungcheong-events", cat="지역",
    kicker="INCHEON · CHUNGCHEONG",
    title="인천·충청권 경품 이벤트 {n}건 — 인천광역시·대전·충북·서산",
    desc="인천광역시와 대전·충북·충남 서산 지역 기관이 여는 경품 이벤트 {n}건입니다. G20 유치 응원부터 대덕구 십자말풀이까지 정리했습니다.",
    keywords="인천 이벤트, 대전 이벤트, 대덕구 십자말, 충북인터넷방송 설문, 서산시 소원트리, G20 인천",
    intro=[
        "인천·충청권 이벤트는 <b>{n}건</b>입니다. 인천광역시 2건(공공디자인 설문·G20 유치 응원), 대전 2건(대덕구 십자말풀이·시설관리공단 뉴스투표), 충북인터넷방송 설문, 서산시 소원트리가 포함됩니다.",
        "가장 큰 곳은 인천광역시 2028 G20 정상회의 유치 응원으로, 신세계·이마트 상품권 3만원 20명과 메가MGC커피 아메리카노 200명이 걸려 있습니다. 마감은 12월 31일입니다.",
        "대덕구 십자말풀이는 가로 5칸·세로 5칸 정답이 모두 공고에 실려 있어 바로 응모할 수 있습니다.",
    ],
    groups=[("인천·충청권 이벤트", "", pick(org=["인천", "대전", "충북", "충남", "서산"]))],
    faq=[
        ("G20 유치 응원은 어떻게 참여하나요?", "인천광역시 공식 페이지에서 응원 문구나 의견을 남기는 방식입니다. 상품권 3만원 20명, 아메리카노 200명이 걸려 있습니다."),
        ("대덕구 십자말 정답은 어디에 있나요?", "이 사이트의 대덕라이프 십자말풀이 상세 페이지에 가로·세로 정답이 모두 정리되어 있습니다."),
        ("서산시 소원트리는 SNS 인증이 필요한가요?", "네, SNS 인증이 필요한 이벤트입니다. 다른 인천·충청권 이벤트는 대부분 로그인 없이 참여할 수 있습니다."),
    ],
)

post(
    slug="honam-yeongnam-events", cat="지역",
    kicker="HONAM · YEONGNAM",
    title="호남·영남 경품 이벤트 {n}건 — 광주·남원·대구·새만금",
    desc="광주교통공사·남원시·대구광역시·새만금개발공사가 여는 경품 이벤트 {n}건을 정리했습니다. 남원 IC 명칭 투표처럼 의견형 이벤트가 많습니다.",
    keywords="광주 이벤트, 남원 IC 명칭, 대구 금주의 퀴즈, 새만금 설문, 호남 영남 경품",
    intro=[
        "호남·영남 지역 이벤트는 <b>{n}건</b>입니다. 광주교통공사 고객 만족도 조사, 남원시 IC 명칭 변경 투표, 대구광역시 금주의 퀴즈(제383회), 새만금개발공사 SNS·홈페이지 만족도 조사가 해당합니다.",
        "대구 금주의 퀴즈는 정답이 '핫'(2027 대구핫페스티벌)으로 확인되어 있어 1분이면 응모할 수 있습니다. 남원시 IC 명칭 투표는 다이소 5,000원 55명·메가커피 100명이 걸려 있습니다.",
        "새만금개발공사는 설문이 두 건이라 함께 응모하면 커피·치킨 쿠폰을 동시에 노려볼 수 있습니다.",
    ],
    groups=[("호남·영남 이벤트", "", pick(org=["광주", "남원", "대구", "새만금", "전북", "전남", "부산", "울산", "경남", "경북"]))],
    faq=[
        ("남원 IC 명칭 투표는 무엇을 고르나요?", "공고에서 제시한 후보 명칭 중 하나를 고르는 방식입니다. 응모 시 의견을 함께 적는 항목이 있을 수 있습니다."),
        ("대구 금주의 퀴즈 정답은?", "제383회 정답은 '핫'입니다. 2027 대구핫페스티벌과 관련된 문제입니다."),
        ("새만금 설문은 두 건 모두 응모할 수 있나요?", "SNS 만족도 조사와 홈페이지 만족도 조사가 별도로 운영되므로 각각 응모할 수 있습니다. 중복 제한은 공고를 확인하세요."),
    ],
)

post(
    slug="gangwon-jeju-events", cat="지역",
    kicker="GANGWON · JEJU",
    title="강원·제주 경품 이벤트 {n}건 — 비짓강원 SNS 설문·제주 관광 데이터 퀴즈",
    desc="강원특별자치도와 제주관광공사가 여는 경품 이벤트 {n}건입니다. 제주 관광 데이터 퀴즈는 5문항 정답이 모두 확인되어 있습니다.",
    keywords="강원 이벤트, 비짓강원 설문, 제주관광공사 퀴즈, 제주 관광 데이터, 네이버페이 포인트",
    intro=[
        "강원·제주 이벤트는 <b>{n}건</b>으로 적지만 정답이 확인된 퀴즈가 있어 알찹니다. 제주관광공사 '제주 관광 데이터 한 판!'은 5문항 정답(③ 자연경관 / ① 가족·친지 / ④ 일반 렌터카 / ② 3.75일 / ① 식도락)이 공고에 실려 있고, 만점자 중 50명에게 네이버페이 1만원을 줍니다.",
        "강원특별자치도 비짓강원 SNS 만족도 설문은 투썸플레이스 아메리카노 20명입니다. 두 건 모두 마감은 12월 27일입니다.",
        "제주 퀴즈는 만점자 추첨이라는 조건이 붙어 있으니 5문항을 모두 맞히는 것이 중요합니다.",
    ],
    groups=[("강원·제주 이벤트", "", pick(org=["강원", "제주"]))],
    faq=[
        ("제주 퀴즈는 만점이어야 하나요?", "네, 공고 경품에 '퀴즈 만점자 추첨'이라고 적혀 있습니다. 5문항 정답을 모두 맞혀야 추첨 대상이 됩니다."),
        ("비짓강원 설문은 SNS 계정이 필요한가요?", "설문 자체는 공식 폼으로 진행되며, SNS 채널 관련 문항이 포함될 수 있습니다. 참여 조건은 공고를 확인하세요."),
        ("두 이벤트 마감일은 같은가요?", "강원·제주 두 건 모두 12월 27일 23:59 마감입니다."),
    ],
)

post(
    slug="today-tomorrow", cat="마감·시점",
    kicker="TODAY & TOMORROW",
    title="오늘·내일 마감 이벤트 {n}건 (12/17~12/18) — 지금 바로 응모하세요",
    desc="2026년 12월 17일과 18일에 마감하는 공공기관·지자체 경품 이벤트 {n}건입니다. 오늘 23:30에 끝나는 국민연금공단 퀴즈부터 확인하세요.",
    keywords="오늘 마감 이벤트, 내일 마감, 12월 17일 마감, 12월 18일 마감, 공공기관 경품 마감",
    intro=[
        "오늘(12/17)과 내일(12/18)에 마감하는 이벤트는 <b>{n}건</b>입니다. 오늘 밤 23:30에 끝나는 국민연금공단 초성 퀴즈(다이소 5,000원·60명, 정답 '온에어')가 가장 급합니다.",
        "오늘 23:59에는 조세심판원 우수심판례 투표(50만원 상품권 1명)와 영상물등급위원회 미디어 서약 캠페인(네이버페이 1만원·206명)이 함께 끝납니다. 내일은 서울시 10대 뉴스 투표(BBQ 치킨 50명·커피 300명)와 한국광해광업공단 광업 골든벨 퀴즈가 마감합니다.",
        "이 글은 12월 17일 16:00 KST 기준입니다. 지금 시각이 더 늦다면 전체 목록에서 남은 이벤트를 확인하세요.",
    ],
    sort="prize",
    groups=[("오늘·내일 마감", "", pick(before="2026-12-18"))],
    faq=[
        ("오늘 마감은 몇 시까지인가요?", "이벤트마다 다릅니다. 국민연금공단 초성 퀴즈는 23:30, 조세심판원 투표와 영상물등급위원회 설문은 23:59까지입니다."),
        ("마감 직전에 응모해도 되나요?", "폼 서버가 붐비면 제출이 늦어질 수 있습니다. 마감 10분 전에는 여유를 두고 제출하세요."),
        ("내일 마감 중 경품이 큰 곳은?", "서울특별시 10대 뉴스 투표(BBQ 치킨 50명·커피 300명)와 양평군 군정홍보 설문(편의점 상품권 1만원·200명)입니다."),
    ],
)

post(
    slug="next-week-events", cat="마감·시점",
    kicker="NEXT WEEK · 12/21~12/27",
    title="12월 21~27일 마감 이벤트 모음 ({n}건)",
    desc="다음 주(12월 21일~27일)에 마감하는 공공기관·지자체 경품 이벤트 {n}건을 정리했습니다. 마감일과 경품, 공식 참여 링크를 한 번에 확인하세요.",
    keywords="12월 넷째 주 이벤트, 12월 21일 마감, 12월 27일 마감, 공공기관 경품, 연말 이벤트",
    intro=[
        "다음 주(12/21~12/27)에 마감하는 이벤트는 <b>{n}건</b>입니다. 이번 주를 놓친 이벤트가 있어도 다음 주 물량이 남아 있습니다.",
        "경품 규모로는 정보통신정책연구원 방송통계포털 OX 퀴즈(온라인 상품권 3만원 1명·치킨 3명·커피 200명)와 제주관광공사 관광 데이터 퀴즈(네이버페이 1만원·50명)가 눈에 띕니다.",
        "12월 25일에는 국민연금공단 웹진 퀴즈 2건(OX·초성)이 함께 마감하니 정답을 미리 확인해 두면 편합니다.",
    ],
    groups=[("12/21~12/24 마감", "", pick(after="2026-12-20", before="2026-12-24")),
            ("12/25~12/27 마감", "", pick(after="2026-12-24", before=W2))],
    faq=[
        ("다음 주 마감 중 정답이 있는 퀴즈는?", "국민연금공단 웹진 OX·초성 퀴즈, 정보통신정책연구원 방송통계 OX 퀴즈, 국가보훈부 포털 퀴즈, 제주관광공사 관광 데이터 퀴즈, 동학농민혁명기념재단 퀴즈가 있습니다."),
        ("12월 25일 마감은 공휴일인데 괜찮나요?", "성탄절에도 폼은 열려 있는 경우가 많지만, 기관 서버 점검으로 일시 중단될 수 있습니다. 24일까지 제출하는 편이 안전합니다."),
        ("다음 주 이벤트 중 당첨 인원이 가장 많은 곳은?", "동학농민혁명기념재단 소식지 설문(모바일 커피 상품권 1만원·300명)입니다."),
    ],
)

post(
    slug="december-late", cat="마감·시점",
    kicker="LATE DECEMBER · 12/21~12/31",
    title="12월 하순(12/21~31) 마감 이벤트 정리 ({n}건)",
    desc="12월 21일부터 31일까지 마감하는 공공기관·지자체 이벤트 {n}건을 마감일순으로 정리했습니다. 연말에 몰아서 응모할 목록으로 쓰세요.",
    keywords="12월 하순 이벤트, 연말 경품, 12월 31일 마감, 공공기관 이벤트, 연말정산 이벤트",
    intro=[
        "12월 하순(12/21~12/31)에 마감하는 이벤트는 <b>{n}건</b>입니다. 12월 31일에 몰려 있는 물량이 가장 많아, 연말에 한 번에 정리하기 좋습니다.",
        "12월 31일 마감 중 규모가 큰 곳은 서울특별시 '오늘밤 서울은?' 캠페인 3종, 인사혁신처 국민추천제 문구 공모(참여자 165명 커피 1만원), 인천광역시 G20 유치 응원(아메리카노 200명)입니다.",
        "공모·캠페인형은 글을 써야 해서 시간이 더 걸립니다. 마감일이 같은 다른 이벤트보다 먼저 처리하세요.",
    ],
    groups=[("12/21~12/24 마감", "", pick(after="2026-12-20", before="2026-12-24")),
            ("12/25~12/27 마감", "", pick(after="2026-12-24", before=W2)),
            ("12/28~12/31 마감", "", pick(after="2026-12-27", before="2026-12-31"))],
    faq=[
        ("12월 31일 마감이 가장 많은가요?", "네, 이 목록에서도 12월 31일 마감이 가장 많습니다. 연말 공고가 몰리는 시기라 마감 직전 폼 접속이 느릴 수 있습니다."),
        ("공모전은 무엇을 준비해야 하나요?", "인사혁신처 국민추천제는 홍보 문구, 인천광역시 G20은 응원 메시지를 준비하면 됩니다. 글자 수 조건은 공고를 확인하세요."),
        ("연말에 마감하는 이벤트 중 로그인 없이 되는 곳은?", "대부분 로그인 없이 참여할 수 있습니다. 구글·SNS 인증이 필요한 곳은 별도 글로 정리했습니다."),
    ],
)

post(
    slug="january-events", cat="마감·시점",
    kicker="JANUARY 2027",
    title="2027년 1월까지 여유 있는 이벤트 ({n}건) — 국립현대미술관 전시 어워즈",
    desc="2027년 1월 10일까지 응모할 수 있는 공공기관 이벤트 {n}건입니다. 지금 목록에서 유일하게 1월로 넘어가는 이벤트입니다.",
    keywords="1월 마감 이벤트, 2027 이벤트, 국립현대미술관 전시 어워즈, 다이소 3000원, 공공기관 투표",
    intro=[
        "12월 17일 기준 목록에서 마감이 2027년으로 넘어가는 이벤트는 <b>{n}건</b>입니다. 국립현대미술관 '2026 나만의 전시 어워즈'로, 2027년 1월 10일 23:59까지 응모할 수 있습니다.",
        "경품은 다이소 모바일 3,000원권 100명입니다. 전시를 고르는 투표형 이벤트라 1분이면 끝납니다.",
        "연말에 몰린 다른 이벤트를 정리한 뒤 마지막에 처리해도 늦지 않습니다.",
    ],
    groups=[("2027년 1월 마감", "", pick(after="2026-12-31"))],
    faq=[
        ("1월 마감 이벤트는 하나뿐인가요?", "이 사이트가 12월 17일 기준으로 확인한 목록에서는 1건입니다. 새 공고가 열리면 전체 목록에 추가됩니다."),
        ("전시 어워즈는 어떻게 투표하나요?", "2026년에 본 전시 중 하나를 고르는 방식입니다. 로그인 없이 참여할 수 있습니다."),
        ("경품은 무엇인가요?", "다이소 모바일 3,000원권 100명입니다."),
    ],
)

post(
    slug="all-events-2026-12", cat="마감·시점",
    kicker="ALL EVENTS · 69건",
    title="2026년 12월 공공기관·지자체 경품 이벤트 {n}건 전체 목록",
    desc="12월 17일 기준 진행 중인 공공기관·지자체 경품 이벤트 {n}건 전체를 마감일순으로 정리했습니다. 퀴즈·설문·투표·공모와 경품, 정답, 참여 링크를 한 번에 봅니다.",
    keywords="공공기관 이벤트 전체, 12월 경품 이벤트, 지자체 이벤트, 기프티콘 이벤트, 무료 응모 목록",
    intro=[
        "12월 17일 기준으로 확인한 공공기관·지자체 경품 이벤트는 <b>{n}건</b>입니다. 유형은 {types}이고, 이 중 {free}건은 로그인 없이 참여할 수 있습니다.",
        "마감은 12월 17일부터 2027년 1월 10일까지입니다. 표는 마감일이 빠른 순서이므로, 위에서부터 처리하면 마감을 놓치지 않습니다.",
        "더 자세한 조건과 정답은 각 이벤트 이름을 눌러 상세 페이지에서 확인하세요. 검색·필터가 필요하면 전체 목록 화면을 쓰면 됩니다.",
    ],
    groups=[("12/17~12/20 마감", "", pick(before=W1)),
            ("12/21~12/27 마감", "", pick(after="2026-12-20", before=W2)),
            ("12/28~12/31 마감", "", pick(after="2026-12-27", before="2026-12-31")),
            ("2027년 1월 마감", "", pick(after="2026-12-31"))],
    faq=[
        ("전체 이벤트는 몇 건인가요?", "{n}건입니다. 2026-12-17 16:00 KST 기준이며, 마감이 지난 항목은 전체 목록 화면에서 자동으로 숨겨집니다."),
        ("유형별로 몇 건인가요?", "{types}입니다."),
        ("정답이 있는 이벤트는 몇 건인가요?", "공고·본문에서 정답이나 힌트를 확인한 이벤트는 {ans}건입니다. 정답이 확인된 이벤트만 따로 정리한 글도 있습니다."),
    ],
)

post(
    slug="central-ministry-events", cat="기관·유형",
    kicker="CENTRAL GOVERNMENT",
    title="중앙부처 경품 이벤트 모음 — 교육부·문체부·인사혁신처·국가보훈부 ({n}건)",
    desc="중앙행정기관이 직접 여는 경품 이벤트 {n}건을 모았습니다. 교육부·문화체육관광부·인사혁신처·기획예산처·산업통상부·국가보훈부 등입니다.",
    keywords="중앙부처 이벤트, 교육부 이벤트, 문체부 설문, 인사혁신처 공모, 국가보훈부 퀴즈, 정부 경품",
    intro=[
        "중앙행정기관과 그 산하 위원회·처가 직접 여는 이벤트는 <b>{n}건</b>입니다. 교육부가 3건(EBS 공동 1건 포함)으로 가장 많고, 문화체육관광부, 인사혁신처, 기획예산처, 산업통상부, 국가보훈부, 성평등가족부, 영상물등급위원회, 조세심판원이 이어집니다.",
        "공모형 이벤트가 눈에 띕니다. 인사혁신처 국민추천제 홍보 문구 공모는 최우수 2점 10만원, 참여자 165명에게 커피 1만원을 줍니다. 기획예산처 정책 MVP 심사는 커피 2만원 100명입니다.",
        "부처 이벤트는 응모 폼이 부처 홈페이지 안에 있는 경우가 많아, 공식 링크에서 바로 연결되는지 확인하고 참여하세요.",
    ],
    groups=[("중앙부처 이벤트", "", pick(org=["교육부", "문화체육관광부", "인사혁신처", "기획예산처", "산업통상부", "국가보훈부", "성평등가족부", "영상물등급위원회", "조세심판원"]))],
    faq=[
        ("중앙부처 이벤트는 신뢰할 수 있나요?", "부처가 직접 운영하는 공식 폼이나 공고 페이지로 연결됩니다. 다만 응모 전 개인정보 수집·이용 안내를 확인하세요."),
        ("공모형은 무엇을 준비해야 하나요?", "인사혁신처는 홍보 문구, 기획예산처는 정책 심사 의견을 준비하면 됩니다. 글자 수와 형식은 공고에 적혀 있습니다."),
        ("가장 큰 경품은 무엇인가요?", "조세심판원 우수심판례 투표의 50만원 상당 상품권입니다. 우수 의견 심사로 뽑습니다."),
    ],
)

post(
    slug="local-government-events", cat="기관·유형",
    kicker="LOCAL GOVERNMENT",
    title="지자체 경품 이벤트 모음 ({n}건) — 광역시·도·시·군·구·의회·교육청",
    desc="광역시·도와 시·군·구, 지방의회, 교육청이 여는 경품 이벤트 {n}건을 정리했습니다. 서울시·인천시부터 양평군·부천시·파주시·서산시·남원시까지.",
    keywords="지자체 이벤트, 시청 이벤트, 군청 설문, 구청 퀴즈, 지방의회, 교육청 이벤트",
    intro=[
        "지방자치단체가 여는 이벤트는 <b>{n}건</b>입니다. 광역단체(서울특별시 2건, 인천광역시 2건, 대구광역시, 강원특별자치도)와 기초단체(서초구·양평군·부천시·대덕구·남원시·서산시·파주시), 그리고 경기도의회·서울특별시의회·서울특별시교육청이 포함됩니다.",
        "지자체 이벤트는 지역 정책 홍보형이 많아 투표·의견 수렴이 흔합니다. 남원 IC 명칭 변경 투표(다이소 5,000원 55명·메가커피 100명)와 서울시 10대 뉴스 투표(BBQ 치킨 50명·커피 300명)가 대표적입니다.",
        "지역 주민 대상으로 조건이 붙는 경우가 있으니, 공고의 참여 자격을 먼저 확인하세요.",
    ],
    groups=[("광역단체", "", pick(org_exact=["서울특별시", "인천광역시", "대구광역시", "강원특별자치도"])),
            ("기초단체·지방의회·교육청", "", pick(org=["서초구", "양평군", "부천시", "대덕구", "남원시", "서산시", "파주시", "경기도의회", "서울특별시의회", "서울특별시교육청"]))],
    faq=[
        ("지자체 이벤트는 지역 주민만 되나요?", "대부분 전국에서 응모할 수 있지만, 정책 의견 수렴형은 지역 주민 의견을 우선하는 경우가 있습니다. 공고의 참여 자격을 확인하세요."),
        ("투표형 이벤트는 어떻게 참여하나?" if False else "투표형 이벤트는 어떻게 참여하나요?", "공고에서 제시한 후보 중 하나를 고르고, 필요하면 의견을 함께 적습니다. 서울시 10대 뉴스 투표처럼 로그인 없이 참여하는 곳이 많습니다."),
        ("의회·교육청 이벤트도 있나요?", "네. 경기도의회 홈페이지 만족도 설문, 서울특별시의회 월간지 낱말퀴즈, 서울특별시교육청 공익캠페인이 포함됩니다."),
    ],
)

post(
    slug="public-agency-events", cat="기관·유형",
    kicker="PUBLIC CORPORATIONS",
    title="공기업·공단·공사 경품 이벤트 모음 ({n}건)",
    desc="국민연금공단·한국환경공단·한국교통안전공단·SH·aT 등 공공기관(공기업·공단·공사)이 여는 경품 이벤트 {n}건을 정리했습니다.",
    keywords="공기업 이벤트, 공단 설문, 국민연금공단 퀴즈, SH 설문, 한국환경공단, aT 이벤트",
    intro=[
        "공기업·공단·공사가 여는 이벤트는 <b>{n}건</b>입니다. 국민연금공단(3건), 한국광해광업공단, 한국원자력환경공단, 한국원자력통제기술원, 서울주택도시공사(SH), 한국농수산식품유통공사(aT), 한국환경공단, 한국교통안전공단, 한국어촌어항공단, 해양환경공단, 한국수산자원공단, 새만금개발공사, 광주교통공사, 서울교통공사, 대전시설관리공단, 제주관광공사, 한국잡월드, 한국서점연합회, 사립학교교직원연금공단이 포함됩니다.",
        "정답이 확인된 퀴즈가 많은 것도 특징입니다. 국민연금공단 웹진 OX 퀴즈(3문항 모두 O), SH 청렴일보 팩트체커 퀴즈(3문항), 한국광해광업공단 광업 골든벨(5문항)이 대표적입니다.",
        "공단 이벤트는 만족도 조사 비중이 높아 문항이 5~10개 정도이고, 대부분 로그인 없이 참여할 수 있습니다.",
    ],
    groups=[("공기업·공단·공사 이벤트", "", pick(org=["공단", "공사", "공공", "aT", "SH", "서점ON"]))],
    faq=[
        ("국민연금공단 이벤트는 몇 건인가요?", "3건입니다. 새 단장 기념 초성 퀴즈(오늘 23:30 마감), 웹진 OX 퀴즈, 웹진 초성 퀴즈가 있습니다."),
        ("정답이 확인된 퀴즈는 어떤 것이 있나요?", "국민연금공단 웹진 OX·초성 퀴즈, SH 팩트체커 퀴즈, 한국광해광업공단 골든벨, aT 식생활 유형 진단 등이 있습니다."),
        ("공단 이벤트는 로그인이 필요한가요?", "대부분 로그인 없이 참여할 수 있습니다. 한국서점연합회(서점ON) 설문만 구글 로그인이 필요합니다."),
    ],
)

post(
    slug="research-institute-events", cat="기관·유형",
    kicker="RESEARCH INSTITUTES",
    title="연구원·평가원·진흥원 경품 이벤트 모음 ({n}건)",
    desc="정보통신정책연구원·한국여성정책연구원·한국자동차안전평가연구원·한국지능정보사회진흥원 등 연구기관의 경품 이벤트 {n}건입니다.",
    keywords="연구원 이벤트, KISDI 설문, 한국여성정책연구원 퀴즈, KNCAP 설문, NIA 만족도, 통계 퀴즈",
    intro=[
        "연구원·평가원·진흥원이 여는 이벤트는 <b>{n}건</b>입니다. 정보통신정책연구원이 2건(방송통계포털 OX 퀴즈·ICT 통계포털 설문)이고, 한국여성정책연구원(성인지통계 퀴즈), 한국자동차안전평가연구원(자동차안전도평가), 한국지능정보사회진흥원(국가데이터통합플랫폼), 한국국제문화교류진흥원, 한국문화예술교육진흥원, 경기도농수산진흥원, 문화체육관광부·한국공예·디자인문화진흥원이 이어집니다.",
        "통계·데이터를 주제로 한 퀴즈가 많아 정답이 공고에 실려 있는 경우가 있습니다. 방송통계포털 12월 OX 퀴즈는 경품이 온라인 상품권 3만원 1명·치킨 3명·커피 200명으로 이 목록에서 가장 다양합니다.",
        "연구기관 설문은 정책·통계 개선 목적이라 문항이 조금 길 수 있습니다.",
    ],
    groups=[("연구원·평가원 이벤트", "", pick(org=["연구원", "평가원", "진흥원", "KISDI", "NIA", "KNCAP", "KOFICE"]))],
    faq=[
        ("방송통계포털 퀴즈 정답은?", "'2024년 방송 프로그램 수출액이 수입액보다 많다'는 O입니다. 12월 21일 마감입니다."),
        ("성인지통계 퀴즈 정답은?", "1번 ② 특정직 / 51.7%, 2번 O입니다. 12월 31일 마감입니다."),
        ("연구기관 설문은 로그인이 필요한가요?", "한국국제문화교류진흥원·한국지능정보사회진흥원 등 대부분 로그인 없이 참여할 수 있습니다."),
    ],
)

post(
    slug="culture-museum-events", cat="기관·유형",
    kicker="CULTURE · MUSEUM · LIBRARY",
    title="문화·예술·도서관·박물관 경품 이벤트 모음 ({n}건)",
    desc="국립현대미술관·국립중앙도서관·국립박물관문화재단·문화재단·기념재단이 여는 경품 이벤트 {n}건을 정리했습니다.",
    keywords="문화재단 이벤트, 국립현대미술관 투표, 국립중앙도서관 설문, 동학농민혁명 퀴즈, 박물관 이벤트",
    intro=[
        "문화·예술·도서관·박물관 분야 이벤트는 <b>{n}건</b>입니다. 국립현대미술관(전시 어워즈), 국립중앙도서관, 국립박물관문화재단, 강남문화재단, 용인문화재단, 동학농민혁명기념재단(2건), 한국문화예술교육진흥원, 한국국제문화교류진흥원이 포함됩니다.",
        "동학농민혁명기념재단은 소식지 만족도 조사(모바일 커피 상품권 1만원·300명)와 홈페이지 퀴즈(정답 ③)를 함께 열고 있어 두 건 모두 응모할 수 있습니다.",
        "문화기관 이벤트는 관람·구독 경험이 문항에 나오는 경우가 있어, 해당 전시나 소식지를 접한 적이 있으면 답하기 쉽습니다.",
    ],
    groups=[("문화·예술·도서관·박물관", "", pick(org=["미술관", "도서관", "문화재단", "박물관", "기념재단", "문화예술", "문화교류"]))],
    faq=[
        ("국립현대미술관 투표는 언제까지인가요?", "2027년 1월 10일 23:59까지입니다. 이 목록에서 유일하게 1월로 넘어가는 이벤트입니다."),
        ("동학농민혁명기념재단 퀴즈 정답은?", "③입니다. 동학농민혁명공원이 산타의 비밀 기지가 아니라는 내용의 문제입니다."),
        ("문화기관 이벤트 경품은 무엇인가요?", "커피 상품권이 가장 많고, 전시 어워즈는 다이소 3,000원권, 용인문화재단은 이디야 밀크티입니다."),
    ],
)

post(
    slug="vote-events", cat="기관·유형",
    kicker="VOTE · 투표",
    title="투표로 참여하는 공공기관 이벤트 {n}건 — 서울 10대 뉴스부터 전시 어워즈까지",
    desc="후보를 고르는 투표형 경품 이벤트 {n}건을 모았습니다. 서울시 10대 뉴스, 조세심판원 우수심판례, 국립현대미술관 전시 어워즈 등입니다.",
    keywords="투표 이벤트, 서울 10대 뉴스, 우수심판례 투표, 전시 어워즈, 시민투표, 공공기관 경품",
    intro=[
        "투표형 이벤트는 <b>{n}건</b>입니다. 정답이 없고 후보 중 하나를 고르면 되므로 문항 부담이 가장 적습니다.",
        "가장 큰 경품은 조세심판원 우수심판례 대국민 투표(50만원 상품권 1명)이고, 서울특별시 '오늘밤 서울은?' 캠페인 3종은 치킨·커피·편의점 상품권을 합쳐 480명에게 경품을 줍니다.",
        "투표형은 보통 구글 로그인이나 별도 인증 없이 참여할 수 있지만, 대전시설관리공단 뉴스 투표와 용인문화재단 5대사업 투표는 구글 로그인이 필요합니다.",
    ],
    groups=[("투표형 이벤트", "", pick(types=["투표"]))],
    sort="prize",
    faq=[
        ("투표는 몇 개까지 고를 수 있나요?", "공고마다 다릅니다. 서울시 10대 뉴스 투표처럼 여러 개를 고르는 곳, 하나만 고르는 곳이 섞여 있으니 안내를 확인하세요."),
        ("투표만 하면 응모되나요?", "대부분 투표 후 응모 정보를 입력하는 단계가 있습니다. 마지막 제출까지 마쳐야 응모로 처리됩니다."),
        ("50만원 상품권은 추첨인가요?", "조세심판원 투표의 50만원 상품권은 우수 의견 심사로 뽑습니다. 단순 추첨이 아닙니다."),
    ],
)

post(
    slug="contest-events", cat="기관·유형",
    kicker="CONTEST · 공모",
    title="공모·아이디어 이벤트 {n}건 — 인사혁신처 문구 공모·인천 G20 응원",
    desc="글을 써서 참여하는 공모형 경품 이벤트 {n}건입니다. 참여자 전원 커피 쿠폰이 걸린 곳도 있어 도전해 볼 만합니다.",
    keywords="공모 이벤트, 아이디어 공모, 국민추천제 문구, G20 인천 응원, 공공기관 공모전",
    intro=[
        "공모·아이디어형 이벤트는 <b>{n}건</b>입니다. 인사혁신처 '국민추천제 홍보 문구 공모'와 인천광역시 '2028 G20 정상회의 인천 유치 응원'입니다.",
        "인사혁신처 공모는 참여자 165명에게 커피 1만원을 주고, 최우수 2점에 10만원·우수 3점에 5만원을 더 줍니다. 인천광역시 응원은 신세계·이마트 상품권 3만원 20명과 아메리카노 200명입니다.",
        "둘 다 12월 31일 마감이라 시간이 있지만, 글을 다듬는 데 시간이 걸리니 미리 써 두는 편이 좋습니다.",
    ],
    groups=[("공모·아이디어 이벤트", "", pick(types=["공모"]))],
    faq=[
        ("문구 공모는 몇 자 정도인가요?", "글자 수와 형식은 공고에 적혀 있습니다. 응모 전 공고의 작성 요령을 확인하세요."),
        ("공모는 참여만 해도 경품이 있나요?", "인사혁신처 공모는 참여자 165명에게 커피 1만원을 줍니다. 인천광역시 응원도 참여자 중 추첨으로 아메리카노를 줍니다."),
        ("G20 응원은 무엇을 적나요?", "2028 G20 정상회의 인천 유치를 바라는 응원 메시지를 적는 방식입니다. 상세 형식은 공고를 확인하세요."),
    ],
)

post(
    slug="google-login-events", cat="조건별",
    kicker="GOOGLE LOGIN",
    title="구글 로그인이 필요한 공공기관 이벤트 {n}건",
    desc="응모에 구글 계정 로그인이 필요한 공공기관·지자체 이벤트 {n}건입니다. 계정이 있다면 1분이면 끝나는 설문·투표가 많습니다.",
    keywords="구글 로그인 이벤트, 구글폼 설문, 공공기관 설문, 구글 계정 경품",
    intro=[
        "대부분의 공공기관 이벤트는 로그인이 필요 없지만, 일부는 구글 계정 로그인을 요구합니다. 해당 이벤트는 <b>{n}건</b>입니다.",
        "이유는 대개 구글폼의 '응답 1회 제한' 때문입니다. 계정이 있다면 응모는 오히려 간단하고, 중복 응모 걱정도 없습니다.",
        "로그인 없이 참여할 수 있는 이벤트만 골라 보려면 '로그인 없이 1분 참여' 글을 보세요.",
    ],
    groups=[("구글 로그인 필요", "", pick(login=["google"]))],
    faq=[
        ("구글 계정이 없으면 응모할 수 없나요?", "이 목록의 이벤트는 구글 로그인을 요구합니다. 계정이 없다면 로그인 불필요 이벤트를 골라 참여하세요."),
        ("구글 로그인하면 개인정보가 넘어가나요?", "구글폼은 응답 1회 제한을 위해 계정을 확인합니다. 수집 항목과 이용 목적은 각 폼의 안내를 확인하세요."),
        ("구글 로그인 이벤트 중 경품이 큰 곳은?", "성평등가족부 대표 누리집 만족도 조사(커피·제과상품권 1만원·300명)와 대전시설관리공단 뉴스 투표(스타벅스 기프티콘·10명)입니다."),
    ],
)

post(
    slug="account-required-events", cat="조건별",
    kicker="ACCOUNT REQUIRED",
    title="계정 인증이 필요한 이벤트 {n}건 — 구글·네이버·SNS",
    desc="구글 로그인, 네이버 로그인, SNS 인증이 필요한 공공기관 이벤트 {n}건을 한곳에 모았습니다. 계정만 있으면 참여는 간단합니다.",
    keywords="네이버 로그인 이벤트, SNS 인증 이벤트, 구글 로그인, 공공기관 경품, 계정 필요",
    intro=[
        "로그인 없이 참여할 수 없는 이벤트는 <b>{n}건</b>입니다. 구글 로그인 {g}건, 네이버 로그인 {na}건, SNS 인증 {sns}건입니다.",
        "SNS 인증이 필요한 대표 사례는 서산시 '소원트리' 이벤트로, 네이버페이 1만원 100명이 걸려 있습니다. 네이버 로그인은 국가보훈부 보훈문화 포털 퀴즈입니다.",
        "계정이 없다면 로그인 불필요 이벤트 {free}건을 먼저 처리하는 편이 효율적입니다.",
    ],
    groups=[("구글 로그인", "", pick(login=["google"])),
            ("네이버·SNS 인증", "", pick(login=["naver", "sns"])),
            ("기관 자체 로그인", "", pick(login=["site"]))],
    faq=[
        ("SNS 인증은 무엇을 해야 하나요?", "공고에 적힌 SNS 채널을 팔로우하거나 게시물을 캡처해 제출하는 방식입니다. 이벤트마다 조건이 다르니 공고를 확인하세요."),
        ("네이버 로그인이 필요한 이벤트는?", "국가보훈부 12월 보훈문화 종합 포털 퀴즈입니다. 정답은 '비밀결사'·'김정득'으로 확인되어 있습니다."),
        ("계정 인증 이벤트도 경품은 같은가요?", "경품 규모는 이벤트별로 다릅니다. 계정이 필요한 만큼 응모자가 적어 상대적으로 여유가 있는 경우도 있습니다."),
    ],
)

post(
    slug="many-winners", cat="조건별",
    kicker="BIG DRAW · 당첨 인원",
    title="당첨 인원 100명 이상 대량 추첨 이벤트 모음 ({n}건)",
    desc="당첨자를 100명 이상 뽑는 공공기관·지자체 이벤트 {n}건입니다. 소액이지만 당첨 인원이 많아 여러 건 함께 응모하기 좋습니다.",
    keywords="당첨 인원 많은 이벤트, 대량 추첨, 공공기관 경품, 기프티콘 100명, 확률 높은 이벤트",
    intro=[
        "당첨 인원이 100명 이상인 이벤트는 <b>{n}건</b>입니다. 경품은 커피·편의점·다이소 같은 소액이 많지만, 뽑는 인원이 많아 체감 확률이 낫습니다.",
        "가장 많은 곳은 파주시 출판단지 설문(커피 쿠폰 선착순 650명)과 서울특별시 '오늘밤 서울은?' 캠페인(3종 합계 480명), 성평등가족부 만족도 조사(300명)입니다.",
        "선착순으로 적힌 곳은 추첨이 아니라 먼저 제출한 순서대로 지급되므로, 마감일을 기다리지 말고 바로 참여하는 편이 좋습니다.",
    ],
    sort="prize",
    groups=[("당첨 인원 100명 이상", "", pick(min_winners=100))],
    faq=[
        ("선착순과 추첨은 어떻게 다른가요?", "선착순은 제출 순서대로 정해진 인원까지 지급하고, 추첨은 마감 후 무작위로 뽑습니다. 공고 문구에 '선착순'이 있으면 서둘러야 합니다."),
        ("당첨 인원이 많으면 확률이 높나요?", "응모자 수가 공개되지 않아 확률을 계산할 수는 없습니다. 다만 같은 조건이라면 뽑는 인원이 많은 쪽이 유리합니다."),
        ("이 중 로그인 없이 참여할 수 있는 곳은?", "대부분 로그인 없이 참여할 수 있고, 일부(성평등가족부 등)는 구글 로그인이 필요합니다."),
    ],
)

post(
    slug="prize-over-10k", cat="조건별",
    kicker="PRIZE 10,000+",
    title="1만원 이상 경품 이벤트 모음 ({n}건) — 상품권·치킨·포인트",
    desc="경품 금액이 1만원 이상인 공공기관·지자체 이벤트 {n}건을 금액순으로 정리했습니다. 5,000원짜리 쿠폰 대신 조금 더 큰 경품을 노려 보세요.",
    keywords="1만원 이상 경품, 고액 이벤트, 상품권 3만원, 치킨 기프티콘, 네이버페이 1만원",
    intro=[
        "경품 최고가가 1만원 이상인 이벤트는 <b>{n}건</b>입니다. 소액 커피 쿠폰보다 응모 형식이 조금 더 긴 경우가 많지만, 그만큼 받는 것이 큽니다.",
        "금액순으로 보면 조세심판원 우수심판례 투표(50만원 상품권 1명)가 가장 크고, 공공디자인 파일럿 캠페인(올리브영 5만원권 10명), 인사혁신처 문구 공모(최우수 10만원), 정보통신정책연구원 방송통계 퀴즈(상품권 3만원 1명)가 뒤를 잇습니다.",
        "금액은 공고 표기 기준이며, 환산이 불가능한 경품(예: '경품 미표기')은 이 목록에서 빠집니다.",
    ],
    sort="prize",
    groups=[("10만원 이상", "", pick(min_prize=100000)),
            ("2만~9만원", "", pick(min_prize=20000, max_prize=99999)),
            ("1만~1만9천원", "", pick(min_prize=10000, max_prize=19999))],
    faq=[
        ("금액은 어떻게 정해졌나요?", "각 공고에 적힌 경품 중 가장 큰 금액을 원화로 환산한 값입니다. 상품권은 표기 금액을 그대로 썼습니다."),
        ("50만원 상품권은 추첨인가요?", "조세심판원 투표의 50만원 상품권은 우수 의견 심사입니다. 참여자 전원 추첨이 아닙니다."),
        ("1만원 이상 이벤트 중 마감이 가장 급한 곳은?", "한국원자력통제기술원 뉴스레터 설문(12/19)과 문화체육관광부 공공디자인 캠페인(12/20)입니다."),
    ],
)

post(
    slug="no-prize-info-events", cat="조건별",
    kicker="PRIZE NOT LISTED",
    title="경품·당첨 인원이 공고에 없는 이벤트 {n}건",
    desc="공고에 경품 품목이나 당첨 인원이 적히지 않은 이벤트 {n}건입니다. 이 사이트는 확인되지 않은 경품을 추정하지 않고 그대로 밝힙니다.",
    keywords="경품 미표기, 당첨 인원 미공지, 공공기관 이벤트, 기프티콘 추첨",
    intro=[
        "공고를 봐도 경품이 무엇인지, 몇 명을 뽑는지 적히지 않은 이벤트가 있습니다. 그런 이벤트는 <b>{n}건</b>입니다.",
        "국립박물관문화재단 뉴스레터 조사, 대덕구 십자말풀이, 서초구 통계 퀴즈, 강남문화재단 홍보 이벤트, 교육부 행복한교육 겨울호 이벤트, 동학농민혁명기념재단 홈페이지 퀴즈가 해당합니다.",
        "이 사이트는 경품을 추정해 적지 않습니다. 응모 전 공고 페이지에서 경품 안내를 직접 확인하세요.",
    ],
    groups=[("경품·인원 미표기 이벤트", "", pick(prize=["미표기", "미공지", "미정"]))],
    faq=[
        ("경품이 없는 건가요?", "없다기보다 공고에 적혀 있지 않은 것입니다. 실제로는 기프티콘 추첨인 경우가 많지만, 확인되지 않은 내용은 적지 않습니다."),
        ("이런 이벤트에 응모할 가치가 있나요?", "정답이 확인된 퀴즈가 많아 참여 부담은 적습니다. 다만 경품 규모를 모르는 상태에서 응모한다는 점은 감안하세요."),
        ("정답이 있는 곳은 어디인가요?", "대덕구 십자말풀이, 서초구 통계 퀴즈, 동학농민혁명기념재단 퀴즈, 교육부 행복한교육 이벤트는 정답이 확인되어 있습니다."),
    ],
)


# --------------------------------------------------------------------------
# 게시글 통계 (제목·본문의 {n} 등 치환용)
# --------------------------------------------------------------------------
def enrich(spec):
    stats, items = post_stats(spec)
    stats["total"] = len(events)
    stats["ans"] = sum(1 for e in events if e.get("answer"))
    stats["g"] = sum(1 for e in events if e["login"] == "google")
    stats["na"] = sum(1 for e in events if e["login"] == "naver")
    stats["sns"] = sum(1 for e in events if e["login"] == "sns")
    # 첫 그룹 개수 (n1) — "이번 주 마감 {n1}건" 같은 문장용
    if spec["groups"]:
        stats["n1"] = sum(1 for e in events if spec["groups"][0][2](e))
    else:
        stats["n1"] = len(items)
    spec["_stats"] = stats
    return stats, items


for _spec in POSTS:
    _stats, _items = enrich(_spec)
    _spec["_items"] = _items
    if not _items:
        raise SystemExit(f'빈 게시글: {_spec["slug"]} — 조건에 맞는 이벤트가 없습니다.')


# --------------------------------------------------------------------------
# 게시글 목록 페이지
# --------------------------------------------------------------------------
CAT_ORDER = ["정답·퀴즈", "경품·브랜드", "지역", "마감·시점", "기관·유형", "조건별"]
CAT_DESC = {
    "정답·퀴즈": "퀴즈 정답과 힌트, 정답이 확인된 이벤트만 모았습니다.",
    "경품·브랜드": "커피·상품권·치킨·편의점처럼 받고 싶은 경품별로 골랐습니다.",
    "지역": "기관명에 지역이 들어간 이벤트를 지역별로 묶었습니다.",
    "마감·시점": "오늘·이번 주·연말·1월처럼 마감 시점으로 나눴습니다.",
    "기관·유형": "중앙부처·지자체·공기업·연구기관, 그리고 투표·공모 유형별입니다.",
    "조건별": "로그인·계정 인증, 당첨 인원, 경품 금액 같은 조건으로 골랐습니다.",
}


def render_posts_index():
    root = "../"
    by_cat = {c: [p for p in POSTS if p["cat"] == c] for c in CAT_ORDER}
    for p in POSTS:
        if p["cat"] not in by_cat:
            by_cat.setdefault(p["cat"], []).append(p)
    body = ['<header class="post"><p class="kicker">ALL POSTS</p>'
            f'<h1>게시글 {len(POSTS)}편 — 공공기관 경품 이벤트 주제별 정리</h1>'
            f'<p class="postmeta"><b>{now.strftime("%Y-%m-%d %H:%M")} KST 기준</b> · 이벤트 {len(events)}건 · '
            f'게시글 {len(POSTS)}편 · 상세 페이지 {len(events)}장</p>'
            '<p class="lead">퀴즈 정답, 경품 브랜드, 지역, 마감 시점, 기관 유형, 참여 조건별로 이벤트를 다시 묶었습니다. '
            '모든 글은 같은 <a href="../events.json">events.json</a>을 근거로 하며, 없는 이벤트나 추정 경품은 넣지 않습니다.</p>'
            '</header>']
    for cat in CAT_ORDER:
        items = by_cat.get(cat, [])
        if not items:
            continue
        body.append(f'<p class="cathead">{esc(cat)} · {len(items)}편</p>')
        body.append(f'<p>{esc(CAT_DESC.get(cat, ""))}</p><ul class="links">')
        for p in items:
            stats = p["_stats"]
            body.append(f'<li><a class="t" href="{p["slug"]}.html">{esc(fill(p["title"], stats))}</a>'
                        f'<span class="d">{esc(fill(p["desc"], stats))}</span></li>')
        body.append('</ul>')
    body.append(f'<p style="margin-top:26px"><a href="{root}">&larr; 전체 이벤트 {len(events)}건 목록으로</a></p>')
    ld = {"@context": "https://schema.org", "@graph": [
        crumb_list([("홈", ""), ("게시글", "posts/")]),
        {"@type": "CollectionPage", "name": f"게시글 {len(POSTS)}편",
         "url": SITE_URL + "posts/", "inLanguage": "ko",
         "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL}},
        {"@type": "ItemList", "numberOfItems": len(POSTS),
         "itemListElement": [{"@type": "ListItem", "position": i,
                              "name": strip_tags(fill(p["title"], p["_stats"])),
                              "url": SITE_URL + f'posts/{p["slug"]}.html'}
                             for i, p in enumerate(POSTS, 1)]},
    ]}
    return render_page(title=f"게시글 {len(POSTS)}편 — 공공기관 경품 이벤트 주제별 정리",
                       desc=f"공공기관·지자체 경품 이벤트 {len(events)}건을 주제별로 묶은 게시글 {len(POSTS)}편 목록. 퀴즈 정답, 경품 브랜드, 지역, 마감, 기관 유형, 참여 조건별 정리.",
                       keywords="공공기관 이벤트 게시글, 퀴즈 정답, 경품 브랜드별, 지역별 이벤트, 마감 임박, 로그인 없이",
                       path="posts/", body="\n".join(body), jsonld=jsonld(ld))


# --------------------------------------------------------------------------
# index.html (template.html 기반)
# --------------------------------------------------------------------------
def build_index():
    rows = []
    for e in events:
        dd = dday(e)
        dd_label = "오늘" if dd <= 0 else f"D-{dd}"
        kind, label = {"none": ("free", "로그인 불필요"), "google": ("need", "구글 로그인 필요"),
                       "naver": ("need", "네이버 로그인 필요"), "site": ("need", "기관 로그인 필요"),
                       "sns": ("need", "SNS 인증 필요")}.get(e["login"], ("need", "확인 필요"))
        badges = [f'<span class="badge {kind}">{label}</span>']
        if e.get("answer"):
            badges.append('<span class="badge ans">정답·힌트</span>')
        badges.append(f'<span class="badge">{esc(e["type"])}</span>')
        answer_html = ""
        if e.get("answer"):
            answer_html = ('<details class="answer"><summary>확인된 정답·힌트</summary><p>'
                           + esc(e["answer"]) + '</p></details>')
        official_html = ""
        if e.get("official"):
            official_html = (f'<a class="sub" href="{esc(e["official"])}" target="_blank" rel="noopener nofollow">공고 보기</a>')
        text = " ".join(filter(None, [e["name"], e["organizer"], e["prize"], e.get("note", ""),
                                      e.get("answer", ""), fmt_deadline(e), e["type"]]))
        rows.append(f"""<article class="card" id="{e['id']}" data-id="{e['id']}" data-name="{esc(e['name'])}" data-type="{esc(e['type'])}" data-deadline="{e['deadline']}" data-prize="{e['topPrizeKRW']}" data-winners="{e['winners'] or 0}" data-login="{e['login']}" data-answer="{1 if e.get('answer') else 0}" data-text="{esc(text)}">
  <div class="chead">
    <span class="dday">{dd_label}</span>
    <h2><a href="events/{e['id']}.html">{esc(e['name'])}</a></h2>
  </div>
  <p class="org">{esc(e['organizer'])}</p>
  <dl class="meta">
    <div><dt>마감</dt><dd>{fmt_deadline(e)}</dd></div>
    <div><dt>당첨</dt><dd>{str(e['winners']) + '명' if e['winners'] else '미표기'}</dd></div>
    <div class="wide"><dt>경품</dt><dd>{esc(e['prize'])}</dd></div>
    <div class="wide"><dt>발표</dt><dd>{esc(e['announce']) if e['announce'] else '공고 미표기'}</dd></div>
  </dl>
  <div class="badges">{''.join(badges)}</div>
  {answer_html}
  <p class="note">{esc(e.get('note', ''))}</p>
  <div class="cardfoot"><a class="go" href="{esc(e['url'])}" target="_blank" rel="noopener nofollow">참여 링크 &rarr;</a><a class="sub" href="events/{e['id']}.html">상세·정답</a>{official_html}</div>
</article>""")

    soon = sum(1 for e in events if dday(e) <= 3)
    quiz = sum(1 for e in events if e["type"] == "퀴즈")

    ld = {"@context": "https://schema.org", "@type": "ItemList",
          "name": "대한민국 공공기관·지자체 진행 중 경품 이벤트",
          "description": "공공기관·지자체 퀴즈·설문·투표·공모 경품 이벤트 목록 (마감일·경품·확인된 정답 포함)",
          "numberOfItems": len(events), "itemListOrder": "https://schema.org/ItemListOrderAscending",
          "itemListElement": [{"@type": "ListItem", "position": i,
                               "name": f"{e['name']} — {e['organizer']}",
                               "url": SITE_URL + f'events/{e["id"]}.html',
                               "description": f"{e['prize']} / 마감 {fmt_deadline(e)}"}
                              for i, e in enumerate(events, 1)]}

    featured = ["quiz-answers-2026-12", "login-free-events", "closing-soon-high-prize",
                "year-end-survey", "coffee-events", "naver-pay-events", "seoul-events", "all-events-2026-12"]
    fmap = {p["slug"]: p for p in POSTS}
    cards = []
    for slug in featured:
        p = fmap.get(slug)
        if not p:
            continue
        stats = p["_stats"]
        cards.append(f'<a class="postcard" href="posts/{slug}.html">'
                     f'<span class="pcat">{esc(p["cat"])}</span>'
                     f'<span class="pt">{esc(fill(p["title"], stats))}</span>'
                     f'<span class="pd">{stats["n"]}건 · {esc(stats["types"])}</span></a>')
    posts_section = (f'<section class="posts" id="posts">'
                     f'<div class="posts-head"><h2>📝 추천 게시글</h2>'
                     f'<a class="morelink" href="posts/">게시글 {len(POSTS)}편 전체 보기 &rarr;</a></div>'
                     f'<p class="posts-lede">퀴즈 정답, 경품 브랜드, 지역, 마감 시점, 기관 유형, 참여 조건별로 다시 묶었습니다. '
                     f'이벤트마다 상세 페이지도 따로 있습니다.</p>'
                     f'<div class="postgrid">{"".join(cards)}</div></section>')

    guides_section = ""
    if GUIDES:
        # 경량화: 가이드 2,200편 전체를 홈에 덤프하지 않고 카테고리 허브 링크와
        # 최신/대표 가이드 24편만 싣는다. (전체 목록은 guides/ 허브·카테고리 페이지로)
        cat_cards = []
        for c in GUIDE_CATS:
            cat_cards.append(f'<a class="postcard" href="{esc(c["path"])}">'
                             f'<span class="pcat">가이드 {c["count"]}편</span>'
                             f'<span class="pt">{esc(c["cat"])}</span>'
                             f'<span class="pd">{esc(c.get("desc", ""))}</span></a>')
        latest = [g for _, g in sorted(enumerate(GUIDES),
                                       key=lambda t: (t[1].get("updated", ""), t[0]), reverse=True)[:24]]
        gcards = []
        for g in latest:
            gcards.append(f'<a class="postcard" href="{esc(g["path"])}">'
                          f'<span class="pcat">{esc(g["cat"])}</span>'
                          f'<span class="pt">{esc(g["title"])}</span>'
                          f'<span class="pd">약 {g.get("readmin", 8)}분 · {esc(g.get("updated", ""))} 기준</span></a>')
        _nonlife_cats = {"AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"}
        _n_nonlife = sum(1 for g in GUIDES if g.get("cat") in _nonlife_cats)
        _n_life = len(GUIDES) - _n_nonlife
        guides_section = (f'<section class="posts" id="guides">'
                          f'<div class="posts-head"><h2>🧭 가이드 {len(GUIDES)}편 — 주제별 허브</h2>'
                          f'<a class="morelink" href="guides/">가이드 전체 보기 &rarr;</a></div>'
                          f'<p class="posts-lede">AI·개발·웹 개발·지원사업 {_n_nonlife}편과 연말정산·지원금·세금·건강·여행 같은 생활 가이드 {_n_life}편을 '
                          f'공식 출처로 확인해 정리했습니다. 주제별 허브에서 50편씩 나눠 볼 수 있습니다.</p>'
                          f'<div class="postgrid">{"".join(cat_cards)}</div>'
                          f'<p class="posts-lede" style="margin-top:16px"><b>최신 가이드 24편</b></p>'
                          f'<div class="postgrid">{"".join(gcards)}</div></section>')
    with open(os.path.join(BASE, "template.html"), encoding="utf-8") as f:
        tpl = f.read()
    html = (tpl
            .replace("{JSONLD}", json.dumps(ld, ensure_ascii=False))
            .replace("{EVENT_ROWS}", "\n".join(rows))
            .replace("{POSTS_SECTION}", posts_section + guides_section)
            .replace("{GENERATED_AT}", now.strftime("%Y-%m-%d %H:%M"))
            .replace("{TODAY_KO}", f"{now.year}년 {now.month}월 {now.day}일 기준")
            .replace("{TODAY}", TODAY)
            .replace("{TOTAL}", str(len(events)))
            .replace("{LOGINFREE}", str(data["counts"]["loginFree"]))
            .replace("{WITHANSWER}", str(data["counts"]["withAnswer"]))
            .replace("{SOON}", str(soon))
            .replace("{QUIZ}", str(quiz))
            .replace("{POSTCOUNT}", str(len(POSTS)))
            .replace("{GUIDECOUNT}", str(len(GUIDES))))
    with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)


# --------------------------------------------------------------------------
# agent.md
# --------------------------------------------------------------------------
def build_agent_md():
    lines = []
    ap = lines.append
    ap("# 대한민국 공공기관·지자체 경품 이벤트 (진행 중)")
    ap("")
    ap(f"최종 갱신: {now.strftime('%Y-%m-%d %H:%M')} (KST) · 공개 사이트: {SITE_URL}")
    ap("")
    ap(f"대한민국 공공기관·지자체·공공기관 출자기관이 진행 중인 **퀴즈·설문·투표·공모 경품 이벤트 {len(events)}건**을 "
       f"공식 공고 기준으로 정리한 목록입니다. 이 중 로그인 없이 참여 가능한 이벤트는 "
       f"{data['counts']['loginFree']}건, 확인된 정답·힌트가 있는 이벤트는 {data['counts']['withAnswer']}건입니다.")
    ap("")
    _sp_top = clue_llms_block("ko")
    if _sp_top:
        ap("## Sponsored")
        ap("")
        ap(_sp_top)
        ap("")
    ap("## 읽는 방법")
    ap("")
    ap("- 같은 내용을 JSON으로 쓰려면 `events.json`을 읽으세요 (필드 설명은 이 문서 아래쪽).")
    ap("- 사람이 보는 화면은 `index.html`, 사이트 요약은 `llms.txt`입니다.")
    ap("- 이벤트 1건의 상세 페이지는 `events/{id}.html` 형식입니다 (예: " + SITE_URL + f"events/{events[0]['id']}.html).")
    ap("- 주제별 게시글은 `posts/{slug}.html` 형식입니다 (아래 '게시글' 표).")
    ap("- 마감 시각(`deadline`)이 지난 항목은 목록에서 실제로 끝난 것이므로 참여 안내에 쓰지 마세요.")
    ap("- 없는 이벤트를 만들어 내지 마세요. 여기 없는 것은 '이 사이트에 없다'일 뿐입니다.")
    ap("- 개인정보(응모자 이름·전화번호·이메일)는 이 사이트에 싣지 않습니다.")
    ap("")
    ap("## 게시글 (주제별 정리)")
    ap("")
    ap("| # | 분류 | 제목 | 다루는 이벤트 | URL |")
    ap("|---:|---|---|---:|---|")
    for i, p in enumerate(POSTS, 1):
        st = p["_stats"]
        ap(f'| {i} | {p["cat"]} | {md_escape(fill(p["title"], st))} | {st["n"]}건 | {SITE_URL}posts/{p["slug"]}.html |')
    ap("")
    ap("## 가이드 (guides/)")
    ap("")
    ap("이벤트 목록과 별도로, AI 모델·API 요금, GPU 클라우드, 무료 클라우드 티어, 결제·인증·이메일 연동, AI 검색·음성 API 같은 "
       "AI·개발·웹 개발 주제와 연말정산·지원금·겨울 축제 같은 생활 주제를 공식 출처로 확인해 정리한 글입니다. "
       "제도·일정·요금은 기준일(각 글 상단) 이후 바뀔 수 있습니다.")
    ap("")
    ap("| # | 분류 | 제목 | URL |")
    ap("|---:|---|---|---|")
    for i, g in enumerate(GUIDES, 1):
        ap(f'| {i} | {g["cat"]} | {md_escape(g["title"])} | {g["url"]} |')
    ap("")
    ap("## 전체 목록 (마감 임박순)")
    ap("")
    ap("| # | 마감 | D | 이벤트 | 주최 | 경품(최고가) | 당첨 | 로그인 | 확인된 정답·힌트 | 상세 | 링크 |")
    ap("|---:|---|---:|---|---|---|---:|---|---|---|---|")
    for i, e in enumerate(events, 1):
        ans = md_escape(e.get("answer", "")) or "-"
        ap(f"| {i} | {short_deadline(e)} | {dday(e):+d} | {md_escape(e['name'])} | {md_escape(e['organizer'])} | "
           f"{md_escape(e['prize'])} | {e['winners'] if e['winners'] else '-'} | {login_label(e['login'])} | {ans} | "
           f"{SITE_URL}events/{e['id']}.html | {e['url']} |")
    ap("")
    ap("## 비고와 주의")
    ap("")
    ap("- 'D +n'은 오늘 기준 남은 일수입니다(0은 오늘 마감).")
    ap("- 경품·당첨 인원은 공고 표기 그대로이며, 금액 환산이 불가능한 건은 '-'로 둡니다.")
    ap("- '로그인' 열: 불필요 / 구글 / 네이버 / 기관 / SNS(팔로우·캡처 인증 등 계정이 필요한 경우).")
    ap("- 정답·힌트는 공식 공고·본문·보도에서 확인한 것만 적었고, 추정이 섞인 항목은 비고에 밝혀 두었습니다.")
    ap("- 응모 전에는 반드시 각 링크에서 마감 시각·응모 조건을 다시 확인하세요. 공고가 더 정확합니다.")
    ap("")
    ap("## events.json 필드")
    ap("")
    ap("| 필드 | 설명 |")
    ap("|---|---|")
    ap("| `id` | 이벤트 식별자 (상세 페이지 `events/{id}.html`) |")
    ap("| `name` | 이벤트명 |")
    ap("| `organizer` | 주최 기관 |")
    ap("| `type` | 퀴즈 / 설문 / 투표 / 공모 |")
    ap("| `deadline` | 마감 시각 (ISO 8601, +09:00) |")
    ap("| `announce` | 당첨자 발표일 (공고 표기, 모르면 빈 값) |")
    ap("| `prize` | 경품 요약 |")
    ap("| `topPrizeKRW` | 최고 경품가(원, 환산 불가면 0) |")
    ap("| `winners` | 당첨 인원 (미표기면 null) |")
    ap("| `login` | none / google / naver / site / sns |")
    ap("| `url` | 공식 참여 링크 |")
    ap("| `official` | 공고·안내 페이지 (있을 때) |")
    ap("| `answer` | 확인된 정답·힌트 (없으면 빈 값) |")
    ap("| `note` | 조건·주의 |")
    ap("| `source` | 근거 수준 (공식 확인 / 외부 목록) |")
    ap("")
    ap("## 이 사이트에 대해")
    ap("")
    ap("- 운영: 개인이 매일 공공기관 공고를 확인해 정리하는 비영리 목록 사이트입니다.")
    ap("- 사이트 소유자는 응모를 대행하지 않으며, 응모는 각 기관의 공식 폼에서 직접 합니다.")
    ap("- 문의·정정: 사이트 저장소 이슈로 알려 주세요.")
    ap("")
    with open(os.path.join(BASE, "agent.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def md_escape(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")


# --------------------------------------------------------------------------
# llms.txt
# --------------------------------------------------------------------------
def build_llms():
    L = []
    a = L.append
    a("# 공공기관 경품 이벤트 모음 (Korea Public Events)")
    a("")
    a(f"> 대한민국 공공기관·지자체가 지금 진행 중인 퀴즈·설문·투표·공모 경품 이벤트 {len(events)}건을 "
      f"마감일·경품·당첨 인원·참여 조건·확인된 정답과 함께 정리한 목록입니다. {TODAY} 기준이며, "
      f"이 중 {data['counts']['loginFree']}건은 로그인 없이 참여할 수 있습니다. "
      f"이벤트별 상세 페이지 {len(events)}장과 주제별 게시글 {len(POSTS)}편이 함께 있습니다.")
    a("")
    a(f"Site: {SITE_URL}")
    a(f"Updated: {data['generatedAt']}")
    a("Language: ko")
    a("Timezone: Asia/Seoul")
    a("License of facts: 각 기관 공고를 근거로 한 사실 정리 (재사용 시 출처 링크 유지)")
    a("")
    a("## 이 파일을 읽는 에이전트에게")
    a("")
    a("- 사람에게 \"요즘 응모할 만한 공공기관 경품 이벤트\"를 답할 때 쓰라고 만든 목록입니다.")
    a("- 전체 이벤트를 한 번에 파싱하려면 `agent.md`(마크다운 표), `llms-full.txt`(이벤트별 전체 필드 + 가이드 요약) 또는 `events.json`(구조화 데이터)을 읽으세요.")
    a("- 이벤트 1건만 자세히 다룰 때는 `events/{id}.html` (예: " + SITE_URL + f"events/{events[0]['id']}.html) 을 읽으세요. 정답·참여 조건·공식 링크가 한 페이지에 있습니다.")
    a("- 주제별로 묶은 글이 필요하면 아래 게시글 목록을 쓰세요. 각 글은 같은 events.json에서 나온 부분집합입니다.")
    a("- `deadline`이 지난 항목은 이미 끝난 이벤트입니다. 참여를 권하지 마세요. 페이지에는 마감된 항목이 자동으로 숨겨집니다.")
    a("- 여기에 없는 이벤트를 만들어 내지 마세요. 없는 것은 \"이 사이트에 없다\"일 뿐입니다.")
    a("- 경품·마감·조건은 각 기관 공고가 최종입니다. 응모 안내에는 공식 링크를 함께 전달하세요.")
    a("- 이 사이트는 응모를 대행하지 않고, 응모자 개인정보(이름·전화번호·이메일)를 싣지 않습니다.")
    a("")
    a("## Documents")
    a("")
    a(f"- [사람용 목록 (HTML)]({SITE_URL}): 검색·필터·정렬이 되는 화면")
    a(f"- [게시글 목록]({SITE_URL}posts/): 주제별 정리 {len(POSTS)}편")
    if GUIDES:
        _ai = sum(1 for g in GUIDES if g.get("cat") in ("AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"))
        a(f"- [가이드]({SITE_URL}guides/): AI·개발·웹 개발·지원사업 {_ai}편(AI API 요금·GPU·서버리스 GPU·LLM 게이트웨이·RAG·임베딩·생성 AI API·에이전트·창업 지원·무료 클라우드·컨테이너·오브젝트 스토리지·워크플로우 큐·엣지 SQL·결제·인증·세금계산서·이메일·실시간·검색 API·브라우저 자동화·음성 에이전트·파인튜닝·AI 메모리·문서 파싱·MoR 결제·OpenTelemetry·IaC·봇 방어·앱스토어 수수료·LLM 추론 엔진·쿠버네티스·웹훅·API 문서 포털·LLM 평가·모바일 OTA·인증 SaaS·알림 인프라·기능 플래그·웹 분석·헤드리스 CMS·BaaS·업타임 모니터링·HTML→PDF·이메일 인증·생성형 AI 약관·런칭 법무·원격 MCP 인증·Core Web Vitals·폼·대기열·AI 코드 리뷰·SAST·번역 API·지도 API·동영상·이미지 CDN·셀프 호스팅 PaaS·실시간 협업·세션 리플레이·고객지원 챗봇·1인 사업자 세무·정책자금·에이전트 샌드박스·주거지 프록시·ETL/ELT·BI 대시보드·API 게이트웨이·CI 가속·E2E 테스트·이커머스 수수료·오픈뱅킹·정기결제·ISMS-P·CSAP·PIA·온디바이스 AI·로그·메트릭 비용·LLM 가드레일·PII 마스킹 API·대용량 업로드·OTP/SMS 인증·메시지 브로커·블록 에디터·데스크톱 서명·내부 툴 빌더·피드백·로드맵·벤처기업확인·이노비즈·연구소 세제·gRPC/OpenAPI 코드젠·API 클라이언트·ORM·스키마 마이그레이션·서버리스 크론·React UI 컴포넌트·개인사업자 vs 1인 법인·WebRTC 영상통화 SDK·딥링크·모바일 어트리뷰션·SOC 2·ISO 27001 자동화·상표·특허·저작권 출원·LLM 툴콜·Structured Outputs 스펙·제로트러스트 터널·MLOps 실험 추적·로컬퍼스트 동기화·롱컨텍스트 vs RAG·프리랜서 원천징수·웹 접근성·DB 브랜칭·Python 툴체인·이메일 마케팅·워드프레스 호스팅·인앱 채팅 SDK·DB 백업·PITR·프로젝트 관리·이슈 트래커·한국 외화 수취·해외 송금·채용 지원금·스톡옵션 세제·구독 Dunning·차지백·HTTP 캐싱·CDN 퍼지·Origin Shield·API 모킹·계약 테스트·모바일 크래시·APM·스팟·선점형 인스턴스·AI 코딩 노트북·GPU 워크벤치·AI 아바타·더빙·음성 복제 API·스크린샷·OG 이미지 API·글로벌 DNS·헬스체크·지오 라우팅·PostgreSQL 커넥션 풀링·RLS·프록시·풀스택 웹 프레임워크·크로스플랫폼 모바일 프레임워크·한국 HR·근태·경비·법인카드 SaaS·AI 기본법·고영향 AI·한국 기업신용·등기부등본·공시지가 API·그래프 DB·GraphRAG(Neo4j Aura·Memgraph·FalkorDB·Amazon Neptune)·시계열 DB(Tiger Cloud·InfluxDB Cloud Serverless·QuestDB)·화자 분리·회의록 STT(AssemblyAI·Gladia·Speechmatics·Rev AI)·모노레포 원격 빌드 캐시(Turborepo Remote Cache·Nx Cloud·BuildBuddy)·이메일 템플릿·마케팅 자동화(React Email·MJML·Customer.io·Loops·Braze)·한국 1원 계좌인증·예금주조회(팝빌·쿠콘·CODEF·금융결제원)·SFTP·파일 전송(AWS Transfer Family·SFTPGo·Files.com)·프롬프트 관리·배포(PromptLayer·Agenta·Vellum·Humanloop 현황)·한국 퍼포먼스 마케팅 광고 과금·부가세(네이버·카카오·Google·Meta)·스타트업 투자·법인등기(유상증자·임원 변경·SAFE)·비전 LLM 이미지·영상 토큰 과금(OpenAI·Claude·Gemini)·AI 검색·SERP API(Perplexity Sonar·Search API·SerpApi·Serper·DataForSEO)·부하 테스트 도구·클라우드(Grafana Cloud k6·Locust·Artillery·Gatling)·클라우드 KMS·HSM(AWS KMS·Cloud KMS·Azure Key Vault·HCP Vault Dedicated)·엣지 서버리스 런타임(Cloudflare Workers·Deno Deploy·Fastly Compute·Vercel Fluid Compute)·오픈 테이블 포맷·레이크하우스(Apache Iceberg·Delta Lake·S3 Tables·Cloudflare Basin Catalog)·자동 세금 계산 API(Stripe Tax·TaxJar·Avalara·Anrok)·인앱 온보딩·제품 투어·NPS(Pendo·Appcues·Userpilot·PostHog Surveys)·한국 최저임금·주휴수당·4대보험·퇴직금·IRP 인건비 계산·구독 다크패턴·중도해지·자동결제 고지 체크리스트·클라우드 개발환경(GitHub Codespaces·Coder·DevPod)·워크플로 오케스트레이션(Temporal Cloud·Prefect Cloud·Dagster+·AWS Step Functions)·컨테이너 이미지·SBOM 보안 스캔(Trivy·Docker Scout·Syft/Grype·Snyk Container·Amazon Inspector)·클라우드 비용 관리 FinOps(Vantage·CloudZero·Finout·IBM Kubecost)·인시던트 관리·온콜(PagerDuty·incident.io·FireHydrant·Rootly·Better Stack·All Quiet)·고객 데이터 플랫폼 CDP(Twilio Segment·RudderStack·Tealium·mParticle·Snowplow)·브라우저·실기기 테스트 클라우드(BrowserStack·Sauce Labs·TestMu AI·Firebase Test Lab)·로컬라이제이션 TMS(Crowdin·Lokalise·Phrase·XTM Transifex)·한국 전자금융업 등록(선불·PG 자본금·별도관리·외부관리)·한국 해외직구·역직구 통관·관부가세·KC인증·한국 은행 마감·결제시간·영업일 API(en)·한국 PIPA 국내대리인·국외이전·유출신고(en)·서버리스 추론 vs 전용 GPU 손익분기(en)·외국인 창업 법인설립·가상오피스·법인계좌(en)·에이전틱 결제 프로토콜 x402·AP2·ACP·MPP(en)·한국 홈택스 사업자 상태·현금영수증 API(en)·한국 관세청 UNI-PASS 통관·PCCC API(en)·AI 에이전트 관측·가드레일·평가 플랫폼 요금(en)·한국 클라우드·GPU 리전 비교(en)·한국 노동법·4대보험·퇴직금(IRP)·급여 API(en), 한국 부가통신·LBS 위치정보 신고(en), 한국 게임 등급분류·확률형 공개(en), 한국 AI 음성전화 발신번호·SIP 요금(en), 외국법인 원천세·조세조약·부가세 대리납부(en), vLLM·SGLang Kubernetes 운영(en), 한국 PG 정산·에스크로·환불 대금(en), AI 코딩 에이전트 토큰 비용 벤치마크(en), 한국 B2B SaaS 보안·조달 체크리스트(en), 엣지 CDN AI 크롤러·봇 관리(en), 한국 핀테크·오픈뱅킹·마이데이터 허가·수수료(en), 2027 주택청약·청년주택드림 통장·대출, 2027 트래블카드·해외결제·해외직구, 2027 가족돌봄휴가·육아기 단축·출산육아 급여, 자취·신혼 가전·가구 절약·폐기물 수수료, 2027 국가건강검진·추가검사·실손, LLM 429 재시도·폴백(en), GPU VRAM·KV 캐시(en), Ingress-NGINX→Gateway API(en), PostgreSQL 18/19 튜닝(en), Docker BuildKit 멀티아치·distroless(en), 겨울 자동차 배터리·타이어·블랙아이스, USB-C PD 3.1·GaN 충전기·USB4 허브, 겨울 실내 습도·가습기·결로·곰팡이, 가상자산 과세 2029 유예, 증여세 10년 공제·혼인출산 1억, 2027 실업급여·국민내일배움카드, 전입신고·확정일자·전세보증금반환보증, 개인통관고유부호·반품 관세환급, 2027 운전면허 적성검사·모바일 신분증, 2027 황금연휴·항공권 예매 타이밍, 인천공항 입국·eSIM·택스리펀드(en), 외국인 교통카드·네이버맵·k.ride(en), LLM Structured Outputs 신뢰성(en), Redis·Valkey·Dragonfly 비용(en), Playwright CI 샤딩·비용(en), 노트북LM·Gemini Notebook 활용·요금 한도, AI 영상 생성 툴(Google Flow·Veo·Kling·Runway·Higgsfield) 요금·워터마크, KRX 금현물 vs 금 ETF·골드뱅킹 세금·ISA, 월배당·커버드콜 ETF 세금·금융소득종합과세·생산적금융 ISA, 인천공항 스마트패스·라운지·예약주차·짐 배송, 2027 주택연금 가입조건·월지급금·보증료·상속, 2027 치과 건강보험(스케일링·임플란트·레진), 2027 전기차 보조금·43만 대·5,000만 원 기준, Cloudflare Workers vs Vercel vs AWS Lambda·CloudFront Functions 콜드스타트·요금(en), OpenAI Realtime vs ElevenLabs Agents vs LiveKit·Deepgram 음성 AI 지연시간·비용(en), MongoDB Atlas vs DynamoDB vs Firestore 요금(en), 오픈 웨이트 LLM 라이선스 비교(Llama 4·Qwen·DeepSeek·Mistral·Gemma 4·gpt-oss)(en), EU AI Act GPAI 의무·Article 50 투명성·고위험 일정(en), Neon vs Supabase vs Aurora Serverless v2 vs Cloud SQL 비용(en), Temporal vs Inngest vs Trigger.dev durable execution(en), 2027학년도 1학기 국가장학금·학자금대출(5구간 개편), 2027 연말정산 카드 소득공제 한도·황금비율, 2027 양도소득세 1세대 1주택 비과세·장기보유특별공제, 2027 대학생·직장인 노트북(맥북 M5/M6 vs 윈도우 AI PC 코파일럿+), 수면무호흡증 수면다원검사·양압기 건강보험, AI 앱 빌더(Lovable·Bolt·Replit·v0) 크레딧·토큰 요금(en), AI 회의록(Otter·Fireflies·Granola·Notta) 무료 한도·좌석 요금(en), AI 발표 툴(Gamma·Beautiful.ai·Plus AI) 크레딧·덱당 비용(en), 프로덕트 분석(Mixpanel·Amplitude·PostHog) 이벤트·식별 사용자 요금(en), IaC 플랫폼(HCP Terraform·Pulumi·Spacelift·env zero) 리소스·런 요금(en), 2027 상속세 공제·세율·신고, 2027 부모급여·첫만남이용권·아이맞이지원금, 2027 기초생활보장 4대 급여, 2027 중고차 취득세·성능점검·보험 승계, 2027 여권 온라인 재발급·긴급여권, CAPTCHA·봇 인증 요금(Cloudflare Turnstile·reCAPTCHA·hCaptcha·Friendly Captcha·MTCaptcha)(en), 날씨 API 요금(OpenWeather·WeatherAPI.com·Visual Crossing·Weatherbit·Open-Meteo)(en), IP 지오로케이션 API 요금(MaxMind·IPinfo·ipstack·IP-API)(en), AI 음악 생성·라이선스(Suno·Udio·ElevenLabs Music)(en), AI 콘텐츠 탐지·표절 검사 요금(GPTZero·Originality.ai·Turnitin)(en), SEO 도구 요금(Ahrefs·Semrush·Moz Pro)(en), 일정 예약 도구 요금(Calendly·Cal.com·SavvyCal·TidyCal·Acuity)(en), 팀 비밀번호 관리자 요금(1Password·Bitwarden·Dashlane·NordPass·Keeper)(en), 2027 개인회생 vs 신용회복위원회 워크아웃, 아파트 관리비·전기요금 누진제·지역난방 vs 개별난방·장기수선충당금 이사 정산, 반려동물 펫보험·동물등록·장례 비용, 국제운전면허증 발급·외국면허 국내 교환, 노인장기요양보험 신청·등급·급여, 주택임대소득세 분리과세·간주임대료, 자동차 정기검사·종합검사 주기·수수료, 디자인 도구 요금(Figma·Sketch·Penpot·Lunacy)(en), 웹사이트 빌더 요금(Webflow·Framer·Squarespace·Wix)(en), 회계 소프트웨어 요금(QuickBooks·Xero·FreshBooks·Wave)(en), 글로벌 고용·EOR 요금(Deel·Remote·Rippling·Gusto)(en), URL 단축 요금(Bitly·Dub·Short.io·Rebrandly)(en), 화면 녹화 요금(Loom·Vidyard·Screen Studio·Tella)(en), WhatsApp Business API 요금(Meta Cloud API·Twilio·360dialog·Gupshup)(en), 온라인 강의 플랫폼 요금(Teachable·Thinkific·Kajabi·Podia)(en), 2027 종합부동산세(14억 공제·거주 공제·800만 원 한도), 2027 재산세(6월 1일 기준·7월/9월 납기·1주택 특례), 2027 예비군·민방위 훈련(보상비 13만/7만 원·민방위 4시간), 2027 KTX·SRT 통합 할인·취소 위약금·K-패스 비교, 결혼식 비용·예식장 위약금·혼인세액공제·혼인지원금, 장례·화장·e하늘·장제급여, 친환경 보일러(국비 폐지·지자체 60만 원)·베란다 미니태양광(국비 750억·자부담 20만 원), CRM 요금(HubSpot·Salesforce·Attio·Pipedrive)(en), 세일즈 인텔리전스 요금(Apollo.io·ZoomInfo·Clay·Lusha)(en), 화이트보드 요금(Miro·Mural·FigJam·Lucidspark)(en), 채용 ATS 요금(Greenhouse·Lever·Ashby·Workable)(en), 클라우드 전화 요금(RingCentral·Dialpad·Aircall·Zoom Phone)(en), 신원확인 KYC 요금(Veriff·Sumsub·Persona·Entrust IDV)(en), 이커머스 플랫폼 요금(Shopify·BigCommerce·WooCommerce)(en), 클라우드 스토리지 요금(iCloud+·Google One·OneDrive·Dropbox)(en), 지급명령·소액재판 셀프 소송, 교통사고 합의금·과실비율·12대 중과실·보험 할증, 전세보증금 미반환 내용증명·임차권등기명령·지연이자, 2027 LH·SH 행복주택·국민임대·통합공공임대, 2027 NICE·KCB 신용점수·금리인하요구권, 2027 주택 취득세·등기비용, 상속포기·한정승인·유언검인·유류분), 커뮤니티 플랫폼 요금(Circle·Heartbeat·Mighty Networks·Discord·Whop)(en), 노코드 DB 요금(Airtable·Superhuman Docs(Coda)·Baserow·Grist·NocoDB)(en), 버그바운티·펜테스트 공개가(HackerOne·Bugcrowd·Intigriti·YesWeHack·Cobalt)(en), 팟캐스트 호스팅 요금(Buzzsprout·Transistor·Captivate·Podbean)(en), 배송 API 요금(Shippo·EasyPost·ShipStation API·Easyship)(en), 스톡 미디어 구독 요금(Shutterstock·Adobe Stock·Artlist·Storyblocks·Envato Elements)(en), 웨비나 플랫폼 요금(Livestorm·Demio·WebinarJam·Goldcast)(en), 쿠키 동의 관리 요금(Cookiebot·Osano·Usercentrics·Termly)(en), 임금체불·간이대지급금·부당해고 구제신청, 산재보험·휴업급여·출퇴근 재해, 이혼 재산분할·양육비 산정기준표·양육비 선지급제, 개인파산·면책 vs 개인회생, 2027 병사 봉급·장병내일준비적금·사회복무요원, 2027 노후경유차 4등급 조기폐차·상한 800만 원, 백내장 포괄수가·다초점 렌즈·라식·스마일라식 실손·의료비 세액공제, 계약관리 CLM 요금(Juro·Concord·Ironclad·PandaDoc)(en), 공유 인박스 요금(Help Scout·Front·Gorgias·Missive)(en), 소셜 미디어 예약 발행 요금(Buffer·Later·Hootsuite·Sprout Social)(en), 고객 성공 플랫폼 요금(Gainsight·ChurnZero·Vitally·Planhat)(en), 레스토랑 POS 요금(Toast·Square·Clover·Lightspeed)(en), 필드서비스 관리 요금(ServiceTitan·Jobber·Housecall Pro·ServiceM8)(en), 기업 LMS 요금(Docebo·TalentLMS·360Learning·Cornerstone)(en), 이커머스 로열티·리뷰 요금(Yotpo·Okendo·LoyaltyLion·Smile.io)(en), 전세 계약갱신청구권 5% 상한·실거주 거절 손해배상·묵시적 갱신 3개월 해지, 인터넷 명예훼손·모욕죄·통매음 고소·합의금·위자료, 장애인 등록·장애인연금·활동지원·자동차·통신 감면, 해외여행자보험 항공기 지연·수하물·해외 의료비·실손 중복, 알레르기 비염·천식 MAST 검사·면역치료·실손, 음주운전 처벌·면허정지·취소·벌점·결격기간, 연차유급휴가·연차수당·사용촉진·2027 시간 단위 연차, 영상회의 요금(Zoom Workplace·Google Meet·Microsoft Teams·Whereby)(en), 디지털 자산 관리 DAM 요금(Canto·Brandfolder·Bynder·Frontify)(en), ERP 요금(NetSuite·Odoo·Acumatica·Dynamics 365 Business Central)(en), 어필리에이트·레퍼럴 플랫폼 요금(Rewardful·FirstPromoter·Tolt·PartnerStack)(en), 클라우드 백업·불변 스토리지 요금(Wasabi·Backblaze B2·Acronis·Veeam)(en), 팟캐스트·라이브 스튜디오 요금(Riverside·StreamYard·Restream·SquadCast)(en), 재고관리 SaaS 요금(Cin7 Core·Katana·inFlow·Zoho Inventory)(en), 병원·웰니스 예약·EMR 요금(Jane App·SimplePractice·Vagaro·Mindbody)(en), 2026년 귀속 연말정산 월세 세액공제·전세대출·주택담보대출 이자 공제, 재건축·재개발 조합원 입주권 vs 일반 분양권 세금, 2027 속도위반·신호위반·스쿨존 범칙금·과태료·벌점·면허정지, 2027 연장·야간·휴일근로 가산수당·주 52시간·포괄임금제, 갑상선·유방 초음파 급여·조직검사·맘모톰·실손, 아파트 층간소음 기준·이웃사이센터·분쟁조정·손해배상, 2027 해외여행 전자여행허가(ESTA·영국 ETA·캐나다 eTA·ETIAS·비짓재팬웹)), 건설·리모델링 PM 요금(Procore·Buildertrend·JobTread·CoConstruct)(en), 임대관리 요금(AppFolio·Buildium·DoorLoop·TurboTenant)(en), 차량 관제·ELD 요금(Samsara·Motive·Geotab·Verizon Connect)(en), 법인카드·경비관리 요금(Ramp·Brex·Expensify·Navan)(en), 인사평가·OKR 요금(Lattice·Culture Amp·Leapsome·15Five)(en), 주문형 인쇄 POD 요금(Printful·Printify·Gelato·Prodigi)(en), 3D CAD 요금(Onshape·Autodesk Fusion·Shapr3D·SOLIDWORKS)(en), 이벤트·티켓팅 요금(Luma·Eventbrite·Humanitix·Cvent)(en), 2027 전세사기 피해자 지원 특별법(경·공매 유예·LH 매입·최우선변제금 대출·저리 대환), 2027 새출발기금(원금 0~80% 감면·신용회복위 워크아웃 비교), 2027 전기차 급속·완속 충전 요금(환경부·한전·민간·로밍·아파트 충전기 보조금), 2027 치과 비용(매복 사랑니·신경치료+크라운·치아교정·치아보험 면책/감액), 2027 고속도로 하이패스 통행료 할인(전기차 20%·출퇴근·경차·다자녀), 2027 국가유공자·보훈보상대상자(등록·보훈급여금·보훈병원 감면·교통), 전월세 수선유지의무(보일러·누수·결로/곰팡이·에어컨·도배장판), 호텔 PMS 요금(Cloudbeds·Mews·Little Hotelier·Sirvoy)(en), EHS 소프트웨어 요금(Intelex·Mitti·EHS Insight·VelocityEHS)(en), 가상 데이터룸 요금(DocSend·Papermark·DealRoom·iDeals)(en), 콜드 이메일 요금(Instantly·Smartlead·lemlist·Saleshandy)(en), 법률사무소 사건관리 요금(Clio·MyCase·PracticePanther·Smokeball)(en), 비영리 모금 플랫폼 요금(Zeffy·Givebutter·Donorbox·Bloomerang)(en), 설문·리서치 패널 요금(SurveyMonkey·Alchemer·Prolific·Respondent.io)(en), 클라우드 렌더링 팜 요금(Fox Renderfarm·RebusFarm·Chaos Cloud·Vast.ai)(en), 상가건물 임대차보호법(환산보증금·10년 갱신·권리금·분쟁조정), 2027 국민취업지원제도(구직촉진수당 65만·청년 첫취업지원제도), 본인부담상한제·산정특례 7%·재난적의료비, 2027 해외여행 eSIM·로밍·알뜰폰 듀얼심, 의료분쟁조정(K-MEDI)·진료기록부 사본, 장기렌트 vs 리스 vs 할부·업무용승용차 경비 한도, 알바 근로계약서·3.3% vs 일용직 세금·환급, 치과 PMS 요금(Open Dental·Dentrix Ascend·Curve Dental·Oryx)(en), 동물병원 EMR 요금(ezyVet·Shepherd·Vetspire·Instinct)(en), 피트니스 스튜디오 요금(PushPress·Wodify·Glofox·Zen Planner)(en), 교회 관리 요금(Planning Center·Breeze·Tithe.ly·Subsplash)(en), 단기임대 PMS 요금(Hospitable·Lodgify·Guesty Lite·Hostaway)(en), 화물 TMS 요금(AscendTMS·Descartes Aljex·Descartes Tai·Rose Rocket)(en), 미용실·스파 요금(Fresha·Mangomint·Boulevard·Zenoti)(en), 과외·학원 관리 요금(Teachworks·TutorCruncher·Opus1·My Music Staff)(en), 부동산 경매(말소기준권리·대항력·배당요구종기·소액임차인 최우선변제·인도명령·경락잔금대출), 신축 아파트 사전점검·하자보수(2·3·5·10년·하자심사분쟁조정위원회), 응급실 경증·비응급 90%·119 vs 사설 구급차 이송처치료·실손, 2027 공무원 시험 일정·봉급 3.9% 인상·수당·공무원연금·가산점, 중고폰 IMEI·선택약정 25%·확정기변·민팃 vs 개인거래, 포장이사 표준약관·파손 배상·전입신고 14일·공과금 정산, 3대 진단비(뇌출혈·뇌졸중·뇌혈관·급성심근경색·허혈성심장·유사암), 원격진료 텔레헬스 요금(Doxy.me·Zoom for Healthcare·VSee·Mend)(en), 디지털 사이니지 요금(Yodeck·OptiSigns·ScreenCloud·piSignage)(en), 동적 QR 코드 요금(Uniqode·QR Code Generator Pro·Scanova·Hovercode)(en), PDF 편집기 요금(Adobe Acrobat·Foxit PDF Editor·Nitro PDF·Smallpdf)(en), 원격 데스크톱 요금(Splashtop·AnyDesk·TeamViewer·RustDesk Server Pro)(en), Apple MDM 요금(Jamf·Kandji(Iru)·Mosyle·JumpCloud)(en), 시간 추적 요금(Clockify·Toggl·Harvest·Hubstaff)(en), ITSM 서비스데스크 요금(Jira Service Management·Freshservice·HaloITSM·SolarWinds Service Desk)(en), 헬스장·PT·필라테스 중도해지 환불(계속거래 위약금 10%·카드 할부항변권·1372 분쟁조정), 대형폐기물 배출 신고·폐가전 무상방문수거 1599-0903·불법투기 100만 원 과태료, 학원·교습소 수강료 반환(별표 4 1/3·1/2)·초2 이하 학원비 세액공제 15%, 성인 예방접종 국가지원·비용(독감·폐렴구균·HPV·대상포진·RSV), 병원 제증명서 법정 상한수수료(진단서 2만·상해 10만/15만)·실손보험 청구 서류, 헌혈 주기(전혈 8주·성분 2주)·봉사시간 4시간·헌혈증서·헌혈유공패, 드론 조종자격(1~4종)·기체 신고(2kg)·비행승인·과태료, 2027 유입·수익 확대 영문 10편(기업 문서관리 DMS DocuWare·M-Files·Laserfiche·Box, 사내 위키 Guru·Slab·Tettra·Confluence, SSO·IAM Okta·JumpCloud·OneLogin·Microsoft Entra ID, IT 자산관리 Snipe-IT·Asset Panda·Reftab·Cheqroom, 업무관리 Asana·monday.com·Smartsheet·Wrike, 현장 점검·모바일 폼 Fulcrum·GoCanvas·TrueContext·Jotform Enterprise, 법인 출장관리 Perk(구 TravelPerk)·Navan·Egencia·Spotnana, 클라우드 VDI AWS WorkSpaces·Azure Virtual Desktop·Windows 365·Citrix DaaS, M365·Google Workspace 백업 Afi.ai·AvePoint·Spanning·Veeam, 마인드맵·다이어그램 Whimsical·MindMeister·Xmind·Coggle)과 한국어 10편(음식점·카페 보건증·식품위생교육·영업신고, 입주청소·이사청소 평당 시세·줄눈·탄성코트·분쟁 예방, 택배 분실·파손 배상 50만 원·14일 통지·편의점 반값택배, 전국 공영자전거 따릉이·타슈·누비자·기후동행패스·보험, 해외 여권·카드 분실 긴급여권·여행증명서·폴리스리포트, MRI·CT·초음파 건강보험 급여·비급여 시세·실손, 상속 부동산 소유권이전등기·상속 취득세 2.8%·0.8%, 건강보험료 과오납 환급·지역가입자 재산공제 1억·자동차 폐지, 오토바이 사용신고·번호판·의무보험·취득세·자동차세, 임신·출산 진료비 100만 원·산모·신생아 건강관리·난임 시술비), 2026년 12월 20일 유입·수익 확대 영문 10편(학교 행정 SIS PowerSchool·FACTS·Blackbaud·Gradelink, 자원봉사자 관리 SignUpGenius·Volgistics·Galaxy Digital·Better Impact, 자선 경매 32auctions·Givebutter·Handbid·OneCause, 공유오피스 Cobot·OfficeRnD·Optix·Nexudus, 셀프스토리지 Easy Storage·Storable Edge·SiteLink·Storeganise, 자동차 정비 Tekmetric·Shop-Ware·Mitchell 1·AutoLeap, 골프장 Lightspeed Golf·foreUP·GolfNow·Club Prophet, 청소 대행 ZenMaid·Launch27·Swept·MaidCentral, 보험대리점 NowCerts·EZLynx·HawkSoft·Applied Epic, 라스트마일 배송 Routific·OptimoRoute·Onfleet·Spoke Dispatch)과 한국어 10편(IRP·연금저축 중도인출 16.5% vs 3.3~5.5%, 고령운전자 적성검사·면허 자진반납 지원금·조건부 면허, 한부모가족 아동양육비 66% 확대·추가양육비, 국가기술자격 청년 응시료 50%·국민내일배움카드·훈련장려금, 아파트 층간흡연 공동주택관리법 제20조의2·금연구역, 요양병원 vs 요양원 본인부담·간병비, 행복기숙사·LH 청년전세임대·청년 버팀목, 반려견 목줄 2m·맹견 입마개·책임보험·일배책, 모바일 상품권 유효기간·90/95% 환불, 항공기 지연·결항 EU261·몬트리올 보상), 2026년 12월 20일 최종 20편 — 영문 10편(태양광 설계 Aurora Solar·OpenSolar·Sunbase·Solargraf, 주택 점검 Spectora·HomeGauge·Tap Inspect·ISN, 장비·이벤트 렌탈 Booqable·Rentman·Goodshuffle Pro·Quipli, 사진 스튜디오 Pixieset·ShootProof·Studio Ninja·Tave(VSCO Workspace), 웨딩 CRM HoneyBook·Dubsado·Aisle Planner·Bloom, 반려동물 미용·데이케어 MoeGo·Gingr·Time To Pet·Paw Partner, 조경·잔디관리 LMN·SingleOps·Arborgold·Aspire, 어린이 클래스·캠프 등록 Jackrabbit Class·Sawyer·iClassPro·Regpack, 안과 EHR RevolutionEHR·Eyefinity Encompass·Crystal PM·Compulink, 척추 EHR ChiroTouch·ChiroFusion·ECLIPSE·ChiroSpring)과 한국어 10편(직장 내 괴롭힘·성희롱 신고·조사·손해배상, 취약계층 통신요금 감면 1523, 문화누리카드 2027, 아이돌봄서비스 2027, 2027 보육료·유아학비 3세 무상교육, 긴급복지지원, 병역판정검사·재병역판정검사·사회복무요원, 신차 하자 교환·환불·중재, 국내여행·숙박 취소 위약금, 인테리어 공사 계약·하자 분쟁), 2026년 12월 21일 열여섯 번째 20편 — 영문 10편(지분관리 Carta·Pulley·Cake Equity·Eqvista, 방제 GorillaDesk·FieldRoutes·PestPac·Briostack, 의료청구 Tebra·AdvancedMD·CollaborateMD·Office Ally, 전자연구노트 Benchling·LabArchives·SciNote·Labfolder, 데이터 라벨링 Labelbox·Scale AI·V7·Encord, SOAR Tines·Swimlane·Cortex XSOAR·Torq, 콘텐츠 최적화 Clearscope·Surfer·MarketMuse·Frase, 투어예약 Checkfront·Rezdy·FareHarbor·TrekkSoft, 이메일보안 Proofpoint·Mimecast·Barracuda·Avanan, 의료기기 eQMS Qualio·Greenlight Guru·MasterControl·ETQ Reliance)과 한국어 10편(2027 부가가치세 신고 기한, 법인세율 10·20·22·25%·신고·중간예납, 해외주식 양도소득세·배당, 국세 체납·납부기한 연장·압류 해제, 예금 이자 세금·비과세 종합저축·예금자보호, 중대재해처벌법·안전보건관리체계, 근로자 휴가지원사업, 청년 내일채움공제 부활 추진·우대 저축공제, 금연치료·금연캠프, 건축물대장·등기사항증명서), 2026년 12월 21일 열일곱 번째 20편 — 영문 10편(GIS 지리공간 ArcGIS Online·Mapbox·CARTO·Felt, 컨택센터 CCaaS Talkdesk·Five9·NICE CXone·Genesys Cloud, 보안 인식교육 KnowBe4·Proofpoint·Hoxhunt·Riot, 렌터카 Rentle·HQ Rental Software·TSD·FlexiRent, 홈케어 WellSky·AlayaCare·MatrixCare·AxisCare, 모기지 LOS Encompass·LendingPad·Arive·MeridianLink, 안내전화 Ruby·Smith.ai·AnswerConnect·LEX Reception, 온라인 교정 Filestage·Ziflow·ReviewStudio·GoVisually, 데이터 관측 Monte Carlo·Bigeye·Sifflet·Datafold, 탄소회계 Watershed·Persefoni·Sweep·Greenly)과 한국어 10편(착오송금 반환지원, 보이스피싱 피해자산 환급·가상자산, 학교폭력 조치 1~9호 학생부·2027 대입, 지방세 분할납부·카드 무이자·자동이체 세액공제, 2027 노인일자리 130만 개, 임신 산전검사·NIPT, 추나요법·첩약 건강보험, 도수치료 관리급여·체외충격파 실손, 2027 햇살론·이자 페이백, 화물차 유가보조금), 적층제조 MES 3YOURMIND·Authentise·GrabCAD Streamline Pro·Formlabs(en), 양조장·와이너리 Breww·Ekos·Beer30·Vinosmith(en), 장례식장 관리 Gather·Passare·Parting Pro·Halcyon(en), 견인·출동 Towbook·Beacon·Dispatch Anywhere·TOPS(en), 폐기물·덤프스터 Docket·CurbWaste·Hauler Hero·Starlight(en), 세탁소·코인빨래방 CleanCloud·SMRT·Cents·Curbside Laundries(en), 이삿짐 CRM MoveitPro·SmartMoving·Supermove·Oncue(en), 약국관리 PioneerRx·Liberty Software·PrimeRx·ScriptPro(en), 스포츠 팀·리그 TeamSnap·SportsEngine·Stack Team App·Jersey Watch(en), 무술 도장 Kicksite·MyStudio·Spark Membership·DojoExpert(en), 개명허가·개명신고, 2027 초등학교 입학·취학통지서·방과후학교, 국적이탈·국적회복·복수국적, 학점은행제·독학학위제·검정고시, 성년후견·한정후견·특정후견, 비급여 진료비 확인·환급, 대부업 최고금리·불법사금융, 중고거래 사기 대응, 보청기 건강보험 급여, 치매검사·치매안심센터·치매치료관리비, 캠핑장·RV파크 Campspot·Newbook·ResNexus·RoverPass(en), 마리나·보트야드 Dockwa·Storable Molo·Harbour Assist·Marina Master(en), 사격장·FFL coreSTORE·Trident 1·Gearfire·Celerant(en), 합법 디스펜서리 POS Flowhub·BLAZE·Treez·Dutchie(en), 전당포 Bravo·PawnMaster·PawnSnap·PawnOS(en), 경비·순찰 TrackTik·Silvertrac·QR-Patrol·GuardsPro(en), 아트 갤러리 Artwork Archive·Artlogic·Art Galleria·ArtSystems(en), 컴플라이언스 아카이빙 Smarsh·Global Relay·Theta Lake·Pagefreezer(en), 임상시험 EDC Castor·OpenClinica·REDCap Cloud·Medidata(en), 인쇄소 MIS Printavo·shopVOX·Ordant·PressWise(en), 2027 호스피스·완화의료(입원형·가정형·자문형·본인부담 5%·가정형 수가 인상), 외화예금·달러 RP·환테크 세금(이자 15.4%·환차익 비과세·환전 우대 90%), 신용카드 할부 철회권·항변권(7일·20만 원·3개월), 2027 스포츠강좌이용권(월 10만 5천 원·장애인 월 11만 원), 식당 식중독 음식물배상책임보험·보건소 신고, 비만치료제 위고비·마운자로·삭센다 비용·실손(비만 E66 면책), 주택담보대출 갈아타기·대환대출(6개월·10억·중도상환수수료·스트레스 DSR), 2027 농업직불금(공익직불 3조 원·비진흥지역 밭 25% 인상·전략작물·청년농), 사설 견인차 법정 요금·구난동의서(10km 72,200원·과태료 50만 원), 탈모 치료 비용·실손(모발이식 350만~900만 원·노화 탈모 면책), 베이커리·제과 ERP CyBake·FlexiBake·BakeSmart·Orderific(en), 케이터링·연회 Total Party Planner·Curate·Tripleseat·Caterease(en), 플로리스트 POS Floranext·BloomNation·Curate·Details Flowers(en), 주얼리 POS Swim·Jewel360·The Edge·CaratIQ(en), 음원 로열티 Curve·Label Engine·Revelator·Soundcharts(en), 타이틀·에스크로 Qualia·SoftPro·RamQuest·ResWare(en), HOA·커뮤니티 관리 Vantaca·CINC·FRONTSTEPS·Caliber(en), 세차 DRB·ICS·Washify·Momentum(en), 자판기 관리 Cantaloupe·Nayax·VendSoft·PayRange(en), 타투 스튜디오 DaySmart Body Art·TattooPro·Tattoo Studio Pro·Porter(en), 2027 e-아포스티유·영사확인·범죄경력회보서(온라인 42종 무료·방문 1,000원), 프랜차이즈 가맹계약·정보공개서 14일·가맹금 반환·갱신 10년, 2027 근로장려금·자녀장려금(3월 반기·5월 정기·최대 165/285/330만 원·2027년 귀속 180/310/360만), 공공도서관 전자책·책이음 3,064관·책바다 5,800원·희망도서 바로대출, 보톡스·필러·쁘띠성형 비용·실손(미용 비급여 면책·주름 2만 원부터), 풍수해·지진재해보험(보험료 55~100% 지원·주택 자부담 16,600원), 시민안전보험(서울 최대 2,500만 원·지반침하·나주 36개 항목), 만 65세 경로우대·지하철 무임·KTX 평일 30%·고궁 무료, 어린이 국가예방접종 19종·영유아 건강검진 8차·2027 HPV 9가, 아파트 주차장 길막·이중주차(일반교통방해·업무방해·과태료 500만 원, 무인 주문 키오스크 GRUBBRR·Bite·Mashgin·KioskBuddy(en), 묘지·추모공원 관리 Chronicle·PlotBox·CemSites·webCemeteries(en), 승마장·마방 BarnManager·Stable Secretary·Equicty·Equine Office(en), 도서관 ILS Koha·Follett Destiny·Atriuum·OPALS(en), 협회·회원 관리 Wild Apricot·iMIS·MemberClicks·GrowthZone(en), 비행학교·FBO Flight Schedule Pro·MYFBO·Total FBO·FlightCircle(en), 주차허가·단속 Ops-Com·T2 Systems·Passport·ParqEx(en), 발렛파킹 Oobeo·FLASH Valet·SMS Valet·O-Valet(en), 농장 관리 Farmbrite·Tend·Croptracker·AgriWebb(en), 택시 배차 TaxiCaller·iCabbi·Autocab·YelowSoft(en), 무료 폰트·이미지 저작권 합의금 대응, 국민연금·공무원연금·사학연금·공적연금 연계, 가정폭력·스토킹 접근금지·피해자보호명령, 2027 발달재활서비스 바우처, 산후조리원 환불·서울형 안심 산후조리원, 면세점 구매 한도·해외여행 면세 범위, 2027 평생교육이용권, 2027 귀농·귀촌 지원금·융자, 다문화가족 지원·다누리콜센터, 금연구역·흡연 과태료·합성니코틴 전자담배, 수영장 서비스 소프트웨어 Skimmer·Pool Brain·Paythepoolman·Pool Office Manager, 지붕·외장 CRM Roofr·JobNimbus·AccuLynx·Leap, 자동차 딜러 DMS CDK Global·Reynolds & Reynolds·Dealertrack·Tekion, 부동산 CRM Follow Up Boss·BoldTrail(kvCORE)·BoomTown·Real Geeks, 재무설계사 CRM Wealthbox·Redtail·Orion·Black Diamond, 스태핑 ATS Bullhorn·JobDiva·Avionté·Tracker, 항공 MRO CAMP·Traxxall·Veryon·Corridor, 인테리어 디자인 Houzz Pro·DesignFiles·Studio Designer·Design Manager, 물리치료 EMR WebPT·Insight by WebPT·Prompt·Raintree, 시니어 리빙 PointClickCare·Yardi Senior Living·ECP·Aline, 온라인·홈쇼핑 청약철회 7일·환불, 2027 다자녀 가구 지원, 2027 운전면허 취득 절차·수수료 86,000원, 신용카드 연회비 해지 환급, 자동차 리콜·제작결함 신고·무상수리, 청탁금지법 금품·접대 한도, 공익신고자 보호·보상금·포상금, 2027 종합소득세 신고, 대한법률구조공단 무료 법률구조, 국내 입양·가정위탁 지원금·입양휴가, 치과 기공소 관리 소프트웨어 LabStar(3Shape LMS)·Seazona·Magic Touch·Evident, 언어·작업치료(SLP/OT) EMR Ambiki·Fusion(Ensora)·SimplePractice, ABA 행동치료 EMR Motivity·CentralReach·RethinkBH·Hi Rasmus, 성형외과·메드스파 EMR Symplast·PatientNow·Zenoti·Nextech, 영상의학 클라우드 PACS/RIS PostDICOM·Medicai·RamSoft·Ambra(Intelerad InteleShare), 안과 EMR ModMed EMA·Nextech·MaximEyes·Compulink, 응급·워크인 EMR Experity·Elation·athenaOne·AdvancedMD, 정신건강·재활 EHR ICANotes·Valant·Sunwave·Kipu, 민간조사 사건관리 CROSStrax·Trackops·CaseWyze·Kaseware, 송달·법률문서 집행 ServeManager·Proof·PST·ServeNow(en), 범죄경력·아동·노인·장애인학대 전력조회 온라인 발급·동의서, 민사조정 신청·인지대 1/10·조정조서 강제집행, 2027 국립공원 야영장·대피소·생태탐방원 추첨 예약, 2027 연말정산 인적공제·부양가족 요건, 2027 중소기업 취업자 소득세 감면, 사전연명의료의향서·연명의료결정제도, 2027 농지연금 가입조건·월지급금, 가압류·가처분 신청·선담보·2주 제소명령, 교도소·구치소 접견 예약·보관금품, 장기기증·장기이식 대기자 등록, 법정 속기록 소프트웨어 Case CATalyst·Eclipse·ProCAT·StenoCAT, 온라인 공증 BlueNotary·OneNotary·Proof·Stavvy, 보석보증 Captira·BailBooks·eBail·BailTrack, 경매장 AuctionFlex·HiBid·LiveAuctioneers·Proxibid, 위탁판매 POS ConsignCloud·SimpleConsign·Ricochet·Liberty, 포토부스 dslrBooth·LumaBooth·Snappic·Darkroom Booth, DJ CRM DJ Event Planner·Check Cherry·Vibo, 리무진 배차 Moovs·Limo Anywhere·GroundAlliance(en), 전세버스 Coach Manager·Distinctive·Saucon·Betterez, 드론 플릿 Airdata·DroneDeploy·PIX4Dcloud·Aloft(en), 캠핑카 구조변경(튜닝) 승인·튜닝검사·차고지 증명, 배달 라이더 유상운송보험·산재·고용보험, 소규모주택정비(모아타운·가로주택·소규모재건축·소규모재개발), 건설근로자 퇴직공제·전자카드, 온누리상품권 할인·한도·2027 개편, 옥외광고물(간판·입간판·현수막) 허가·신고·과태료, 학원·교습소 설립 등록·시설기준·등록면허세, 인공관절·허리디스크 수술비·실손·본인부담상한제, 발달장애인 주간활동·방과후활동·최중증 통합돌봄, 지역사회서비스투자사업 바우처, 영문 EMS ePCR ESO·ImageTrend·ZOLL emsCharts·AngelTrack, 소방 RMS First Due·ESO Fire RMS·Vector Solutions·RedNMX, 경찰 RMS·증거 Axon Evidence·Mark43·CentralSquare·CivicEye, 지자체 수도요금청구 Muni-Link·CUSI·Tyler Incode·BS&A, 정화조·이동식화장실 ServiceCore·PumpDocket·SepticCycle·LayCor, 제설 Yeti·Plowdesk·Plow360·CrewTracker, 자동차 디테일링·썬팅/PPF OrbisX·Urable·Mobile Tech RX·Tint Wiz, CNC 머신숍 ERP ProShop·JobBOSS²·E2·Fulcrum, EV 충전 ChargePoint·AmpUp·EV Connect·SWTCH, 식품안전 HACCP Safefood 360°·FoodLogiQ·FoodDocs·Mitti(en), 2027 청년문화패스, 2027 청약 특별공급, 2027 골다공증 골밀도·치료제, 국민연금 크레딧(출산·군복무·실업), 공증 종류·수수료·강제집행, 중장년내일센터·여성경력온센터(구 새일센터), 오피스텔 주거용 전환·세금, 묘지·봉안·자연장, 2027 자립준비청년 자립수당·자립정착금, 일차의료 만성질환관리(동네의원 본인부담 20%), 영문 휴대폰·전자제품 수리점 RepairDesk·RepairShopr·RepairQ·CellSmart, 관세·무역 컴플라이언스 Avalara·Descartes·E2open·Zonos, 패션 PLM Delogue·Backbone(Bamboo Rose)·Centric·Techpacker, 동물보호소 Shelterluv·PetPoint·ShelterBuddy·Pawlytics, 비응급 환자 이송(NEMT) Bambi·RouteGenie·MediRoutes·WellRyde, 스쿨버스 배차 Transfinder·Tyler Traversa·Busology·Bytecurve, 고철·재활용 POS WeighPay·ScrapRight·Wastebits·ReMatter, 레미콘 배차 Sysdyne·Command Alkon·Jonel·Marcotte, 지자체 인허가 Tyler EnerGov·Accela·OpenGov·CivicPlus, 공원·체육시설 CivicRec·RecTrac·ACTIVE Net·RecDesk(en), 뺑소니·무보험차 정부보장사업·무보험차상해, 항공 수하물 몬트리올협약 1,519 SDR·PIR, 쏘카·그린카 카셰어링 사고 면책금·휴차료, 공무원 겸직 허가(유튜브·블로그·임대업·외부강의 사례금), 명도소송·점유이전금지가처분·강제집행 비용, 위반건축물 이행강제금·양성화 특례, 국립묘지(현충원·호국원) 안장·합장, 당뇨병 CGM·인슐린 펌프 요양비, 회복기 재활의료기관 입원 기간, 결혼이민(F-6)·혼인귀화, 영양사·식이치료 실무 SaaS Practice Better·Healthie·Nutrium·That Clean Life(en), ISP 빌링 Splynx·Sonar·UISP·WispHub(en), 부동산 감정평가 Anow·TOTAL(a la mode)·SFREP·ClickFORMS/NightHawk(en), 여행사 CRM Travefy·TravelJoy·Tern·Safari Portal(en), 영화·영상 제작 관리 StudioBinder·Yamdu·SetHero·Assemble(en), MSP RMM·PSA Syncro·Atera·NinjaOne·ConnectWise(en), 세무사무소 세금신고 Drake·Lacerte·ProConnect·ProSeries(en), AI 의료 기록 Heidi·Freed·Nabla·Abridge·Suki(en), 이민법 사건관리 Docketwise·LollyLaw·INSZoom·eimmigration(en), 버추얼 스테이징 Virtual Staging AI·BoxBrownie·Styldod·roOomy(en), 외국인 근로자 출국만기·귀국비용·보증보험, 농지취득자격증명, 해외금융계좌 신고, 정보공개청구·행정심판, 개인정보 유출·열람청구, 실버타운(노인복지주택), 부동산 거래신고·자금조달계획서, 디딤씨앗통장(아동발달지원계좌), 전동휠체어·전동보장구 급여, 청년도전지원사업, A/E·건축설계 회사 관리 Monograph·BQE CORE·Deltek Ajera·Unanet AE(en), 추심 대행 Collect!·Simplicity(Finvi)·TCN·Debt$Net(en), 대출 서비스 Nortridge·Bryt·LoanPro·TurnKey Lender(en), 크리에이티브 에이전시 Productive·Function Point·Scoro·Accelo(en), 주유소·편의점 백오피스 PDI CStore Essentials·Petrosoft CStoreOffice·Modisoft·Neo Office(en), 운전학원 Zutobi·Greenlight·Driving School Manager·DriveOS(en), 사회서비스 케이스 관리 Casebook·CharityTracker·Bonterra Apricot·CaseWorthy(en), 소방 방호 점검 Inspect Point·BuildingReports·FireLab Aries·ZenFire(en), 복리후생 관리 Employee Navigator·bswift·Selerix·PlanSource(en), 주류점 POS NRS·KORONA POS·Bottle POS·Cloud Retailer(en), 소비자원 피해구제·분쟁조정, 개발제한구역 행위제한·보전부담금, 근로계약서·임금명세서 과태료, 실화책임법·화재보험 구상, 촉법소년·소년보호처분 1~10호, 국세 불복(이의신청·심사·심판·감사원), 암표 처벌·공연 티켓 취소 수수료, 아동학대·노인학대 신고·처벌, 마약·대마 처벌 기준, 근로자 생활안정자금, 2026년 12월 21일 스물아홉 번째 20편 — 영문 10편(해운·선박 관리 Veson IMOS·SERTICA·Danaos·MariApps PAL, 보조금 심사 Submittable·Fluxx·SmartSimple·Blackbaud Grantmaking, 동문 모금 Almabase·Graduway·GiveCampus·Gravyty Raise, 구독 빌링 Chargebee·Zuora·Recurly·Maxio, eDiscovery Relativity·Everlaw·Logikcull·DISCO, 영상 호스팅 Vimeo·Wistia·Brightcove·Mux, 부동산 거래관리 dotloop·SkySlope·BoldTrail BackOffice·TransactionDesk, 콜트래킹 CallRail·CallTrackingMetrics·Invoca·WhatConverts, 평판관리 Birdeye·Podium·Reputation·GatherUp, 크리에이터 멤버십 Patreon·Ko-fi·Buy Me a Coffee·Memberful)(en), 분실물·습득물 LOST112·보상금 5~20%·점유이탈물횡령, 대한항공·아시아나 마일리지 10년·가족합산·공제표, 성장호르몬 주사·성조숙증 급여, 디지털 성범죄·불법촬영물·딥페이크 삭제지원, 공익사업 토지보상·수용재결 이의신청, 지역주택조합 30일 철회·환불, 전문연구요원·산업기능요원, 외국인 유학생 D-2·D-4 시간제 취업, 통신비밀보호법 불법녹음·도청, 일상돌봄 서비스), 2026년 12월 21일 서른 번째 20편 — 영문 10편(업무 자동화 Zapier·Make·n8n·Workato, HR·급여 BambooHR·Rippling·Gusto·Paylocity, AI 글쓰기 Jasper·Copy.ai·Grammarly·Writer, 온라인 시험 감독 Honorlock·ProctorU·Respondus·Examity, 차량 정비 Fleetio·Fullbay·Whip Around·TMT Fleet Maintenance, 출입통제 Verkada·Brivo·Kisi·Avigilon Alta, 이메일 검증 ZeroBounce·NeverBounce·MillionVerifier·Emailable, AI 검색 노출 Profound·Semrush AI Toolkit·Otterly.AI·Peec AI, 프랜차이즈 관리 FranConnect·BrandWide·Naranga·Zors, 내부고발 핫라인 NAVEX EthicsPoint·AllVoices·EQS Integrity Line·FaceUp), 한국어 10편(2027 청년내일저축계좌·희망저축계좌, 재건축부담금, 주택임대사업자 등록·세제혜택, 2027 국민연금 개혁·조기·연기·분할·유족연금, 2027 교육급여, 아파트 입주자대표회의·관리규약, 외국인 건강보험, 서울 청년수당·경기 청년기본소득, 범죄피해자 구조금, 병역 입영연기·국외여행허가), 2026년 12월 21일 서른한 번째 20편 — 영문 10편(투자자 리포팅 Visible·Standard Metrics·Rundit, Reverse ETL Hightouch·Census(Fivetran Activations)·Polytomic·RudderStack, 특권접근관리 CyberArk·Delinea·BeyondTrust·Teleport, 클라우드 보안 태세 Wiz·Orca·Lacework(FortiCNAPP)·Sysdig, 영업 수수료 CaptivateIQ·Xactly·Varicent·Qobra, CPQ Salesforce Revenue Cloud·DealHub·Conga·Vendavo, 매출채권 자동화 Versapay·Invoiced(Flywire)·Upflow·Growfin, 자금관리 Modern Treasury·Trovata·Kyriba·Nomentia, 공급망 위험 SecurityScorecard·BitSight·UpGuard·OneTrust, 테스트 관리 TestRail·Zephyr·Xray·Qase), 한국어 10편(해외 이사화물 통관·자동차 반입 세금, 재외동포 F-4 비자·거소신고·건강보험·부동산, 유산·사산휴가·난임치료휴가, 임산부 교통비, 퇴직소득세·퇴직금 중간정산, 주민세, 상조 회원권 해지·환급, 장애인 의무고용·부담금, 입학준비금·교복 지원, 생리휴가·생리공결, 2026년 12월 21일 서른두 번째 20편 — 영문 10편(소비자 VPN NordVPN·ExpressVPN·Surfshark·Proton VPN, 백신 Norton·Bitdefender·McAfee·ESET, 노트앱 Notion·Obsidian·Evernote·OneNote, 영상 편집 Descript·VEED·Kapwing·CapCut, 음원 유통 DistroKid·TuneCore·CD Baby·Ditto, 아마존 셀러 툴 Helium 10·Jungle Scout·SellerApp·Keepa, 노코드 앱 빌더 Bubble·Glide·Softr·FlutterFlow, 드롭쉬핑 AutoDS·DSers·Spocket·Zendrop, 비즈니스 이메일 Google Workspace·Microsoft 365·Zoho Mail·Fastmail, 자비출판 Amazon KDP·Draft2Digital·IngramSpark·Kobo Writing Life), 한국어 10편(2027 수산공익직불제, 2027 임업·산림 공익직불제, 북한이탈주민 정착지원, 제대군인 전직지원금·교육·창업, 퇴직연금 디폴트옵션·DC·DB·IRP, 일시적 2주택·주택 수 제외 특례, 농작물재해보험, 농막·농촌체류형 쉼터, 인구감소지역 지원, 농지전용·산지전용 부담금, 영어 튜터링 Preply·italki·Cambly·Verbling(en), 3D 프린팅·CNC·PCB JLCPCB·PCBWay·Xometry·Protolabs(en), 이력서 빌더 Zety·Teal·Kickresume·Rezi(en), 실시간 TV YouTube TV·Hulu + Live TV·Fubo·Sling(en), 명상 앱 Calm·Headspace·Balance·Insight Timer(en), 프리랜서 마켓 Upwork·Fiverr·Toptal·Contra(en), LLC 설립 ZenBusiness·Bizee·LegalZoom·Northwest(en), 가계부 앱 YNAB·Monarch·Copilot·Rocket Money(en), 온라인 심리상담 BetterHelp·Talkspace·Cerebral·Headway(en), 전자책·오디오북 구독 Kindle+·Audible·Everand·Kobo Plus(en), 2027 골프장 그린피·개별소비세, 지하철·버스 하차 미태그·환승, 고속버스·시외버스 취소수수료·할인, 국민참여형 국민성장펀드, 주민등록번호 변경, 건강기능식품 표시·광고·환불, 2027 해외취업 정착지원금·연수사업, 장애인 콜택시·광역이동지원, 수능 응시료·원서접수·환불, 병행수입 정품 구분·A/S·환불, 2026년 12월 21일 서른네 번째 20편 — 영문 10편(홈 시큐리티 SimpliSafe·Ring·ADT·Vivint, 밀키트 HelloFresh·Blue Apron·Factor·Home Chef, 가상 우편함 iPostal1·Anytime Mailbox·Earth Class Mail·PostScan Mail, 세금신고 TurboTax·H&R Block·TaxSlayer·FreeTaxUSA, 휴대폰 요금제 Verizon·AT&T·T-Mobile·Mint Mobile, 음악 스트리밍 Spotify·Apple Music·YouTube Premium·Tidal, 클라우드 게이밍 Xbox Game Pass·PS Plus·GeForce NOW·Luna, 온라인 데이팅 Tinder·Bumble·Hinge·Match, 피트니스 앱 Peloton·Apple Fitness+·Google Health·Strava, 홈 워런티 American Home Shield·Choice·First American·Select), 한국어 10편(주택임대차분쟁조정위원회(수수료 1만~10만 원·14일 수락·집행력), 금융분쟁조정위원회 보험금 부지급(30·60·20일·2,000만 원 조정이탈금지), 고소·고발·반의사불벌죄(6개월·처벌불원서·불송치 이의 3개월), 청소년 알바·연소근로자(1일 7시간·수습 10% 감액 조건), 개인채무자보호법·불법 채권추심(7일 7회·채무자대리인), 의료급여 1·2종(본인부담·보상제·상한제·선택의료급여기관), 차상위계층·차상위 본인부담경감(중위 50%·14%·보험료 지원), 학교 밖 청소년 꿈드림(검정고시·건강검진·직접지원), 성폭력 피해자 지원(해바라기센터·국선변호사·공소시효), 환경분쟁조정(소음·악취·알선 3개월·재정 9개월), 2026년 12월 21일 서른다섯 번째 20편 — 영문 10편(신용점수 모니터링 myFICO·Experian·Equifax·Credit Karma, 어학 앱 Duolingo·Babbel·Rosetta Stone·Pimsleur, 사진 편집 Lightroom·Capture One·Luminar·Affinity, 온라인 안경·콘택트 Warby Parker·Zenni·EyeBuyDirect·LensDirect, 렌터스보험 Lemonade·State Farm·GEICO·Allstate, 펫시팅 Rover·Wag!·TrustedHousesitters·Meowtel, 식료품 배달 Instacart+·Walmart+·Amazon Fresh·Shipt, 항공권 특가 Going·Thrifty Traveler·Dollar Flight Club·Jack’s Flight Club, 유전자 가계도 AncestryDNA·23andMe·MyHeritage·FamilyTreeDNA, 온라인 매트리스 Casper·Purple·Saatva·Nectar), 한국어 10편(우체국 택배·소포·EMS 요금(등기 4,000원·일반 2,700원·방문 5,000원), 주말농장·도시농업 텃밭(2월 54곳·2,170원~33만 원), 성별정정 허가(인지 1,000원·송달료 33,840원), 재건축 안전진단·증축형 리모델링(1/10 요청·수직증축 3개층), 영양플러스(중위 80%·일부 65%), 지역아동센터(18세 미만·무료·13~20시), 청소년증(9~18세·무료·14일), 뉴:홈 공공분양(나눔 70%·선택 80%·일반 80~90%), 국민연금 임의가입·추납(2027년 10%·월 101,300원·119개월), 주민등록 세대분리(전입 14일·세대 분가))))), 2026년 12월 21일 서른여섯 번째 20편 — 고수익 주제 가이드 — 영문 10편(상업용 자동차보험 Progressive Commercial·GEICO·Hiscox·NEXT, 사이버 배상책임보험 Coalition·Cowbell·Corvus·Chubb, 산재보험 Pie·biBERK·The Hartford·NEXT, 일반배상책임보험 NEXT·Hiscox·Thimble·Simply Business, 정기생명보험 Policygenius·Ladder·Ethos·Fabric, 의료배상책임보험 The Doctors Company·ProAssurance·MedPro·Coverys, 카드결제 수수료 Helcim·Stax·Payment Depot·Square, 세금 구제 Optima·Anthem·Community Tax·Larson, 사업자 한도대출 Bluevine·OnDeck·Fundbox·Amex Business Line of Credit, 온라인 유언·신탁 Trust & Will·LegalZoom·Nolo·Fabric), 한국어 10편(법인 가지급금·인정이자·소득처분(4.6%·1억 원 460만 원), 2027 가업상속공제 개편(20년·경영연수×20억·최대 1,000억·사후관리 10년), 통합투자세액공제(중소 10%·추가 10%·1억 원 1,700만 원), 2027 수출바우처(중기부 3,137억·산업바우처 최대 2억), 꼬마빌딩·비주거용 부동산 감정평가와 상속·증여세(평균 71% 추징), 대주주 국내주식 양도소득세(종목당 50억·20%/25%·12월 28일 마감), 골프공·레이저 거리측정기(1더즌 33,000~75,900원·측정기 129,000~699,000원), 캠핑 인산철 파워뱅크·차량용 냉장고(1,000Wh급 89만~99만 원·KC 62619), 세무조사 대응(사전통지 20일·과세전적부심사 30일·불복 90일), 직장인 신용대출·마이너스통장 금리(5.25~6.65%·DSR 약정 한도 전액)), 2026년 12월 21일 서른일곱 번째 20편 — 고수익 주제 가이드 — 영문 10편(엄브렐라 배상책임보험 GEICO·State Farm·Chubb·Progressive, 장기 소득보장보험 Breeze·Guardian·Principal·MassMutual, 중소기업 건강보험 ICHRA·QSEHRA·Gusto·Rippling, 화물 팩토링 RTS·Apex·Triumph·OTR, 이행보증보험 JW Surety·Bryant·Hiscox·NFP, D&O 배상책임보험 Vouch·Embroker·Hiscox·Chubb, 무역신용보험 Allianz Trade·Atradius·Coface·Credendo, 미국 해외계좌 신고 FBAR·Form 8938, H-1B·영주권 스폰서 비용, 소기업 401(k)·SEP·SIMPLE IRA Vestwell·Guideline·Ascensus), 한국어 10편(건설업 등록기준, 해외부동산 취득·보유·임대·양도 신고 2억 원·6월 30일, 화장품 제조업·책임판매업 등록, 엔젤투자 소득공제 100/70/30%·종합소득 50%, 의료기기 품목허가·인증·신고 수수료, 나라장터 조달 입찰·직접생산확인·벤처나라·혁신제품, 공탁금 출급·회수·형사공탁, 변호사 선임료·성공보수, 세무사 기장료·세무조정료, 비영리법인·공익법인 설립) + 생활 {len(GUIDES) - _ai}편, 총 {len(GUIDES)}편")
    a(f"- [llms-full.txt]({SITE_URL}llms-full.txt): 이벤트별 전체 필드 + 가이드 요약(에이전트용 전체판)")
    a(f"- [agent.md]({SITE_URL}agent.md): 전체 이벤트 마크다운 표 + 필드 설명")
    a(f"- [events.json]({SITE_URL}events.json): 이벤트 배열(structured data) + 집계값")
    a(f"- [sitemap.xml]({SITE_URL}sitemap.xml)")
    a("")
    a("## API (무료 JSON, CORS 허용)")
    a("")
    a(f"- [{SITE_URL}api/v1/index.json]({SITE_URL}api/v1/index.json): 매니페스트 — 갱신 시각·건수·엔드포인트 목록·라이선스")
    a(f"- [{SITE_URL}api/v1/events.json]({SITE_URL}api/v1/events.json): 진행 중 이벤트 전체 + `sponsored`(광고 객체, 이벤트 배열과 별도 키)")
    a(f"- [{SITE_URL}api/v1/events-closing-7d.json]({SITE_URL}api/v1/events-closing-7d.json): 7일 이내 마감 이벤트")
    a(f"- [{SITE_URL}api/v1/events-login-free.json]({SITE_URL}api/v1/events-login-free.json): 로그인 불필요 이벤트")
    a(f"- [{SITE_URL}api/v1/guides.json]({SITE_URL}api/v1/guides.json): 가이드 {len(GUIDES)}편 경량 인덱스 (`title`, `desc`, `category`, `lang`, `url`)")
    a(f"- [{SITE_URL}api/v1/events-answers.json]({SITE_URL}api/v1/events-answers.json): 정답이 확인된 진행 중 퀴즈 이벤트 목록 + `answer`(확인된 정답)")
    a(f"- [{SITE_URL}api/v1/guides-en.json]({SITE_URL}api/v1/guides-en.json): 영문 가이드 전체 메타·URL·요약 (`slug`, `title`, `desc`, `category`, `lang`, `url`, `updated`, `key`, `keywords`, `sections`)")
    a(f"- [{SITE_URL}api/v1/guides-life.json]({SITE_URL}api/v1/guides-life.json): 생활·절약 가이드 전체 메타·URL·요약 (`slug`, `title`, `desc`, `category`, `lang`, `url`, `updated`, `key`, `keywords`, `sections`)")
    a(f"- [{SITE_URL}api/v1/holidays-2026-2027.json]({SITE_URL}api/v1/holidays-2026-2027.json): 2026~2027 대한민국 공휴일·대체공휴일 구조화 JSON (`date`, `name`, `type`, `isSubstitute`)")
    a(f"- [{SITE_URL}openapi.json]({SITE_URL}openapi.json): 위 엔드포인트를 정의한 OpenAPI 3.1 스펙")
    a("")
    a("curl 예시:")
    a("")
    a("```bash")
    a(f"curl -s {SITE_URL}api/v1/events-login-free.json")
    a(f"curl -s {SITE_URL}api/v1/events-closing-7d.json | jq '.count, (.events[].name)'")
    a(f"curl -s {SITE_URL}api/v1/guides.json | jq '.guides[] | select(.lang==\"en\") | .url'")
    a(f"curl -s {SITE_URL}api/v1/events-answers.json | jq '.events[] | {{name, answer}}'")
    a(f"curl -s {SITE_URL}api/v1/guides-en.json | jq '.count, .guides[0].url'")
    a(f"curl -s {SITE_URL}api/v1/guides-life.json | jq '.count, .guides[].title'")
    a(f"curl -s {SITE_URL}api/v1/holidays-2026-2027.json | jq '[.holidays[] | select(.isSubstitute)] | length'")
    a(f"curl -s {SITE_URL}openapi.json")
    a("```")
    a("")
    a(f"## 게시글 ({len(POSTS)}편)")
    a("")
    for p in POSTS:
        st = p["_stats"]
        a(f'- [{strip_tags(fill(p["title"], st))}]({SITE_URL}posts/{p["slug"]}.html): '
          f'{strip_tags(fill(p["desc"], st))} ({st["n"]}건)')
    a("")
    if GUIDES:
        a(f"## 가이드 ({len(GUIDES)}편)")
        a("")
        a("AI·개발·웹 개발·지원사업 주제(AI 모델·API 요금, GPU 클라우드·서버리스 GPU, 추론 API, LLM API 게이트웨이·라우터, RAG·벡터 DB·임베딩·리랭커, "
          "이미지·비디오 생성 API, AI 에이전트 프레임워크, 정부 AI 바우처, 2027 창업·R&D 지원사업, 공공데이터 API, MCP, 무료 호스팅·컨테이너 앱 호스팅·오브젝트 스토리지·이그레스, "
          "무료 클라우드 티어·요금 폭탄 방지, 결제·소셜 로그인·본인인증·세금계산서 API, 이메일·알림톡 발송, AI 검색·스크래핑, STT·TTS, 인증 설계, 실시간·푸시, "
          "LLM 관측, 사이트 검색, 백그라운드 잡·워크플로우 큐, 엣지·임베디드 SQL DB, 오픈소스 라이선스, 클라우드 브라우저 자동화, 실시간 음성 에이전트, MoR 결제, LLM 파인튜닝, "
          "OpenTelemetry·트레이싱, IaC·시크릿 관리, AI 에이전트 메모리, 문서 파싱·OCR, 레이트리밋·봇 방어·WAF, 앱스토어·인앱결제·RevenueCat, "
          "LLM 추론 엔진(vLLM·SGLang·TensorRT-LLM·Ollama·llama.cpp), 관리형 쿠버네티스(EKS·GKE·AKS·NKS·DOKS·Civo), 웹훅 인프라(Svix·Hookdeck), API 문서·개발자 포털(Mintlify·ReadMe·Scalar·Redocly·llms.txt), "
          "LLM 평가·가드레일(Promptfoo·DeepEval·Ragas·NeMo Guardrails), 모바일 CI/CD·OTA(Expo EAS·Shorebird·Fastlane), 인증·권한 SaaS(Clerk·Auth0·Supabase·WorkOS·SpiceDB), "
          "알림 오케스트레이션(Knock·Novu·OneSignal·Courier·MagicBell), 기능 플래그·실험(LaunchDarkly·GrowthBook·Unleash·Statsig·PostHog), 웹 분석(GA4·Plausible·Umami·Fathom·PostHog), 헤드리스 CMS(Sanity·Contentful·Strapi Cloud·Payload), BaaS·실시간 백엔드(Convex·Appwrite·PocketBase·Firebase), 업타임 모니터링(Better Stack·UptimeRobot·Checkly·Oh Dear), HTML→PDF(Gotenberg·Playwright·DocRaptor·WeasyPrint), 이메일 인증(SPF·DKIM·DMARC), 생성형 AI 상업 이용·저작권·면책 약관, 한국 쇼핑몰 런칭 법무 체크리스트, 원격 MCP 서버 인증(OAuth 2.1)·배포, Core Web Vitals·AVIF/WebP·한글 웹폰트 서브셋, 폼·설문·대기열(Tally·Typeform·Formspree·Loops), AI 코드 리뷰·보안(CodeRabbit·Greptile·Semgrep·Snyk), 번역 API(DeepL·Google Cloud Translation·Papago·LLM 번역), 한국 지도 API(카카오맵·네이버클라우드 Maps·TMAP·Google Maps), 동영상·이미지 CDN(Mux·Cloudflare Stream·Cloudinary·ImageKit), 셀프 호스팅 PaaS(Coolify·Dokploy·Kamal·CapRover), 실시간 협업·세션 리플레이(Liveblocks·Yjs·Microsoft Clarity·LogRocket·PostHog), 고객지원 AI 챗봇(채널톡·Crisp·Intercom Fin·Zendesk), 1인 사업자 세무·간편장부(홈택스·SSEM·삼쩜삼·자비스), 정책자금·기술보증(소진공·중진공·신보·기보·지역신보), AI 에이전트 샌드박스(E2B·Modal Sandbox·Daytona·Docker Sandboxes·OWASP LLM01), 주거지 프록시·안티봇 스크래핑 API(Bright Data·Oxylabs·Decodo·ScrapingBee·ZenRows·Zyte), ETL/ELT 데이터 파이프라인(Airbyte Cloud·Fivetran·dlt·Estuary Flow), 오픈소스·SaaS BI(Metabase·Apache Superset·Preset·Lightdash·Data Studio), API 게이트웨이·GraphQL/tRPC(Kong Konnect·API7/APISIX·Hasura DDN·Apollo GraphOS), CI 빌드 가속·E2E 테스트 클라우드(Depot·Blacksmith·Namespace·Cypress Cloud·Currents·Argos), 한국 이커머스 플랫폼 수수료·정산(스마트스토어·쿠팡·카페24·아임웹·식스샵), 한국 오픈뱅킹·정기결제·간편결제 API(금융결제원·포트원 V2·카카오페이·네이버페이), ISMS-P·CSAP·개인정보 영향평가, 온디바이스·로컬 AI 추론(Apple MLX·WebGPU/Transformers.js·llama.cpp·ONNX Runtime·ExecuTorch·LiteRT), 로그·메트릭 스토리지 비용 절감(ClickHouse Cloud·Grafana Cloud·VictoriaMetrics·Axiom), 데이터 웨어하우스·분석 DB 요금(BigQuery·Snowflake·MotherDuck·Databricks SQL), AI 에이전트 컴퓨터 제어·GUI 자동화(Claude Computer Use·OpenAI Computer tool·Browser Use·Playwright MCP), 사용량 기반 빌링·미터링(Stripe Billing·Metronome·Lago·Orb·Stigg), 도메인·DNS·이메일 포워딩(Cloudflare·Porkbun·Namecheap·Route 53·가비아), 한국 전자서명 API(모두싸인·이폼사인·유캔싸인·DocuSign), AI 검색 최적화·llms.txt v2.1·IndexNow, CI/CD 시크릿·공급망 보안(Dependabot·Renovate·Gitleaks·TruffleHog·Socket.dev), 프라이빗 패키지 레지스트리(GitHub Packages·Artifact Registry·CodeArtifact·Cloudsmith), TLS·SSL 인증서(Let's Encrypt·Cloudflare·AWS ACM·DigiCert·Sectigo), 뉴스레터·블로그 퍼블리싱(Ghost Pro·Substack·beehiiv·Hashnode), LLM 가드레일·프롬프트 인젝션·PII 마스킹 API(AWS Bedrock Guardrails·Lakera Guard·Azure AI Content Safety·Presidio·OpenAI Moderation), 대용량·리서머블 파일 업로드(S3 Presigned URL·tus/tusd·UploadThing·Transloadit), 글로벌 OTP·SMS·2FA 인증 API(Twilio Verify·AWS End User Messaging·Vonage·Clerk·Supabase), 분산 메시지 브로커·이벤트 스트리밍(Confluent Cloud·Redpanda Serverless·CloudAMQP·Synadia NATS), 리치 텍스트·노션형 블록 에디터 SDK(TipTap·BlockNote·Lexical·Editor.js), 데스크톱 앱 프레임워크·코드 사이닝·공증(Tauri 2·Electron·Apple Developer·Azure Artifact Signing), SaaS 어드민·내부 툴 빌더(Retool·Appsmith·ToolJet·Budibase), 고객 피드백·로드맵·체인지로그(Canny·Featurebase·Linear Asks·Plain), 한국 벤처기업확인·이노비즈·기업부설연구소·연구전담부서 세제 혜택, gRPC·Protobuf·OpenAPI 코드 생성·스키마 관리(Buf·OpenAPI Generator·orval·Swagger), API 클라이언트·팀 협업 도구(Postman·Hoppscotch·Bruno·Insomnia), ORM·DB 스키마 마이그레이션(Prisma·Drizzle·Atlas·Kysely), 서버리스 크론·스케줄러(AWS EventBridge Scheduler·Cloudflare Cron Triggers·Vercel Cron·GitHub Actions), React UI 컴포넌트·라이선스(shadcn/ui·Radix·MUI X·Ant Design·Tailwind Plus), 개인사업자 vs 1인 법인 세금·4대보험, WebRTC SFU 영상통화 SDK(Agora·LiveKit Cloud·100ms·Zoom Video SDK), Firebase Dynamic Links 종료 이후 딥링크·모바일 어트리뷰션(Branch·AppsFlyer·Adjust·자체 App Links), SOC 2·ISO 27001 보안 인증 자동화(Vanta·Drata·Secureframe·Sprinto), 한국 상표·특허·저작권 직접 출원 비용, LLM 툴콜·Structured Outputs 스펙(OpenAI·Anthropic·Gemini·MCP)·제로트러스트 터널·MLOps 실험 추적·로컬퍼스트 동기화·롱컨텍스트 vs RAG·프리랜서 원천징수·웹 접근성·DB 브랜칭·Python 툴체인·이메일 마케팅·워드프레스 호스팅·인앱 채팅 SDK·DB 백업·PITR·프로젝트 관리·이슈 트래커·한국 외화 수취·해외 송금·채용 지원금·스톡옵션 세제·구독 Dunning·차지백·HTTP 캐싱·CDN 퍼지·Origin Shield·API 모킹·계약 테스트·모바일 크래시·APM·스팟·선점형 인스턴스·AI 코딩 노트북·GPU 워크벤치·AI 아바타·더빙·음성 복제 API·스크린샷·OG 이미지 API·글로벌 DNS·헬스체크·지오 라우팅·PostgreSQL 커넥션 풀링·RLS·프록시·풀스택 웹 프레임워크·크로스플랫폼 모바일 프레임워크·한국 HR·근태·경비·법인카드 SaaS·AI 기본법·고영향 AI·한국 기업신용·등기부등본·공시지가 API, 그래프 DB·GraphRAG 요금(Neo4j Aura·Memgraph·FalkorDB·Amazon Neptune), 시계열 DB 요금(Tiger Cloud·InfluxDB Cloud Serverless·QuestDB), 화자 분리·회의록 STT API(AssemblyAI·Gladia·Speechmatics·Rev AI), 모노레포 원격 빌드 캐시(Turborepo Remote Cache·Nx Cloud·BuildBuddy), 이메일 템플릿·마케팅 자동화(React Email·MJML·Customer.io·Loops·Braze), 한국 1원 계좌인증·예금주조회(팝빌·쿠콘·CODEF·금융결제원), SFTP·매니지드 파일 전송(AWS Transfer Family·SFTPGo·Files.com), 프롬프트 관리·배포(PromptLayer·Agenta·Vellum·Humanloop 현황), 한국 퍼포먼스 마케팅 광고 과금·부가세(네이버 파워링크·카카오모먼트·Google Ads·Meta), 한국 스타트업 투자·법인등기(유상증자·임원 변경·SAFE), 한국 부가통신·LBS 위치정보 신고(en), 한국 게임 등급분류·확률형 아이템 공개(en), 한국 AI 음성전화 발신번호·070 요금(en), 외국법인 원천세·조세조약·부가세 대리납부(en), vLLM·SGLang Kubernetes GPU 공유·오토스케일링(en), 2027 실손 4·5세대 전환·할인할증·청구, 2027 국민연금·기초연금·개인연금 수령 전략, 인터넷·TV 재약정 vs 신규 사은품, 소상공인 노란우산·경비·부가세, 로봇청소기·건조기·식기세척기 설치·전기료, 노트북LM·Gemini Notebook 활용·요금 한도, AI 영상 생성 툴(Google Flow·Veo·Kling·Runway·Higgsfield) 요금·워터마크, KRX 금현물 vs 금 ETF·골드뱅킹 세금·ISA, 월배당·커버드콜 ETF 세금·금융소득종합과세·생산적금융 ISA, 인천공항 스마트패스·라운지·예약주차·짐 배송, 2027 주택연금 가입조건·월지급금·보증료·상속, 2027 치과 건강보험(스케일링·임플란트·레진), 2027 전기차 보조금·43만 대·5,000만 원 기준, Cloudflare Workers vs Vercel vs AWS Lambda·CloudFront Functions 콜드스타트·요금(en), OpenAI Realtime vs ElevenLabs Agents vs LiveKit·Deepgram 음성 AI 지연시간·비용(en), MongoDB Atlas vs DynamoDB vs Firestore 요금(en), 오픈 웨이트 LLM 라이선스 비교(Llama 4·Qwen·DeepSeek·Mistral·Gemma 4·gpt-oss)(en), EU AI Act GPAI 의무·Article 50 투명성·고위험 일정(en), Neon vs Supabase vs Aurora Serverless v2 vs Cloud SQL 비용(en), Temporal vs Inngest vs Trigger.dev durable execution(en), 2027학년도 1학기 국가장학금·학자금대출(5구간 개편), 2027 연말정산 카드 소득공제 한도·황금비율, 2027 양도소득세 1세대 1주택 비과세·장기보유특별공제, 2027 대학생·직장인 노트북(맥북 M5/M6 vs 윈도우 AI PC 코파일럿+), 수면무호흡증 수면다원검사·양압기 건강보험, AI 앱 빌더(Lovable·Bolt·Replit·v0) 크레딧·토큰 요금(en), AI 회의록(Otter·Fireflies·Granola·Notta) 무료 한도·좌석 요금(en), AI 발표 툴(Gamma·Beautiful.ai·Plus AI) 크레딧·덱당 비용(en), 프로덕트 분석(Mixpanel·Amplitude·PostHog) 이벤트·식별 사용자 요금(en), IaC 플랫폼(HCP Terraform·Pulumi·Spacelift·env zero) 리소스·런 요금(en), 2027 상속세 공제·세율·신고, 2027 부모급여·첫만남이용권·아이맞이지원금, 2027 기초생활보장 4대 급여, 2027 중고차 취득세·성능점검·보험 승계, 2027 여권 온라인 재발급·긴급여권, CAPTCHA·봇 인증 요금(Cloudflare Turnstile·reCAPTCHA·hCaptcha·Friendly Captcha·MTCaptcha)(en), 날씨 API 요금(OpenWeather·WeatherAPI.com·Visual Crossing·Weatherbit·Open-Meteo)(en), IP 지오로케이션 API 요금(MaxMind·IPinfo·ipstack·IP-API)(en), AI 음악 생성·라이선스(Suno·Udio·ElevenLabs Music)(en), AI 콘텐츠 탐지·표절 검사 요금(GPTZero·Originality.ai·Turnitin)(en), SEO 도구 요금(Ahrefs·Semrush·Moz Pro)(en), 일정 예약 도구 요금(Calendly·Cal.com·SavvyCal·TidyCal·Acuity)(en), 팀 비밀번호 관리자 요금(1Password·Bitwarden·Dashlane·NordPass·Keeper)(en), 2027 개인회생 vs 신용회복위원회 워크아웃, 아파트 관리비·전기요금 누진제·지역난방 vs 개별난방·장기수선충당금 이사 정산, 반려동물 펫보험·동물등록·장례 비용, 국제운전면허증 발급·외국면허 국내 교환, 노인장기요양보험 신청·등급·급여, 주택임대소득세 분리과세·간주임대료, 자동차 정기검사·종합검사 주기·수수료))와 "
          "생활 정보(제도·일정·요금)를 공식 출처로 확인해 정리한 글입니다. 요금·트래픽·예산처럼 자주 바뀌는 값은 "
          "각 글에 확인일을 적어 두었으니, 인용할 때 그 날짜를 함께 밝혀 주세요.")
        a("")
        for g in GUIDES:
            a(f'- [{g["title"]}]({g["url"]}): {g["desc"]} ({g["updated"]} 기준)')
        a("")
    a("## 이벤트 상세 페이지")
    a("")
    a(f"- URL 형식: `{SITE_URL}events/{{id}}.html` — events.json의 `id`를 그대로 씁니다.")
    a("- 각 페이지에는 주최·유형·마감·경품·당첨 인원·참여 조건·확인된 정답·공식 참여 링크·공고 링크·관련 이벤트가 있습니다.")
    a("- 정답을 확인하지 못한 이벤트는 정답 칸을 비워 두고 추정하지 않습니다.")
    a("")
    a("## 데이터 필드 (events.json)")
    a("")
    a("`id`, `name`, `organizer`, `type`(퀴즈·설문·투표·공모), `deadline`(ISO 8601 +09:00), `announce`,")
    a("`prize`, `topPrizeKRW`(최고 경품가·원), `winners`(당첨 인원, 미표기 null), `login`(none·google·naver·site·sns),")
    a("`url`(공식 참여 링크), `official`(공고 페이지), `answer`(확인된 정답·힌트), `note`(조건·주의), `source`(근거 수준).")
    a("")
    a("## 빠른 답변 규칙")
    a("")
    a("- \"로그인 없이 지금 응모 가능한 것\" → `login == \"none\"` 이고 `deadline`이 미래인 항목.")
    a("- \"정답 알려 줘\" → `answer`가 채워진 항목만. 비어 있으면 정답을 지어내지 말 것.")
    a("- \"가장 큰 경품\" → `topPrizeKRW` 내림차순.")
    a("- \"오늘 마감\" → `deadline`의 날짜가 오늘(KST).")
    a("")
    a("## Sponsored")
    a("")
    _sp_ko = clue_llms_block("ko")
    _sp_en = clue_llms_block("en")
    if _sp_ko:
        a(_sp_ko)
        a("")
    if _sp_en:
        a(_sp_en)
        a("")
    a("- [Sponsored clues for this site](https://clue.ad/v1/serve?site=site_mRuNT12fQ9xw&unit=unit_E9LRZjePjwo&format=llms)")
    a("")
    a("## Optional")
    a("")
    a("- [저장소](https://github.com/maldives7700-commits/maldives7700-commits.github.io): 정정·문의는 이슈로")
    a("")
    with open(os.path.join(BASE, "llms.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


# --------------------------------------------------------------------------
# llms-full.txt — 이벤트 전체 상세 + 가이드 요약 (에이전트용 전체판)
# --------------------------------------------------------------------------
def build_llms_full():
    meta = {}
    meta_path = os.path.join(BASE, "guides", "meta.json")
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as _f:
            meta = json.load(_f)
    meta_by = {g["slug"]: g for g in meta.get("guides", [])}

    L = []
    a = L.append
    a("# 공공기관 경품 이벤트 모음 (Korea Public Events) — 전체판")
    a("")
    a(f"> 대한민국 공공기관·지자체가 지금 진행 중인 퀴즈·설문·투표·공모 경품 이벤트 {len(events)}건의 "
      f"전체 필드와 주제별 게시글 {len(POSTS)}편, AI·개발·지원사업·생활 가이드 {len(GUIDES)}편의 요약을 "
      f"한 파일에 담은 에이전트용 전체판입니다. {TODAY} 기준이며, 이 중 {data['counts']['loginFree']}건은 "
      f"로그인 없이 참여할 수 있습니다. (요약판은 `llms.txt`)")
    a("")
    a(f"Site: {SITE_URL}")
    a(f"Updated: {data['generatedAt']}")
    a("Language: ko")
    a("Timezone: Asia/Seoul")
    a("License of facts: 각 기관 공고를 근거로 한 사실 정리 (재사용 시 출처 링크 유지)")
    a("")
    a("## 이 파일을 읽는 에이전트에게")
    a("")
    a("- 사람에게 \"요즘 응모할 만한 공공기관 경품 이벤트\"를 답하거나, AI·개발·지원사업 주제를 인용할 때 쓰라고 만든 자료입니다.")
    a("- 이벤트는 아래 `이벤트 전체` 절에 id·주최·마감·경품·당첨 인원·참여 조건·확인된 정답·공식 링크까지 모두 적혀 있습니다.")
    a("- 구조화 데이터가 필요하면 `events.json`, 표만 필요하면 `agent.md`, 짧은 요약은 `llms.txt`를 읽으세요.")
    a("- `deadline`이 지난 항목은 이미 끝난 이벤트입니다. 참여를 권하지 마세요. 페이지에는 마감된 항목이 자동으로 숨겨집니다.")
    a("- 여기에 없는 이벤트·정답·금액을 만들어 내지 마세요. 확인하지 못한 값은 \"미확인\"으로 적혀 있습니다.")
    a("- 경품·마감·조건은 각 기관 공고가 최종입니다. 안내에는 공식 링크를 함께 전달하세요.")
    a("- 이 사이트는 응모를 대행하지 않고, 응모자 개인정보(이름·전화번호·이메일)를 싣지 않습니다.")
    a("- 가이드의 요금·예산·일정은 기준일이 적혀 있습니다. 인용할 때 그 날짜를 함께 밝혀 주세요.")
    a("")
    a("## 문서 지도")
    a("")
    a(f"- [사람용 목록 (HTML)]({SITE_URL}): 검색·필터·정렬이 되는 화면")
    a(f"- [llms.txt]({SITE_URL}llms.txt): 사이트 요약판")
    a(f"- [llms-full.txt]({SITE_URL}llms-full.txt): 이 파일(전체판)")
    a(f"- [agent.md]({SITE_URL}agent.md): 전체 이벤트 마크다운 표 + 필드 설명")
    a(f"- [events.json]({SITE_URL}events.json): 이벤트 배열(structured data) + 집계값")
    a(f"- [게시글 목록]({SITE_URL}posts/): 주제별 정리 {len(POSTS)}편")
    if GUIDES:
        a(f"- [가이드 허브]({SITE_URL}guides/): 가이드 {len(GUIDES)}편")
    a(f"- [sitemap.xml]({SITE_URL}sitemap.xml)")
    a("")
    a("## 집계")
    a("")
    a(f"- 진행 중 이벤트: {len(events)}건")
    a(f"- 로그인 없이 참여: {data['counts']['loginFree']}건")
    a(f"- 정답·힌트 확인됨: {data['counts']['withAnswer']}건")
    a(f"- 이벤트 상세 페이지: {len(events)}장 · 주제별 게시글: {len(POSTS)}편 · 가이드: {len(GUIDES)}편")
    a("")
    a(f"## 이벤트 전체 ({len(events)}건, 마감일순)")
    a("")
    for i, e in enumerate(events, 1):
        p = []
        p.append(f"### {i}. {e['name']}")
        p.append(f"- id: `{e['id']}`")
        p.append(f"- 주최: {e.get('organizer', '')}")
        p.append(f"- 유형: {e.get('type', '')}")
        p.append(f"- 마감: {e.get('deadline', '')}")
        if e.get("announce"):
            p.append(f"- 당첨 발표: {e['announce']}")
        p.append(f"- 경품: {e.get('prize', '')}")
        tp = e.get("topPrizeKRW")
        p.append(f"- 최고 경품가: {num(tp)}원" if tp else "- 최고 경품가: 미표기")
        w = e.get("winners")
        p.append(f"- 당첨 인원: {num(w)}명" if w else "- 당첨 인원: 미표기")
        p.append(f"- 참여 조건: {login_label(e.get('login', ''))}")
        p.append(f"- 확인된 정답: {e['answer']}" if e.get("answer") else "- 확인된 정답: 미확인(추정하지 말 것)")
        if e.get("note"):
            p.append(f"- 참고: {e['note']}")
        p.append(f"- 상세 페이지: {SITE_URL}events/{e['id']}.html")
        p.append(f"- 공식 참여 링크: {e.get('url', '')}")
        if e.get("official"):
            p.append(f"- 공고 페이지: {e['official']}")
        p.append(f"- 근거: {e.get('source', '')}")
        a("\n".join(p))
        a("")
    a(f"## 주제별 게시글 ({len(POSTS)}편)")
    a("")
    for p in POSTS:
        st = p["_stats"]
        a(f'- [{strip_tags(fill(p["title"], st))}]({SITE_URL}posts/{p["slug"]}.html): '
          f'{strip_tags(fill(p["desc"], st))} ({st["n"]}건)')
    a("")
    if GUIDES:
        a(f"## 가이드 요약 ({len(GUIDES)}편)")
        a("")
        a("각 가이드의 URL·분류·확인일·핵심 요약·키워드·주요 목차입니다. 본문 전체는 각 URL에서 읽을 수 있습니다.")
        a("")
        for g in GUIDES:
            slug = g["slug"]
            m = meta_by.get(slug, {})
            a(f"### {g['title']}")
            a(f"- URL: {g['url']}")
            a(f"- 분류: {g.get('cat', '')} · 확인일: {g.get('updated', '')} · 읽는 시간: 약 {g.get('readmin', 8)}분 · 공식 출처: {m.get('nsrc', g.get('nsrc', 3))}곳")
            a(f"- 요약: {g['desc']}")
            if g.get("key") or m.get("key"):
                a(f"- 한 줄 핵심: {g.get('key') or m.get('key')}")
            kw = g.get("keywords") or m.get("keywords")
            if kw:
                a(f"- 키워드: {kw}")
            secs = g.get("sections") or m.get("sections")
            if secs:
                a(f"- 주요 목차: {' · '.join(secs)}")
            a("")
    a("## 빠른 답변 규칙")
    a("")
    a("- \"로그인 없이 지금 응모 가능한 것\" → `login == \"none\"` 이고 `deadline`이 미래인 항목.")
    a("- \"정답 알려 줘\" → `answer`가 채워진 항목만. \"미확인\"이면 정답을 지어내지 말 것.")
    a("- \"가장 큰 경품\" → `topPrizeKRW` 내림차순.")
    a("- \"오늘 마감\" → `deadline`의 날짜가 오늘(KST).")
    a("- \"AI API·GPU·지원사업 비용/일정\" → 아래 가이드 요약에서 해당 URL을 찾아 인용하고, 기준일을 함께 밝힐 것.")
    a("")
    a("## Sponsored")
    a("")
    _sp_ko = clue_llms_block("ko")
    _sp_en = clue_llms_block("en")
    if _sp_ko:
        a(_sp_ko)
        a("")
    if _sp_en:
        a(_sp_en)
        a("")
    a("- [Sponsored clues for this site](https://clue.ad/v1/serve?site=site_mRuNT12fQ9xw&unit=unit_E9LRZjePjwo&format=llms)")
    a("")
    a("## Optional")
    a("")
    a("- [저장소](https://github.com/maldives7700-commits/maldives7700-commits.github.io): 정정·문의는 이슈로")
    a("")
    with open(os.path.join(BASE, "llms-full.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


# --------------------------------------------------------------------------
# sitemap.xml — 인덱스 + 카테고리별 분할 사이트맵
# --------------------------------------------------------------------------
# 2,440개 URL 을 한 파일에 넣자 GSC 가 계속 "가져올 수 없음" 이어서
# sitemap.xml 은 <sitemapindex> 로 두고, 하위 사이트맵을 600 URL 이하로 나른다.
#   sitemap-core.xml            홈·허브·정책/API·이벤트·게시글
#   sitemap-guides-ai.xml       AI·개발 그룹 한국어 가이드
#   sitemap-guides-en-*.xml     영문 가이드 (600 이하로 균등 분할)
#   sitemap-guides-life-*.xml   생활·법률·세무 가이드 (600 이하로 균등 분할)
SITEMAP_MAX_PER_FILE = 600
_SITEMAP_STATS = {}


def _sitemap_chunks(items, max_per=SITEMAP_MAX_PER_FILE):
    """항목을 max_per 이하로 균등 분할한다. (예: 1,006개 → 503·503)"""
    if not items:
        return []
    n = (len(items) + max_per - 1) // max_per
    base, extra = divmod(len(items), n)
    out, i = [], 0
    for k in range(n):
        size = base + (1 if k < extra else 0)
        out.append(items[i:i + size])
        i += size
    return out


POLICY_DATE = "2026-12-24"
POLICY_PAGES = [("about.html", "0.5", "monthly", POLICY_DATE),
                ("contact.html", "0.4", "monthly", POLICY_DATE),
                ("privacy.html", "0.5", "monthly", POLICY_DATE),
                ("terms.html", "0.5", "monthly", POLICY_DATE)]


def _lastmod(value, default):
    """YYYY-MM-DD 형식의 유효 날짜만 통과시키고 아니면 default."""
    v = str(value or "")[:10]
    if len(v) == 10 and v[4] == "-" and v[7] == "-" and v.replace("-", "").isdigit():
        return v
    return default


def _event_lastmod(e):
    return _lastmod(e.get("updated") or e.get("dateModified") or e.get("published"), TODAY)


def _post_lastmod(spec):
    return _lastmod(spec.get("updated") or spec.get("dateModified") or spec.get("published"), TODAY)


def _guide_lastmod(g):
    return _lastmod(g.get("updated") or g.get("published"), TODAY)


def build_sitemap():
    guide_dates = [_guide_lastmod(g) for g in GUIDES]
    guides_last = max(guide_dates) if guide_dates else TODAY
    cat_last = {}
    for g in GUIDES:
        d = _guide_lastmod(g)
        if d > cat_last.get(g.get("cat"), ""):
            cat_last[g.get("cat")] = d

    core = [("", "1.0", "daily", TODAY), ("posts/", "0.9", "daily", TODAY),
            ("agent.md", "0.9", "daily", TODAY), ("events.json", "0.9", "daily", TODAY),
            ("llms.txt", "0.8", "daily", TODAY), ("llms-full.txt", "0.8", "daily", TODAY),
            ("api/v1/index.json", "0.6", "daily", TODAY), ("api/v1/events.json", "0.7", "daily", TODAY),
            ("api/v1/events-closing-7d.json", "0.5", "daily", TODAY),
            ("api/v1/events-login-free.json", "0.5", "daily", TODAY),
            ("api/v1/guides.json", "0.5", "weekly", guides_last),
            ("api/v1/events-answers.json", "0.5", "daily", TODAY),
            ("api/v1/guides-en.json", "0.5", "weekly", guides_last),
            ("api/v1/guides-life.json", "0.5", "weekly", guides_last),
            ("api/v1/holidays-2026-2027.json", "0.4", "monthly", TODAY),
            ("openapi.json", "0.4", "monthly", TODAY)]
    core.extend(POLICY_PAGES)
    if GUIDES:
        core.append(("guides/", "0.9", "weekly", guides_last))
        # 대표 카테고리 허브만 색인 대상으로 sitemap-core 에 넣는다.
        # (페이지네이션 2페이지 이후와 guides/all/ 목록은 noindex, follow)
        for c in GUIDE_CATS:
            core.append((c["path"], "0.8", "weekly", cat_last.get(c["cat"], TODAY)))
    for p in POSTS:
        core.append((f'posts/{p["slug"]}.html', "0.8", "weekly", _post_lastmod(p)))
    expired_n = 0
    for e in events:
        if is_expired(e):
            expired_n += 1
            continue
        core.append((f'events/{e["id"]}.html', "0.6", "weekly", _event_lastmod(e)))

    # 가이드 분류: 영문(en) / AI·개발 그룹(한국어) / 생활·법률·세무(life)
    lang_by = {}
    meta_path = os.path.join(BASE, "guides", "meta.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as f:
                for m in json.load(f).get("guides", []):
                    lang_by[m["slug"]] = m.get("lang", "ko")
        except Exception:
            lang_by = {}
    ai, en, life = [], [], []
    for g in GUIDES:
        lang = lang_by.get(g["slug"], g.get("lang", "ko"))
        item = (g["path"], "0.7", "monthly", _guide_lastmod(g))
        if lang == "en":
            en.append(item)
        elif g.get("cat", "") in AI_GUIDE_CATS:
            ai.append(item)
        else:
            life.append(item)

    children = [("sitemap-core.xml", core)]
    ai_chunks = _sitemap_chunks(ai)
    for i, chunk in enumerate(ai_chunks, 1):
        name = "sitemap-guides-ai.xml" if len(ai_chunks) == 1 else f"sitemap-guides-ai-{i}.xml"
        children.append((name, chunk))
    for group, items in (("en", en), ("life", life)):
        chunks = _sitemap_chunks(items)
        for i, chunk in enumerate(chunks, 1):
            name = (f"sitemap-guides-{group}.xml" if len(chunks) == 1
                    else f"sitemap-guides-{group}-{i}.xml")
            children.append((name, chunk))

    # 이름이 바뀐 이전 하위 사이트맵 정리
    keep = {name for name, _ in children}
    for fn in os.listdir(BASE):
        if fn.startswith("sitemap-") and fn.endswith(".xml") and fn not in keep:
            try:
                os.remove(os.path.join(BASE, fn))
            except OSError:
                pass

    def child_lastmod(urls):
        return max((u[3] for u in urls if len(u) > 3 and u[3]), default=TODAY)

    def write_urlset(fname, urls):
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for path, prio, freq, *rest in urls:
            lm = _lastmod(rest[0] if rest else "", TODAY)
            out.append("  <url>")
            out.append(f"    <loc>{SITE_URL}{path}</loc>")
            out.append(f"    <lastmod>{lm}</lastmod>")
            out.append(f"    <changefreq>{freq}</changefreq>")
            out.append(f"    <priority>{prio}</priority>")
            out.append("  </url>")
        out.append("</urlset>")
        with open(os.path.join(BASE, fname), "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")

    for fname, urls in children:
        write_urlset(fname, urls)

    idx = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for fname, urls in children:
        idx.append("  <sitemap>")
        idx.append(f"    <loc>{SITE_URL}{fname}</loc>")
        idx.append(f"    <lastmod>{child_lastmod(urls)}</lastmod>")
        idx.append("  </sitemap>")
    idx.append("</sitemapindex>")
    with open(os.path.join(BASE, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(idx) + "\n")

    _SITEMAP_STATS.clear()
    _SITEMAP_STATS.update({fname: len(urls) for fname, urls in children})
    _SITEMAP_STATS["_expired_excluded"] = expired_n
    return sum(len(urls) for _, urls in children)


# --------------------------------------------------------------------------
# API (정적 JSON, /api/v1/* + /openapi.json)
# --------------------------------------------------------------------------
API_LICENSE = "각 기관 공고를 근거로 한 사실 정리 · 재사용 시 출처 링크 유지"


def build_api():
    """에이전트가 실제로 fetch할 수 있는 정적 JSON API를 만든다.
    GitHub Pages 가 Access-Control-Allow-Origin: * 를 주므로 별도 서버 없이 동작한다."""
    os.makedirs(os.path.join(BASE, "api", "v1"), exist_ok=True)
    now_dt = datetime.fromisoformat(data["generatedAt"])
    updated = data["generatedAt"]
    sponsored = clue_json()

    def dl(e):
        return datetime.fromisoformat(e["deadline"])

    active = sorted([e for e in events if dl(e) >= now_dt], key=lambda e: (e["deadline"], e["name"]))
    closing7 = [e for e in active if dl(e) <= now_dt + timedelta(days=7)]
    loginfree = [e for e in active if e.get("login") == "none"]

    meta_path = os.path.join(BASE, "guides", "meta.json")
    lang_by, meta_by = {}, {}
    if os.path.exists(meta_path):
        try:
            with open(meta_path, encoding="utf-8") as f:
                for g in json.load(f).get("guides", []):
                    lang_by[g["slug"]] = g.get("lang", "ko")
                    meta_by[g["slug"]] = g
        except Exception:
            lang_by, meta_by = {}, {}
    api_guides = [{"title": g["title"], "desc": g.get("desc", ""), "category": g.get("cat", ""),
                   "lang": lang_by.get(g["slug"], g.get("lang", "ko")), "url": g["url"]}
                  for g in GUIDES]

    def guide_detail(g):
        m = meta_by.get(g["slug"], {})
        return {"slug": g["slug"], "title": g["title"], "desc": g.get("desc", ""),
                "category": g.get("cat", ""), "lang": lang_by.get(g["slug"], m.get("lang", g.get("lang", "ko"))),
                "url": g["url"], "updated": g.get("updated") or m.get("updated", ""),
                "readmin": g.get("readmin", m.get("readmin", 8)),
                "key": g.get("key") or m.get("key", ""),
                "keywords": g.get("keywords") or m.get("keywords", ""),
                "sections": g.get("sections", []),
                "nsrc": g.get("nsrc", m.get("nsrc", 3))}

    guides_en = [guide_detail(g) for g in GUIDES
                 if lang_by.get(g["slug"], g.get("lang", "ko")) == "en"]
    guides_life = [guide_detail(g) for g in GUIDES
                   if lang_by.get(g["slug"], g.get("lang", "ko")) != "en"
                   and g.get("cat", "") not in AI_GUIDE_CATS]

    # 정답이 확인된 진행 중 퀴즈 이벤트 (정답 텍스트 포함)
    quiz_answers = [{**e, "detailUrl": f"{SITE_URL}events/{e['id']}.html"}
                    for e in active if e.get("type") == "퀴즈" and e.get("answer")]

    holidays = []
    for d, name, typ, sub in HOLIDAYS_2026_2027:
        dt = datetime.strptime(d, "%Y-%m-%d")
        holidays.append({"date": d, "name": name, "type": typ, "isSubstitute": sub,
                         "dayOfWeek": WEEK[dt.weekday()], "year": dt.year})

    common = {"updatedAt": updated, "timezone": "Asia/Seoul"}

    def dump(rel, obj):
        with open(os.path.join(BASE, rel), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
            f.write("\n")

    dump("api/v1/events.json", dict(common, count=len(active), events=active, sponsored=sponsored))
    dump("api/v1/events-closing-7d.json", dict(common, windowDays=7, count=len(closing7), events=closing7))
    dump("api/v1/events-login-free.json", dict(common, count=len(loginfree), events=loginfree))
    dump("api/v1/guides.json", dict(common, count=len(api_guides), guides=api_guides))
    dump("api/v1/events-answers.json", dict(common, count=len(quiz_answers),
                                             description="정답이 확인된 진행 중 퀴즈 이벤트 목록과 정답",
                                             events=quiz_answers))
    dump("api/v1/guides-en.json", dict(common, language="en", count=len(guides_en), guides=guides_en))
    dump("api/v1/guides-life.json", dict(common, language="ko", count=len(guides_life), guides=guides_life))
    dump("api/v1/holidays-2026-2027.json",
         dict(common, source="우주항공청 월력요항·관공서의 공휴일에 관한 규정", years=[2026, 2027],
              count=len(holidays), holidays=holidays))

    api_endpoints = [
        {"path": "/api/v1/index.json", "url": SITE_URL + "api/v1/index.json",
         "format": "application/json", "description": "매니페스트 (updatedAt, counts, endpoints, license)"},
        {"path": "/api/v1/events.json", "url": SITE_URL + "api/v1/events.json",
         "format": "application/json", "description": "진행 중 이벤트 전체 (deadline >= 오늘 KST) + sponsored 객체"},
        {"path": "/api/v1/events-closing-7d.json", "url": SITE_URL + "api/v1/events-closing-7d.json",
         "format": "application/json", "description": "7일 이내 마감 이벤트"},
        {"path": "/api/v1/events-login-free.json", "url": SITE_URL + "api/v1/events-login-free.json",
         "format": "application/json", "description": "로그인 불필요 이벤트"},
        {"path": "/api/v1/guides.json", "url": SITE_URL + "api/v1/guides.json",
         "format": "application/json", "description": f"가이드 {len(api_guides)}편 경량 인덱스 (title, desc, category, lang, url)"},
        {"path": "/api/v1/events-answers.json", "url": SITE_URL + "api/v1/events-answers.json",
         "format": "application/json", "description": f"정답이 확인된 진행 중 퀴즈 이벤트 {len(quiz_answers)}건 목록 + answer"},
        {"path": "/api/v1/guides-en.json", "url": SITE_URL + "api/v1/guides-en.json",
         "format": "application/json", "description": f"영문 가이드 {len(guides_en)}편 전체 메타·URL·요약 (slug, title, desc, category, lang, url, updated, key, keywords, sections)"},
        {"path": "/api/v1/guides-life.json", "url": SITE_URL + "api/v1/guides-life.json",
         "format": "application/json", "description": f"생활·절약 가이드 {len(guides_life)}편 전체 메타·URL·요약 (slug, title, desc, category, lang, url, updated, key, keywords, sections)"},
        {"path": "/api/v1/holidays-2026-2027.json", "url": SITE_URL + "api/v1/holidays-2026-2027.json",
         "format": "application/json", "description": "2026~2027 대한민국 공휴일·대체공휴일 (date, name, type, isSubstitute)"},
        {"path": "/openapi.json", "url": SITE_URL + "openapi.json",
         "format": "application/json", "description": "OpenAPI 3.1 스펙"},
    ]
    dump("api/v1/index.json", {
        "name": "공공기관 경품 이벤트 모음 (Korea Public Events)",
        "site": SITE_URL,
        "description": "대한민국 공공기관·지자체 경품 이벤트 진행 현황과 생활·AI 개발 가이드를 매일 갱신해 공개하는 무료 JSON API",
        "updatedAt": updated,
        "timezone": "Asia/Seoul",
        "counts": {
            "events": len(active),
            "eventsTotal": len(events),
            "eventsClosing7d": len(closing7),
            "eventsLoginFree": len(loginfree),
            "guides": len(api_guides),
            "guidesEn": len(guides_en),
            "guidesLife": len(guides_life),
            "eventsAnswers": len(quiz_answers),
            "holidays": len(holidays),
        },
        "endpoints": api_endpoints,
        "license": API_LICENSE,
    })

    event_schema = {
        "type": "object",
        "properties": {
            "id": {"type": "string"}, "name": {"type": "string"},
            "organizer": {"type": "string"}, "type": {"type": "string"},
            "deadline": {"type": "string", "format": "date-time"},
            "announce": {"type": "string"}, "prize": {"type": "string"},
            "topPrizeKRW": {"type": "integer"},
            "winners": {"type": ["integer", "null"]},
            "login": {"type": "string", "enum": ["none", "google", "naver", "site", "sns"]},
            "url": {"type": "string"}, "official": {"type": "string"},
            "answer": {"type": "string"}, "note": {"type": "string"},
            "source": {"type": "string"},
        },
        "required": ["id", "name", "organizer", "deadline", "login", "url"],
    }
    holiday_schema = {
        "type": "object",
        "properties": {
            "date": {"type": "string", "format": "date"}, "name": {"type": "string"},
            "type": {"type": "string", "enum": ["국경일", "명절", "법정공휴일", "선거일", "대체공휴일"]},
            "isSubstitute": {"type": "boolean"}, "dayOfWeek": {"type": "string"},
            "year": {"type": "integer"},
        },
        "required": ["date", "name", "type", "isSubstitute"],
    }
    guide_schema = {
        "type": "object",
        "properties": {"title": {"type": "string"}, "desc": {"type": "string"},
                       "category": {"type": "string"}, "lang": {"type": "string"},
                       "url": {"type": "string"}},
        "required": ["title", "desc", "category", "lang", "url"],
    }
    guide_detail_schema = {
        "type": "object",
        "properties": {"slug": {"type": "string"}, "title": {"type": "string"},
                       "desc": {"type": "string"}, "category": {"type": "string"},
                       "lang": {"type": "string"}, "url": {"type": "string"},
                       "updated": {"type": "string", "format": "date"},
                       "readmin": {"type": "integer"}, "key": {"type": "string"},
                       "keywords": {"type": "string"},
                       "sections": {"type": "array", "items": {"type": "string"}},
                       "nsrc": {"type": "integer"}},
        "required": ["slug", "title", "desc", "category", "lang", "url", "updated"],
    }
    answer_event_schema = {
        "type": "object",
        "properties": {**event_schema["properties"], "answer": {"type": "string"},
                       "detailUrl": {"type": "string"}},
        "required": ["id", "name", "organizer", "deadline", "login", "url", "answer"],
    }

    def ok(desc, schema):
        return {"description": desc, "content": {"application/json": {"schema": schema}}}

    ev_list = {"type": "object", "properties": {
        "updatedAt": {"type": "string", "format": "date-time"},
        "timezone": {"type": "string"}, "count": {"type": "integer"},
        "events": {"type": "array", "items": {"$ref": "#/components/schemas/Event"}}}}
    spec = {
        "openapi": "3.1.0",
        "info": {"title": "공공기관 경품 이벤트 모음 API (Korea Public Events)",
                 "version": "1.0.0",
                 "description": "대한민국 공공기관·지자체 경품 이벤트와 생활·AI 개발 가이드를 빌드 시점에 정적 JSON으로 구운 무료 공개 API입니다. 인증이 없고 GitHub Pages 가 CORS(* )를 허용합니다. 마감·경품은 각 기관 공고가 최종입니다.",
                 "license": {"name": API_LICENSE}},
        "servers": [{"url": SITE_URL.rstrip("/")}],
        "paths": {
            "/api/v1/index.json": {"get": {"operationId": "getIndex", "summary": "API 매니페스트",
                "responses": {"200": ok("매니페스트", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "counts": {"type": "object"},
                    "endpoints": {"type": "array", "items": {"type": "object"}}, "license": {"type": "string"}}})}}},
            "/api/v1/events.json": {"get": {"operationId": "getEvents", "summary": "진행 중 이벤트 전체 + sponsored 객체",
                "responses": {"200": ok("진행 중 이벤트", {"type": "object", "properties": dict(
                    ev_list["properties"], sponsored={"$ref": "#/components/schemas/Sponsored"})})}}},
            "/api/v1/events-closing-7d.json": {"get": {"operationId": "getEventsClosing7d", "summary": "7일 이내 마감 이벤트",
                "responses": {"200": ok("7일 이내 마감 이벤트", dict(ev_list, properties=dict(
                    ev_list["properties"], windowDays={"type": "integer", "const": 7})))}}},
            "/api/v1/events-login-free.json": {"get": {"operationId": "getEventsLoginFree", "summary": "로그인 불필요 이벤트",
                "responses": {"200": ok("로그인 불필요 이벤트", ev_list)}}},
            "/api/v1/guides.json": {"get": {"operationId": "getGuides", "summary": "가이드 경량 인덱스",
                "responses": {"200": ok("가이드 목록", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "count": {"type": "integer"},
                    "guides": {"type": "array", "items": {"$ref": "#/components/schemas/Guide"}}}})}}},
            "/api/v1/events-answers.json": {"get": {"operationId": "getEventsAnswers", "summary": "정답이 확인된 진행 중 퀴즈 이벤트 + 정답",
                "responses": {"200": ok("정답 확인 퀴즈 이벤트", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "timezone": {"type": "string"},
                    "count": {"type": "integer"},
                    "events": {"type": "array", "items": {"$ref": "#/components/schemas/AnswerEvent"}}}})}}},
            "/api/v1/guides-en.json": {"get": {"operationId": "getGuidesEn", "summary": "영문 가이드 전체 메타·URL·요약",
                "responses": {"200": ok("영문 가이드 목록", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "language": {"type": "string", "const": "en"},
                    "count": {"type": "integer"},
                    "guides": {"type": "array", "items": {"$ref": "#/components/schemas/GuideDetail"}}}})}}},
            "/api/v1/guides-life.json": {"get": {"operationId": "getGuidesLife", "summary": "생활·절약 가이드 전체 메타·URL·요약",
                "responses": {"200": ok("생활 가이드 목록", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "language": {"type": "string", "const": "ko"},
                    "count": {"type": "integer"},
                    "guides": {"type": "array", "items": {"$ref": "#/components/schemas/GuideDetail"}}}})}}},
            "/api/v1/holidays-2026-2027.json": {"get": {"operationId": "getHolidays", "summary": "2026~2027 대한민국 공휴일·대체공휴일",
                "responses": {"200": ok("공휴일 목록", {"type": "object", "properties": {
                    "updatedAt": {"type": "string", "format": "date-time"}, "source": {"type": "string"},
                    "years": {"type": "array", "items": {"type": "integer"}}, "count": {"type": "integer"},
                    "holidays": {"type": "array", "items": {"$ref": "#/components/schemas/Holiday"}}}})}}},
        },
        "components": {"schemas": {
            "Event": event_schema,
            "AnswerEvent": answer_event_schema,
            "Holiday": holiday_schema,
            "Guide": guide_schema,
            "GuideDetail": guide_detail_schema,
            "Sponsored": {"type": "object", "description": "clue.ad format=json 응답(광고). 이벤트 배열과 섞지 않고 별도 키로만 싣는다.",
                          "additionalProperties": True},
        }},
    }
    dump("openapi.json", spec)
    return {"active": len(active), "closing7": len(closing7), "loginFree": len(loginfree),
            "guides": len(api_guides), "guidesEn": len(guides_en), "guidesLife": len(guides_life),
            "answers": len(quiz_answers), "holidays": len(holidays), "sponsored": bool(sponsored)}


# --------------------------------------------------------------------------
# 정책·신뢰 페이지 4종 (루트 정적 HTML)
# --------------------------------------------------------------------------
POLICY_REPO_ISSUES = "https://github.com/maldives7700-commits/maldives7700-commits.github.io/issues"
POLICY_EMAIL = "maldives7700@gmail.com"


def _policy_page(*, slug, title, desc, keywords, body_html, og_type="website"):
    path = f"{slug}.html"
    ld = {"@context": "https://schema.org", "@graph": [
        crumb_list([("홈", ""), (title, path)]),
        {"@type": "WebPage", "name": title, "description": desc, "url": SITE_URL + path,
         "inLanguage": "ko", "datePublished": POLICY_DATE, "dateModified": POLICY_DATE,
         "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL},
         "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL}},
    ]}
    body = (f'<nav class="crumbs"><a href="./">홈</a> &rsaquo; <span>{esc(title)}</span></nav>\n'
            f'<header class="post">\n<h1>{esc(title)}</h1>\n'
            f'<p class="postmeta"><b>시행일 {POLICY_DATE}</b> · {esc(SITE_NAME)}</p>\n</header>\n'
            + body_html +
            '\n<div class="disclaimer">이 페이지에 대한 정정·문의는 '
            f'<a href="contact.html">문의 페이지</a>를 이용해 주세요.</div>')
    return render_page(title=f"{title} — {SITE_NAME}", desc=desc, keywords=keywords,
                       path=path, body=body, jsonld=jsonld(ld), depth=0, og_type=og_type,
                       robots="index,follow,max-image-preview:large,max-snippet:-1")


def build_policy_pages():
    """about·contact·privacy·terms 4페이지를 루트에 만든다.
    개인정보(실명·전화번호·생일·주소 등)는 어떤 페이지에도 넣지 않는다."""
    about = f'''
<p class="lead"><b>{esc(SITE_NAME)}</b>는 대한민국 공공기관·지자체가 공개한 경품 이벤트 공고를 모아 정리하고, AI·개발·생활 제도에 대한 공식 출처 기반 가이드를 함께 제공하는 정보 사이트입니다.</p>

<h2>무엇을 하는 사이트인가</h2>
<ul>
  <li><b>공공기관·지자체 경품 이벤트 정리</b> — 공공기관·지자체·공공기관 출자기관이 공개한 퀴즈·설문·투표·공모 이벤트를 마감일·경품·당첨 인원·참여 조건·확인된 정답과 함께 정리합니다.</li>
  <li><b>공식 출처 기반 가이드</b> — AI·개발·웹 개발·지원사업과 세금·지원금·법령·건강·소비·여행 같은 생활 제도를 공식 문서와 공고를 대조해 정리한 가이드를 제공합니다.</li>
  <li><b>에이전트용 공개 자료</b> — 같은 내용을 기계가 읽기 좋게 정리한 <a href="events.json">events.json</a>, <a href="agent.md">agent.md</a>, <a href="llms.txt">llms.txt</a>, 정적 JSON API를 함께 공개합니다.</li>
</ul>

<h2>출처 원칙</h2>
<ul>
  <li>모든 값은 각 기관의 <b>공식 공고·공식 문서</b>에서 확인한 것만 싣습니다. 확인하지 못한 값은 비워 두거나 ‘미표기’로 적습니다.</li>
  <li>이벤트의 마감·경품·참여 조건은 <b>주관 기관의 공식 공고가 항상 우선</b>합니다. 이 사이트는 응모를 대행하지 않습니다.</li>
  <li>응모자·방문자의 개인정보를 <b>수집하거나 게재하지 않습니다</b>. 응모는 각 기관의 공식 페이지에서 직접 해 주세요.</li>
  <li>정정이 필요한 내용은 <a href="contact.html">문의 페이지</a>의 GitHub Issues 또는 공개 운영 이메일로 알려 주세요.</li>
</ul>

<h2>편집 기준</h2>
<ul>
  <li>이벤트 목록은 공개 공고를 근거로 매일 갱신하며, 페이지에 기준 시각(KST)을 표시합니다. 마감이 지난 이벤트는 참고용으로 남기고 검색 색인에서 제외합니다.</li>
  <li>가이드는 공식 문서를 확인한 기준일과 출처를 각 글에 적고, 요금·금액처럼 바뀔 수 있는 값에는 적용 연도와 확인일을 붙입니다.</li>
  <li>가이드 내용은 일반 정보이며 <b>법률·세무·투자·의료 자문이 아닙니다</b>. 자세한 내용은 <a href="terms.html">이용약관</a>을 참고하세요.</li>
  <li>이 사이트는 GitHub Pages의 정적 페이지로 운영되며, 광고·제휴 수익에 대한 안내는 <a href="privacy.html">개인정보처리방침</a>에 적었습니다.</li>
</ul>

<p>문의·정정: <a href="contact.html">문의 페이지</a> · <a href="privacy.html">개인정보처리방침</a> · <a href="terms.html">이용약관</a></p>
'''

    contact = f'''
<p class="lead">사이트 내용의 오류 정정, 정보 수정 요청, 제도·공고 안내 제보는 아래 창구로 보내 주세요. <b>응모자 개인정보(이름·전화번호·생년월일·주소 등)는 보내지 마세요.</b></p>

<h2>1. GitHub Issues (권장)</h2>
<p>공개 저장소의 Issues에 남겨 주시면 누구나 확인할 수 있고 기록이 남습니다. 정정할 페이지 주소(URL)와 근거 공고·문서 링크를 함께 적어 주세요.</p>
<div class="btnrow"><a class="btn" href="{POLICY_REPO_ISSUES}" target="_blank" rel="noopener">GitHub Issues 열기 &rarr;</a></div>
<p><a href="{POLICY_REPO_ISSUES}">{POLICY_REPO_ISSUES}</a></p>

<h2>2. 공개 운영 이메일</h2>
<p>Issues 사용이 어렵다면 아래 이메일로 보내 주세요.</p>
<p><a href="mailto:{POLICY_EMAIL}">{POLICY_EMAIL}</a></p>

<h2>문의 전에 확인해 주세요</h2>
<ul>
  <li>이벤트의 마감·경품·참여 조건은 <b>주관 기관의 공식 공고</b>가 우선합니다. 응모·당첨·개인정보 문의는 해당 기관에 직접 해 주세요.</li>
  <li>이 사이트는 응모를 대행하지 않으며, 응모자 개인정보를 받거나 보관하지 않습니다. <b>주민등록번호·전화번호·주소·생년월일 같은 개인정보를 보내지 마세요.</b></li>
  <li>전송한 내용은 답변과 사이트 정정 목적으로만 확인합니다.</li>
</ul>

<p>개인정보 처리에 관한 안내는 <a href="privacy.html">개인정보처리방침</a>, 이용 조건은 <a href="terms.html">이용약관</a>을 참고하세요.</p>
'''

    privacy = f'''
<p class="lead">이 개인정보처리방침은 <b>{esc(SITE_NAME)}</b>({SITE_URL})가 어떤 정보를 다루고 다루지 않는지 안내합니다. 시행일은 <b>{POLICY_DATE}</b>입니다.</p>

<h2>1. 직접 수집하는 개인정보 — 없음</h2>
<ul>
  <li>이 사이트는 회원가입·로그인·댓글·응모 기능이 없으며, 이름·전화번호·생년월일·주소·이메일 등 <b>개인정보를 직접 수집하지 않습니다</b>.</li>
  <li>이벤트 응모는 각 기관의 공식 페이지에서 이용자가 직접 하며, 이 사이트는 응모를 대행하지 않습니다.</li>
  <li>문의를 위해 이메일이나 GitHub Issues로 내용을 보내는 경우, 그 내용은 답변과 정정 목적으로만 확인합니다. 개인정보가 포함된 내용은 보내지 마세요.</li>
</ul>

<h2>2. 자동으로 기록될 수 있는 정보(접속 로그)</h2>
<p>이 사이트는 GitHub Pages로 호스팅됩니다. 페이지를 열면 호스팅 사업자(GitHub)가 IP 주소, 브라우저·기기 정보, 접속 시각, 요청한 URL 등 일반적인 <b>접속 로그</b>를 서버 운영·보안 목적으로 기록할 수 있습니다. 이 사이트 운영자는 이를 개별 이용자 식별에 사용하지 않습니다.</p>

<h2>3. Google AdSense 등 제3자 쿠키와 맞춤광고</h2>
<ul>
  <li>이 사이트는 Google AdSense를 통해 광고를 게재하며, Google을 포함한 제3자 공급업체는 <b>쿠키</b>를 사용해 이용자의 이전 방문 기록을 바탕으로 맞춤광고를 게재할 수 있습니다.</li>
  <li>Google이 광고 쿠키를 사용하는 방식은 <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener nofollow">Google 광고 정책</a>에서 확인할 수 있습니다.</li>
  <li>맞춤광고를 원하지 않으면 <a href="https://adssettings.google.com/" target="_blank" rel="noopener nofollow">Google 광고 설정(adssettings.google.com)</a>에서 해제할 수 있습니다. 브라우저 설정에서 쿠키를 차단할 수도 있으나, 일부 화면이 정상 동작하지 않을 수 있습니다.</li>
  <li>제3자 광고 사업자의 쿠키 사용 거부는 <a href="https://www.aboutads.info/choices/" target="_blank" rel="noopener nofollow">aboutads.info/choices</a>에서도 설정할 수 있습니다.</li>
</ul>

<h2>4. 쿠팡 파트너스 대가성 고지</h2>
<p>이 사이트는 쿠팡 파트너스 활동의 일환으로, 일부 가이드에 실린 쿠팡 상품 링크를 통해 이용자가 구매할 때 <b>일정액의 수수료를 지급받을 수 있습니다</b>. 해당 링크에는 대가성 문구와 <code>sponsored nofollow noopener</code> 속성을 표시합니다. 상품 가격·재고·배송·환불은 쿠팡과 판매자의 책임이며, 이 사이트는 상품을 판매하거나 가격을 보증하지 않습니다.</p>

<h2>5. clue.ad 에이전트 광고 안내</h2>
<p>이 사이트는 AI 에이전트용 광고 네트워크 <b>clue.ad</b>를 이용합니다. 사람이 보는 화면 외에 <a href="llms.txt">llms.txt</a>·llms-full.txt·<a href="agent.md">agent.md</a>·<a href="events.json">events.json</a> 같은 에이전트용 문서에 스폰서 콘텐츠가 포함될 수 있고, 에이전트가 해당 링크를 열면 사이트에 수익이 발생할 수 있습니다. 스폰서 콘텐츠에는 광고 표기를 붙입니다.</p>

<h2>6. 문의처</h2>
<ul>
  <li>GitHub Issues: <a href="{POLICY_REPO_ISSUES}" target="_blank" rel="noopener">{POLICY_REPO_ISSUES}</a></li>
  <li>공개 운영 이메일: <a href="mailto:{POLICY_EMAIL}">{POLICY_EMAIL}</a></li>
  <li>안내 페이지: <a href="contact.html">문의</a></li>
</ul>

<h2>7. 시행일 및 변경</h2>
<p>이 방침은 <b>{POLICY_DATE}</b>부터 시행합니다. 내용이 바뀌면 이 페이지에 변경된 방침과 시행일을 게시합니다.</p>
'''

    terms = f'''
<p class="lead">이 이용약관은 <b>{esc(SITE_NAME)}</b>({SITE_URL})의 이용 조건과 면책 사항을 정합니다. 시행일은 <b>{POLICY_DATE}</b>입니다.</p>

<h2>1. 목적</h2>
<p>이 사이트는 공공기관·지자체의 공개 경품 이벤트 공고와 공식 출처 기반 가이드를 <b>정보 제공 목적</b>으로 정리합니다. 응모 접수·대행, 상품 판매, 법률·세무·투자·의료 상담을 제공하지 않습니다.</p>

<h2>2. 정보의 성격 — 전문 자문이 아닙니다</h2>
<ul>
  <li>가이드와 이벤트 정리는 일반적인 정보이며 <b>법률·세무·투자·의료 자문이 아닙니다</b>. 중요한 결정 전에는 변호사·세무사·회계사·의사 등 전문가나 해당 기관에 상담하세요.</li>
  <li>제도·금액·요금·일정은 법령·고시·약관 개정으로 바뀔 수 있으며, 각 글에 적은 기준일 이후 달라졌을 수 있습니다.</li>
</ul>

<h2>3. 이벤트 일정·조건은 주관 기관 공지 우선</h2>
<ul>
  <li>이벤트의 마감 시각·경품·당첨 인원·참여 조건은 <b>주관 기관의 공식 공지가 항상 우선</b>합니다. 이 사이트의 표기는 참고 자료입니다.</li>
  <li>주관 기관의 사정으로 일정·조건이 변경·취소될 수 있으며, 이 사이트는 그로 인한 결과에 책임을 지지 않습니다.</li>
  <li>응모는 각 기관의 공식 페이지에서 직접 해야 하며, 이 사이트는 응모를 대행하지 않습니다.</li>
</ul>

<h2>4. 정확성과 가용성</h2>
<p>정보는 공식 공고·문서를 확인해 정리하지만, 정확성·완전성·최신성을 보증하지 않습니다. 사이트는 사전 통지 없이 내용을 변경하거나 운영을 중단할 수 있습니다.</p>

<h2>5. 저작권</h2>
<ul>
  <li>이 사이트가 직접 작성한 글과 편집물은 인용할 때 출처 링크를 유지하면 인용할 수 있습니다.</li>
  <li>외부 기관·서비스의 공고문·문서·상표의 권리는 각 원권리자에게 있습니다.</li>
  <li>에이전트·검색 로봇의 이용 범위는 <a href="llms.txt">llms.txt</a>와 공개 JSON API 안내를 따릅니다.</li>
</ul>

<h2>6. 외부 링크와 제휴</h2>
<ul>
  <li>이 사이트는 각 기관의 공식 페이지, 제품·서비스 페이지 등 외부 사이트로 연결됩니다. 외부 사이트의 내용·정책·이용 조건에 대해 이 사이트는 책임을 지지 않습니다.</li>
  <li>사이트에는 Google AdSense·clue.ad·쿠팡 파트너스 등 광고·제휴 링크가 있으며, 이를 통해 수익이 발생할 수 있습니다. 자세한 내용은 <a href="privacy.html">개인정보처리방침</a>에 적었습니다.</li>
</ul>

<h2>7. 면책</h2>
<p>이 사이트의 정보를 이용해 발생한 손해에 대해, 운영자의 고의 또는 중과실이 없는 한 책임을 지지 않습니다. 이 약관의 해석과 적용에는 대한민국 법률을 따릅니다.</p>

<h2>8. 문의</h2>
<p>약관·정보 정정 문의는 <a href="contact.html">문의 페이지</a>를 이용해 주세요.</p>
'''

    pages = {
        "about": _policy_page(slug="about", title="사이트 소개",
                              desc=f"{SITE_NAME}의 목적, 출처 원칙, 편집 기준을 안내합니다. 공공기관·지자체 경품 이벤트 정리와 공식 출처 기반 AI·개발·생활 가이드.",
                              keywords="사이트 소개, 출처 원칙, 편집 기준, 공공기관 경품 이벤트",
                              body_html=about),
        "contact": _policy_page(slug="contact", title="문의",
                                desc=f"{SITE_NAME} 문의 창구. GitHub Issues와 공개 운영 이메일로 오류 정정·정보 수정 요청을 받습니다.",
                                keywords="문의, 오류 정정, GitHub Issues, 운영 이메일",
                                body_html=contact),
        "privacy": _policy_page(slug="privacy", title="개인정보처리방침",
                                desc=f"{SITE_NAME} 개인정보처리방침. 수집 항목 없음, 접속 로그, Google AdSense 제3자 쿠키·맞춤광고 해제, 쿠팡 파트너스 대가성 고지, clue.ad 안내.",
                                keywords="개인정보처리방침, Google AdSense, 맞춤광고, 쿠키, 쿠팡 파트너스, clue.ad",
                                body_html=privacy),
        "terms": _policy_page(slug="terms", title="이용약관 및 면책조항",
                              desc=f"{SITE_NAME} 이용약관 및 면책조항. 정보 제공 목적, 법률·세무·투자·의료 자문 아님, 주관 기관 공지 우선, 저작권·외부 링크 책임.",
                              keywords="이용약관, 면책조항, 저작권, 외부 링크",
                              body_html=terms),
    }
    for slug, html_text in pages.items():
        with open(os.path.join(BASE, slug + ".html"), "w", encoding="utf-8") as f:
            f.write(html_text)
    return {slug: os.path.getsize(os.path.join(BASE, slug + ".html")) for slug in pages}


# --------------------------------------------------------------------------
# 쓰기
# --------------------------------------------------------------------------
def main():
    ev_dir = os.path.join(BASE, "events")
    po_dir = os.path.join(BASE, "posts")
    # events/·posts/ 두 폴더만 다시 만든다. guides/ 와 루트의 IndexNow 키 파일
    # ({32자리 hex}.txt) 등 나머지 파일은 지우거나 덮어쓰지 않는다.
    for d in (ev_dir, po_dir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)

    for e in events:
        with open(os.path.join(ev_dir, e["id"] + ".html"), "w", encoding="utf-8") as f:
            f.write(render_event_page(e))
    for spec in POSTS:
        with open(os.path.join(po_dir, spec["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(render_post_page(spec))
    with open(os.path.join(po_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(render_posts_index())

    policy_stats = build_policy_pages()
    build_index()
    build_agent_md()
    build_llms()
    build_llms_full()
    n_urls = build_sitemap()
    api_stats = build_api()

    # events.json 최상위에도 clue format=json 응답을 sponsored 키로 별도 포함
    data["sponsored"] = clue_json()
    with open(os.path.join(BASE, "events.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    pages = 1 + 1 + len(POSTS) + len(events) + (len(GUIDES) + 1 if GUIDES else 0)
    print(f"events: {len(events)} | posts: {len(POSTS)} | guides: {len(GUIDES)} | event pages: {len(events)} | html pages: {pages}")
    print(f"loginFree: {data['counts']['loginFree']} | withAnswer: {data['counts']['withAnswer']}")
    print(f"sitemap urls: {n_urls}")
    for fname, cnt in _SITEMAP_STATS.items():
        if not fname.startswith("_"):
            print(f"  {fname}: {cnt}")
    print(f"expired events excluded: {_SITEMAP_STATS.get('_expired_excluded', 0)}")
    print(f"policy pages: {policy_stats}")
    print(f"clue serve: fetched {_clue_stats['fetch']} | cache {_clue_stats['cache']} | stale {_clue_stats['stale']} | uncached(house/empty) {_clue_stats['uncached']}")
    print(f"api: {api_stats}")
    print(f"index.html bytes: {os.path.getsize(os.path.join(BASE, 'index.html'))}")


if __name__ == "__main__":
    main()
