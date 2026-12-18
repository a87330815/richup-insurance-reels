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


def container_status(cid):
    """업로드가 실패한 컨테이너의 실제 상태·오류 문구 (rupload 의 400 은 내용이 없어서)."""
    try:
        return api("GET", cid, fields="status_code,status")
    except SystemExit as e:
        return {"조회실패": str(e)}


def finished(cids, timeout):
    """처리 중인 컨테이너들을 timeout 초까지 지켜보다가 FINISHED 가 된 첫 컨테이너 id 를 돌려줍니다."""
    t0 = time.time()
    while cids:
        for c in list(cids):
            code = container_status(c).get("status_code")
            if code == "FINISHED":
                return c
            if code in ("ERROR", "EXPIRED"):
                cids.remove(c)
        if time.time() - t0 >= timeout:
            return None
        time.sleep(10)
    return None


def upload_video(path, attempts=5, **params):
    """resumable 컨테이너를 만들고 파일을 직접 올립니다. 컨테이너 id 를 돌려줍니다.

    한 번 실패한 컨테이너는 다시 쓰지 않습니다. 실패하면 컨테이너 상태(실제 오류 문구)를 남기고,
    새 컨테이너로 처음부터 다시 올립니다. 헤더는 Meta 문서대로 Content-Type 없이 보냅니다
    (12/9·12/13 성공 건도 Content-Type 없는 요청만 통과했습니다).
    """
    data = Path(path).read_bytes()
    last = ""
    pending = []
    for n in range(1, attempts + 1):
        res = api("POST", f"{IG_ID}/media", upload_type="resumable", **params)
        cid = res["id"]
        uri = res.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{VER}/{cid}"
        h = {"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(len(data))}
        t0 = time.time()
        try:
            r = requests.post(uri, data=data, timeout=300, headers=h)
            code, text = r.status_code, r.text
            dbg = {k: v for k, v in r.headers.items() if k.lower() in ("x-fb-debug", "x-fb-trace-id", "x-fb-rev")}
        except requests.RequestException as e:
            code, text, dbg = 0, f"{type(e).__name__}: {e}", {}
        shown = uri.replace(cid, "<id>")
        print(f"  업로드 {n}/{attempts} {shown} ({len(data) / 1e6:.1f}MB, {time.time() - t0:.0f}초) → HTTP {code} {scrub(text[:200])}")
        if code == 200:
            try:
                ok = r.json().get("success", True)
            except ValueError:
                ok = False
            if ok:
                print(f"  올림 {Path(path).name} → 컨테이너 {cid}")
                return cid
        st = container_status(cid)
        print(f"    컨테이너 상태: {json.dumps(st, ensure_ascii=False)}  {dbg}")
        # rupload 가 400 을 돌려줘도 서버는 파일을 받아 처리를 이어가는 경우가 있습니다
        # (12/16: 400 직후 컨테이너가 FINISHED, 12/18: 3분 넘게 IN_PROGRESS).
        # 처리 중인 컨테이너는 버리지 않고 모아 두었다가, 매 시도 뒤와 마지막에 전부 다시 확인합니다.
        # 끝난 것 하나만 돌려주므로 게시는 한 번만 됩니다.
        if st.get("status_code") in ("IN_PROGRESS", "FINISHED"):
            pending.append(cid)
        done = finished(pending, 180 if n < attempts else 600)
        if done:
            print(f"    HTTP 400 였지만 컨테이너 처리 완료 → 이 컨테이너로 게시합니다 ({done})")
            return done
        if pending:
            print(f"    처리 중인 컨테이너 {len(pending)}개는 계속 지켜보며 새 컨테이너로 다시 올립니다")
        last = f"HTTP {code}: {scrub(text[:300])}"
        if n < attempts:
            time.sleep(20 * n)
    raise SystemExit(f"업로드 실패 {last}")


def diagnose():
    """게시 전 점검: 토큰·계정·24시간 게시 한도."""
    for path, kw in ((IG_ID, {"fields": "username,media_count"}),
                     (f"{IG_ID}/content_publishing_limit", {"fields": "quota_usage,config"})):
        try:
            print(f"  점검 {path.replace(IG_ID, '<ig>')}: {json.dumps(api('GET', path, **kw), ensure_ascii=False)}")
        except SystemExit as e:
            print(f"  점검 {path.replace(IG_ID, '<ig>')} 실패: {e}")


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
    diagnose()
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
