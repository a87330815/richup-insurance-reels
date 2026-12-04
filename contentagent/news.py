"""(계정 공통) 네이버 뉴스 검색으로 최근 소재 모으기.

키: 뉴스 전용 NAVER_NEWS_CLIENT_ID / NAVER_NEWS_CLIENT_SECRET (GitHub Secrets). 없으면 사진용 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET.
  1) NAVER API HUB(네이버 클라우드) 뉴스 엔드포인트 → 2) 네이버 개발자센터 검색 API 순서로 시도합니다.
계정 파일 "news_queries" 로 키워드를 바꿀 수 있습니다. 결과는 최신순, 최근 days 일만 남깁니다.

  python -m contentagent.news <계정id> <출력 news.json> [--days 21]
"""
import json, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

HUB = "https://naverapihub.apigw.ntruss.com/search/v1/news"
DEV = "https://openapi.naver.com/v1/search/news.json"
DEFAULT_QUERIES = ["GA 설계사", "법인보험대리점", "보험설계사 제재", "보험 판매수수료", "보험업감독규정 개정",
                   "금감원 보험 제재", "보험 판매중지", "보험 절판", "GA 시책", "보험 모집질서"]


def _clean(s):
    return re.sub(r"<.*?>", "", s or "").replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def _call(url, headers):
    req = urllib.request.Request(url, headers={**headers, "User-Agent": "contentagent"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def search(q, display=30):
    # 뉴스 전용 키(NAVER_NEWS_*)가 있으면 그걸, 없으면 사진용 키를 씁니다.
    cid = (os.environ.get("NAVER_NEWS_CLIENT_ID") or os.environ.get("NAVER_CLIENT_ID") or "").strip()
    sec = (os.environ.get("NAVER_NEWS_CLIENT_SECRET") or os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    if not (cid and sec):
        raise RuntimeError("NAVER_CLIENT_ID/SECRET 없음")
    qs = urllib.parse.urlencode({"query": q, "display": display, "sort": "date"})
    errs = []
    for name, base, h in (("hub", HUB, {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec}),
                          ("dev", DEV, {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec})):
        try:
            return name, _call(base + "?" + qs, h).get("items", [])
        except Exception as e:
            errs.append(f"{name}: {str(e)[:120]}")
    raise RuntimeError(" / ".join(errs))


def collect(queries, days=21):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    seen, out, log = set(), [], []
    for q in queries:
        try:
            via, items = search(q)
            log.append(f"[뉴스] '{q}' → {len(items)}건 ({via})")
        except Exception as e:
            log.append(f"[뉴스] '{q}' 실패: {e}")
            continue
        for it in items:
            try:
                dt = parsedate_to_datetime(it.get("pubDate", ""))
            except Exception:
                continue
            link = it.get("originallink") or it.get("link")
            key = _clean(it.get("title"))[:40]
            if dt < since or key in seen:
                continue
            seen.add(key)
            out.append({"date": dt.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"), "query": q,
                        "title": _clean(it.get("title")), "desc": _clean(it.get("description")),
                        "url": link, "naver": it.get("link")})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out, log


def main(argv):
    days = 21
    if "--days" in argv:
        i = argv.index("--days"); days = int(argv[i + 1]); del argv[i:i + 2]
    account, dest = argv[0], Path(argv[1])
    cfg = json.loads(Path(f"accounts/{account}.json").read_text(encoding="utf-8"))
    items, log = collect(cfg.get("news_queries") or DEFAULT_QUERIES, days)
    print("\n".join(log))
    print(f"[뉴스] 최근 {days}일 기사 {len(items)}건")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"made": datetime.now(timezone.utc).isoformat(), "days": days, "log": log,
                                "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if items else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
