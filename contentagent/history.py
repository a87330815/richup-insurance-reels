"""(계정 공통) 이미 만든 소재 기록 — 같은 사안을 두 번 만들지 않게 합니다 (지점장 지시 2026-12-04).

기록 = contentagent-out 브랜치(그리고 로컬 contentagent/out)의 <계정>/<폴더>/script.json 전부.
게시 여부와 상관없이 '만든 것'이면 중복입니다.
같은 사안 판단: 근거 기사 주소가 같거나, 흔하지 않은 낱말(고유명사·숫자 등)이 4개 이상 겹치면 같은 사안.

  python -m contentagent --account richup made [--out 파일]   기록 목록 출력(_made.json)
"""
import json, re, subprocess
from pathlib import Path

REF = "origin/contentagent-out"
SKIP = re.compile(r"^(_|voicetest|tts|.*_topics)", re.I)
MIN_COMMON = 4


def _git(*a):
    return subprocess.run(["git", "-c", "core.quotepath=false", *a], capture_output=True, text=True)


def _tok(text):
    """흔하지 않은 낱말. 숫자 낱말은 '6000명급'→'6000명'처럼 숫자+단위만 남깁니다."""
    from .topics import _ptokens
    out = set()
    for t in _ptokens(text):
        if re.search(r"(니다|세요|까요|부터|에서|으로)$", t):  # 서술어·조사 붙은 낱말은 사안 구분에 안 씀
            continue
        m = re.match(r"^(\d[\d,.]*[가-힣%]?)", t)
        out.add(m.group(1) if m else t)
    return out


def _entry(folder, s, published=None):
    tr = s.get("topic_review") or {}
    text = " ".join([s.get("title", ""), s.get("hook", ""), s.get("series", ""),
                     tr.get("headline", ""), tr.get("linked_news", "")]
                    + [sl.get("head", "") + " " + sl.get("body", "") for sl in s.get("slides", [])]
                    + [s.get("caption", "")[:500]])
    tr = s.get("topic_review") or {}
    return {"folder": folder, "title": s.get("title", ""), "date": folder[:10],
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


def match(text, urls, made, exclude=None, min_common=MIN_COMMON):
    """같은 사안이면 (기록, 사유) 를, 아니면 None. 흔한 낱말(GENERIC)은 세지 않습니다."""
    tok = _tok(text) - GENERIC
    urls = {u for u in urls or [] if u}
    best = None
    for e in made:
        if exclude and e["folder"] == exclude:
            continue
        if urls & set(e["urls"]):
            return e, "근거 기사 주소가 같음"
        common = tok & set(e["tokens"])
        if len(common) >= min_common and (not best or len(common) > len(best[1])):
            best = (e, common)
    if best:
        return best[0], "겹치는 낱말 " + ", ".join(sorted(best[1])[:6])
    return None


def check_script(script, made, folder=None):
    """대본이 이미 만든 소재와 같은 사안이면 block. [(level, where, msg)]"""
    tr = script.get("topic_review") or {}
    text = " ".join([script.get("title", ""), script.get("hook", ""), tr.get("headline", ""), tr.get("linked_news", "")])
    # 지점장이 특정 편을 '다시 만들라'고 지시한 경우만: topic_review.remake_of = 그 결과폴더, remake_reason = 지시 내용
    redo = tr.get("remake_of")
    if redo:
        if not tr.get("remake_reason"):
            return [("block", "topic_review", "remake_of 를 쓰려면 remake_reason(지점장 지시 내용)을 적으십시오.")]
        redo = [redo] if isinstance(redo, str) else list(redo)
        made = [e for e in made if e.get("folder") not in redo]
    m = match(text, [s.get("url") for s in script.get("sources", [])], made, exclude=folder, min_common=3)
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
