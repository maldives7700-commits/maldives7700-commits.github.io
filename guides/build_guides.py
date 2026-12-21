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
            ' data-unit="unit_E9LRZjePjwo" data-lang="auto" data-max="2"></script>')
CLUE_SLOT = '<div data-clue-slot></div>'
LASTMOD = "2026-12-21"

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
"""

SHELL = """<!DOCTYPE html>
<html lang="{{LANG}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<meta name="description" content="{{DESC}}">
<meta name="keywords" content="{{KEYWORDS}}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">
<meta name="clue-site-verification" content="{{VERIFY}}">
<meta name="google-adsense-account" content="ca-pub-4712559952765737">
<meta name="google-site-verification" content="rPyuysFMXDolEMVB-vdLi9H6-jutVQ6NHjCzEhEZk6A" />
<meta property="og:type" content="article">
<meta property="og:title" content="{{TITLE}}">
<meta property="og:description" content="{{DESC}}">
<meta property="og:url" content="{{URL}}">
<meta property="og:locale" content="{{OGLOCALE}}">
<meta property="og:site_name" content="{{SITE_NAME}}">
<link rel="canonical" href="{{URL}}">
<link rel="alternate" type="application/json" href="../events.json" title="events.json">
<link rel="alternate" type="text/markdown" href="../agent.md" title="agent.md">
<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4712559952765737" crossorigin="anonymous"></script>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90'%3E%F0%9F%A7%AD%3C/text%3E%3C/svg%3E">
<script type="application/ld+json">{{JSONLD}}</script>
<style>{{CSS}}</style>
</head>
<body>
<div class="wrap">
<nav class="topnav"><a href="../">&larr; 이벤트 전체 목록</a><a href="../posts/">게시글</a><a href="./">가이드 전체</a><a href="../events.json">events.json</a></nav>
{{BODY}}
<footer>
  <p>{{SITE_NAME}} · 생활 가이드 · 기준 {{LASTMOD}} KST · 내용은 아래 공식 출처를 근거로 정리했으며, 제도·일정·요금은 바뀔 수 있습니다. 신청·결제 전 공식 페이지에서 최신 조건을 확인하세요.</p>
  <p><a href="../">이벤트 전체 목록</a> · <a href="../posts/">게시글</a> · <a href="./">가이드 전체</a> · <a href="../sitemap.xml">sitemap.xml</a></p>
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


def main():
    with open(os.path.join(BASE, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    guides = meta["guides"]

    rendered = {}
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

        rel = [x for x in guides if x["slug"] in g.get("related", [])]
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
        _guides_all = meta["guides"]
        _ai_cats = {"AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"}
        _n_ai = sum(1 for x in _guides_all if x["cat"] in _ai_cats)
        _n_life = len(_guides_all) - _n_ai
        frag = frag.replace("{{SITEBOX}}", (
            '<h2 id="more">이 사이트의 다른 자료</h2>'
            '<ul class="links">'
            '<li><a class="t" href="../">공공기관·지자체 경품 이벤트 전체 목록</a>'
            '<span class="d">마감일·경품·참여 조건·확인된 정답을 매일 갱신합니다.</span></li>'
            '<li><a class="t" href="../posts/">주제별 게시글</a>'
            '<span class="d">퀴즈 정답, 경품 브랜드, 지역, 마감 시점별로 묶은 글</span></li>'
            '<li><a class="t" href="./">가이드 전체</a>'
            f'<span class="d">AI·개발·웹 개발·지원사업 {_n_ai}편(AI API 요금·GPU·게이트웨이·RAG·임베딩·생성 AI API·결제·인증·세금계산서·이메일·무료 클라우드·컨테이너·스토리지·워크플로우·엣지 SQL·검색·음성 API·브라우저 자동화·음성 에이전트·파인튜닝·AI 메모리·문서 파싱·MoR 결제·OpenTelemetry·IaC·봇 방어·앱스토어 수수료·LLM 추론 엔진·쿠버네티스·웹훅·API 문서 포털·LLM 평가·모바일 OTA·인증 SaaS·알림 인프라·기능 플래그·웹 분석·헤드리스 CMS·BaaS·업타임 모니터링·HTML→PDF·이메일 인증·생성형 AI 약관·런칭 법무·원격 MCP 인증·Core Web Vitals·폼·대기열·AI 코드 리뷰·SAST·번역 API·지도 API·동영상·이미지 CDN·셀프 호스팅 PaaS·실시간 협업·세션 리플레이·고객지원 챗봇·1인 사업자 세무·정책자금·에이전트 샌드박스·주거지 프록시·ETL/ELT·BI 대시보드·API 게이트웨이·GraphQL/tRPC·CI 가속·E2E 테스트·이커머스 수수료·오픈뱅킹·정기결제·ISMS-P·CSAP·PIA·온디바이스 AI·로그·메트릭 비용·데이터 웨어하우스·SQL 요금·컴퓨터 제어·GUI 자동화·사용량 빌링·미터링·도메인·DNS·이메일 포워딩·한국 전자서명 API·GEO·llms.txt·IndexNow·공급망 보안·시크릿 스캐닝·패키지 레지스트리·TLS·SSL 인증서·뉴스레터 플랫폼·LLM 가드레일·PII 마스킹 API·대용량·리서머블 업로드·OTP/SMS/2FA API·메시지 브로커·블록 에디터 SDK·데스크톱 프레임워크·코드 사이닝·내부 툴 빌더·고객 피드백·로드맵·체인지로그·한국 벤처기업확인·이노비즈·기업부설연구소·gRPC/Protobuf/OpenAPI 코드젠·API 클라이언트·팀 협업 도구·ORM/DB 스키마 마이그레이션·서버리스 크론 스케줄러·React UI 컴포넌트·라이선스·개인사업자 vs 1인 법인 세금·4대보험·WebRTC SFU 영상통화 SDK·딥링크·모바일 어트리뷰션·SOC 2·ISO 27001 자동화·한국 상표·특허·저작권 출원 비용·LLM 툴콜·Structured Outputs 스펙·제로트러스트 터널·MLOps 실험 추적·로컬퍼스트 동기화·롱컨텍스트 vs RAG·프리랜서 원천징수·웹 접근성·DB 브랜칭·Python 툴체인·이메일 마케팅·워드프레스 호스팅·인앱 채팅 SDK·DB 백업·PITR·프로젝트 관리·이슈 트래커·한국 외화 수취·해외 송금·채용 지원금·스톡옵션 세제·구독 Dunning·차지백·HTTP 캐싱·CDN 퍼지·Origin Shield·API 모킹·계약 테스트·모바일 크래시·APM·스팟·선점형 인스턴스·AI 코딩 노트북·GPU 워크벤치·AI 아바타·더빙·음성 복제 API·스크린샷·OG 이미지 API·글로벌 DNS·헬스체크·지오 라우팅·PostgreSQL 커넥션 풀링·RLS·프록시·풀스택 웹 프레임워크·크로스플랫폼 모바일 프레임워크·한국 HR·근태·경비·법인카드 SaaS·AI 기본법·고영향 AI·한국 기업신용·등기부등본·공시지가 API·비전 LLM 이미지·영상 토큰 과금(OpenAI·Claude·Gemini)·AI 검색·SERP API(Perplexity Sonar·Search API·SerpApi·Serper·DataForSEO)·부하 테스트 도구·클라우드(Grafana Cloud k6·Locust·Artillery·Gatling)·클라우드 KMS·HSM(AWS KMS·Cloud KMS·Azure Key Vault·HCP Vault Dedicated)·엣지 서버리스 런타임(Cloudflare Workers·Deno Deploy·Fastly Compute·Vercel Fluid Compute)·오픈 테이블 포맷·레이크하우스(Apache Iceberg·Delta Lake·S3 Tables·Cloudflare Basin Catalog)·자동 세금 계산 API(Stripe Tax·TaxJar·Avalara·Anrok)·인앱 온보딩·제품 투어·NPS(Pendo·Appcues·Userpilot·PostHog Surveys)·한국 최저임금·주휴수당·4대보험·퇴직금·IRP 인건비 계산·구독 다크패턴·중도해지·자동결제 고지 체크리스트·클라우드 개발환경(GitHub Codespaces·Coder·DevPod)·워크플로 오케스트레이션(Temporal Cloud·Prefect Cloud·Dagster+·AWS Step Functions)·컨테이너 이미지·SBOM 보안 스캔(Trivy·Docker Scout·Syft/Grype·Snyk Container·Amazon Inspector)·클라우드 비용 관리 FinOps(Vantage·CloudZero·Finout·IBM Kubecost)·인시던트 관리·온콜(PagerDuty·incident.io·FireHydrant·Rootly·Better Stack·All Quiet)·고객 데이터 플랫폼 CDP(Twilio Segment·RudderStack·Tealium·mParticle·Snowplow)·브라우저·실기기 테스트 클라우드(BrowserStack·Sauce Labs·TestMu AI·Firebase Test Lab)·로컬라이제이션 TMS(Crowdin·Lokalise·Phrase·XTM Transifex)·한국 전자금융업 등록(선불·PG 자본금·별도관리·외부관리)·한국 해외직구·역직구 통관·관부가세·KC인증·한국 은행 마감·결제시간·영업일 API(en)·한국 PIPA 국내대리인·국외이전·72시간 유출신고(en)·서버리스 LLM 추론 vs 전용 GPU 손익분기(en)·외국인 창업 법인설립·가상오피스·법인계좌(en)·에이전틱 결제 프로토콜 x402·AP2·ACP·MPP(en)·한국 홈택스 사업자 상태·현금영수증 API(en)·한국 관세청 UNI-PASS 통관·PCCC API(en)·AI 에이전트 관측·가드레일·평가 플랫폼 요금(en)·한국 클라우드·GPU 리전 비교(en)·한국 노동법·4대보험·퇴직금(IRP)·급여 API(en)·한국 부가통신·LBS 위치정보 신고(en)·한국 게임 등급분류·확률형 공개(en)·한국 AI 음성전화 발신번호·SIP 요금(en)·외국법인 원천세·조세조약·부가세 대리납부(en)·vLLM·SGLang Kubernetes 운영(en), 한국 PG 정산·에스크로·환불 대금(en), AI 코딩 에이전트 토큰 비용 벤치마크(en), 한국 B2B SaaS 보안·조달 체크리스트(en), 엣지 CDN AI 크롤러·봇 관리(en), 한국 핀테크·오픈뱅킹·마이데이터 허가·수수료(en), 2027 주택청약·청년주택드림 통장·대출, 2027 트래블카드·해외결제·해외직구, 2027 가족돌봄휴가·육아기 단축·출산육아 급여, 자취·신혼 가전·가구 절약·폐기물 수수료, 2027 국가건강검진·추가검사·실손, LLM 429 재시도·멀티 프로바이더 폴백 아키텍처(en), GPU VRAM·KV 캐시·양자화 산정(en), Ingress-NGINX→Gateway API 마이그레이션(en), PostgreSQL 18/19 EXPLAIN·autovacuum·REPACK 튜닝(en), Docker BuildKit 멀티아치·캐시·distroless(en), 겨울 자동차 배터리·타이어 공기압·부동액·블랙아이스, USB-C PD 3.1 EPR·5A 케이블·GaN 65~240W 충전기·USB4 멀티허브, 겨울 실내 적정 습도·가습기 방식별 전기요금·화상·세균·결로·곰팡이, 가상자산 과세 2029년 유예·의제취득가액·손실 이월공제, 증여세 10년 공제·혼인출산 1억·신고기한, 2027 실업급여 하한 68,480원·상한 역전·국민내일배움카드 300~500만 원, 전입신고·확정일자·임대차신고 과태료·HUG·HF·SGI 전세보증금반환보증 보증료율, 개인통관고유부호 2027 생일 만료·일회용 인증번호·해외직구 반품 관세환급, 2027 운전면허 적성검사·갱신·모바일 운전면허증·모바일 주민등록증, 2027 황금연휴 연차 캘린더·항공권·숙소 예매 타이밍, 인천공항 입국·K-ETA 면제 연장·SES·eSIM·택스리펀드(en), 외국인 티머니·기후동행카드 단기권·와우패스·네이버맵·k.ride(en), LLM Structured Outputs·JSON Schema 제약·재시도 설계(en), Redis 8·Valkey·Dragonfly 라이선스·eviction·관리형 비용(en), Playwright CI 샤딩·blob 리포트·브라우저 캐시·GitHub Actions 비용(en), 연말정산 의료비·난임·미숙아·교육비·보장성보험료, 정치자금·특례·일반기부금 세액공제, 맞벌이·중도입사·이직·중도퇴사 연말정산, 헤드리스 AI 코딩 에이전트(claude -p·codex exec·copilot -p·agent -p), 추론(thinking) 토큰 과금·effort 제어, MCP vs A2A v1.0, OpenAI Assistants API 종료·Responses 이전, pgvector vs Qdrant vs turbopuffer 비용, 2027 청년미래적금·적금·파킹통장 금리, 2027 에너지바우처·고효율 가전·소상공인 지원, 노트북LM·Gemini Notebook 활용·요금 한도, AI 영상 생성 툴(Google Flow·Veo·Kling·Runway·Higgsfield) 요금·워터마크, KRX 금현물 vs 금 ETF·골드뱅킹 세금·ISA, 월배당·커버드콜 ETF 세금·금융소득종합과세·생산적금융 ISA, 인천공항 스마트패스·라운지·예약주차·짐 배송, 2027 주택연금 가입조건·월지급금·보증료·상속, 2027 치과 건강보험(스케일링·임플란트·레진), 2027 전기차 보조금·43만 대·5,000만 원 기준, Cloudflare Workers vs Vercel vs AWS Lambda·CloudFront Functions 콜드스타트·요금(en), OpenAI Realtime vs ElevenLabs Agents vs LiveKit·Deepgram 음성 AI 지연시간·비용(en), MongoDB Atlas vs DynamoDB vs Firestore 요금(en), 오픈 웨이트 LLM 라이선스 비교(Llama 4·Qwen·DeepSeek·Mistral·Gemma 4·gpt-oss)(en), EU AI Act GPAI 의무·Article 50 투명성·고위험 일정(en), Neon vs Supabase vs Aurora Serverless v2 vs Cloud SQL 비용(en), Temporal vs Inngest vs Trigger.dev durable execution(en), 2027학년도 1학기 국가장학금·학자금대출(5구간 개편), 2027 연말정산 카드 소득공제 한도·황금비율, 2027 양도소득세 1세대 1주택 비과세·장기보유특별공제, 2027 대학생·직장인 노트북(맥북 M5/M6 vs 윈도우 AI PC 코파일럿+), 수면무호흡증 수면다원검사·양압기 건강보험, AI 앱 빌더(Lovable·Bolt·Replit·v0) 크레딧·토큰 요금(en), AI 회의록(Otter·Fireflies·Granola·Notta) 무료 한도·좌석 요금(en), AI 발표 툴(Gamma·Beautiful.ai·Plus AI) 크레딧·덱당 비용(en), 프로덕트 분석(Mixpanel·Amplitude·PostHog) 이벤트·식별 사용자 요금(en), IaC 플랫폼(HCP Terraform·Pulumi·Spacelift·env zero) 리소스·런 요금(en), 2027 상속세 공제·세율·신고, 2027 부모급여·첫만남이용권·아이맞이지원금, 2027 기초생활보장 4대 급여, 2027 중고차 취득세·성능점검·보험 승계, 2027 여권 온라인 재발급·긴급여권, CAPTCHA·봇 인증 요금(Cloudflare Turnstile·reCAPTCHA·hCaptcha·Friendly Captcha·MTCaptcha)(en), 날씨 API 요금(OpenWeather·WeatherAPI.com·Visual Crossing·Weatherbit·Open-Meteo)(en), IP 지오로케이션 API 요금(MaxMind·IPinfo·ipstack·IP-API)(en), AI 음악 생성·라이선스(Suno·Udio·ElevenLabs Music)(en), AI 콘텐츠 탐지·표절 검사 요금(GPTZero·Originality.ai·Turnitin)(en), SEO 도구 요금(Ahrefs·Semrush·Moz Pro)(en), 일정 예약 도구 요금(Calendly·Cal.com·SavvyCal·TidyCal·Acuity)(en), 팀 비밀번호 관리자 요금(1Password·Bitwarden·Dashlane·NordPass·Keeper)(en), 2027 개인회생 vs 신용회복위원회 워크아웃, 아파트 관리비·전기요금 누진제·지역난방 vs 개별난방·장기수선충당금 이사 정산, 반려동물 펫보험·동물등록·장례 비용, 국제운전면허증 발급·외국면허 국내 교환, 노인장기요양보험 신청·등급·급여, 주택임대소득세 분리과세·간주임대료, 자동차 정기검사·종합검사 주기·수수료, 디자인 도구 요금(Figma·Sketch·Penpot·Lunacy)(en), 웹사이트 빌더 요금(Webflow·Framer·Squarespace·Wix)(en), 회계 소프트웨어 요금(QuickBooks·Xero·FreshBooks·Wave)(en), 글로벌 고용·EOR 요금(Deel·Remote·Rippling·Gusto)(en), URL 단축 요금(Bitly·Dub·Short.io·Rebrandly)(en), 화면 녹화 요금(Loom·Vidyard·Screen Studio·Tella)(en), WhatsApp Business API 요금(Meta Cloud API·Twilio·360dialog·Gupshup)(en), 온라인 강의 플랫폼 요금(Teachable·Thinkific·Kajabi·Podia)(en), 2027 종합부동산세(14억 공제·거주 공제·800만 원 한도), 2027 재산세(6월 1일 기준·7월/9월 납기·1주택 특례), 2027 예비군·민방위 훈련(보상비 13만/7만 원·민방위 4시간), 2027 KTX·SRT 통합 할인·취소 위약금·K-패스 비교, 결혼식 비용·예식장 위약금·혼인세액공제·혼인지원금, 장례·화장·e하늘·장제급여, 친환경 보일러(국비 폐지·지자체 60만 원)·베란다 미니태양광(국비 750억·자부담 20만 원), CRM 요금(HubSpot·Salesforce·Attio·Pipedrive)(en), 세일즈 인텔리전스 요금(Apollo.io·ZoomInfo·Clay·Lusha)(en), 화이트보드 요금(Miro·Mural·FigJam·Lucidspark)(en), 채용 ATS 요금(Greenhouse·Lever·Ashby·Workable)(en), 클라우드 전화 요금(RingCentral·Dialpad·Aircall·Zoom Phone)(en), 신원확인 KYC 요금(Veriff·Sumsub·Persona·Entrust IDV)(en), 이커머스 플랫폼 요금(Shopify·BigCommerce·WooCommerce)(en), 클라우드 스토리지 요금(iCloud+·Google One·OneDrive·Dropbox)(en), 지급명령·소액재판 셀프 소송, 교통사고 합의금·과실비율·12대 중과실·보험 할증, 전세보증금 미반환 내용증명·임차권등기명령·지연이자, 2027 LH·SH 행복주택·국민임대·통합공공임대, 2027 NICE·KCB 신용점수·금리인하요구권, 2027 주택 취득세·등기비용, 상속포기·한정승인·유언검인·유류분), 커뮤니티 플랫폼 요금(Circle·Heartbeat·Mighty Networks·Discord·Whop)(en), 노코드 DB 요금(Airtable·Superhuman Docs(Coda)·Baserow·Grist·NocoDB)(en), 버그바운티·펜테스트 공개가(HackerOne·Bugcrowd·Intigriti·YesWeHack·Cobalt)(en), 팟캐스트 호스팅 요금(Buzzsprout·Transistor·Captivate·Podbean)(en), 배송 API 요금(Shippo·EasyPost·ShipStation API·Easyship)(en), 스톡 미디어 구독 요금(Shutterstock·Adobe Stock·Artlist·Storyblocks·Envato Elements)(en), 웨비나 플랫폼 요금(Livestorm·Demio·WebinarJam·Goldcast)(en), 쿠키 동의 관리 요금(Cookiebot·Osano·Usercentrics·Termly)(en), 임금체불·간이대지급금·부당해고 구제신청, 산재보험·휴업급여·출퇴근 재해, 이혼 재산분할·양육비 산정기준표·양육비 선지급제, 개인파산·면책 vs 개인회생, 2027 병사 봉급·장병내일준비적금·사회복무요원, 2027 노후경유차 4등급 조기폐차·상한 800만 원, 백내장 포괄수가·다초점 렌즈·라식·스마일라식 실손·의료비 세액공제, 계약관리 CLM 요금(Juro·Concord·Ironclad·PandaDoc)(en), 공유 인박스 요금(Help Scout·Front·Gorgias·Missive)(en), 소셜 미디어 예약 발행 요금(Buffer·Later·Hootsuite·Sprout Social)(en), 고객 성공 플랫폼 요금(Gainsight·ChurnZero·Vitally·Planhat)(en), 레스토랑 POS 요금(Toast·Square·Clover·Lightspeed)(en), 필드서비스 관리 요금(ServiceTitan·Jobber·Housecall Pro·ServiceM8)(en), 기업 LMS 요금(Docebo·TalentLMS·360Learning·Cornerstone)(en), 이커머스 로열티·리뷰 요금(Yotpo·Okendo·LoyaltyLion·Smile.io)(en), 전세 계약갱신청구권 5% 상한·실거주 거절 손해배상·묵시적 갱신 3개월 해지, 인터넷 명예훼손·모욕죄·통매음 고소·합의금·위자료, 장애인 등록·장애인연금·활동지원·자동차·통신 감면, 해외여행자보험 항공기 지연·수하물·해외 의료비·실손 중복, 알레르기 비염·천식 MAST 검사·면역치료·실손, 음주운전 처벌·면허정지·취소·벌점·결격기간, 연차유급휴가·연차수당·사용촉진·2027 시간 단위 연차, 영상회의 요금(Zoom Workplace·Google Meet·Microsoft Teams·Whereby)(en), 디지털 자산 관리 DAM 요금(Canto·Brandfolder·Bynder·Frontify)(en), ERP 요금(NetSuite·Odoo·Acumatica·Dynamics 365 Business Central)(en), 어필리에이트·레퍼럴 플랫폼 요금(Rewardful·FirstPromoter·Tolt·PartnerStack)(en), 클라우드 백업·불변 스토리지 요금(Wasabi·Backblaze B2·Acronis·Veeam)(en), 팟캐스트·라이브 스튜디오 요금(Riverside·StreamYard·Restream·SquadCast)(en), 재고관리 SaaS 요금(Cin7 Core·Katana·inFlow·Zoho Inventory)(en), 병원·웰니스 예약·EMR 요금(Jane App·SimplePractice·Vagaro·Mindbody)(en), 2026년 귀속 연말정산 월세 세액공제·전세대출·주택담보대출 이자 공제, 재건축·재개발 조합원 입주권 vs 일반 분양권 세금, 2027 속도위반·신호위반·스쿨존 범칙금·과태료·벌점·면허정지, 2027 연장·야간·휴일근로 가산수당·주 52시간·포괄임금제, 갑상선·유방 초음파 급여·조직검사·맘모톰·실손, 아파트 층간소음 기준·이웃사이센터·분쟁조정·손해배상, 2027 해외여행 전자여행허가(ESTA·영국 ETA·캐나다 eTA·ETIAS·비짓재팬웹)), 건설·리모델링 PM 요금(Procore·Buildertrend·JobTread·CoConstruct)(en), 임대관리 요금(AppFolio·Buildium·DoorLoop·TurboTenant)(en), 차량 관제·ELD 요금(Samsara·Motive·Geotab·Verizon Connect)(en), 법인카드·경비관리 요금(Ramp·Brex·Expensify·Navan)(en), 인사평가·OKR 요금(Lattice·Culture Amp·Leapsome·15Five)(en), 주문형 인쇄 POD 요금(Printful·Printify·Gelato·Prodigi)(en), 3D CAD 요금(Onshape·Autodesk Fusion·Shapr3D·SOLIDWORKS)(en), 이벤트·티켓팅 요금(Luma·Eventbrite·Humanitix·Cvent)(en), 2027 전세사기 피해자 지원 특별법(경·공매 유예·LH 매입·최우선변제금 대출·저리 대환), 2027 새출발기금(원금 0~80% 감면·신용회복위 워크아웃 비교), 2027 전기차 급속·완속 충전 요금(환경부·한전·민간·로밍·아파트 충전기 보조금), 2027 치과 비용(매복 사랑니·신경치료+크라운·치아교정·치아보험 면책/감액), 2027 고속도로 하이패스 통행료 할인(전기차 20%·출퇴근·경차·다자녀), 2027 국가유공자·보훈보상대상자(등록·보훈급여금·보훈병원 감면·교통), 전월세 수선유지의무(보일러·누수·결로/곰팡이·에어컨·도배장판), 호텔 PMS 요금(Cloudbeds·Mews·Little Hotelier·Sirvoy)(en), EHS 소프트웨어 요금(Intelex·Mitti·EHS Insight·VelocityEHS)(en), 가상 데이터룸 요금(DocSend·Papermark·DealRoom·iDeals)(en), 콜드 이메일 요금(Instantly·Smartlead·lemlist·Saleshandy)(en), 법률사무소 사건관리 요금(Clio·MyCase·PracticePanther·Smokeball)(en), 비영리 모금 플랫폼 요금(Zeffy·Givebutter·Donorbox·Bloomerang)(en), 설문·리서치 패널 요금(SurveyMonkey·Alchemer·Prolific·Respondent.io)(en), 클라우드 렌더링 팜 요금(Fox Renderfarm·RebusFarm·Chaos Cloud·Vast.ai)(en), 상가건물 임대차보호법(환산보증금·10년 갱신·권리금·분쟁조정), 2027 국민취업지원제도(구직촉진수당 65만·청년 첫취업지원제도), 본인부담상한제·산정특례 7%·재난적의료비, 2027 해외여행 eSIM·로밍·알뜰폰 듀얼심, 의료분쟁조정(K-MEDI)·진료기록부 사본, 장기렌트 vs 리스 vs 할부·업무용승용차 경비 한도, 알바 근로계약서·3.3% vs 일용직 세금·환급, 치과 PMS 요금(Open Dental·Dentrix Ascend·Curve Dental·Oryx)(en), 동물병원 EMR 요금(ezyVet·Shepherd·Vetspire·Instinct)(en), 피트니스 스튜디오 요금(PushPress·Wodify·Glofox·Zen Planner)(en), 교회 관리 요금(Planning Center·Breeze·Tithe.ly·Subsplash)(en), 단기임대 PMS 요금(Hospitable·Lodgify·Guesty Lite·Hostaway)(en), 화물 TMS 요금(AscendTMS·Descartes Aljex·Descartes Tai·Rose Rocket)(en), 미용실·스파 요금(Fresha·Mangomint·Boulevard·Zenoti)(en), 과외·학원 관리 요금(Teachworks·TutorCruncher·Opus1·My Music Staff)(en), 부동산 경매(말소기준권리·대항력·배당요구종기·소액임차인 최우선변제·인도명령·경락잔금대출), 신축 아파트 사전점검·하자보수(2·3·5·10년·하자심사분쟁조정위원회), 응급실 경증·비응급 90%·119 vs 사설 구급차 이송처치료·실손, 2027 공무원 시험 일정·봉급 3.9% 인상·수당·공무원연금·가산점, 중고폰 IMEI·선택약정 25%·확정기변·민팃 vs 개인거래, 포장이사 표준약관·파손 배상·전입신고 14일·공과금 정산, 3대 진단비(뇌출혈·뇌졸중·뇌혈관·급성심근경색·허혈성심장·유사암), FP&A Cube·Pigment·Mosaic(Bob Finance)·Causal(Lucanet), 데이터 카탈로그 Atlan·Alation·Collate(OpenMetadata)·DataHub Cloud, 3D·VFX Blender·Cinema 4D·Maya Indie·Houdini, 이커머스 반품 Loop·AfterShip·Redo·Narvar, WMS ShipHero·Extensiv·SkuVault·Logiwa, 채용 신원조회 Checkr·GoodHire·Sterling·HireRight, EDR CrowdStrike Falcon·SentinelOne·Defender for Business·Huntress, 인플루언서 마케팅 GRIN·Aspire·CreatorIQ·Later Influence, 공격표면 스캐너 Detectify·Intruder·Tenable·Qualys, 미팅봇 API Recall.ai·Meeting BaaS·Daily·Agora(en), 로또·연금복권·경품·이벤트 당첨금 세금, 주정차 과태료·견인·이의신청, 폐차·말소등록·자동차세·보험 환급, 2027 정신건강 심리상담 바우처·F코드·Z코드 실손, 혼인·출생·사망·전입신고 기한·과태료, KBS TV 수신료 분리징수·해지·면제, 주민등록증·운전면허증·카드·휴대폰 분실 대응, 배달앱 멤버십(배민클럽 에디션 2·쿠팡 와우·요기패스), 공영·거주자우선주차 감면, 윗집 누수 손해배상·일배책·내용증명, 클라우드 SIEM Microsoft Sentinel·Splunk Cloud·Datadog Cloud SIEM·Sumo Logic, 사설 PKI AWS Private CA·Smallstep·Venafi(Palo Alto NGTS)·HCP Vault PKI, SMS 마케팅 Attentive·Postscript·SimpleTexting·EZ Texting, AP 자동화 BILL·Tipalti·Stampli·AvidXchange, PIM Akeneo·Salsify·Plytix·Pimcore, 레스토랑 예약 OpenTable·Resy·SevenRooms·Tock, 이러닝 저작 Articulate 360·iSpring Suite·Elucidat·Camtasia, 구매·조달 Precoro·Procurify·Zip·Coupa, 이사회 포털 Boardable·OnBoard·Diligent·Azeus Convene, 미국 3PL Amazon FBA·ShipBob·ShipMonk·Red Stag(en), 인감증명서·본인서명사실확인서·주민등록등초본·가족관계증명서 무료 발급, 운전경력증명서·자동차365·중고차 침수차, 주택용 소방시설(소화기·단독경보형 감지기)·내용연수 10년·폐기, 미성년자 여권·부모미동반 해외여행 동의서 공증, 유기동물 입양·입양비 지원금 25만 원, 숨은 돈 찾기(어카운트인포·내보험찾아줌·휴면예금·카드포인트·통신 미환급금), 전세자금대출 연장·증액·목적물 변경·중도상환수수료, 개인사업자 폐업 신고·부가세·종소세·희망리턴패키지, 아파트 인테리어·발코니 확장 행위허가·취득세, 봉사활동 시간 인정·1365·VMS 연계, 프린트 관리 PaperCut Pocket·Hive·MF vs Vasion Print(구 PrinterLogic) vs Printix vs YSoft SAFEQ(en), 방문자 관리 Envoy Visitors·Sine·Eptura Visitor(구 Proxyclick)·SwipedOn(en), 좌석·회의실 예약 Skedda·deskbird·Robin·Envoy Reservations(en), 교대 근무 스케줄링 Deputy·When I Work·Homebase·Sling(en), CMMS MaintainX·UpKeep·Limble·Fiix(en), 어린이집 관리 Brightwheel·Procare·Lillio·Kangarootime(en), 임직원 인정 Bonusly·Nectar·Awardco·Kudos(en), 미디어 모니터링 Brand24·Mention·Meltwater·Cision(en), 건설 적산 STACK·PlanSwift·Buildxact·Bluebeam Revu(en), 회계법인 업무관리 TaxDome·Karbon·Canopy·Jetpack Workflow(en), CCTV 설치·안내판·열람·모자이크 비용, 통장 압류·압류금지 250만 원·생계비계좌·범위변경 신청, 간호·간병통합서비스 vs 사설 간병인 비용·실손, 현금영수증 의무발행 142개 업종·전자세금계산서 기한, 전동킥보드·전기자전거 면허·헬멧·음주 범칙금·일배책, 안심상속 원스톱·상속포기 전 예금 인출 주의, 전기·도시가스·지역난방·상하수도 복지할인, 2027 워킹홀리데이 호주·일본·캐나다·영국·독일, 부동산 중개보수 상한요율표·월세 환산·부가세, 반려동물 비행기 기내·위탁·검역, 기업 문서관리 DMS DocuWare·M-Files·Laserfiche·Box(en), 사내 위키 Guru·Slab·Tettra·Confluence(en), SSO·IAM Okta·JumpCloud·OneLogin·Microsoft Entra ID(en), IT 자산관리 Snipe-IT·Asset Panda·Reftab·Cheqroom(en), 업무관리 Asana·monday.com·Smartsheet·Wrike(en), 현장 점검·모바일 폼 Fulcrum·GoCanvas·TrueContext·Jotform Enterprise(en), 법인 출장관리 Perk(구 TravelPerk)·Navan·Egencia·Spotnana(en), 클라우드 VDI AWS WorkSpaces·Azure Virtual Desktop·Windows 365·Citrix DaaS(en), M365·Google Workspace 백업 Afi.ai·AvePoint·Spanning·Veeam(en), 마인드맵·다이어그램 Whimsical·MindMeister·Xmind·Coggle(en), 음식점·카페 보건증·식품위생교육·영업신고, 입주청소·이사청소 평당 시세·줄눈·탄성코트·분쟁 예방, 택배 분실·파손 배상 50만 원·14일 통지·편의점 반값택배, 전국 공영자전거 따릉이·타슈·누비자·기후동행패스·보험, 해외 여권·카드 분실 긴급여권·여권증명서·폴리스리포트, MRI·CT·초음파 건강보험 급여·비급여 시세·실손, 상속 부동산 소유권이전등기·상속 취득세 2.8%·0.8%, 건강보험료 과오납 환급·지역가입자 재산공제 1억·자동차 폐지, 오토바이 사용신고·번호판·의무보험·취득세·자동차세, 임신·출산 진료비 100만 원·산모신생아 건강관리·난임 시술비, 학교 행정 SIS PowerSchool·FACTS SIS·Blackbaud·Gradelink(en), 자원봉사자 관리 SignUpGenius·Volgistics·Galaxy Digital·Better Impact(en), 자선 경매·갈라 32auctions·Givebutter·Handbid·OneCause(en), 공유오피스 관리 Cobot·OfficeRnD·Optix·Nexudus(en), 셀프스토리지 Easy Storage Solutions·Storable Edge·SiteLink·Storeganise(en), 자동차 정비소 Tekmetric·Shop-Ware·Mitchell 1·AutoLeap(en), 골프장 티타임 Lightspeed Golf·foreUP·GolfNow·Club Prophet(en), 청소 대행 ZenMaid·Launch27·Swept·MaidCentral(en), 보험대리점 AMS NowCerts·EZLynx·HawkSoft·Applied Epic(en), 라스트마일 배송 Routific·OptimoRoute·Onfleet·Spoke Dispatch(en), IRP·연금저축 중도인출 16.5% vs 3.3~5.5%, 고령운전자 인지선별검사·면허 자진반납 지원금·조건부 면허, 한부모가족 아동양육비 중위 66%·추가양육비, 국가기술자격 청년 응시료 50%·국민내일배움카드·훈련장려금, 아파트 층간흡연 공동주택관리법 제20조의2·금연구역, 요양병원 vs 요양원 본인부담·간병비, 행복기숙사·LH 청년전세임대·청년 버팀목(중소기업 우대), 반려견 목줄 2m·맹견 입마개·책임보험·일배책, 모바일 상품권 유효기간·90/95% 환불, 항공기 지연·결항 EU261·몬트리올 보상, 태양광 설계 Aurora Solar·OpenSolar·Sunbase·Solargraf(en), 주택 점검 Spectora·HomeGauge·Tap Inspect·ISN(en), 장비·이벤트 렌탈 Booqable·Rentman·Goodshuffle Pro·Quipli(en), 사진 스튜디오 Pixieset·ShootProof·Studio Ninja·Tave(en), 웨딩 CRM HoneyBook·Dubsado·Aisle Planner·Bloom(en), 반려동물 미용·데이케어 MoeGo·Gingr·Time To Pet·Paw Partner(en), 조경·잔디관리 LMN·SingleOps·Arborgold·Aspire(en), 어린이 클래스·캠프 등록 Jackrabbit Class·Sawyer·iClassPro·Regpack(en), 안과 EHR RevolutionEHR·Eyefinity Encompass·Crystal PM·Compulink(en), 척추 EHR ChiroTouch·ChiroFusion·ECLIPSE·ChiroSpring(en), 직장 내 괴롭힘·성희롱 신고·조사·손해배상(근로기준법 제76조의3·불리한 처우 3년/3천만 원), 취약계층 통신요금 감면(생계·의료 33,500원·차상위 21,500원·기초연금 11,000원·1523), 문화누리카드 2027(2026년 15만 원·2027 정부안 286만 명·인구감소지역 5만 원·자동재충전 5만 원), 아이돌봄서비스 2027(12,790원→13,430원 예고·연 960시간·소득판정 4유형), 2027 보육료·유아학비(0~2세 6% 인상·3세반 무상교육·급간식비), 긴급복지지원(중위 75%·4인 생계비 1,994,600원·의료비 300만 원·129), 병역판정검사·재병역판정검사·사회복무요원(신체등급 1~7급·5년 차 재검·소집순위), 신차 하자 교환·환불(제47조의2·중대 하자 2회·환불 주행 150,000 계산), 국내여행·숙박 취소 위약금(숙박 5일 전·당일 3일 전·성수기 주말 90%·최저인원 계약금 100%), 인테리어 공사 계약·하자 분쟁(위약금 10% 한도·지연 연 5%·하자 1·2·3년), 지분관리 Carta·Pulley·Cake Equity·Eqvista(en), 방제 GorillaDesk·FieldRoutes·PestPac·Briostack(en), 의료청구 Tebra·AdvancedMD·CollaborateMD·Office Ally(en), 전자연구노트 Benchling·LabArchives·SciNote·Labfolder(en), 데이터 라벨링 Labelbox·Scale AI·V7·Encord(en), SOAR Tines·Swimlane·Cortex XSOAR·Torq(en), 콘텐츠 최적화 Clearscope·Surfer·MarketMuse·Frase(en), 투어예약 Checkfront·Rezdy·FareHarbor·TrekkSoft(en), 이메일보안 Proofpoint·Mimecast·Barracuda·Avanan(en), 의료기기 eQMS Qualio·Greenlight Guru·MasterControl·ETQ Reliance(en), 2027 부가가치세 신고 기한(2026년 2기 1월 25일·4월 26일·7월 26일·간이 1년 1회·예정고지 50%), 2027 법인세 신고·세율(10·20·22·25% 인상·3월 31일·성실신고 4월 30일·중간예납 8월 31일·분납), 해외주식 양도소득세(연 250만 원 공제·22%·5월 31일·지방세 8월 2일·손익통산·배당 15.4%), 국세 체납 대응(납부기한 연장 9개월·압류·매각 유예 1년·가산세 0.022%/3%+월 0.67%·압류 해제), 예금 이자 세금(15.4%·비과세 종합저축 5,000만 원·ISA 200/400만 원·예금자보호 1억 원·금융소득 2,000만 원), 중대재해처벌법(5인 이상 전면·사망 1년/10억·법인 50억·안전보건관리체계 9가지·반기 점검), 근로자 휴가지원사업(20+10+10만 원 40만 원·2027 정부안 21만 명·기업 단위 신청), 청년 내일채움공제 부활 추진·재직자 우대 저축공제(월 10~50만 원·기업 20/40%·청년 90% 감면), 금연치료 건강보험·금연캠프(연 3차수·6회 상담·1~2회 20%·3~6회 무료·4박 5일 무료), 건축물대장·등기사항증명서(건축물대장 무료·등기부등본 인터넷 1,400원·방문 1,600원·열람 1,100원·소유자 무료), GIS 지리공간 ArcGIS Online·Mapbox·CARTO·Felt(en), 컨택센터 CCaaS Talkdesk·Five9·NICE CXone·Genesys Cloud(en), 보안 인식교육 KnowBe4·Proofpoint·Hoxhunt·Riot(en), 렌터카 소프트웨어 Rentle·HQ Rental Software·TSD·FlexiRent(en), 홈케어 WellSky·AlayaCare·MatrixCare·AxisCare(en), 모기지 LOS Encompass·LendingPad·Arive·MeridianLink(en), 안내전화 Ruby·Smith.ai·AnswerConnect·LEX Reception(en), 온라인 교정 Filestage·Ziflow·ReviewStudio·GoVisually(en), 데이터 관측 Monte Carlo·Bigeye·Sifflet·Datafold(en), 탄소회계 Watershed·Persefoni·Sweep·Greenly(en), 착오송금 반환지원(5만~1억 원·1년·회수비용 8~18%·지급명령), 보이스피싱 피해자산 환급(지급정지 3영업일·채권소멸 2개월·환급 14일·2026-10 가상자산), 학교폭력 조치 1~9호 학생부 보존·삭제 심의·2027 대입 전 전형, 지방세 분할납부·카드 무이자 할부·자동이체·전자송달 세액공제(250~1,600원), 2027 노인일자리 130만 개(공익 월 29만 원·역량활용 월 77만 원·12월 24일 모집), 임신 산전검사·NIPT(초음파 7회 급여·NIPT 30~85만 원·국민행복카드 100만 원), 추나요법 연 20회·첩약 6개 질환(2026-12-31 종료 예정), 도수치료 관리급여 43,850원·체외충격파·3대 비급여 실손(350만 원·50회·5세대 면책), 2027 햇살론(일반 1,500만·특례 1,000만·유스 1,200만·이자 50% 페이백 예정·민생지킴대출), 화물차 유가보조금(경유 213원/ℓ·유가연동 1,700원 초과분 70%·유류구매카드), 적층제조 MES 3YOURMIND·Authentise·GrabCAD Streamline Pro·Formlabs(en), 양조장·와이너리 Breww·Ekos·Beer30·Vinosmith(en), 장례식장 관리 Gather·Passare·Parting Pro·Halcyon(en), 견인·출동 Towbook·Beacon·Dispatch Anywhere·TOPS(en), 폐기물·덤프스터 Docket·CurbWaste·Hauler Hero·Starlight(en), 세탁소·코인빨래방 CleanCloud·SMRT·Cents·Curbside Laundries(en), 이삿짐 CRM MoveitPro·SmartMoving·Supermove·Oncue(en), 약국관리 PioneerRx·Liberty Software·PrimeRx·ScriptPro(en), 스포츠 팀·리그 TeamSnap·SportsEngine·Stack Team App·Jersey Watch(en), 무술 도장 Kicksite·MyStudio·Spark Membership·DojoExpert(en), 개명허가·개명신고, 2027 초등학교 입학·취학통지서·방과후학교, 국적이탈·국적회복·복수국적, 학점은행제·독학학위제·검정고시, 성년후견·한정후견·특정후견, 비급여 진료비 확인·환급, 대부업 최고금리·불법사금융, 중고거래 사기 대응, 보청기 건강보험 급여, 치매검사·치매안심센터·치매치료관리비, 캠핑장·RV파크 Campspot·Newbook·ResNexus·RoverPass(en), 마리나·보트야드 Dockwa·Storable Molo·Harbour Assist·Marina Master(en), 사격장·FFL coreSTORE·Trident 1·Gearfire·Celerant(en), 합법 디스펜서리 POS Flowhub·BLAZE·Treez·Dutchie(en), 전당포 Bravo·PawnMaster·PawnSnap·PawnOS(en), 경비·순찰 TrackTik·Silvertrac·QR-Patrol·GuardsPro(en), 아트 갤러리 Artwork Archive·Artlogic·Art Galleria·ArtSystems(en), 컴플라이언스 아카이빙 Smarsh·Global Relay·Theta Lake·Pagefreezer(en), 임상시험 EDC Castor·OpenClinica·REDCap Cloud·Medidata(en), 인쇄소 MIS Printavo·shopVOX·Ordant·PressWise(en), 2027 호스피스·완화의료(입원형·가정형·자문형·본인부담 5%·가정형 수가 인상), 외화예금·달러 RP·환테크 세금(이자 15.4%·환차익 비과세·환전 우대 90%), 신용카드 할부 철회권·항변권(7일·20만 원·3개월), 2027 스포츠강좌이용권(월 10만 5천 원·장애인 월 11만 원), 식당 식중독 음식물배상책임보험·보건소 신고, 비만치료제 위고비·마운자로·삭센다 비용·실손(비만 E66 면책), 주택담보대출 갈아타기·대환대출(6개월·10억·중도상환수수료·스트레스 DSR), 2027 농업직불금(공익직불 3조 원·비진흥지역 밭 25% 인상·전략작물·청년농), 사설 견인차 법정 요금·구난동의서(10km 72,200원·과태료 50만 원), 탈모 치료 비용·실손(모발이식 350만~900만 원·노화 탈모 면책), 베이커리·제과 ERP CyBake·FlexiBake·BakeSmart·Orderific(en), 케이터링·연회 Total Party Planner·Curate·Tripleseat·Caterease(en), 플로리스트 POS Floranext·BloomNation·Curate·Details Flowers(en), 주얼리 POS Swim·Jewel360·The Edge·CaratIQ(en), 음원 로열티 Curve·Label Engine·Revelator·Soundcharts(en), 타이틀·에스크로 Qualia·SoftPro·RamQuest·ResWare(en), HOA·커뮤니티 관리 Vantaca·CINC·FRONTSTEPS·Caliber(en), 세차 DRB·ICS·Washify·Momentum(en), 자판기 관리 Cantaloupe·Nayax·VendSoft·PayRange(en), 타투 스튜디오 DaySmart Body Art·TattooPro·Tattoo Studio Pro·Porter(en), 2027 e-아포스티유·영사확인·범죄경력회보서(온라인 42종 무료·방문 1,000원), 프랜차이즈 가맹계약·정보공개서 14일·가맹금 반환·갱신 10년, 2027 근로장려금·자녀장려금(3월 반기·5월 정기·최대 165/285/330만 원·2027년 귀속 180/310/360만), 공공도서관 전자책·책이음 3,064관·책바다 5,800원·희망도서 바로대출, 보톡스·필러·쁘띠성형 비용·실손(미용 비급여 면책·주름 2만 원부터), 풍수해·지진재해보험(보험료 55~100% 지원·주택 자부담 16,600원), 시민안전보험(서울 최대 2,500만 원·지반침하·나주 36개 항목), 만 65세 경로우대·지하철 무임·KTX 평일 30%·고궁 무료, 어린이 국가예방접종 19종·영유아 건강검진 8차·2027 HPV 9가, 아파트 주차장 길막·이중주차(일반교통방해·업무방해·과태료 500만 원, 무인 주문 키오스크 GRUBBRR·Bite·Mashgin·KioskBuddy(en), 묘지·추모공원 관리 Chronicle·PlotBox·CemSites·webCemeteries(en), 승마장·마방 BarnManager·Stable Secretary·Equicty·Equine Office(en), 도서관 ILS Koha·Follett Destiny·Atriuum·OPALS(en), 협회·회원 관리 Wild Apricot·iMIS·MemberClicks·GrowthZone(en), 비행학교·FBO Flight Schedule Pro·MYFBO·Total FBO·FlightCircle(en), 주차허가·단속 Ops-Com·T2 Systems·Passport·ParqEx(en), 발렛파킹 Oobeo·FLASH Valet·SMS Valet·O-Valet(en), 농장 관리 Farmbrite·Tend·Croptracker·AgriWebb(en), 택시 배차 TaxiCaller·iCabbi·Autocab·YelowSoft(en), 무료 폰트·이미지 저작권 합의금 대응, 국민연금·공무원연금·사학연금·공적연금 연계, 가정폭력·스토킹 접근금지·피해자보호명령, 2027 발달재활서비스 바우처, 산후조리원 환불·서울형 안심 산후조리원, 면세점 구매 한도·해외여행 면세 범위, 2027 평생교육이용권, 2027 귀농·귀촌 지원금·융자, 다문화가족 지원·다누리콜센터, 금연구역·흡연 과태료·합성니코틴 전자담배, 수영장 서비스 소프트웨어 Skimmer·Pool Brain·Paythepoolman·Pool Office Manager, 지붕·외장 CRM Roofr·JobNimbus·AccuLynx·Leap, 자동차 딜러 DMS CDK Global·Reynolds &amp; Reynolds·Dealertrack·Tekion, 부동산 CRM Follow Up Boss·BoldTrail(kvCORE)·BoomTown·Real Geeks, 재무설계사 CRM Wealthbox·Redtail·Orion·Black Diamond, 스태핑 ATS Bullhorn·JobDiva·Avionté·Tracker, 항공 MRO CAMP·Traxxall·Veryon·Corridor, 인테리어 디자인 Houzz Pro·DesignFiles·Studio Designer·Design Manager, 물리치료 EMR WebPT·Insight by WebPT·Prompt·Raintree, 시니어 리빙 PointClickCare·Yardi Senior Living·ECP·Aline, 온라인·홈쇼핑 청약철회 7일·환불, 2027 다자녀 가구 지원, 2027 운전면허 취득 절차·수수료 86,000원, 신용카드 연회비 해지 환급, 자동차 리콜·제작결함 신고·무상수리, 청탁금지법 금품·접대 한도, 공익신고자 보호·보상금·포상금, 2027 종합소득세 신고, 대한법률구조공단 무료 법률구조, 국내 입양·가정위탁 지원금·입양휴가, 치과 기공소 관리 소프트웨어 LabStar(3Shape LMS)·Seazona·Magic Touch·Evident, 언어·작업치료(SLP/OT) EMR Ambiki·Fusion(Ensora)·SimplePractice, ABA 행동치료 EMR Motivity·CentralReach·RethinkBH·Hi Rasmus, 성형외과·메드스파 EMR Symplast·PatientNow·Zenoti·Nextech, 영상의학 클라우드 PACS/RIS PostDICOM·Medicai·RamSoft·Ambra(Intelerad InteleShare), 안과 EMR ModMed EMA·Nextech·MaximEyes·Compulink, 응급·워크인 EMR Experity·Elation·athenaOne·AdvancedMD, 정신건강·재활 EHR ICANotes·Valant·Sunwave·Kipu, 민간조사 사건관리 CROSStrax·Trackops·CaseWyze·Kaseware, 송달·법률문서 집행 ServeManager·Proof·PST·ServeNow(en), 범죄경력·아동·노인·장애인학대 전력조회 온라인 발급·동의서, 민사조정 신청·인지대 1/10·조정조서 강제집행, 2027 국립공원 야영장·대피소·생태탐방원 추첨 예약, 2027 연말정산 인적공제·부양가족 요건, 2027 중소기업 취업자 소득세 감면, 사전연명의료의향서·연명의료결정제도, 2027 농지연금 가입조건·월지급금, 가압류·가처분 신청·선담보·2주 제소명령, 교도소·구치소 접견 예약·보관금품, 장기기증·장기이식 대기자 등록, 법정 속기록 소프트웨어 Case CATalyst·Eclipse·ProCAT·StenoCAT, 온라인 공증 BlueNotary·OneNotary·Proof·Stavvy, 보석보증 Captira·BailBooks·eBail·BailTrack, 경매장 AuctionFlex·HiBid·LiveAuctioneers·Proxibid, 위탁판매 POS ConsignCloud·SimpleConsign·Ricochet·Liberty, 포토부스 dslrBooth·LumaBooth·Snappic·Darkroom Booth, DJ CRM DJ Event Planner·Check Cherry·Vibo, 리무진 배차 Moovs·Limo Anywhere·GroundAlliance(en), 전세버스 Coach Manager·Distinctive·Saucon·Betterez, 드론 플릿 Airdata·DroneDeploy·PIX4Dcloud·Aloft(en), 캠핑카 구조변경(튜닝) 승인·튜닝검사·차고지 증명, 배달 라이더 유상운송보험·산재·고용보험, 소규모주택정비(모아타운·가로주택·소규모재건축·소규모재개발), 건설근로자 퇴직공제·전자카드, 온누리상품권 할인·한도·2027 개편, 옥외광고물(간판·입간판·현수막) 허가·신고·과태료, 학원·교습소 설립 등록·시설기준·등록면허세, 인공관절·허리디스크 수술비·실손·본인부담상한제, 발달장애인 주간활동·방과후활동·최중증 통합돌봄, 지역사회서비스투자사업 바우처, 영문 EMS ePCR ESO·ImageTrend·ZOLL emsCharts·AngelTrack, 소방 RMS First Due·ESO Fire RMS·Vector Solutions·RedNMX, 경찰 RMS·증거 Axon Evidence·Mark43·CentralSquare·CivicEye, 지자체 수도요금청구 Muni-Link·CUSI·Tyler Incode·BS&A, 정화조·이동식화장실 ServiceCore·PumpDocket·SepticCycle·LayCor, 제설 Yeti·Plowdesk·Plow360·CrewTracker, 자동차 디테일링·썬팅/PPF OrbisX·Urable·Mobile Tech RX·Tint Wiz, CNC 머신숍 ERP ProShop·JobBOSS²·E2·Fulcrum, EV 충전 ChargePoint·AmpUp·EV Connect·SWTCH, 식품안전 HACCP Safefood 360°·FoodLogiQ·FoodDocs·Mitti(en), 2027 청년문화패스, 2027 청약 특별공급, 2027 골다공증 골밀도·치료제, 국민연금 크레딧(출산·군복무·실업), 공증 종류·수수료·강제집행, 중장년내일센터·여성경력온센터(구 새일센터), 오피스텔 주거용 전환·세금, 묘지·봉안·자연장, 2027 자립준비청년 자립수당·자립정착금, 일차의료 만성질환관리(동네의원 본인부담 20%), 영문 휴대폰·전자제품 수리점 RepairDesk·RepairShopr·RepairQ·CellSmart, 관세·무역 컴플라이언스 Avalara·Descartes·E2open·Zonos, 패션 PLM Delogue·Backbone(Bamboo Rose)·Centric·Techpacker, 동물보호소 Shelterluv·PetPoint·ShelterBuddy·Pawlytics, 비응급 환자 이송(NEMT) Bambi·RouteGenie·MediRoutes·WellRyde, 스쿨버스 배차 Transfinder·Tyler Traversa·Busology·Bytecurve, 고철·재활용 POS WeighPay·ScrapRight·Wastebits·ReMatter, 레미콘 배차 Sysdyne·Command Alkon·Jonel·Marcotte, 지자체 인허가 Tyler EnerGov·Accela·OpenGov·CivicPlus, 공원·체육시설 CivicRec·RecTrac·ACTIVE Net·RecDesk(en), 뺑소니·무보험차 정부보장사업·무보험차상해, 항공 수하물 몬트리올협약 1,519 SDR·PIR, 쏘카·그린카 카셰어링 사고 면책금·휴차료, 공무원 겸직 허가(유튜브·블로그·임대업·외부강의 사례금), 명도소송·점유이전금지가처분·강제집행 비용, 위반건축물 이행강제금·양성화 특례, 국립묘지(현충원·호국원) 안장·합장, 당뇨병 CGM·인슐린 펌프 요양비, 회복기 재활의료기관 입원 기간, 결혼이민(F-6)·혼인귀화, 영양사·식이치료 실무 SaaS Practice Better·Healthie·Nutrium·That Clean Life(en), ISP 빌링 Splynx·Sonar·UISP·WispHub(en), 부동산 감정평가 Anow·TOTAL(a la mode)·SFREP·ClickFORMS/NightHawk(en), 여행사 CRM Travefy·TravelJoy·Tern·Safari Portal(en), 영화·영상 제작 관리 StudioBinder·Yamdu·SetHero·Assemble(en), MSP RMM·PSA Syncro·Atera·NinjaOne·ConnectWise(en), 세무사무소 세금신고 Drake·Lacerte·ProConnect·ProSeries(en), AI 의료 기록 Heidi·Freed·Nabla·Abridge·Suki(en), 이민법 사건관리 Docketwise·LollyLaw·INSZoom·eimmigration(en), 버추얼 스테이징 Virtual Staging AI·BoxBrownie·Styldod·roOomy(en), 외국인 근로자 출국만기·귀국비용·보증보험, 농지취득자격증명, 해외금융계좌 신고, 정보공개청구·행정심판, 개인정보 유출·열람청구, 실버타운(노인복지주택), 부동산 거래신고·자금조달계획서, 디딤씨앗통장(아동발달지원계좌), 전동휠체어·전동보장구 급여, 청년도전지원사업, A/E·건축설계 회사 관리 Monograph·BQE CORE·Deltek Ajera·Unanet AE(en), 추심 대행 Collect!·Simplicity(Finvi)·TCN·Debt$Net(en), 대출 서비스 Nortridge·Bryt·LoanPro·TurnKey Lender(en), 크리에이티브 에이전시 Productive·Function Point·Scoro·Accelo(en), 주유소·편의점 백오피스 PDI CStore Essentials·Petrosoft CStoreOffice·Modisoft·Neo Office(en), 운전학원 Zutobi·Greenlight·Driving School Manager·DriveOS(en), 사회서비스 케이스 관리 Casebook·CharityTracker·Bonterra Apricot·CaseWorthy(en), 소방 방호 점검 Inspect Point·BuildingReports·FireLab Aries·ZenFire(en), 복리후생 관리 Employee Navigator·bswift·Selerix·PlanSource(en), 주류점 POS NRS·KORONA POS·Bottle POS·Cloud Retailer(en), 소비자원 피해구제·분쟁조정, 개발제한구역 행위제한·보전부담금, 근로계약서·임금명세서 과태료, 실화책임법·화재보험 구상, 촉법소년·소년보호처분 1~10호, 국세 불복(이의신청·심사·심판·감사원), 암표 처벌·공연 티켓 취소 수수료, 아동학대·노인학대 신고·처벌, 마약·대마 처벌 기준, 근로자 생활안정자금, 2026년 12월 21일 스물아홉 번째 20편 — 영문 10편(해운·선박 관리 Veson IMOS·SERTICA·Danaos·MariApps PAL, 보조금 심사 Submittable·Fluxx·SmartSimple·Blackbaud Grantmaking, 동문 모금 Almabase·Graduway·GiveCampus·Gravyty Raise, 구독 빌링 Chargebee·Zuora·Recurly·Maxio, eDiscovery Relativity·Everlaw·Logikcull·DISCO, 영상 호스팅 Vimeo·Wistia·Brightcove·Mux, 부동산 거래관리 dotloop·SkySlope·BoldTrail BackOffice·TransactionDesk, 콜트래킹 CallRail·CallTrackingMetrics·Invoca·WhatConverts, 평판관리 Birdeye·Podium·Reputation·GatherUp, 크리에이터 멤버십 Patreon·Ko-fi·Buy Me a Coffee·Memberful)(en), 분실물·습득물 LOST112·보상금 5~20%·점유이탈물횡령, 대한항공·아시아나 마일리지 10년·가족합산·공제표, 성장호르몬 주사·성조숙증 급여, 디지털 성범죄·불법촬영물·딥페이크 삭제지원, 공익사업 토지보상·수용재결 이의신청, 지역주택조합 30일 철회·환불, 전문연구요원·산업기능요원, 외국인 유학생 D-2·D-4 시간제 취업, 통신비밀보호법 불법녹음·도청, 일상돌봄 서비스), 2026년 12월 21일 서른 번째 20편 — 영문 10편(업무 자동화 Zapier·Make·n8n·Workato, HR·급여 BambooHR·Rippling·Gusto·Paylocity, AI 글쓰기 Jasper·Copy.ai·Grammarly·Writer, 온라인 시험 감독 Honorlock·ProctorU·Respondus·Examity, 차량 정비 Fleetio·Fullbay·Whip Around·TMT Fleet Maintenance, 출입통제 Verkada·Brivo·Kisi·Avigilon Alta, 이메일 검증 ZeroBounce·NeverBounce·MillionVerifier·Emailable, AI 검색 노출 Profound·Semrush AI Toolkit·Otterly.AI·Peec AI, 프랜차이즈 관리 FranConnect·BrandWide·Naranga·Zors, 내부고발 핫라인 NAVEX EthicsPoint·AllVoices·EQS Integrity Line·FaceUp), 한국어 10편(2027 청년내일저축계좌·희망저축계좌, 재건축부담금, 주택임대사업자 등록·세제혜택, 2027 국민연금 개혁·조기·연기·분할·유족연금, 2027 교육급여, 아파트 입주자대표회의·관리규약, 외국인 건강보험, 서울 청년수당·경기 청년기본소득, 범죄피해자 구조금, 병역 입영연기·국외여행허가), 2026년 12월 21일 서른한 번째 20편 — 영문 10편(투자자 리포팅 Visible·Standard Metrics·Rundit, Reverse ETL Hightouch·Census(Fivetran Activations)·Polytomic·RudderStack, 특권접근관리 CyberArk·Delinea·BeyondTrust·Teleport, 클라우드 보안 태세 Wiz·Orca·Lacework(FortiCNAPP)·Sysdig, 영업 수수료 CaptivateIQ·Xactly·Varicent·Qobra, CPQ Salesforce Revenue Cloud·DealHub·Conga·Vendavo, 매출채권 자동화 Versapay·Invoiced(Flywire)·Upflow·Growfin, 자금관리 Modern Treasury·Trovata·Kyriba·Nomentia, 공급망 위험 SecurityScorecard·BitSight·UpGuard·OneTrust, 테스트 관리 TestRail·Zephyr·Xray·Qase), 한국어 10편(해외 이사화물 통관·자동차 반입 세금, 재외동포 F-4 비자·거소신고·건강보험·부동산, 유산·사산휴가·난임치료휴가, 임산부 교통비, 퇴직소득세·퇴직금 중간정산, 주민세, 상조 회원권 해지·환급, 장애인 의무고용·부담금, 입학준비금·교복 지원, 생리휴가·생리공결, 2026년 12월 21일 서른두 번째 20편 — 영문 10편(소비자 VPN NordVPN·ExpressVPN·Surfshark·Proton VPN, 백신 Norton·Bitdefender·McAfee·ESET, 노트앱 Notion·Obsidian·Evernote·OneNote, 영상 편집 Descript·VEED·Kapwing·CapCut, 음원 유통 DistroKid·TuneCore·CD Baby·Ditto, 아마존 셀러 툴 Helium 10·Jungle Scout·SellerApp·Keepa, 노코드 앱 빌더 Bubble·Glide·Softr·FlutterFlow, 드롭쉬핑 AutoDS·DSers·Spocket·Zendrop, 비즈니스 이메일 Google Workspace·Microsoft 365·Zoho Mail·Fastmail, 자비출판 Amazon KDP·Draft2Digital·IngramSpark·Kobo Writing Life), 한국어 10편(2027 수산공익직불제, 2027 임업·산림 공익직불제, 북한이탈주민 정착지원, 제대군인 전직지원금·교육·창업, 퇴직연금 디폴트옵션·DC·DB·IRP, 일시적 2주택·주택 수 제외 특례, 농작물재해보험, 농막·농촌체류형 쉼터, 인구감소지역 지원, 농지전용·산지전용 부담금, 영어 튜터링 Preply·italki·Cambly·Verbling(en), 3D 프린팅·CNC·PCB JLCPCB·PCBWay·Xometry·Protolabs(en), 이력서 빌더 Zety·Teal·Kickresume·Rezi(en), 실시간 TV YouTube TV·Hulu + Live TV·Fubo·Sling(en), 명상 앱 Calm·Headspace·Balance·Insight Timer(en), 프리랜서 마켓 Upwork·Fiverr·Toptal·Contra(en), LLC 설립 ZenBusiness·Bizee·LegalZoom·Northwest(en), 가계부 앱 YNAB·Monarch·Copilot·Rocket Money(en), 온라인 심리상담 BetterHelp·Talkspace·Cerebral·Headway(en), 전자책·오디오북 구독 Kindle+·Audible·Everand·Kobo Plus(en), 2027 골프장 그린피·개별소비세, 지하철·버스 하차 미태그·환승, 고속버스·시외버스 취소수수료·할인, 국민참여형 국민성장펀드, 주민등록번호 변경, 건강기능식품 표시·광고·환불, 2027 해외취업 정착지원금·연수사업, 장애인 콜택시·광역이동지원, 수능 응시료·원서접수·환불, 병행수입 정품 구분·A/S·환불, 2026년 12월 21일 서른네 번째 20편 — 영문 10편(홈 시큐리티 SimpliSafe·Ring·ADT·Vivint, 밀키트 HelloFresh·Blue Apron·Factor·Home Chef, 가상 우편함 iPostal1·Anytime Mailbox·Earth Class Mail·PostScan Mail, 세금신고 TurboTax·H&R Block·TaxSlayer·FreeTaxUSA, 휴대폰 요금제 Verizon·AT&T·T-Mobile·Mint Mobile, 음악 스트리밍 Spotify·Apple Music·YouTube Premium·Tidal, 클라우드 게이밍 Xbox Game Pass·PS Plus·GeForce NOW·Luna, 온라인 데이팅 Tinder·Bumble·Hinge·Match, 피트니스 앱 Peloton·Apple Fitness+·Google Health·Strava, 홈 워런티 American Home Shield·Choice·First American·Select), 한국어 10편(주택임대차분쟁조정위원회(수수료 1만~10만 원·14일 수락·집행력), 금융분쟁조정위원회 보험금 부지급(30·60·20일·2,000만 원 조정이탈금지), 고소·고발·반의사불벌죄(6개월·처벌불원서·불송치 이의 3개월), 청소년 알바·연소근로자(1일 7시간·수습 10% 감액 조건), 개인채무자보호법·불법 채권추심(7일 7회·채무자대리인), 의료급여 1·2종(본인부담·보상제·상한제·선택의료급여기관), 차상위계층·차상위 본인부담경감(중위 50%·14%·보험료 지원), 학교 밖 청소년 꿈드림(검정고시·건강검진·직접지원), 성폭력 피해자 지원(해바라기센터·국선변호사·공소시효), 환경분쟁조정(소음·악취·알선 3개월·재정 9개월), 2026년 12월 21일 서른다섯 번째 20편 — 영문 10편(신용점수 모니터링 myFICO·Experian·Equifax·Credit Karma, 어학 앱 Duolingo·Babbel·Rosetta Stone·Pimsleur, 사진 편집 Lightroom·Capture One·Luminar·Affinity, 온라인 안경·콘택트 Warby Parker·Zenni·EyeBuyDirect·LensDirect, 렌터스보험 Lemonade·State Farm·GEICO·Allstate, 펫시팅 Rover·Wag!·TrustedHousesitters·Meowtel, 식료품 배달 Instacart+·Walmart+·Amazon Fresh·Shipt, 항공권 특가 Going·Thrifty Traveler·Dollar Flight Club·Jack’s Flight Club, 유전자 가계도 AncestryDNA·23andMe·MyHeritage·FamilyTreeDNA, 온라인 매트리스 Casper·Purple·Saatva·Nectar), 한국어 10편(우체국 택배·소포·EMS 요금(등기 4,000원·일반 2,700원·방문 5,000원), 주말농장·도시농업 텃밭(2월 54곳·2,170원~33만 원), 성별정정 허가(인지 1,000원·송달료 33,840원), 재건축 안전진단·증축형 리모델링(1/10 요청·수직증축 3개층), 영양플러스(중위 80%·일부 65%), 지역아동센터(18세 미만·무료·13~20시), 청소년증(9~18세·무료·14일), 뉴:홈 공공분양(나눔 70%·선택 80%·일반 80~90%), 국민연금 임의가입·추납(2027년 10%·월 101,300원·119개월), 주민등록 세대분리(전입 14일·세대 분가))))), 2026년 12월 21일 서른여섯 번째 20편 — 고수익 주제 가이드 — 영문 10편(상업용 자동차보험 Progressive Commercial·GEICO·Hiscox·NEXT, 사이버 배상책임보험 Coalition·Cowbell·Corvus·Chubb, 산재보험 Pie·biBERK·The Hartford·NEXT, 일반배상책임보험 NEXT·Hiscox·Thimble·Simply Business, 정기생명보험 Policygenius·Ladder·Ethos·Fabric, 의료배상책임보험 The Doctors Company·ProAssurance·MedPro·Coverys, 카드결제 수수료 Helcim·Stax·Payment Depot·Square, 세금 구제 Optima·Anthem·Community Tax·Larson, 사업자 한도대출 Bluevine·OnDeck·Fundbox·Amex Business Line of Credit, 온라인 유언·신탁 Trust & Will·LegalZoom·Nolo·Fabric), 한국어 10편(법인 가지급금·인정이자·소득처분(4.6%·1억 원 460만 원), 2027 가업상속공제 개편(20년·경영연수×20억·최대 1,000억·사후관리 10년), 통합투자세액공제(중소 10%·추가 10%·1억 원 1,700만 원), 2027 수출바우처(중기부 3,137억·산업바우처 최대 2억), 꼬마빌딩·비주거용 부동산 감정평가와 상속·증여세(평균 71% 추징), 대주주 국내주식 양도소득세(종목당 50억·20%/25%·12월 28일 마감), 골프공·레이저 거리측정기(1더즌 33,000~75,900원·측정기 129,000~699,000원), 캠핑 인산철 파워뱅크·차량용 냉장고(1,000Wh급 89만~99만 원·KC 62619), 세무조사 대응(사전통지 20일·과세전적부심사 30일·불복 90일), 직장인 신용대출·마이너스통장 금리(5.25~6.65%·DSR 약정 한도 전액)), 2026년 12월 21일 서른일곱 번째 20편 — 고수익 주제 가이드 — 영문 10편(엄브렐라 배상책임보험 GEICO·State Farm·Chubb·Progressive, 장기 소득보장보험 Breeze·Guardian·Principal·MassMutual, 중소기업 건강보험 ICHRA·QSEHRA·Gusto·Rippling, 화물 팩토링 RTS·Apex·Triumph·OTR, 이행보증보험 JW Surety·Bryant·Hiscox·NFP, D&O 배상책임보험 Vouch·Embroker·Hiscox·Chubb, 무역신용보험 Allianz Trade·Atradius·Coface·Credendo, 미국 해외계좌 신고 FBAR·Form 8938, H-1B·영주권 스폰서 비용, 소기업 401(k)·SEP·SIMPLE IRA Vestwell·Guideline·Ascensus), 한국어 10편(건설업 등록기준, 해외부동산 취득·보유·임대·양도 신고 2억 원·6월 30일, 화장품 제조업·책임판매업 등록, 엔젤투자 소득공제 100/70/30%·종합소득 50%, 의료기기 품목허가·인증·신고 수수료, 나라장터 조달 입찰·직접생산확인·벤처나라·혁신제품, 공탁금 출급·회수·형사공탁, 변호사 선임료·성공보수, 세무사 기장료·세무조정료, 비영리법인·공익법인 설립)과 생활 {_n_life}편</span></li>'
            '</ul>'))

        faqs = faqs_from(frag)
        url_path = f'guides/{g["slug"]}.html'
        ld = {"@context": "https://schema.org", "@graph": [
            crumbs([("홈", ""), ("가이드", "guides/"), (plain(g["title"]), url_path)]),
            {"@type": "Article", "headline": plain(g["title"]), "description": plain(g["desc"]),
             "url": SITE_URL + url_path, "datePublished": g.get("published", LASTMOD),
             "dateModified": g.get("updated", LASTMOD), "inLanguage": lang,
             "isAccessibleForFree": True, "articleSection": g["cat"],
             "author": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
             "publisher": {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL},
             "mainEntityOfPage": {"@type": "WebPage", "@id": SITE_URL + url_path}},
        ]}
        if faqs:
            ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs]})

        head = (f'<nav class="crumbs"><a href="../">홈</a> &rsaquo; <a href="./">가이드</a> '
                f'&rsaquo; <span>{esc(g["cat"])}</span></nav>\n'
                f'<header class="post">\n<p class="kicker">{esc(g["kicker"])}</p>\n'
                f'<h1>{esc(g["title"])}</h1>\n'
                f'<p class="postmeta"><b>{esc(g.get("updated", LASTMOD))} 확인</b> · '
                f'읽는 시간 약 {g.get("readmin", 8)}분 · 공식 출처 {g.get("nsrc", 3)}곳 대조</p>\n'
                f'<p class="postmeta">{esc(g["cat"])} 가이드 · {esc(SITE_NAME)}</p>\n</header>')

        body = head + "\n" + frag
        page = fill(SHELL, TITLE=esc(g["title"]), DESC=esc(plain(g["desc"])),
                    KEYWORDS=esc(g["keywords"]), VERIFY=CLUE_VERIFY, URL=SITE_URL + url_path,
                    SITE_NAME=SITE_NAME, JSONLD=jsonld(ld), CSS=CSS, BODY=body,
                    LANG=lang, OGLOCALE=("en_US" if lang == "en" else "ko_KR"),
                    LASTMOD=g.get("updated", LASTMOD), CLUE_SLOT=CLUE_SLOT, CLUE_TAG=CLUE_TAG)
        rendered[g["slug"]] = page
        with open(os.path.join(BASE, g["slug"] + ".html"), "w", encoding="utf-8") as f:
            f.write(page)

    # ── 허브 ────────────────────────────────────────────────────────────
    with open(os.path.join(BASE, "_content", "_index.html"), encoding="utf-8") as f:
        hub = f.read()

    cats = []
    for g in guides:
        if g["cat"] not in cats:
            cats.append(g["cat"])
    # AI·개발·지원사업·공공데이터·업무·생산성은 허브 본문에서 직접 링크하므로
    # 카드 목록에서는 빼고, 생활 가이드만 카드로 묶는다. (요약 표에는 전부 실린다)
    NON_CARD_CATS = {"AI·개발", "웹 개발", "지원사업", "공공데이터", "업무·생산성"}
    cats = [c for c in cats if c not in NON_CARD_CATS]
    cards, table = [], []
    for c in cats:
        cards.append(f'<p class="pill a">{esc(c)}</p>')
        cards.append('<div class="gcards">')
        for g in [x for x in guides if x["cat"] == c]:
            cards.append(f'<a class="gcard" href="{g["slug"]}.html">'
                         f'<span class="gcat">{esc(g["cat"])} · {g.get("readmin", 8)}분</span>'
                         f'<span class="gt">{esc(g["title"])}</span>'
                         f'<span class="gd">{esc(short(g["desc"]))}</span></a>')
        cards.append('</div>')
    for g in guides:
        table.append(f'<tr><td class="n">{esc(g["cat"])}</td>'
                     f'<td><a href="{g["slug"]}.html">{esc(g["title"])}</a></td>'
                     f'<td class="num">{esc(g.get("key", ""))}</td></tr>')
    table_html = ('<div class="tbl"><table><thead><tr><th>분류</th><th>가이드</th>'
                  '<th>한 줄 핵심</th></tr></thead><tbody>' + "".join(table) + '</tbody></table></div>')

    hub = hub.replace("{{GUIDE_CARDS}}", "\n".join(cards)).replace("{{GUIDE_TABLE}}", table_html)
    faqs = faqs_from(hub)
    hub_path = "guides/"
    ld = {"@context": "https://schema.org", "@graph": [
        crumbs([("홈", ""), ("가이드", hub_path)]),
        {"@type": "CollectionPage", "name": meta["hub"]["title"], "description": meta["hub"]["desc"],
         "url": SITE_URL + hub_path, "inLanguage": "ko",
         "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL}},
        {"@type": "ItemList", "numberOfItems": len(guides),
         "itemListElement": [{"@type": "ListItem", "position": i, "name": plain(g["title"]),
                              "url": SITE_URL + f'guides/{g["slug"]}.html',
                              "description": plain(g["desc"])} for i, g in enumerate(guides, 1)]},
    ]}
    if faqs:
        ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faqs]})

    head = (f'<nav class="crumbs"><a href="../">홈</a> &rsaquo; <span>가이드</span></nav>\n'
            f'<header class="post">\n<p class="kicker">GUIDES · AI·개발 + 생활 · 2026년 12월</p>\n'
            f'<h1>{esc(meta["hub"]["title"])}</h1>\n'
            f'<p class="postmeta"><b>{LASTMOD} 확인</b> · 가이드 {len(guides)}편 · '
            f'한 편당 6~12분</p></header>')
    page = fill(SHELL, TITLE=esc(meta["hub"]["title"]), DESC=esc(plain(meta["hub"]["desc"])),
                KEYWORDS=esc(meta["hub"]["keywords"]), VERIFY=CLUE_VERIFY, URL=SITE_URL + hub_path,
                SITE_NAME=SITE_NAME, JSONLD=jsonld(ld), CSS=CSS, BODY=head + "\n" + hub,
                LANG="ko", OGLOCALE="ko_KR", LASTMOD=LASTMOD, CLUE_SLOT=CLUE_SLOT, CLUE_TAG=CLUE_TAG)
    with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)

    # ── build.py 가 읽는 목록 ────────────────────────────────────────────
    out = {"generatedAt": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
           "hub": {"title": meta["hub"]["title"], "desc": meta["hub"]["desc"], "path": "guides/",
                   "url": SITE_URL + "guides/"},
           "guides": [{"slug": g["slug"], "cat": g["cat"], "title": g["title"],
                       "desc": plain(g["desc"]), "updated": g.get("updated", LASTMOD),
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

    print(f"guides: {len(guides)}편 + 허브 | html: {len(guides) + 1}장")
    for g in guides:
        p = os.path.join(BASE, g["slug"] + ".html")
        print(f"  {g['slug']:<38} {os.path.getsize(p):>7,} bytes")


if __name__ == "__main__":
    main()
