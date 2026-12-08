"""(계정 공통) 숫자 표기 규칙 — 지점장 지시 2026-12-07.

화면 글자·캡션: 천 단위 쉼표.  "1억7660만원" → "1억 7,660만원", "6000명" → "6,000명"
음성(TTS):     숫자를 한글 읽기로.  "1억 7,660만원" → "일억 칠천육백육십만 원"

대본(script.json)은 숫자를 아무렇게나 써도 됩니다. 렌더(render.py)와 음성(voice.py)이 이 규칙으로 바꿉니다.
쉼표를 넣지 않는 것: 연도(2026년), 날짜·전화·소수(12.4 / 010-…), 앞이 0인 수, 주소(URL) 안, 해시태그,
고유명사로 굳은 "1200%룰".
"""
import re

_URL = re.compile(r"https?://\S+|#\S+")
_NUM = re.compile(r"(?<![\w./:\-,])(\d{4,})(?![\d.,]\d)(?!%룰)")
_UNIT_GAP = re.compile(r"(\d)([조억])(?=\d)")


def _comma_plain(s):
    s = _UNIT_GAP.sub(r"\1\2 ", s)  # 6억6040만 → 6억 6040만

    def rep(m):
        d, after = m.group(1), s[m.end():m.end() + 1]
        if d.startswith("0") or after in ("년", "-", "/") or (after == "." and len(d) == 4):
            return d
        if len(d) == 4 and 1900 <= int(d) <= 2100 and after not in "명건원만억개곳배%":
            return d  # 연도(2026 GA 경영전략)
        return f"{int(d):,}"
    return _NUM.sub(rep, s)


def comma(text):
    """천 단위 쉼표. URL·해시태그는 건드리지 않습니다."""
    if not isinstance(text, str):
        return text
    out, last = [], 0
    for m in _URL.finditer(text):
        out.append(_comma_plain(text[last:m.start()])); out.append(m.group()); last = m.end()
    out.append(_comma_plain(text[last:]))
    return "".join(out)


def display_script(obj, skip=("url", "screen", "cover_image", "photo", "photo_kr", "id")):
    """script.json 전체에 쉼표 규칙을 적용한 복사본(주소·파일 경로 칸은 그대로)."""
    if isinstance(obj, dict):
        return {k: (v if k in skip else display_script(v, skip)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [display_script(v, skip) for v in obj]
    return comma(obj)


# ---------------- 음성: 한글 읽기 ----------------
_D = "영일이삼사오육칠팔구"
_NATIVE1 = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"]
_NATIVE10 = ["", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔"]
# 고유어 수(한 명, 두 개)로 읽는 단위 — 99 이하만
_NATIVE_COUNTERS = ("명", "개", "가지", "번", "살", "곳", "시간", "시", "장면", "장", "분기")


def _sino4(n):
    """0~9999 → 한자어 읽기(1천 → 천, 1백 → 백, 1십 → 십)."""
    out = ""
    for val, name in ((1000, "천"), (100, "백"), (10, "십")):
        q, n = divmod(n, val)
        if q:
            out += ("" if q == 1 else _D[q]) + name
    if n:
        out += _D[n]
    return out


def sino(n):
    """정수 → 한자어 읽기. 12345 → 만이천삼백사십오, 176600000 → 일억칠천육백육십만."""
    if n == 0:
        return "영"
    parts, units = [], ["", "만", "억", "조", "경"]
    i = 0
    while n:
        n, r = divmod(n, 10000)
        if r:
            w = _sino4(r)
            if units[i] == "만" and r == 1:
                w = ""  # 일만 → 만
            parts.append(w + units[i])
        i += 1
    return "".join(reversed(parts))


def native(n, before_counter=True):
    if n == 20 and before_counter:
        return "스무"
    t, o = divmod(n, 10)
    return _NATIVE10[t] + _NATIVE1[o]


def _month(n):
    return {6: "유", 10: "시"}.get(n, sino(n)) + "월"


_TOKEN = re.compile(
    r"(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"(?P<unit>(?:\s*[조억만천](?=\s*\d))|(?:[조억만천]))?"
)


def _read_number(s):
    s = s.replace(",", "")
    if "." in s:
        a, b = s.split(".", 1)
        return sino(int(a)) + "점" + "".join(_D[int(c)] for c in b)
    return sino(int(s))


def speech(text):
    """TTS 로 넘길 문장 → 숫자를 한글 읽기로."""
    if not isinstance(text, str):
        return text
    t = re.sub(r"https?://\S+", "", text)
    t = re.sub(r"\bD-(\d+)", lambda m: "디데이 " + sino(int(m.group(1))) + "일 전", t)
    t = re.sub(r"(\d{1,2})\s*/\s*(\d{1,2})(?!\d)", lambda m: _month(int(m.group(1))) + " " + sino(int(m.group(2))) + "일", t)
    t = re.sub(r"(\d+)\s*월", lambda m: _month(int(m.group(1))), t)
    t = re.sub(r"%p", "퍼센트포인트", t)

    # "1억 7,660만원" 처럼 큰 단위가 이어진 덩어리를 통째로 읽기
    def big(m):
        seg = m.group(0)
        out = []
        for num, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*([조억만천]?)", seg):
            w = _read_number(num)
            if unit == "만" and w == "일":
                w = ""
            out.append(w + unit)
        return " ".join(out)
    t = re.sub(r"\d[\d,]*(?:\.\d+)?\s*[조억](?:\s*\d[\d,]*(?:\.\d+)?\s*[조억만천]?)*|\d[\d,]*(?:\.\d+)?\s*[만천](?=\D|$)", big, t)

    def rest(m):
        num, tail = m.group(1), m.group(2) or ""
        plain = num.replace(",", "")
        if "." not in plain and tail and int(plain) < 100 and int(plain) > 0 and tail.startswith(_NATIVE_COUNTERS) \
                and not tail.startswith(("시행", "시점", "시장", "번호", "장관", "장기", "개정", "개선", "개월", "명의", "곳곳")):
            return native(int(plain)) + " " + tail
        return _read_number(num) + (" " if tail and not tail.startswith(("%", "점")) else "") + tail
    t = re.sub(r"(\d[\d,]*(?:\.\d+)?)([가-힣%]*)", rest, t)
    t = t.replace("%룰", " 퍼센트 룰").replace("%", " 퍼센트")
    t = re.sub(r"(만|억|조|천|백|십|[일이삼사오육칠팔구])원", r"\1 원", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()
