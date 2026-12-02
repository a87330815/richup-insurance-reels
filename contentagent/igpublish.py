"""(계정 공통) contentagent-out 의 결과 폴더 하나를 인스타그램에 게시합니다.

공개 주소 없이 올립니다: 인스타 Graph API 의 resumable 업로드(rupload.facebook.com)로 영상 파일을 직접 보냅니다.
  - reel     : reel.mp4 를 릴스로
  - carousel : cards/NN.png 를 장마다 짧은 무음 영상(ffmpeg)으로 바꿔 캐러셀로 (사진은 공개 주소가 필요해서)
caption.txt 를 그대로 캡션으로 씁니다.

환경변수: IG_USER_ID, IG_ACCESS_TOKEN, IG_API_HOST(기본 graph.facebook.com), IG_API_VERSION(기본 v23.0)
사용:
  python -m contentagent.igpublish <결과폴더> --format reel|carousel [--publish]
  --publish 가 없으면 컨테이너 생성·업로드·처리 완료까지만 하고 게시하지 않습니다(드라이런).
결과는 <결과폴더>/published.json (게시했을 때만).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

HOST = os.environ.get("IG_API_HOST") or "graph.facebook.com"
VER = os.environ.get("IG_API_VERSION") or "v23.0"
BASE = f"https://{HOST}/{VER}"
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
IG_ID = os.environ.get("IG_USER_ID", "")
KST = timezone(timedelta(hours=9))


def scrub(t):
    return t.replace(TOKEN, "***") if TOKEN else t


def api(method, path, **params):
    r = requests.request(method, f"{BASE}/{path.lstrip('/')}", headers={"Authorization": f"Bearer {TOKEN}"},
                         params=params if method == "GET" else None, data=None if method == "GET" else params, timeout=60)
    try:
        body = r.json()
    except ValueError:
        raise SystemExit(f"HTTP {r.status_code}: {scrub(r.text[:300])}")
    if "error" in body:
        e = body["error"]
        raise SystemExit(f"API 오류 [{e.get('code')}/{e.get('error_subcode', '-')}] {scrub(e.get('message', ''))}")
    return body


def upload_video(path, **params):
    """resumable 컨테이너를 만들고 파일을 직접 올립니다. 컨테이너 id 를 돌려줍니다."""
    res = api("POST", f"{IG_ID}/media", upload_type="resumable", **params)
    cid = res["id"]
    data = Path(path).read_bytes()
    uris = list(dict.fromkeys([u for u in [res.get("uri"),
                                           f"https://rupload.facebook.com/ig-api-upload/{VER}/{cid}",
                                           f"https://rupload.facebook.com/ig-api-upload/{cid}"] if u]))
    last = ""
    for uri in uris:
        for ctype in ("application/octet-stream", None):
            h = {"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(data))}
            if ctype:
                h["Content-Type"] = ctype
            r = requests.post(uri, data=data, timeout=300, headers=h)
            shown = uri.replace(cid, "<id>")
            print(f"  업로드 시도 {shown} ct={ctype} → HTTP {r.status_code} {scrub(r.text[:160])}")
            if r.status_code == 200 and r.json().get("success", True):
                print(f"  올림 {Path(path).name} ({len(data) / 1e6:.1f}MB) → 컨테이너 {cid}")
                return cid
            last = f"HTTP {r.status_code}: {scrub(r.text[:300])}"
    raise SystemExit(f"업로드 실패 {last}")


def wait(cid, timeout=600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = api("GET", cid, fields="status_code,status")
        code = st.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise SystemExit(f"처리 실패 {cid}: {st.get('status')}")
        time.sleep(8)
    raise SystemExit(f"처리 시간 초과 {cid}")


def card_clips(folder, seconds=5):
    ff = shutil.which("ffmpeg") or sys.exit("ffmpeg 가 없습니다")
    cards = sorted((Path(folder) / "cards").glob("*.png"))[:10]
    if len(cards) < 2:
        raise SystemExit("캐러셀에 쓸 카드가 2장 미만입니다")
    tmp = Path(tempfile.mkdtemp())
    out = []
    for c in cards:
        mp4 = tmp / f"{c.stem}.mp4"
        subprocess.run([ff, "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(c),
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(seconds),
                        "-vf", "scale=1080:1350,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-tune", "stillimage", "-c:a", "aac", "-b:a", "64k", "-shortest", "-movflags", "+faststart", str(mp4)],
                       check=True)
        out.append(mp4)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--format", choices=["reel", "carousel"], default="reel")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args(argv)
    if not (TOKEN and IG_ID):
        raise SystemExit("IG_USER_ID / IG_ACCESS_TOKEN 이 없습니다")
    folder = Path(a.folder)
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    if len(caption) > 2200:
        raise SystemExit(f"캡션이 너무 깁니다({len(caption)}자, 최대 2200)")
    if (folder / "published.json").exists():
        print("이미 게시한 폴더입니다:", (folder / "published.json").read_text(encoding="utf-8")); return 0
    print(f"계정 {IG_ID} / 형식 {a.format} / {'게시' if a.publish else '드라이런(게시 안 함)'} / {folder.name}")
    if a.format == "reel":
        cid = upload_video(folder / "reel.mp4", media_type="REELS", caption=caption, share_to_feed="true")
        wait(cid)
    else:
        kids = [upload_video(p, media_type="VIDEO", is_carousel_item="true") for p in card_clips(folder)]
        for k in kids:
            wait(k)
        cid = api("POST", f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
        wait(cid)
    print("처리 완료:", cid)
    if not a.publish:
        print("드라이런이라 여기서 멈춥니다."); return 0
    mid = api("POST", f"{IG_ID}/media_publish", creation_id=cid)["id"]
    link = api("GET", mid, fields="permalink").get("permalink", "")
    rec = {"media_id": mid, "permalink": link, "format": a.format,
           "published_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
    (folder / "published.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("게시 완료:", json.dumps(rec, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
