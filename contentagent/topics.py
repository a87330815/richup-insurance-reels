"""(계정 공통) 주제 검수 — 소재 후보를 점수화하고, 기준에 못 미치면 탈락시킵니다.

지점장 기준(2026-12-04):
  1) 최근 몇 주 안의 실제 뉴스·이슈여야 한다 (발표일 기준 최신성)
  2) 현직·예비 설계사가 "내 얘기다" 할 내용이어야 한다 (수수료·제재·판매중지·법규처럼 실무가 바뀌는가)
  3) 소비자용(청구법·용어·꿀팁)과 교과서 일반론은 탈락
  4) 정보 전달형도 좋지만, 지금 화제가 되는 쟁점과 연결될 때만 통과 (이슈성 정보형)
  5) 설계사가 AI를 영업에 쓰는 법도 좋다. 단, 당장 따라 할 수 있는 구체적 활용법만 (AI 활용형)
  6) 영업 노하우는 웹 검색으로 찾은 실제 자료, 적어도 2개월(60일) 이내 자료만 참고 (영업 노하우형)
  7) "리치업지점은 요즘 AI로 이걸 하고 있다, 같이 하자" — 지점이 실제로 운영 중인 것만 (지점 AI 사례형)
  8) 통과 소재가 없으면 억지로 만들지 않고 보고한다

갈래(type):
  뉴스형        최근 기사·보도자료 자체가 소재
  이슈성 정보형  topic_pool 정보 주제 중 최근 통과 뉴스와 연결되는 것
  AI 활용형     설계사 업무(보장분석·상담·TA·고객관리·콘텐츠)에 AI 를 쓰는 구체적 방법(최근 기사 근거)
  영업 노하우형  웹 검색으로 찾은 60일 이내 자료(references)를 근거로 한 현장 노하우
  지점 AI 사례형 계정 파일 branch_ai_practices 에 적힌, 지점이 실제로 쓰고 있는 AI 업무

  python -m contentagent --account richup topics <news.json> [--out 폴더] [--date YYYY-MM-DD]
    → 폴더/topics.json, 폴더/topics.md (통과·탈락과 사유). 통과 0건이면 종료코드 2.

계정 파일 "topic_review" 로 기준을 바꿀 수 있습니다(max_age_days, min_score, required 등).
"""
import json, re
from datetime import datetime, timedelta
from pathlib import Path

from .accounts import KST

DEFAULTS = {
    "required": False,       # True 면 대본(script.json)에 topic_review 기록이 없을 때 렌더를 막음
    "max_age_days": 14,      # 발표일이 이보다 오래되면 탈락
    "min_score": 6,          # 통과 점수
    "min_impact": 2,         # 설계사 직접 영향도 최소값
    "ai_max_age_days": 30,   # AI 활용형은 도구·사례 소개라 기준을 조금 넓게
    "ai_min_score": 5,       # AI 활용형은 화제성 기사 수가 적어 통과 점수를 1 낮춤
    "knowhow_max_age_days": 60,  # 영업 노하우 참고 자료는 60일(2개월) 이내 (지점장 2026-12-04)
}
TYPES = ("뉴스형", "이슈성 정보형", "AI 활용형", "영업 노하우형", "지점 AI 사례형", "지점 리쿠르팅형")

# 설계사 실무가 바뀌는 소식 — (이름, 가중치, 정규식)
IMPACT = [
    ("제재·처분", 3, r"제재|과징금|과태료|업무\s*정지|영업\s*정지|등록\s*취소|기관\s*경고|징계|검사\s*결과|적발|중징계|부당\s*영업|철퇴"),
    ("수수료·시책", 3, r"수수료|1200\s*%|천이백|분급|선지급|시책|정착\s*지원금|정착지원|환수|수당|판매\s*보수"),
    ("법규·감독규정", 3, r"보험업법|감독\s*규정|시행령|시행\s*세칙|모범\s*규준|입법\s*예고|개정안|법\s*개정|규제\s*강화|추가\s*규제|수수료\s*규제|룰\s*변경|가이드\s*라인|제도\s*개선|시행\s*예정|시행된다|본격\s*시행"),
    ("판매중지·상품개정", 3, r"판매\s*중지|판매\s*중단|판매\s*종료|절판|예정\s*이율|보험료\s*(인상|인하|오른|내린)|한도\s*(축소|하향|제한)|단종|상품\s*개정|개정\s*상품|무\s*·?\s*저해지|저해지|단기납"),
    ("모집질서·불완전판매", 3, r"승환|경유\s*계약|불완전\s*판매|설명\s*의무|특별\s*이익|모집\s*질서|내부\s*통제|완전\s*판매|명의\s*대여|작성\s*계약|허위\s*계약|부당\s*모집|비교\s*공시|판매\s*수수료\s*공시"),
    ("GA업계·채널", 2, r"\bGA\b|GA\s|GA[가-힣]|법인\s*보험\s*대리점|보험\s*대리점|대리점\s*협회|제판\s*분리|자회사형|판매\s*채널|스카우트|리크루팅|설계사\s*(이동|이탈|수|증가|감소|영입)|대형\s*GA|초대형"),
    ("자격·교육", 2, r"자격\s*시험|설계사\s*등록|위촉|보험\s*연수원|보수\s*교육|등록\s*요건|경력\s*설계사"),
]
# 설계사가 독자라는 신호
AUDIENCE = r"설계사|\bGA\b|GA\s|GA[가-힣]|대리점|모집인|모집|판매\s*채널|영업\s*현장|FC|RC|판매\s*조직|보험\s*영업"
INSURANCE = r"보험|GA|설계사|생명|라이프|손보|화재|해상|대리점|모집"

# 무조건 탈락 — (사유, 정규식)
REJECT = [
    ("소비자용 주제(청구법·꿀팁·가입 요령)", r"청구\s*(방법|하는\s*법|요령|팁)|보험금\s*(잘|제대로|빠르게)\s*받|꿀팁|알아\s*두면|가입\s*(요령|전\s*꼭|팁)|소비자\s*(유의|경보|주의보)|똑똑한\s*보험|보험\s*리모델링\s*팁|보험료\s*아끼|내\s*보험\s*찾"),
    ("용어 풀이·교과서 일반론", r"용어\s*(정리|풀이|설명)|뜻(은|이란)|이란\s*무엇|란\?|총\s*정리|A\s*to\s*Z|기초\s*상식|알기\s*쉽게|한눈에\s*보는\s*보험|보험의\s*기본"),
    ("홍보·사회공헌·행사성 기사", r"사회\s*공헌|봉사|기부|후원|나눔|ESG|캠페인|이벤트|기념식|시상식|홍보\s*대사|협약식|MOU|업무\s*협약|임직원|개최|행사|의\s*날|출범식|발대식|선포"),
    ("여러 소식 모음 기사(브리핑·이모저모)", r"브리핑|이모저모|\bPick\b|모음|오늘의\s*[가-힣]*\s*소식|外|단신|이슈\s*체크|주간\s*[가-힣]*\s*동향"),
    ("주가·실적·인사 기사", r"주가|목표\s*주가|배당|시가\s*총액|증권사\s*리포트|인사\b|부고|선임|취임|승진|신년사"),
    ("설계사와 무관한 일반 사고·생활 기사", r"교통\s*사고\s*(현장|발생)|화재\s*발생|날씨|여행자\s*보험\s*추천|펫\s*보험\s*추천"),
]

# AI 활용형
AI = r"\bAI\b|인공\s*지능|챗\s*GPT|ChatGPT|생성형|GPT|클로드|Claude|제미나이|Gemini|에이전트|LLM|자동화"
AI_TASK = (r"롤\s*플레잉|코칭|실전\s*교육|보험\s*상담|상담\s*활용|보장\s*분석|증권\s*분석|상담\s*(준비|기록|요약)|TA|스크립트|거절\s*처리|고객\s*관리|안내\s*문자|"
           r"문자\s*작성|콘텐츠|카드\s*뉴스|릴스|청약\s*서류|설계\s*(지원|비교)|비교\s*설명|녹취|요약|DB|가망\s*고객|활동\s*관리|판매\s*지원\s*(툴|도구|앱)")
AI_VAGUE = r"AI\s*시대|미래|전망|혁신|패러다임|디지털\s*전환|대체될|사라질|일자리|위협"

STOP = set("보험 보험사 설계사 업계 관련 위해 대한 통해 이번 지난 올해 내년 기자 뉴스 단독 종합 속보 확대 강화 추진 "
           "발표 개편 도입 논란 우려 관리 사례 규제 의무 제도 개정 시행 금융 당국 금감원 금융위".split())


def _cfg(cfg):
    return {**DEFAULTS, **(cfg.get("topic_review") or {})}


def _tokens(text):
    return {w for w in re.findall(r"[0-9A-Za-z가-힣%]{2,}", text) if w not in STOP}


def _date(s):
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:len(datetime.now().strftime(fmt))], fmt).replace(tzinfo=KST)
        except Exception:
            pass
    return None


def cluster(items):
    """같은 소식을 다룬 기사들을 묶습니다(제목 낱말이 많이 겹치면 같은 소식). 묶인 기사 수 = 화제성."""
    groups = []
    for it in items:
        tok = _tokens(it["title"])
        full = tok | _tokens(it.get("desc", ""))
        for g in groups:
            inter = len(tok & g["tok"])
            finter = len(full & g["full"])
            if inter >= 3 or (tok and inter / len(tok | g["tok"]) >= 0.34) or (inter >= 2 and finter >= 6):
                g["full"] |= full
                g["items"].append(it); g["tok"] |= tok
                break
        else:
            groups.append({"tok": set(tok), "full": set(full), "items": [it]})
    return [g["items"] for g in groups]


def score_cluster(arts, cfg, now, series=None, made=None):
    c = _cfg(cfg)
    head = arts[0]  # 최신순 정렬된 입력 가정 → 맨 앞이 최신 기사
    text = " ".join(a["title"] + " " + a.get("desc", "") for a in arts)
    titles = " ".join(a["title"] for a in arts)
    dates = [d for d in (_date(a.get("date", "")) for a in arts) if d]
    first = min(dates) if dates else None
    last = max(dates) if dates else None
    # 최신성은 그 소식의 가장 최근 보도 기준(계속 이어지는 이슈는 오늘도 이슈). 첫 보도일도 함께 기록.
    age = (now - last).days if last else None
    reasons, rejects, score = [], [], 0

    is_ai = bool(re.search(AI, titles, re.I))
    typ = "AI 활용형" if is_ai else "뉴스형"

    # 1) 최신성
    max_age = c["ai_max_age_days"] if is_ai else c["max_age_days"]
    if age is None:
        rejects.append("발표일을 알 수 없음")
    elif age > max_age:
        rejects.append(f"오래된 소식(최근 보도 {last:%Y-%m-%d}, {age}일 전 > 기준 {max_age}일)")
    else:
        rs = 3 if age <= 3 else 2 if age <= 7 else 1
        score += rs
        since = f", 첫 보도 {first:%Y-%m-%d}" if first != last else ""
        reasons.append(f"최신성 +{rs}: 최근 보도 {last:%Y-%m-%d} ({age}일 전{since})")

    # 2) 무조건 탈락 규칙 (제목 기준 — 본문 요약은 언급만 있어도 걸리므로)
    for why, pat in REJECT:
        m = re.search(pat, head["title"], re.I)
        if m:
            rejects.append(f"{why}: '{m.group(0)}'")
    if not re.search(INSURANCE, titles, re.I):
        rejects.append("보험 업계와 무관")

    # 3) 설계사 직접 영향도
    # 영향도·독자 판단은 제목 기준(요약문에만 스친 단어로 점수 받는 것 방지)
    cats = [(n, w) for n, w, pat in IMPACT if re.search(pat, titles, re.I)]
    impact = max((w for _, w in cats), default=0) + (1 if len(cats) >= 2 else 0)
    if cats:
        reasons.append(f"설계사 영향 +{impact}: " + "·".join(n for n, _ in cats))
    audience = bool(re.search(AUDIENCE, titles, re.I))
    if audience:
        reasons.append("설계사·GA 직접 언급")

    if is_ai:
        task = re.search(AI_TASK, titles, re.I) or re.search(AI_TASK, text, re.I)
        vague = re.search(AI_VAGUE, head["title"], re.I)
        if not task:
            rejects.append("AI 일반론 — 설계사 업무에 바로 쓰는 구체적 활용법이 없음")
        elif vague and not audience:
            rejects.append(f"AI 일반론('{vague.group(0)}') — 영업 현장 활용법이 아님")
        else:
            impact = max(impact, 3)  # 우리 계정 차별점(지점장 2026-12-04)
            reasons.append(f"AI 활용: 설계사 업무 '{task.group(0)}'에 적용 가능")
        if not audience:
            rejects.append("설계사·보험 영업 현장과 연결 없음")
    else:
        if impact < c["min_impact"]:
            rejects.append("설계사 실무가 바뀌는 내용이 아님(수수료·제재·판매중지·법규·GA 업계 아님)")
        if not audience and impact < 3:
            rejects.append("설계사가 '내 얘기'로 느낄 연결고리 없음")
    score += impact

    # 3-1) 이미 만든 소재와 같은 사안이면 탈락(게시 여부 무관)
    if made:
        from . import history
        ds = {f"{d:%Y-%m-%d}" for d in dates} | history._dates(text, now.date() if now else None)
        m = history.match(titles, [a.get("url") for a in arts], made, min_common=3, dates=ds,
                          title=head["title"], fams=history.families(cfg),
                          fam_text=titles + " " + " ".join(a.get("desc", "") for a in arts[:3]), today=now.date() if now else None)
        if m:
            rejects.append(f"이미 만든 소재: {m[0]['folder']} '{m[0]['title']}' ({m[1]})")

    # 4) 화제성(여러 매체가 다룸)
    n = len(arts)
    buzz = 2 if n >= 6 else 1 if n >= 3 else 0
    if buzz:
        score += buzz
        reasons.append(f"화제성 +{buzz}: 기사 {n}건")

    # 5) 오늘 시리즈와 맞으면 가산(탈락 사유는 아님)
    want = (series or {}).get("topic_categories") or []
    if want and any(n in want for n, _ in cats):
        score += 1
        reasons.append("오늘 시리즈와 맞음 +1")

    need = c["ai_min_score"] if is_ai else c["min_score"]
    passed = not rejects and score >= need
    if not rejects and not passed:
        rejects.append(f"점수 부족({score} < {need})")
    return {"type": typ, "headline": head["title"], "first_date": f"{first:%Y-%m-%d}" if first else "",
            "latest_date": f"{last:%Y-%m-%d}" if last else "", "articles": n, "categories": [n for n, _ in cats],
            "score": score, "passed": passed, "reasons": reasons, "rejects": rejects,
            "urls": [a.get("url") for a in arts[:3]], "titles": [a["title"] for a in arts[:5]]}


# 정보 주제 ↔ 뉴스 연결 판단에서 빼는 흔한 낱말(이것만 겹쳐서는 '같은 이슈'가 아님)
POOL_STOP = set("GA 공시 범위 상담 보험료 등록 변경 비율 영향 흐름 시장 영업 금지 제공 교육 이수 플랫폼 비교 추천 "
                "설계사 보험설계사 관리 강화 사례 규제 의무 제재 재편 계약 판매 수수료 상품 니즈 환기 타이밍 유형별 대응 "
                "체크리스트 자격시험 준법감시 내부통제".split())


def _ptokens(text):
    out = set()
    for w in re.findall(r"[0-9A-Za-z가-힣%]{2,}", text):
        w = re.sub(r"(과|와|의|을|를|은|는|이|가|에|로)$", "", w)
        if len(w) >= 2 and w not in STOP and w not in POOL_STOP:
            out.add(w)
    return out


def link_pool(cfg, passed):
    """topic_pool 의 정보 주제 중, 통과한 최근 뉴스와 연결되는 것만 '이슈성 정보형'으로 통과.
    연결 = 흔하지 않은 낱말이 2개 이상 겹치거나, 숫자 들어간 고유 낱말(예: 1200%룰)이 겹침."""
    out = []
    for topic in cfg.get("topic_pool", []):
        tok = _ptokens(topic)
        hits = []
        for p in passed:
            ptxt = " ".join(p["titles"])
            common = [t for t in tok if t in ptxt]
            if len(common) >= 2 or any(re.search(r"\d", t) for t in common):
                hits.append((p["id"], common))
        out.append({"type": "이슈성 정보형", "topic": topic, "passed": bool(hits),
                    "linked": [{"id": i, "words": w} for i, w in hits][:3],
                    "reasons": [f"최근 이슈 {i}와 연결({', '.join(w)})" for i, w in hits][:3],
                    "rejects": [] if hits else ["최근 이슈와 연결 없음 — 지금 올리면 교과서 일반론"]})
    return out


def review(news, cfg, now=None, series=None, made=None):
    now = now or datetime.now(KST)
    items = sorted(news.get("items", []), key=lambda x: x.get("date", ""), reverse=True)
    res = [score_cluster(g, cfg, now, series, made) for g in cluster(items)]
    res.sort(key=lambda r: (r["passed"], r["score"], r["latest_date"]), reverse=True)
    for i, r in enumerate(res, 1):
        r["id"] = f"N{i}"
    passed = [r for r in res if r["passed"]]
    pool = link_pool(cfg, passed)
    for i, p in enumerate(pool, 1):
        p["id"] = f"P{i}"
    practices = [{"id": f"A{i}", **p} for i, p in enumerate(cfg.get("branch_ai_practices", []), 1)]
    return {"made": now.isoformat(), "criteria": _cfg(cfg), "news_count": len(items), "practices": practices,
            "passed_news": len(passed), "passed_pool": sum(p["passed"] for p in pool),
            "news": res, "pool": pool}


def to_markdown(rv):
    L = [f"# 주제 검수 ({rv['made'][:16]} KST)",
         f"기사 {rv['news_count']}건 → 소식 {len(rv['news'])}개로 묶음. 통과: 뉴스·AI {rv['passed_news']}개, "
         f"이슈성 정보형 {rv['passed_pool']}개. (이미 만든 소재 {rv.get('made_count', 0)}건과 대조)", ""]
    ok = [r for r in rv["news"] if r["passed"]]
    L.append("## 통과 (점수순)")
    if not ok:
        L.append("- 없음 — 오늘은 억지로 만들지 말고 보고합니다.")
    for r in ok:
        L.append(f"- **{r['id']} [{r['type']}] {r['headline']}** — {r['score']}점, 최근 보도 {r['latest_date']}, 기사 {r['articles']}건")
        L.append(f"  - 사유: {' / '.join(r['reasons'])}")
        L.append(f"  - 출처: {r['urls'][0]}")
    pool_ok = [p for p in rv["pool"] if p["passed"]]
    if pool_ok:
        L += ["", "## 이슈성 정보형 (최근 이슈와 연결된 정보 주제)"]
        for p in pool_ok:
            L.append(f"- **{p['id']} {p['topic']}** — {' / '.join(p['reasons'])}")
    if rv.get("practices"):
        L += ["", "## 지점 AI 사례형 (언제든 가능 · 최근 14일에 다루지 않은 것만)",
              "흐름: 우리 지점은 AI로 이걸 이렇게 한다 → 혼자서는 어렵다 → 합류하면 같이 쓴다. 수익·성과 약속 금지."]
        for p in rv["practices"]:
            L.append(f"- **{p['id']} {p['name']}** — {p.get('what', '')}")
    L += ["", "## 영업 노하우형", "웹 검색으로 60일 이내 자료를 찾은 경우에만. 대본 topic_review.references 에 자료 이름·날짜·주소를 적습니다."]
    L += ["", "## 탈락"]
    for r in [r for r in rv["news"] if not r["passed"]]:
        L.append(f"- {r['id']} {r['headline']} ({r['latest_date']}, {r['score']}점) — {' / '.join(r['rejects'])}")
    pool_no = [p["topic"] for p in rv["pool"] if not p["passed"]]
    if pool_no:
        L.append(f"- 정보 주제 중 최근 이슈와 연결 없음(일반론으로 탈락): {', '.join(pool_no)}")
    return "\n".join(L) + "\n"


def gate(script, cfg, now=None):
    """대본에 붙은 topic_review 기록 검사. [(level, where, msg)]

    topic_review 예:
      {"type": "뉴스형", "id": "N1", "date": "2026-12-02", "reasons": ["..."], "source": "금감원 보도자료"}
      {"type": "이슈성 정보형", "date": "...", "reasons": [...], "linked_news": "기사 제목 (2026-12-01)"}
      {"type": "영업 노하우형", "reasons": [...], "references": [{"name": "", "date": "YYYY-MM-DD", "url": ""}]}
      {"type": "지점 AI 사례형", "practice": "<branch_ai_practices 의 name>", "reasons": [...]}
    """
    c = _cfg(cfg)
    tr = script.get("topic_review")
    if not tr:
        return [("block" if c["required"] else "warn", "topic_review",
                 "주제 검수 기록이 없습니다. `topics` 결과에서 통과한 소재의 type·date·reasons 를 script.json 에 넣으십시오.")]
    out = []
    now = now or datetime.now(KST)
    typ = tr.get("type", "")
    if typ not in TYPES:
        out.append(("block", "topic_review.type", "type 은 " + " / ".join(TYPES) + " 중 하나"))
    if not tr.get("reasons"):
        out.append(("block", "topic_review.reasons", "통과 사유가 비었습니다."))

    if typ == "지점 AI 사례형":
        names = [p.get("name") for p in cfg.get("branch_ai_practices", [])]
        if tr.get("practice") not in names:
            out.append(("block", "topic_review.practice",
                        "지점이 실제로 하고 있는 AI 업무(계정 파일 branch_ai_practices 의 name)만 소재로 씁니다."))
        return out

    if typ == "지점 리쿠르팅형":
        # 지점장이 지시한 모집 릴스. 지원 항목은 계정 promo.support(지점장 확정)만, 회사 관련 사실은 공개 자료(이름·날짜·주소)로만.
        allowed = set((cfg.get("promo") or {}).get("support", []))
        bad = [x for x in tr.get("support", []) if x not in allowed]
        if not tr.get("support"):
            out.append(("block", "topic_review.support", "합류 후 지원 항목(promo.support 중에서)을 적으십시오."))
        if bad:
            out.append(("block", "topic_review.support", f"지점장이 확정하지 않은 지원 항목: {', '.join(bad)}"))
        for r in tr.get("references") or []:
            if not (_date(r.get("date", "")) and r.get("url")):
                out.append(("block", "topic_review.references", f"'{r.get('name', '')}' — 회사 관련 사실은 날짜·주소가 있는 공개 자료로만"))
        return out

    if typ == "영업 노하우형":
        lim = c["knowhow_max_age_days"]
        refs = tr.get("references") or []
        fresh = [r for r in refs if _date(r.get("date", "")) and (now - _date(r["date"])).days <= lim]
        if not fresh:
            out.append(("block", "topic_review.references",
                        f"영업 노하우는 웹 검색으로 찾은 {lim}일 이내 자료(이름·날짜·주소)가 1건 이상 있어야 합니다."))
        for r in refs:
            if r not in fresh:
                out.append(("warn", "topic_review.references", f"'{r.get('name', '')}' {r.get('date', '날짜 없음')} — {lim}일 넘은 자료, 보조로만"))
        return out

    d = _date(tr.get("date", ""))
    lim = c["ai_max_age_days"] if typ == "AI 활용형" else c["max_age_days"]
    if not d:
        out.append(("block", "topic_review.date", "근거 소식의 발표일(YYYY-MM-DD)이 없습니다."))
    elif (now - d).days > lim:
        out.append(("block", "topic_review.date", f"근거 소식이 {(now - d).days}일 전 — 기준 {lim}일 초과(최신 소식 아님)"))
    if typ == "이슈성 정보형" and not tr.get("linked_news"):
        out.append(("block", "topic_review.linked_news", "정보형은 연결된 최근 이슈(기사 제목·날짜)가 있어야 합니다."))
    return out


def main(account, news_path, outdir=None, date=None):
    from . import accounts
    cfg = accounts.load(account)
    now = datetime.strptime(date, "%Y-%m-%d").replace(hour=9, tzinfo=KST) if date else None
    series = accounts.plan(cfg, now)["series"]
    from . import history
    try:
        made = history.entries(account)
    except Exception as e:  # git 이 없는 곳 등
        print("만든 소재 기록을 못 읽음:", e); made = []
    rv = review(json.loads(Path(news_path).read_text(encoding="utf-8")), cfg, now, series, made)
    rv["made_count"] = len(made)
    out = Path(outdir or Path(news_path).parent)
    out.mkdir(parents=True, exist_ok=True)
    (out / "topics.json").write_text(json.dumps(rv, ensure_ascii=False, indent=1), encoding="utf-8")
    md = to_markdown(rv)
    (out / "topics.md").write_text(md, encoding="utf-8")
    print(md)
    return 0 if (rv["passed_news"] or rv["passed_pool"]) else 2
