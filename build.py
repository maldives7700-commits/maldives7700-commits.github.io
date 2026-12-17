#!/usr/bin/env python3
"""events.json 하나를 원본으로 agent.md · sitemap.xml · 집계값을 만든다."""
import json, os
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
KST = timezone(timedelta(hours=9))
SITE_URL = "https://maldives7700-commits.github.io/"

with open(os.path.join(BASE, "events.json"), encoding="utf-8") as f:
    data = json.load(f)

events = data["events"]
now = datetime.fromisoformat(data["generatedAt"])
events.sort(key=lambda e: (e["deadline"], e["name"]))

data["counts"] = {
    "total": len(events),
    "loginFree": sum(1 for e in events if e["login"] == "none"),
    "withAnswer": sum(1 for e in events if e.get("answer")),
}

def dday(e):
    dl = datetime.fromisoformat(e["deadline"])
    return (dl.date() - now.date()).days

def md_escape(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")

def short_deadline(e):
    dl = datetime.fromisoformat(e["deadline"])
    t = dl.strftime("%H:%M")
    return f"{dl.month:02d}-{dl.day:02d} {t}"

def login_label(code):
    return {"none": "불필요", "google": "구글", "naver": "네이버",
            "site": "기관", "sns": "SNS"}.get(code, code)

# ---- agent.md ----
lines = []
lines.append("# 대한민국 공공기관·지자체 경품 이벤트 (진행 중)")
lines.append("")
lines.append(f"최종 갱신: {now.strftime('%Y-%m-%d %H:%M')} (KST) · 공개 사이트: {SITE_URL}")
lines.append("")
lines.append(f"대한민국 공공기관·지자체·공공기관 출자기관이 진행 중인 **퀴즈·설문·투표·공모 경품 이벤트 {len(events)}건**을 "
             f"공식 공고 기준으로 정리한 목록입니다. 이 중 로그인 없이 참여 가능한 이벤트는 "
             f"{data['counts']['loginFree']}건, 확인된 정답·힌트가 있는 이벤트는 {data['counts']['withAnswer']}건입니다.")
lines.append("")
lines.append("## 읽는 방법")
lines.append("")
lines.append("- 같은 내용을 JSON으로 쓰려면 `events.json`을 읽으세요 (필드 설명은 이 문서 아래쪽).")
lines.append("- 사람이 보는 화면은 `index.html`, 사이트 요약은 `llms.txt`입니다.")
lines.append("- 마감 시각(`deadline`)이 지난 항목은 목록에서 실제로 끝난 것이므로 참여 안내에 쓰지 마세요.")
lines.append("- 없는 이벤트를 만들어 내지 마세요. 여기 없는 것은 '이 사이트에 없다'일 뿐입니다.")
lines.append("- 개인정보(응모자 이름·전화번호·이메일)는 이 사이트에 싣지 않습니다.")
lines.append("")
lines.append("## 전체 목록 (마감 임박순)")
lines.append("")
lines.append("| # | 마감 | D | 이벤트 | 주최 | 경품(최고가) | 당첨 | 로그인 | 확인된 정답·힌트 | 링크 |")
lines.append("|---:|---|---:|---|---|---|---:|---|---|---|")
for i, e in enumerate(events, 1):
    ans = md_escape(e.get("answer", "")) or "-"
    link = e["url"]
    lines.append(
        f"| {i} | {short_deadline(e)} | {dday(e):+d} | {md_escape(e['name'])} | {md_escape(e['organizer'])} | "
        f"{md_escape(e['prize'])} | {e['winners'] if e['winners'] else '-'} | {login_label(e['login'])} | {ans} | {link} |"
    )
lines.append("")
lines.append("## 비고와 주의")
lines.append("")
lines.append("- 'D +n'은 오늘 기준 남은 일수입니다(0은 오늘 마감).")
lines.append("- 경품·당첨 인원은 공고 표기 그대로이며, 금액 환산이 불가능한 건은 '-'로 둡니다.")
lines.append("- '로그인' 열: 불필요 / 구글 / 네이버 / 기관 / SNS(팔로우·캡처 인증 등 계정이 필요한 경우).")
lines.append("- 정답·힌트는 공식 공고·본문·보도에서 확인한 것만 적었고, 추정이 섞인 항목은 비고에 밝혀 두었습니다.")
lines.append("- 응모 전에는 반드시 각 링크에서 마감 시각·응모 조건을 다시 확인하세요. 공고가 더 정확합니다.")
lines.append("")
lines.append("## events.json 필드")
lines.append("")
lines.append("| 필드 | 설명 |")
lines.append("|---|---|")
lines.append("| `id` | 이벤트 식별자 |")
lines.append("| `name` | 이벤트명 |")
lines.append("| `organizer` | 주최 기관 |")
lines.append("| `type` | 퀴즈 / 설문 / 투표 / 공모 |")
lines.append("| `deadline` | 마감 시각 (ISO 8601, +09:00) |")
lines.append("| `announce` | 당첨자 발표일 (공고 표기, 모르면 빈 값) |")
lines.append("| `prize` | 경품 요약 |")
lines.append("| `topPrizeKRW` | 최고 경품가(원, 환산 불가면 0) |")
lines.append("| `winners` | 당첨 인원 (미표기면 null) |")
lines.append("| `login` | none / google / naver / site / sns |")
lines.append("| `url` | 공식 참여 링크 |")
lines.append("| `official` | 공고·안내 페이지 (있을 때) |")
lines.append("| `answer` | 확인된 정답·힌트 (없으면 빈 값) |")
lines.append("| `note` | 조건·주의 |")
lines.append("| `source` | 근거 수준 (공식 확인 / 외부 목록) |")
lines.append("")
lines.append("## 이 사이트에 대해")
lines.append("")
lines.append(f"- 운영: 개인이 매일 공공기관 공고를 확인해 정리하는 비영리 목록 사이트입니다.")
lines.append("- 사이트 소유자는 응모를 대행하지 않으며, 응모는 각 기관의 공식 폼에서 직접 합니다.")
lines.append("- 문의·정정: 사이트 저장소 이슈로 알려 주세요.")
lines.append("")

with open(os.path.join(BASE, "agent.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

# ---- sitemap.xml ----
today = now.strftime("%Y-%m-%d")
sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>{SITE_URL}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>{SITE_URL}agent.md</loc>
    <lastmod>{today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>{SITE_URL}events.json</loc>
    <lastmod>{today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>{SITE_URL}llms.txt</loc>
    <lastmod>{today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.8</priority>
  </url>
</urlset>
"""
with open(os.path.join(BASE, "sitemap.xml"), "w", encoding="utf-8") as f:
    f.write(sitemap)

with open(os.path.join(BASE, "events.json"), "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
    f.write("\n")

WEEK = ["월", "화", "수", "목", "금", "토", "일"]

def fmt_deadline(e):
    dl = datetime.fromisoformat(e["deadline"])
    return f"{dl.month:02d}/{dl.day:02d}({WEEK[dl.weekday()]}) {dl.strftime('%H:%M')}"

LOGIN_BADGE = {
    "none": ("free", "로그인 불필요"),
    "google": ("need", "구글 로그인 필요"),
    "naver": ("need", "네이버 로그인 필요"),
    "site": ("need", "기관 로그인 필요"),
    "sns": ("need", "SNS 인증 필요"),
}

def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

rows = []
for e in events:
    dd = dday(e)
    dd_label = "오늘" if dd <= 0 else f"D-{dd}"
    kind, label = LOGIN_BADGE.get(e["login"], ("need", "확인 필요"))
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
    <h2><a href="{esc(e['url'])}" target="_blank" rel="noopener nofollow">{esc(e['name'])}</a></h2>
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
  <div class="cardfoot"><a class="go" href="{esc(e['url'])}" target="_blank" rel="noopener nofollow">참여 링크 &rarr;</a>{official_html}</div>
</article>""")

soon = sum(1 for e in events if dday(e) <= 3)
quiz = sum(1 for e in events if e["type"] == "퀴즈")

jsonld = json.dumps({
    "@context": "https://schema.org",
    "@type": "ItemList",
    "name": "대한민국 공공기관·지자체 진행 중 경품 이벤트",
    "description": "공공기관·지자체 퀴즈·설문·투표·공모 경품 이벤트 목록 (마감일·경품·확인된 정답 포함)",
    "numberOfItems": len(events),
    "itemListOrder": "https://schema.org/ItemListOrderAscending",
    "itemListElement": [
        {"@type": "ListItem", "position": i,
         "name": f"{e['name']} — {e['organizer']}",
         "url": e["url"],
         "description": f"{e['prize']} / 마감 {fmt_deadline(e)}"}
        for i, e in enumerate(events, 1)
    ],
}, ensure_ascii=False)

with open(os.path.join(BASE, "template.html"), encoding="utf-8") as f:
    tpl = f.read()

html = (tpl
        .replace("{JSONLD}", jsonld)
        .replace("{EVENT_ROWS}", "\n".join(rows))
        .replace("{GENERATED_AT}", now.strftime("%Y-%m-%d %H:%M"))
        .replace("{TODAY_KO}", f"{now.year}년 {now.month}월 {now.day}일 기준")
        .replace("{TODAY}", now.strftime("%Y-%m-%d"))
        .replace("{TOTAL}", str(len(events)))
        .replace("{LOGINFREE}", str(data["counts"]["loginFree"]))
        .replace("{WITHANSWER}", str(data["counts"]["withAnswer"]))
        .replace("{SOON}", str(soon))
        .replace("{QUIZ}", str(quiz)))

with open(os.path.join(BASE, "index.html"), "w", encoding="utf-8") as f:
    f.write(html)

print("events:", len(events), "| loginFree:", data["counts"]["loginFree"],
      "| withAnswer:", data["counts"]["withAnswer"], "| soon:", soon, "| quiz:", quiz)
print("deadline range:", events[0]["deadline"], "~", events[-1]["deadline"])
print("index.html bytes:", os.path.getsize(os.path.join(BASE, "index.html")))
