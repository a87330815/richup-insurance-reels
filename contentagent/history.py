"""(계정 공통) 이미 만든 소재 기록 — 같은 사안을 두 번 만들지 않게 합니다 (지점장 지시 2026-12-04).

기록 = contentagent-out 브랜치(그리고 로컬 contentagent/out)의 <계정>/<폴더>/script.json 전부.
게시 여부와 상관없이 '만든 것'이면 중복입니다.
같은 사안 판단(하나라도 맞으면 중복):
  1) 근거 기사 주소가 같음
  2) 흔하지 않은 낱말(고유명사·숫자 등)이 여러 개 겹침 — 조사·줄임말을 맞춰서 셈(금소법=금융소비자보호법, 유튜버도=유튜브)
  3) 같은 발표·사건의 후속 보도: 발표·보도 날짜가 하루 안으로 겹치고 핵심 낱말이 2개 이상 겹침
     (예: 12/4 '보험광고 첫 제재'와 12/8 '유튜브 보험광고 제재' — 둘 다 금융위 11월 30일 발표)
  4) 제목이 글자 단위로 크게 비슷함

  python -m contentagent --account richup dups [--out 폴더]   만든 소재끼리 서로 중복인 쌍 목록(_dups.md)

  python -m contentagent --account richup made [--out 파일]   기록 목록 출력(_made.json)
"""
import json, re, subprocess
from datetime import date, timedelta
from pathlib import Path

REF = "origin/contentagent-out"
SKIP = re.compile(r"^(_|voicetest|tts|.*_topics)", re.I)
MIN_COMMON = 4


def _git(*a):
    return subprocess.run(["git", "-c", "core.quotepath=false", *a], capture_output=True, text=True)


# 같은 말을 한 낱말로 맞춤(줄임말·합성어). 왼쪽이 낱말에 들어 있으면 오른쪽으로 바꿉니다.
SYN = [("금소법", "금융소비자보호법"), ("금융소비자보호법", "금융소비자보호법"), ("금융위", "금융위원회"),
       ("금감원", "금융감독원"), ("금융감독원", "금융감독원"), ("유튜버", "유튜브"), ("유튜브", "유튜브"),
       ("업무광고", "광고"), ("영업광고", "광고"), ("보험광고", "광고"), ("광고", "광고"),
       ("한금서", "한화생명금융서비스"), ("한화생명금융서비스", "한화생명금융서비스"), ("한국보험금융", "한국보험금융"), ("분급", "분급제"),
       ("1200%", "1200%룰"), ("등록취소", "등록취소"), ("과징금", "과징금"), ("과태료", "과태료"),
       ("업무정지", "업무정지"), ("영업정지", "업무정지"), ("명의", "명의"), ("절판", "절판"),
       ("비대위", "비상대책위원회"), ("비상대책위원회", "비상대책위원회"), ("판매수수료", "수수료"),
       ("수수료", "수수료"), ("실손24", "실손24"), ("실손", "실손")]
PARTICLE = re.compile(r"(이라도|이어도|까지|에게|에도|이나|라면|들도|들|도|나|만)$")
# 날짜 겹침(같은 발표) 판단에서는 세지 않는 낱말 — 발표 기관·흔한 주제어라 이것만으로는 같은 사건이 아님
WEAK = set(
    "관심 앞둔 앞두고 경쟁 움직임 본인 안내 구성 바뀌 하고 만들고 지점 지점장 무엇 어떻게 이렇게 정보 상태 직접 필수 이미 시간 하나 사유 확인 확인할 "
    "체크 포인트 출처 요약 여러분 계신가요 영상 수집 도구 활용 규정 일부 함께 대신 있으니 있지 누락 표시".split())  # 말버릇·서술어
EVENT_STOP = {"금융위원회", "금융감독원", "수수료", "과태료", "설계사", "보험", "GA"} | WEAK


def _norm(t):
    for k, v in SYN:
        if k in t:
            return v
    if len(t) >= 3:
        t2 = PARTICLE.sub("", t)
        if len(t2) >= 2:
            t = t2
    return t


def _tok(text):
    """흔하지 않은 낱말. 숫자 낱말은 '6000명급'→'6000명'처럼 숫자+단위만 남깁니다. 조사·줄임말은 맞춥니다."""
    from .topics import _ptokens
    out = set()
    for t in _ptokens(text):
        if re.search(r"(니다|세요|까요|부터|에서|으로)$", t):  # 서술어·조사 붙은 낱말은 사안 구분에 안 씀
            continue
        if re.match(r"^\d{1,2}(월|일)?$|^20\d\d년?$|^https?$|^(go|kr|com|www)$", t):  # 날짜 조각은 event_dates 로 따로 봄
            continue
        m = re.match(r"^(\d[\d,.]*[가-힣%]?)", t)
        out.add(m.group(1) if m else _norm(t))
    return out


def _dates(text, base=None):
    """글 속 날짜(2026-11-30, 2026.11.30, 11월 30일, 11-30) → 'YYYY-MM-DD' 집합. 연도 없으면 base 기준 가까운 과거."""
    base = base or date.today()
    out = set()
    for y, m, d in re.findall(r"(20\d\d)[-.]\s?(\d{1,2})[-.]\s?(\d{1,2})", text):
        try:
            out.add(date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            pass
    rest = re.sub(r"20\d\d[-.]\s?\d{1,2}[-.]\s?\d{1,2}", " ", text)
    for m, d in re.findall(r"(?<![\d-])(\d{1,2})월\s?(\d{1,2})일", rest) + re.findall(r"(?<![\d.-])(\d{1,2})-(\d{2})(?![\d-])", rest):
        try:
            x = date(base.year, int(m), int(d))
        except ValueError:
            continue
        if x > base + timedelta(days=7):
            x = x.replace(year=base.year - 1)
        out.add(x.isoformat())
    return out


def _near(a, b, days=1):
    """두 날짜 집합 중 하루 안으로 겹치는 날짜(앞쪽 기준)."""
    da = [date.fromisoformat(x) for x in a]
    db = [date.fromisoformat(x) for x in b]
    for x in sorted(da):
        if any(abs((x - y).days) <= days for y in db):
            return x.isoformat()
    return None


def _bigrams(t):
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _title_sim(a, b):
    x, y = _bigrams(a), _bigrams(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def _core_caption(cap):
    """캡션에서 본문만 — 모든 게시물에 붙는 모집 안내(📌 이후)·출처·해시태그 줄은 뺍니다."""
    cap = re.split(r"📌|\n\s*출처\s*\n|\n#", cap or "")[0]
    return "\n".join(l for l in cap.split("\n") if not re.match(r"\s*(출처|보도|※|-\s*https?|https?)", l))[:800]


def _entry(folder, s, published=None):
    tr = s.get("topic_review") or {}
    text = " ".join([s.get("title", ""), s.get("hook", ""),
                     tr.get("headline", ""), tr.get("linked_news", "")]
                    + [sl.get("head", "") + " " + sl.get("body", "") for sl in s.get("slides", [])]
                    + [_core_caption(s.get("caption", ""))])
    tr = s.get("topic_review") or {}
    try:
        base = date.fromisoformat(folder[:10])
    except ValueError:
        base = None
    ds = _dates(text, base) | {x.get("date", "")[:10] for x in s.get("sources", []) if re.match(r"\d{4}-\d\d-\d\d", x.get("date", ""))}
    if re.match(r"\d{4}-\d\d-\d\d", tr.get("date", "") or ""):
        ds.add(tr["date"][:10])
    return {"folder": folder, "title": s.get("title", ""), "date": folder[:10], "event_dates": sorted(ds),
            "headline": tr.get("headline", ""),
            "core_text": " ".join([s.get("title", ""), s.get("hook", ""), tr.get("headline", "")]
                                  + [sl.get("head", "") for sl in s.get("slides", [])]
                                  + [_core_caption(s.get("caption", ""))[:150]]),
            "core": sorted(_tok(" ".join([s.get("title", ""), s.get("hook", ""), tr.get("headline", "")]
                                         + [sl.get("head", "") for sl in s.get("slides", [])]
                                         + [_core_caption(s.get("caption", ""))[:200]]))),
            "news_date": tr.get("date") or next((x.get("date") for x in s.get("sources", [])), ""),
            "sources": [x.get("name", "") for x in s.get("sources", [])],
            "urls": [x.get("url", "") for x in s.get("sources", []) if x.get("url", "").count("/") > 3],
            "published": published, "tokens": sorted(_tok(text))}


def entries(account, ref=REF, local=True, extra_dirs=None):
    """만든 소재 기록. contentagent-out 브랜치 + 로컬 결과폴더 + 계정 파일 history_dirs(미리보기 폴더 등, caption.txt 기준)."""
    out = {}
    if extra_dirs is None:
        try:
            from . import accounts
            extra_dirs = accounts.load(account).get("history_dirs") or []
        except Exception:
            extra_dirs = []
    _git("fetch", "-q", "--depth", "1", "origin", f"+refs/heads/contentagent-out:refs/remotes/{ref}")
    ls = _git("ls-tree", "--name-only", ref, f"{account}/")
    for name in ls.stdout.split("\n"):
        folder = name.split("/", 1)[-1].strip()
        if not folder or SKIP.match(folder):
            continue
        r = _git("show", f"{ref}:{account}/{folder}/script.json")
        if r.returncode:
            continue
        try:
            s = json.loads(r.stdout)
        except Exception:
            continue
        pub = _git("show", f"{ref}:{account}/{folder}/published.json")
        out[folder] = _entry(folder, s, json.loads(pub.stdout).get("permalink") if pub.returncode == 0 else None)
    if local:
        for f in sorted(Path(f"contentagent/out/{account}").glob("*/script.json")):
            folder = f.parent.name
            if folder not in out and not SKIP.match(folder):
                try:
                    out[folder] = _entry(folder, json.loads(f.read_text(encoding="utf-8")))
                except Exception:
                    pass
    for d in extra_dirs:
        for f in sorted(Path(d).glob("*/caption.txt")) if Path(d).is_dir() else []:
            folder = f.parent.name
            if folder in out or SKIP.match(folder) or not re.match(r"\d{4}-\d{2}-\d{2}_", folder):
                continue
            cap = f.read_text(encoding="utf-8")
            out[folder] = _entry(folder, {"title": folder[11:], "caption": cap,
                                          "sources": [{"url": u} for u in re.findall(r"https?://\S+", cap)]})
    return list(out.values())


GENERIC = set("고객 기존 내용 청구 위반 확정 지급 이후 1월 1일 1월부터 4년 법률 보험계약 보험금 체계 현장 설계사에게 "
              "설계사들 이번 올해 내년 연말 연초 나눠 첫해 소속 대표 회사 업계 GA업계 보험업계 금융당국 당국 위기 "
              "2026 2025 2026년 AI 피해 영향 우려 강화 확대 축소 방안 논의 결정 발표 공개 보도 기준 시행령 개정안 보험업법 이제 지금 리치업지점 굿리치 리치업 김해1호지점 실제 그대 그대로 과정 자동 처음부터 끝까지 보여드립니다 동행 멘토 선배 신입 지원 합류하면 합류 모집 교육 설계사 환영".split())  # 모든 게시물 끝 모집 안내(promo) 낱말


def _common_words(made):
    """만든 소재 여럿에 두루 나오는 낱말(여러분·체크·보장 같은 말버릇·서술어) — 사안 구분에 안 씀."""
    key = id(made), len(made)
    if _CW.get("key") != key:
        df = {}
        for e in made:
            for t in set(e["tokens"]):
                df[t] = df.get(t, 0) + 1
        lim = max(3, int(len(made) * 0.15))
        _CW.update(key=key, words={t for t, n in df.items() if n > lim})
    return _CW["words"]


_CW = {}
def families(cfg):
    """계정 파일 issue_families — 같은 이슈 묶음(여러 매체가 몇 주씩 이어 쓰는 사안). [(이름, 정규식, 기간일)]"""
    out = []
    for f in (cfg or {}).get("issue_families") or []:
        try:
            out.append((f["name"], re.compile(f["pattern"], re.I), int(f.get("cooldown_days", 14))))
        except (KeyError, re.error):
            pass
    return out


def family_hit(text, e, fams, today=None):
    """후보 text 와 만든 소재 e 가 같은 이슈 묶음이고, e 가 그 묶음의 기간(cooldown_days) 안에 만든 것이면 묶음 이름."""
    today = today or date.today()
    try:
        made_on = date.fromisoformat(e.get("date", "")[:10])
    except ValueError:
        made_on = None
    for name, rx, days in fams:
        if rx.search(text or "") and rx.search(e.get("core_text") or e.get("title", "")):
            if made_on is None or (today - made_on).days <= days:
                return name
    return None


TITLE_SIM = 0.5   # 제목 글자쌍 유사도가 이 이상이면 같은 소재
EVENT_COMMON = 2  # 날짜가 겹칠 때 같은 사건으로 보는 핵심 낱말 수


def match(text, urls, made, exclude=None, min_common=MIN_COMMON, dates=None, title=None, fams=None, today=None, fam_text=None):
    """같은 사안이면 (기록, 사유) 를, 아니면 None. 흔한 낱말(GENERIC)은 세지 않습니다.
    dates: 후보 소식의 발표·보도 날짜('YYYY-MM-DD' 모음). 없으면 text 속 날짜를 씁니다.
    title: 후보 제목(글자 단위 유사도 비교용)."""
    tok = _tok(text) - GENERIC - WEAK - _common_words(made)
    urls = {u for u in urls or [] if u}
    dates = set(dates or []) | _dates(text)
    best = None
    for e in made:
        if exclude and e["folder"] == exclude:
            continue
        if urls & set(e["urls"]):
            return e, "근거 기사 주소가 같음"
        etok = set(e["tokens"])
        common = tok & etok
        if len(common) >= min_common and (not best or len(common) > len(best[1])):
            best = (e, common)
            continue
        key = (tok & set(e.get("core") or e["tokens"])) - EVENT_STOP
        d = _near(dates, e.get("event_dates") or []) if len(key) >= EVENT_COMMON else None
        if d and not best:
            best = (e, common, f"같은 발표·사건({d})의 후속 보도 — 겹치는 낱말 " + ", ".join(sorted(key)[:6]))
        fam = family_hit(fam_text or text, e, fams or [], today) if not best else None
        if fam:
            best = (e, common, f"같은 이슈 묶음 '{fam}'을 이미 다룸")
        for t in [title] if title else []:
            for et in (e.get("title"), e.get("headline")):
                if et and _title_sim(t, et) >= TITLE_SIM and not best:
                    best = (e, common, f"제목이 거의 같음('{et}')")
    if best:
        return best[0], best[2] if len(best) > 2 else "겹치는 낱말 " + ", ".join(sorted(best[1])[:6])
    return None


def pair(a, b, made, min_common=5):
    """만든 소재 두 개가 서로 중복인지(전체 낱말 기준). 사유 또는 None."""
    if set(a["urls"]) & set(b["urls"]):
        return "근거 기사 주소가 같음"
    common = (set(a["tokens"]) & set(b["tokens"])) - GENERIC - WEAK - _common_words(made)
    small = min(len(a["tokens"]), len(b["tokens"])) or 1
    if len(common) >= min_common and len(common) / small >= 0.12:
        return "겹치는 낱말 " + ", ".join(sorted(common)[:8])
    key = (set(a.get("core") or []) & set(b.get("core") or [])) - GENERIC - EVENT_STOP - _common_words(made)
    d = _near(a.get("event_dates") or [], b.get("event_dates") or [], 0)
    if d and len(key) >= EVENT_COMMON:
        return f"같은 발표·사건({d}) — 겹치는 낱말 " + ", ".join(sorted(key)[:6])
    for x in (a.get("title"), a.get("headline")):
        for y in (b.get("title"), b.get("headline")):
            if x and y and _title_sim(x, y) >= TITLE_SIM:
                return f"제목이 거의 같음('{x}' / '{y}')"
    return None


def check_script(script, made, folder=None, cfg=None, today=None):
    """대본이 이미 만든 소재와 같은 사안이면 block. [(level, where, msg)]"""
    tr = script.get("topic_review") or {}
    text = " ".join([script.get("title", ""), script.get("hook", ""), tr.get("headline", ""), tr.get("linked_news", "")]
                    + [sl.get("head", "") for sl in script.get("slides", [])])
    ds = {x.get("date", "")[:10] for x in script.get("sources", []) if re.match(r"\d{4}-\d\d-\d\d", x.get("date", ""))}
    ds |= _dates(" ".join([text, _core_caption(script.get("caption", ""))]
                          + [sl.get("body", "") for sl in script.get("slides", [])]), today)
    # 지점장이 특정 편을 '다시 만들라'고 지시한 경우만: topic_review.remake_of = 그 결과폴더, remake_reason = 지시 내용
    redo = tr.get("remake_of")
    if redo:
        if not tr.get("remake_reason"):
            return [("block", "topic_review", "remake_of 를 쓰려면 remake_reason(지점장 지시 내용)을 적으십시오.")]
        redo = [redo] if isinstance(redo, str) else list(redo)
        made = [e for e in made if e.get("folder") not in redo]
    m = match(text, [s.get("url") for s in script.get("sources", [])], made, exclude=folder, min_common=3,
              dates=ds, title=tr.get("headline") or script.get("title", ""), fams=families(cfg), today=today)
    if m:
        e, why = m
        pub = f", 게시됨 {e['published']}" if e.get("published") else ""
        return [("block", "topic_review", f"이미 만든 소재와 같은 사안 — {e['folder']} '{e['title']}'({why}{pub}). 다른 소재를 고르십시오.")]
    return []


def main(account, out=None):
    made = entries(account)
    slim = [{k: v for k, v in e.items() if k != "tokens"} for e in made]
    txt = json.dumps({"account": account, "count": len(slim), "made": slim}, ensure_ascii=False, indent=1)
    if out:
        Path(out).write_text(txt, encoding="utf-8")
    for e in slim:
        print(f"{e['folder']}\t{e['title']}\t{'게시됨' if e['published'] else ''}")
    print(f"만든 소재 {len(slim)}건")
    return 0


def dups(account, out=None):
    """만든 소재끼리 서로 중복인 묶음을 찾아 _dups.md 로. 같은 묶음 안에서는 하나만 남기고 나머지는 게시 대상에서 뺍니다."""
    from . import accounts
    made = sorted(entries(account), key=lambda e: e["folder"])
    try:
        fams = families(accounts.load(account))
    except Exception:
        fams = []
    parent = {e["folder"]: e["folder"] for e in made}

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    why = []
    for i, a in enumerate(made):
        for b in made[i + 1:]:
            r = pair(a, b, made)
            if not r:
                for name, rx, _ in fams:
                    if rx.search(a.get("core_text", "")) and rx.search(b.get("core_text", "")):
                        r = f"같은 이슈 묶음 '{name}'"
                        break
            if r:
                why.append((a["folder"], b["folder"], r))
                parent[root(b["folder"])] = root(a["folder"])
    groups = {}
    for e in made:
        groups.setdefault(root(e["folder"]), []).append(e)
    lines = [f"# 만든 소재 중복 점검 ({account}, {len(made)}건)", "",
             "같은 묶음 = 같은 사건·같은 발표·같은 이슈. 묶음마다 하나만 남기고 나머지는 게시하지 않습니다.", ""]
    n = 0
    for g in groups.values():
        if len(g) < 2:
            continue
        n += 1
        lines.append(f"## 묶음 {n}")
        for e in g:
            lines.append(f"- {e['folder']} — {e['title']}" + (f" (게시됨 {e['published']})" if e.get("published") else ""))
        for a, b, r in why:
            if root(a) == root(g[0]["folder"]):
                lines.append(f"  - {a} ↔ {b}: {r}")
        lines.append("")
    lines.append(f"중복 묶음 {n}개.")
    md = "\n".join(lines)
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / "_dups.md").write_text(md, encoding="utf-8")
    print(md)
    return 0
