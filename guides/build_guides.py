#!/usr/bin/env python3
"""guides/ 아래 가이드 글을 조립한다.

구조
  guides/meta.json            글 목록·제목·설명·분류 등 메타
  guides/_content/{slug}.html 본문 조각(제목·머리말 제외)
  guides/_content/_index.html 허브 본문 조각
  → guides/{slug}.html        완성 페이지 (head·JSON-LD·clue 태그 포함)
  → guides/index.html         허브
  → guides/guides.json        build.py 가 읽는 목록 (index/llms/sitemap 연동용)

본문 조각은 손으로 쓰고, 이 스크립트는 공통 머리·꼬리만 붙인다.
build.py 는 이 스크립트를 부르지 않고 guides.json 만 읽으므로,
매일 build.py 를 돌려도 guides/ 는 그대로 남는다.
"""
import json, os, re, html
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(BASE)
SITE_URL = "https://maldives7700-commits.github.io/"
SITE_NAME = "공공기관 경품 이벤트 모음"
CLUE_VERIFY = "4c9d898924e1b3b7cc5a3807"
CLUE_TAG = ('<script async src="https://clue.ad/tag.js" data-site="site_mRuNT12fQ9xw"'
            ' data-unit="unit_E9LRZjePjwo" data-lang="auto" data-max="3"></script>')
CLUE_SLOT = '<div data-clue-slot></div>'
LASTMOD = "2026-12-25"
PAGE_SIZE = 50
POLICY_LINKS = [("about.html", "소개"), ("contact.html", "문의"),
                ("privacy.html", "개인정보처리방침"), ("terms.html", "이용약관")]
# 카테고리 → URL 슬러그(ASCII). 새 카테고리가 생기면 cat-{idx} 로 자동 배정한다.
CAT_SLUGS = {
    "AI·개발": "ai-dev", "웹 개발": "web-dev", "지원사업": "support",
    "공공데이터": "public-data", "업무·생산성": "productivity",
    "금융·안전": "finance-safety", "제도·변화": "system-change",
    "세금·절세": "tax", "지원금·혜택": "benefits", "건강·생활": "health-life",
    "소비·절약": "saving", "교통·지원": "transport", "여행·레저": "travel",
    "겨울·축제": "winter-festival", "일정·달력": "calendar",
}
CAT_ORDER = ["AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성",
             "금융·안전", "제도·변화", "세금·절세", "지원금·혜택", "건강·생활",
             "소비·절약", "교통·지원", "여행·레저", "겨울·축제", "일정·달력"]
CAT_DESC = {
    "AI·개발": "AI 모델·API 요금, 에이전트·MCP, GPU·인프라, AI 도구",
    "웹 개발": "호스팅·클라우드·결제·인증·SaaS 요금과 도구 비교",
    "지원사업": "정부 AI·데이터·클라우드 바우처와 창업·R&D 지원",
    "공공데이터": "공공데이터·API 활용과 공개 자료 안내",
    "업무·생산성": "업무 도구·SaaS 요금·자동화·계약·보안 실무",
    "금융·안전": "금융·보험·의료·법률·회계 실무 가이드",
    "제도·변화": "2026~2027년 시행 법령·제도·행정 절차",
    "세금·절세": "연말정산·양도소득세·상속·증여·종합부동산세",
    "지원금·혜택": "정부 지원금·바우처·감면·공공요금 혜택",
    "건강·생활": "건강검진·의료비·보험·생활 건강 정보",
    "소비·절약": "할인·절약·가전·공과금·소비자 제도",
    "교통·지원": "자동차·대중교통·운전면허·교통 지원",
    "여행·레저": "해외여행·여권·eSIM·공항·여행 준비",
    "겨울·축제": "겨울 축제·연말 행사·계절 생활",
    "일정·달력": "공휴일·연차·일정 달력",
}


def cat_slug(cat, idx=0):
    return CAT_SLUGS.get(cat) or f"cat-{idx + 1}"


def norm_dates(g, default):
    """dateModified(updated) 가 datePublished(published) 보다 앞서지 않도록 맞춘다."""
    pub, upd = g.get("published"), g.get("updated")
    if not pub and not upd:
        pub = upd = default
    elif not pub:
        pub = upd
    elif not upd:
        upd = pub
    if upd < pub:
        upd = pub
    g["published"], g["updated"] = pub, upd
    return g

CSS = """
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
  line-height:1.72;font-size:16px;word-break:keep-all;overflow-wrap:break-word}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:820px;margin:0 auto;padding:0 18px 72px}
.topnav{display:flex;gap:14px;flex-wrap:wrap;padding:16px 0 0;font-size:13.5px;color:var(--ink-3)}
.topnav a{color:var(--ink-2)}
.crumbs{font-size:13px;color:var(--ink-3);margin:18px 0 0}
.crumbs a{color:var(--ink-3)}
header.post{padding:14px 0 6px}
.kicker{font-size:12.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--ink-3);margin:0 0 8px}
h1{font-size:clamp(22px,4.4vw,32px);line-height:1.32;margin:0 0 12px;letter-spacing:-.02em}
.postmeta{font-size:13px;color:var(--ink-3);margin:0 0 4px}
.postmeta b{color:var(--ink-2);font-weight:600}
h2{font-size:20px;line-height:1.38;margin:40px 0 8px;letter-spacing:-.01em;scroll-margin-top:16px}
h3{font-size:16.5px;margin:24px 0 6px}
p{margin:0 0 14px;color:var(--ink-2)}
p.lead{color:var(--ink-2);font-size:16.5px}
ul,ol{color:var(--ink-2);padding-left:20px;margin:0 0 14px}
li{margin:5px 0}
b,strong{color:var(--ink)}
.facts{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
  padding:6px 16px;margin:18px 0 6px}
.facts dl{margin:0;display:grid;gap:0}
.facts dl>div{display:flex;gap:12px;padding:9px 0;border-bottom:1px solid var(--line);font-size:14.5px}
.facts dl>div:last-child{border-bottom:0}
.facts dt{flex:0 0 92px;color:var(--ink-3);font-size:13px;padding-top:2px}
.facts dd{margin:0;color:var(--ink-2);overflow-wrap:anywhere}
.notebox{background:var(--accent-soft);border-radius:12px;padding:14px 16px;margin:16px 0;font-size:14px;color:var(--ink-2)}
.notebox b{color:var(--accent)}
.warnbox{border:1px solid color-mix(in srgb,var(--warm) 35%, var(--line));border-radius:12px;
  background:color-mix(in srgb,var(--warm) 8%, var(--card));padding:14px 16px;margin:16px 0;font-size:14px;color:var(--ink-2)}
.warnbox b{color:var(--warm)}
.toc{border:1px solid var(--line);background:var(--card);border-radius:12px;padding:12px 16px;margin:20px 0 6px}
.toc p{margin:0 0 6px;font-size:12.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3)}
.toc ol{margin:0;padding-left:0;font-size:14px;list-style-position:inside}
.toc li{margin:3px 0}
.tbl{overflow-x:auto;margin:14px 0 10px;border:1px solid var(--line);border-radius:12px;background:var(--card)}
table{border-collapse:collapse;width:100%;min-width:560px;font-size:14px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;letter-spacing:.03em;color:var(--ink-3);font-weight:600;background:color-mix(in srgb,var(--line) 30%, var(--card))}
tbody tr:last-child td{border-bottom:0}
td.n{white-space:nowrap;color:var(--ink-2)}
.num{font-variant-numeric:tabular-nums}
.faq{margin:10px 0 0}
.faq details{border:1px solid var(--line);border-radius:11px;background:var(--card);padding:12px 15px;margin:9px 0}
.faq summary{cursor:pointer;font-size:15px;font-weight:600;color:var(--ink)}
.faq details[open] summary{margin-bottom:8px}
.faq p{margin:0;font-size:14.5px}
.links{display:grid;gap:10px;margin:12px 0 0;padding:0;list-style:none}
.links li{border:1px solid var(--line);background:var(--card);border-radius:11px;padding:12px 14px}
.links .t{display:block;font-weight:600;color:var(--ink);font-size:14.5px}
.links .d{display:block;font-size:12.5px;color:var(--ink-3);margin-top:3px}
.steps{counter-reset:st;list-style:none;padding:0;margin:14px 0}
.steps li{counter-increment:st;position:relative;padding:0 0 0 40px;margin:14px 0;color:var(--ink-2)}
.steps li::before{content:counter(st);position:absolute;left:0;top:1px;width:26px;height:26px;border-radius:50%;
  background:var(--accent-soft);color:var(--accent);font-size:13px;font-weight:700;display:flex;align-items:center;justify-content:center}
.steps b{display:block;color:var(--ink)}
.gcards{display:grid;gap:10px;grid-template-columns:1fr;margin:12px 0 0}
@media(min-width:700px){.gcards{grid-template-columns:1fr 1fr}}
a.gcard{display:flex;flex-direction:column;gap:5px;border:1px solid var(--line);background:var(--card);
  border-radius:12px;padding:14px 16px;color:var(--ink)}
a.gcard:hover{border-color:var(--accent);text-decoration:none}
.gcard .gcat{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--accent)}
.gcard .gt{font-size:15px;font-weight:600;line-height:1.42}
.gcard .gd{font-size:13px;color:var(--ink-3)}
.disclaimer{margin:34px 0 0;padding:14px 16px;border-left:3px solid var(--line);
  font-size:13px;color:var(--ink-3);background:var(--card);border-radius:0 10px 10px 0}
.reco{border:1px solid color-mix(in srgb,var(--accent) 40%,var(--line));border-radius:14px;
  background:var(--card);padding:16px 18px;margin:18px 0}
.reco .disc{margin:0 0 12px;padding:9px 12px;border-radius:10px;background:var(--accent-soft);
  color:var(--ink);font-size:13.5px;font-weight:600;line-height:1.5}
.reco ul{list-style:none;padding:0;margin:0;display:grid;gap:10px}
.reco li{border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0}
.reco .rname{display:block;font-weight:700;color:var(--ink);font-size:15.5px;line-height:1.45}
.reco .rspec{display:block;font-size:12.5px;color:var(--ink-3);margin:3px 0 9px}
.reco a.rgo{display:inline-block;padding:8px 14px;border-radius:999px;background:var(--accent);
  color:#fff;font-size:13.5px;font-weight:700}
.reco a.rgo:hover{text-decoration:none;opacity:.9}
@media (prefers-color-scheme: dark){.reco a.rgo{color:#0f1216}}
.reco .rnote{margin:11px 0 0;font-size:12px;color:var(--ink-3)}
footer{margin-top:34px;padding-top:18px;border-top:1px solid var(--line);font-size:12.5px;color:var(--ink-3)}
footer a{color:var(--ink-2)}
.pill{display:inline-block;font-size:12px;padding:3px 9px;border-radius:999px;
  border:1px solid var(--line);color:var(--ink-2);background:var(--card);margin:0 4px 4px 0}
.pill.a{background:var(--accent-soft);color:var(--accent);border-color:transparent;font-weight:600}
.pager{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:22px 0 6px;font-size:14px}
.pager a,.pager .cur,.pager .gap{display:inline-block;min-width:34px;text-align:center;
  border:1px solid var(--line);background:var(--card);border-radius:8px;padding:6px 10px;color:var(--ink-2)}
.pager .cur{background:var(--accent);color:#fff;border-color:transparent;font-weight:700}
.pager .gap{border-color:transparent;background:transparent;color:var(--ink-3)}
"""

SHELL = """<!DOCTYPE html>
<html lang="{{LANG}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<meta name="description" content="{{DESC}}">
<meta name="keywords" content="{{KEYWORDS}}">
<meta name="robots" content="{{ROBOTS}}">
<meta name="clue-site-verification" content="{{VERIFY}}">
<meta name="google-adsense-account" content="ca-pub-4712559952765737">
<meta name="google-site-verification" content="rPyuysFMXDolEMVB-vdLi9H6-jutVQ6NHjCzEhEZk6A" />
<meta name="naver-site-verification" content="2009767a773973d541d21b7ad8a20630eda0e185" />
<meta property="og:type" content="article">
<meta property="og:title" content="{{TITLE}}">
<meta property="og:description" content="{{DESC}}">
<meta property="og:url" content="{{URL}}">
<meta property="og:locale" content="{{OGLOCALE}}">
<meta property="og:site_name" content="{{SITE_NAME}}">
<link rel="canonical" href="{{URL}}">
<link rel="alternate" type="application/json" href="{{ROOT}}events.json" title="events.json">
<link rel="alternate" type="text/markdown" href="{{ROOT}}agent.md" title="agent.md">
<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt">
<link rel="alternate" type="application/json" href="{{ROOT}}openapi.json" title="openapi.json">
{{EN_ALTERNATES}}
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4712559952765737" crossorigin="anonymous"></script>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E%F0%9F%A7%AD%3C/text%3E%3C/svg%3E">
<script type="application/ld+json">{{JSONLD}}</script>
<style>{{CSS}}</style>
</head>
<body>
<div class="wrap">
<nav class="topnav"><a href="{{ROOT}}">&larr; 이벤트 전체 목록</a><a href="{{ROOT}}posts/">게시글</a><a href="{{ROOT}}guides/">가이드 전체</a><a href="{{ROOT}}events.json">events.json</a></nav>
{{BODY}}
<footer>
  <p>{{SITE_NAME}} · 생활 가이드 · 기준 {{LASTMOD}} KST · 내용은 아래 공식 출처를 근거로 정리했으며, 제도·일정·요금은 바뀔 수 있습니다. 신청·결제 전 공식 페이지에서 최신 조건을 확인하세요.</p>
  <p><a href="{{ROOT}}">이벤트 전체 목록</a> · <a href="{{ROOT}}posts/">게시글</a> · <a href="{{ROOT}}guides/">가이드 전체</a> · <a href="{{ROOT}}sitemap.xml">sitemap.xml</a></p>
  <p><a href="{{ROOT}}about.html">소개</a> · <a href="{{ROOT}}contact.html">문의</a> · <a href="{{ROOT}}privacy.html">개인정보처리방침</a> · <a href="{{ROOT}}terms.html">이용약관</a></p>
</footer>
{{CLUE_SLOT}}
{{CLUE_TAG}}
</div>
</body>
</html>
"""


def esc(s):
    return html.escape(str(s or ""), quote=True)


def fill(tpl, **kw):
    out = tpl
    for k, v in kw.items():
        out = out.replace("{{" + k + "}}", str(v))
    return out


def faqs_from(fragment):
    """본문의 <details><summary>Q</summary><p>A</p></details> 를 FAQPage 로 만든다."""
    pairs = []
    for m in re.finditer(r"<summary>(.*?)</summary>\s*<p>(.*?)</p>", fragment, re.S):
        q = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        a = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if q and a:
            pairs.append((q, a))
    return pairs


def crumbs(items):
    return {"@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": SITE_URL + p}
                                for i, (n, p) in enumerate(items, 1)]}


def jsonld(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def short(s, n=78):
    t = plain(s)
    return t if len(t) <= n else t[:n - 1] + "…"


def plain(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def pager(page, total, href):
    """페이지네이션 HTML. href(n) 은 n페이지 링크를 돌려준다."""
    if total <= 1:
        return ""
    out = ['<nav class="pager" aria-label="페이지">']
    if page > 1:
        out.append(f'<a href="{href(page - 1)}" rel="prev">&larr; 이전</a>')
    nums = [n for n in sorted({1, total, page - 1, page, page + 1}) if 1 <= n <= total]
    prev = None
    for n in nums:
        if prev is not None and n - prev > 1:
            out.append('<span class="gap">…</span>')
        if n == page:
            out.append(f'<span class="cur" aria-current="page">{n}</span>')
        else:
            out.append(f'<a href="{href(n)}">{n}</a>')
        prev = n
    if page < total:
        out.append(f'<a href="{href(page + 1)}" rel="next">다음 &rarr;</a>')
    out.append('</nav>')
    return "".join(out)


def guide_card(g, prefix):
    return (f'<a class="gcard" href="{prefix}{g["slug"]}.html">'
            f'<span class="gcat">{esc(g["cat"])} · {g.get("readmin", 8)}분</span>'
            f'<span class="gt">{esc(g["title"])}</span>'
            f'<span class="gd">{esc(short(g["desc"]))}</span></a>')


def render_listing(*, title, desc, keywords, path, root, body, ld,
                   robots="index,follow,max-image-preview:large,max-snippet:-1"):
    return fill(SHELL, TITLE=esc(title), DESC=esc(plain(desc)), KEYWORDS=esc(keywords),
                VERIFY=CLUE_VERIFY, URL=SITE_URL + path, SITE_NAME=SITE_NAME,
                JSONLD=jsonld(ld), CSS=CSS, BODY=body, LANG="ko", OGLOCALE="ko_KR",
                LASTMOD=LASTMOD, CLUE_SLOT=CLUE_SLOT, CLUE_TAG=CLUE_TAG,
                ROOT=root, ROBOTS=robots, EN_ALTERNATES="")


def main():
    with open(os.path.join(BASE, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    guides = meta["guides"]
    DEFAULT_DATE = meta.get("updated") or LASTMOD
    for g in guides:
        norm_dates(g, DEFAULT_DATE)
    _ai_cats = {"AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"}
    _n_ai = sum(1 for x in guides if x["cat"] in _ai_cats)
    _n_life = len(guides) - _n_ai
    _n_en = sum(1 for x in guides if x.get("lang", "ko") == "en")
    by_slug = {g["slug"]: g for g in guides}

    # 카테고리 목록 (CAT_ORDER 우선, 나머지는 등장 순서)
    cats = [c for c in CAT_ORDER if any(g["cat"] == c for g in guides)]
    for g in guides:
        if g["cat"] not in cats:
            cats.append(g["cat"])
    cat_info = []
    for ci, c in enumerate(cats):
        members = [g for g in guides if g["cat"] == c]
        cat_info.append({"cat": c, "slug": cat_slug(c, ci), "count": len(members),
                         "members": members, "desc": CAT_DESC.get(c, f"{c} 주제 가이드"),
                         "path": f"guides/category/{cat_slug(c, ci)}/"})
    cat_by_name = {ci["cat"]: ci for ci in cat_info}

    for g in guides:
        frag_path = os.path.join(BASE, "_content", g["slug"] + ".html")
        with open(frag_path, encoding="utf-8") as f:
            frag = f.read()

        # 목차: 본문 h2 의 id/title 로 자동 생성
        lang = g.get("lang", "ko")
        toc_label = "Contents" if lang == "en" else "이 글의 목차"
        rel_label = "Related guides" if lang == "en" else "함께 보면 좋은 가이드"
        heads = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', frag)
        if heads:
            toc = [f'<nav class="toc"><p>{toc_label}</p><ol>']
            for hid, htxt in heads:
                toc.append(f'<li><a href="#{hid}">{re.sub(r"<[^>]+>", "", htxt)}</a></li>')
            toc.append('</ol></nav>')
            frag = frag.replace("{{TOC}}", "\n".join(toc))
        else:
            frag = frag.replace("{{TOC}}", "")

        rel = [by_slug[x] for x in g.get("related", []) if x in by_slug]
        if rel:
            rel_html = [f'<h2 id="related">{rel_label}</h2><div class="gcards">']
            for x in rel:
                rel_html.append(
                    f'<a class="gcard" href="{x["slug"]}.html"><span class="gcat">{esc(x["cat"])}</span>'
                    f'<span class="gt">{esc(x["title"])}</span><span class="gd">{esc(short(x["desc"]))}</span></a>')
            rel_html.append('</div>')
            frag = frag.replace("{{RELATED}}", "\n".join(rel_html))
        else:
            frag = frag.replace("{{RELATED}}", "")

        # 사이트 안내 링크 상자 (편수는 meta.json 기준으로 자동 계산)
        frag = frag.replace("{{SITEBOX}}", (
            '<h2 id="more">이 사이트의 다른 자료</h2>'
            '<ul class="links">'
            '<li><a class="t" href="../">공공기관·지자체 경품 이벤트 전체 목록</a>'
            '<span class="d">마감일·경품·참여 조건·확인된 정답을 매일 갱신합니다.</span></li>'
            '<li><a class="t" href="../posts/">주제별 게시글</a>'
            '<span class="d">퀴즈 정답, 경품 브랜드, 지역, 마감 시점별로 묶은 글</span></li>'
            '<li><a class="t" href="./">가이드 전체</a>'
            f'<span class="d">AI·개발·웹 개발·지원사업 {_n_ai}편과 생활 가이드 {_n_life}편을 주제별 허브에서 볼 수 있습니다.</span></li>'
            '</ul>'))

        faqs = faqs_from(frag)
        url_path = f'guides/{g["slug"]}.html'
        ld = {"@context": "https://schema.org", "@graph": [
            crumbs([("홈", ""), ("가이드", "guides/"), (plain(g["title"]), url_path)]),
            {"@type": "Article", "headline": plain(g["title"]), "description": plain(g["desc"]),
             "url": SITE_URL + url_path, "datePublished": g["published"],
             "dateModified": g["updated"], "inLanguage": lang,
             "isAccessibleForFree": True, "articleSection": g["cat"],
             "author": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
             "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
             "mainEntityOfPage": {"@type": "WebPage", "@id": SITE_URL + url_path}},
        ]}
        if faqs:
            ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs]})

        ci = cat_by_name[g["cat"]]
        head = (f'<nav class="crumbs"><a href="../">홈</a> &rsaquo; <a href="./">가이드</a> '
                f'&rsaquo; <a href="category/{ci["slug"]}/">{esc(g["cat"])}</a></nav>\n'
                f'<header class="post">\n<p class="kicker">{esc(g["kicker"])}</p>\n'
                f'<h1>{esc(g["title"])}</h1>\n'
                f'<p class="postmeta"><b>{esc(g["updated"])} 확인</b> · '
                f'읽는 시간 약 {g.get("readmin", 8)}분 · 공식 출처 {g.get("nsrc", 3)}곳 대조</p>\n'
                f'<p class="postmeta">{esc(g["cat"])} 가이드 · {esc(SITE_NAME)}</p>\n</header>')

        en_alt = (''
                  if lang != "en" else
                  '<link rel="alternate" type="application/json" href="../api/v1/guides-en.json" title="guides-en.json">\n'
                  '<link rel="alternate" type="text/plain" title="llms-en.txt" href="/llms-en.txt">')
        body = head + "\n" + frag
        page = fill(SHELL, TITLE=esc(g["title"]), DESC=esc(plain(g["desc"])),
                    KEYWORDS=esc(g["keywords"]), VERIFY=CLUE_VERIFY, URL=SITE_URL + url_path,
                    SITE_NAME=SITE_NAME, JSONLD=jsonld(ld), CSS=CSS, BODY=body,
                    LANG=lang, OGLOCALE=("en_US" if lang == "en" else "ko_KR"),
                    LASTMOD=g["updated"], CLUE_SLOT=CLUE_SLOT, CLUE_TAG=CLUE_TAG,
                    ROOT="../",
                    ROBOTS="index,follow,max-image-preview:large,max-snippet:-1",
                    EN_ALTERNATES=en_alt)
        with open(os.path.join(BASE, g["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(page)

    # ── 카테고리 허브 + 페이지네이션 (guides/category/{slug}/) ───────────────
    new_pages = 0
    for ci in cat_info:
        members = ci["members"]
        total_pages = (len(members) + PAGE_SIZE - 1) // PAGE_SIZE
        base_path = ci["path"]
        for page_no in range(1, total_pages + 1):
            chunk = members[(page_no - 1) * PAGE_SIZE: page_no * PAGE_SIZE]
            rel_path = base_path if page_no == 1 else f'{base_path}{page_no}.html'
            fname = os.path.join(BASE, "category", ci["slug"],
                                 "index.html" if page_no == 1 else f"{page_no}.html")
            os.makedirs(os.path.dirname(fname), exist_ok=True)

            def href(n, _base=base_path):
                return "./" if n == 1 else f"{n}.html"

            cards = [guide_card(g, "../../") for g in chunk]
            title = (f'{ci["cat"]} 가이드 {ci["count"]}편' +
                     (f' ({page_no}/{total_pages})' if total_pages > 1 else "") + f' — {SITE_NAME}')
            desc = (f'{ci["cat"]} 주제 가이드 {ci["count"]}편 중 {page_no}/{total_pages}페이지. '
                    f'{ci["desc"]}. 공식 출처 기준일과 링크를 각 글에 적었습니다.')
            body = [
                '<nav class="crumbs"><a href="../../../">홈</a> &rsaquo; <a href="../../">가이드</a> '
                f'&rsaquo; <span>{esc(ci["cat"])}</span></nav>',
                '<header class="post">',
                f'<p class="kicker">GUIDES · {esc(ci["cat"])}</p>',
                f'<h1>{esc(ci["cat"])} 가이드 <span style="color:var(--ink-3)">{ci["count"]}편</span></h1>',
                f'<p class="postmeta"><b>{LASTMOD} 확인</b> · {esc(ci["desc"])} · '
                f'{page_no}/{total_pages}페이지</p>',
                '</header>',
                f'<p class="lead">{esc(ci["desc"])}를 공식 출처로 확인해 정리한 가이드 {ci["count"]}편입니다.</p>',
                '<div class="gcards">' + "\n".join(cards) + '</div>',
                pager(page_no, total_pages, href),
                f'<p style="margin-top:18px"><a href="../../">← 가이드 전체 허브</a> · '
                f'<a href="../../all/">전체 가이드 목록</a></p>',
            ]
            ld = {"@context": "https://schema.org", "@graph": [
                crumbs([("홈", ""), ("가이드", "guides/"), (ci["cat"], base_path)]),
                {"@type": "CollectionPage", "name": title, "description": desc,
                 "url": SITE_URL + rel_path, "inLanguage": "ko",
                 "isPartOf": {"@type": "CollectionPage", "name": meta["hub"]["title"],
                              "url": SITE_URL + "guides/"}},
                {"@type": "ItemList", "numberOfItems": len(chunk),
                 "itemListElement": [{"@type": "ListItem", "position": i,
                                      "name": plain(g["title"]),
                                      "url": SITE_URL + f'guides/{g["slug"]}.html'}
                                     for i, g in enumerate(chunk, 1)]},
            ]}
            page_html = render_listing(
                title=title, desc=desc,
                keywords=f'{ci["cat"]}, 가이드, {SITE_NAME}, 공식 출처',
                path=rel_path, root="../../../", body="\n".join(body), ld=ld,
                robots=("index,follow,max-image-preview:large,max-snippet:-1" if page_no == 1
                        else "noindex, follow"))
            with open(fname, "w", encoding="utf-8") as f:
                f.write(page_html)
            new_pages += 1

    # ── 전체 가이드 목록 (guides/all/, 페이지네이션, noindex·follow) ──────────
    all_total_pages = (len(guides) + PAGE_SIZE - 1) // PAGE_SIZE
    for page_no in range(1, all_total_pages + 1):
        chunk = guides[(page_no - 1) * PAGE_SIZE: page_no * PAGE_SIZE]
        fname = os.path.join(BASE, "all", "index.html" if page_no == 1 else f"{page_no}.html")
        os.makedirs(os.path.dirname(fname), exist_ok=True)
        rel_path = "guides/all/" if page_no == 1 else f"guides/all/{page_no}.html"

        def all_href(n):
            return "./" if n == 1 else f"{n}.html"

        cards = [guide_card(g, "../") for g in chunk]
        title = f'전체 가이드 {len(guides):,}편 ({page_no}/{all_total_pages}) — {SITE_NAME}'
        desc = f'가이드 {len(guides):,}편을 최신 확인일 순으로 {all_total_pages}페이지에 나눈 전체 목록입니다.'
        body = [
            '<nav class="crumbs"><a href="../../">홈</a> &rsaquo; <a href="../">가이드</a> '
            '&rsaquo; <span>전체 목록</span></nav>',
            '<header class="post">',
            '<p class="kicker">ALL GUIDES</p>',
            f'<h1>전체 가이드 <span style="color:var(--ink-3)">{len(guides):,}편</span></h1>',
            f'<p class="postmeta"><b>{LASTMOD} 확인</b> · {page_no}/{all_total_pages}페이지 · '
            '주제별로는 <a href="../">가이드 허브</a>에서 볼 수 있습니다.</p>',
            '</header>',
            '<div class="gcards">' + "\n".join(cards) + '</div>',
            pager(page_no, all_total_pages, all_href),
            '<p style="margin-top:18px"><a href="../">← 가이드 허브</a></p>',
        ]
        ld = {"@context": "https://schema.org", "@graph": [
            crumbs([("홈", ""), ("가이드", "guides/"), ("전체 목록", "guides/all/")]),
            {"@type": "CollectionPage", "name": title, "description": desc,
             "url": SITE_URL + rel_path, "inLanguage": "ko"},
            {"@type": "ItemList", "numberOfItems": len(chunk),
             "itemListElement": [{"@type": "ListItem", "position": i,
                                  "name": plain(g["title"]),
                                  "url": SITE_URL + f'guides/{g["slug"]}.html'}
                                 for i, g in enumerate(chunk, 1)]},
        ]}
        page_html = render_listing(title=title, desc=desc,
                                   keywords="가이드 전체 목록, 공식 출처, " + SITE_NAME,
                                   path=rel_path, root="../../", body="\n".join(body), ld=ld,
                                   robots="noindex, follow")
        with open(fname, "w", encoding="utf-8") as f:
            f.write(page_html)
        new_pages += 1

    # ── 허브 (guides/index.html) — 가볍게: 카테고리 + 최신 가이드 + 큐레이션 ──
    with open(os.path.join(BASE, "_content", "_index.html"), encoding="utf-8") as f:
        hub_src = f.read()

    def section(hid):
        m = re.search(r'<h2 id="' + re.escape(hid) + r'">.*?(?=<h2 id="|\Z)', hub_src, re.S)
        return m.group(0).strip() if m else ""

    # 쿠팡 파트너스 추천 박스(.reco) — list 섹션의 카드 더미와 함께 빠지지 않도록
    # _content/_index.html 에 있는 원문(대가성 고지·상품 2종·링크·rel)을 그대로 떼어 쓴다.
    m_reco = re.search(r'<div class="reco">.*?</div>', hub_src, re.S)
    reco_box = m_reco.group(0).strip() if m_reco else ""

    cat_cards = []
    for ci in cat_info:
        cat_cards.append(
            f'<a class="gcard" href="category/{ci["slug"]}/">'
            f'<span class="gcat">가이드 {ci["count"]}편</span>'
            f'<span class="gt">{esc(ci["cat"])}</span>'
            f'<span class="gd">{esc(ci["desc"])}</span></a>')

    latest = [g for _, g in sorted(enumerate(guides),
                                   key=lambda t: (t[1]["updated"], t[0]), reverse=True)[:24]]
    latest_cards = [guide_card(g, "") for g in latest]

    hub_body = [
        '<nav class="crumbs"><a href="../">홈</a> &rsaquo; <span>가이드</span></nav>',
        '<header class="post">',
        '<p class="kicker">GUIDES · AI·개발 + 생활 · 2026년 12월</p>',
        f'<h1>{esc(meta["hub"]["title"])}</h1>',
        f'<p class="postmeta"><b>{LASTMOD} 확인</b> · 가이드 {len(guides):,}편 · '
        f'한 편당 6~12분 · <a href="all/">전체 목록</a></p>',
        '</header>',
        f'<p class="lead">2026년 12월 기준으로 공식 출처를 확인해 정리한 가이드 <b>{len(guides):,}편</b>입니다. '
        f'AI·개발·웹 개발·지원사업·업무 도구 <b>{_n_ai:,}편</b>(영문 {_n_en:,}편 포함)과 세금·금융·지원금·제도·건강·소비·여행 같은 '
        f'생활 가이드 <b>{_n_life:,}편</b>을 주제별 허브로 나눴습니다. 요금·제도처럼 바뀌는 숫자는 각 글에 기준일과 공식 출처를 적었습니다.</p>',
        '<div class="facts"><dl>',
        f'<div><dt>기준일</dt><dd>{LASTMOD[:4]}년 {int(LASTMOD[5:7])}월 {int(LASTMOD[8:10])}일 (KST)</dd></div>',
        f'<div><dt>구성</dt><dd>AI·개발 그룹 {_n_ai:,}편 · 생활 그룹 {_n_life:,}편 · 총 {len(guides):,}편 (영문 {_n_en:,}편)</dd></div>',
        '<div><dt>글쓰기 원칙</dt><dd>확인하지 못한 숫자는 쓰지 않고, 바뀔 수 있는 값에는 적용 연도와 확인일을 붙였습니다.</dd></div>',
        '</dl></div>',
        section("buying"),
        '<h2 id="categories">주제별 가이드 허브</h2>',
        '<p>카테고리를 고르면 해당 주제의 가이드 50편씩 페이지로 나눠 볼 수 있습니다.</p>',
        '<div class="gcards">' + "\n".join(cat_cards) + '</div>',
        '<h2 id="latest">최신 가이드 24편</h2>',
        '<div class="gcards">' + "\n".join(latest_cards) + '</div>',
        '<p style="margin-top:14px"><a href="all/">전체 가이드 {0:,}편 목록 보기 &rarr;</a></p>'.format(len(guides)),
        '<h2 id="reco">장보기 추천 상품</h2>' if reco_box else "",
        reco_box,
        section("ai"),
        section("web"),
        section("december"),
        section("faq"),
        section("more"),
    ]
    hub_path = "guides/"
    hub_desc = (f"공식 출처로 확인한 가이드 {len(guides):,}편을 주제별 허브로 나눈 목록. "
                f"AI·개발·웹 개발·지원사업·업무 도구 {_n_ai:,}편(영문 {_n_en:,}편 포함), 생활 가이드 {_n_life:,}편.")
    hub_kw = "가이드, 공식 출처, AI·개발, 웹 개발, 지원사업, 세금, 지원금, 생활 정보"
    hub_ld = {"@context": "https://schema.org", "@graph": [
        crumbs([("홈", ""), ("가이드", hub_path)]),
        {"@type": "CollectionPage", "name": meta["hub"]["title"], "description": hub_desc,
         "url": SITE_URL + hub_path, "inLanguage": "ko",
         "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL}},
        {"@type": "ItemList", "numberOfItems": len(cat_info),
         "itemListElement": [{"@type": "ListItem", "position": i, "name": ci["cat"],
                              "url": SITE_URL + ci["path"]} for i, ci in enumerate(cat_info, 1)]},
        {"@type": "ItemList", "name": "최신 가이드", "numberOfItems": len(latest),
         "itemListElement": [{"@type": "ListItem", "position": i, "name": plain(g["title"]),
                              "url": SITE_URL + f'guides/{g["slug"]}.html'}
                             for i, g in enumerate(latest, 1)]},
    ]}
    hub_html = render_listing(
        title=meta["hub"]["title"], desc=hub_desc, keywords=hub_kw,
        path=hub_path, root="../", body="\n".join(h for h in hub_body if h), ld=hub_ld)
    with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
        f.write(hub_html)

    # ── build.py 가 읽는 목록 ────────────────────────────────────────────
    out = {"generatedAt": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
           "hub": {"title": meta["hub"]["title"], "desc": meta["hub"]["desc"], "path": "guides/",
                   "url": SITE_URL + "guides/"},
           "categories": [{"cat": ci["cat"], "slug": ci["slug"], "count": ci["count"],
                           "path": ci["path"], "url": SITE_URL + ci["path"],
                           "desc": ci["desc"]} for ci in cat_info],
           "guides": [{"slug": g["slug"], "cat": g["cat"], "title": g["title"],
                       "desc": plain(g["desc"]), "updated": g["updated"],
                       "published": g["published"],
                       "lang": g.get("lang", "ko"),
                       "readmin": g.get("readmin", 8),
                       "key": g.get("key", ""), "keywords": g.get("keywords", ""),
                       "nsrc": g.get("nsrc", 3),
                       "sections": [plain(ht) for _, ht in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>',
                                          open(os.path.join(BASE, "_content", g["slug"] + ".html"), encoding="utf-8").read())],
                       "url": SITE_URL + f'guides/{g["slug"]}.html',
                       "path": f'guides/{g["slug"]}.html'} for g in guides]}
    with open(os.path.join(BASE, "guides.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"guides: {len(guides)}편 + 허브 | html: {len(guides) + 1}장 | 신규 목록·허브 {new_pages}장 "
          f"(카테고리 {len(cat_info)}개, 전체목록 {all_total_pages}페이지)")
    for g in guides:
        p = os.path.join(BASE, g["slug"] + ".html")
        print(f"  {g['slug']:<38} {os.path.getsize(p):>7,} bytes")


if __name__ == "__main__":
    main()
