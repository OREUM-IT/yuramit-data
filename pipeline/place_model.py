# -*- coding: utf-8 -*-
"""장소 정본(places/)의 파일 형식과 공용 함수.

장소 정본은 사람이 고치는 입력(places/)과 `make places` 가 만드는 산출물로 나뉜다.
이 모듈은 입력 파일을 읽고 쓰는 규칙, id 꼴, 웹과 같은 바이트를 내는 JSON 직렬화를
한 곳에 모은다. place_build·project·place_tools 가 모두 이것을 쓴다.

  places/master.csv     원장 id마다 1행 (active·merged·removed 모두)
  places/details.jsonl  id마다 1줄. 설명·출처·카카오 URL·사진·k100 상세·공식 중·일 이름
  places/aliases.csv    합친 id(drop) → 남긴 id(keep)
  places/fixes.csv      고침 사슬. 좌표는 '처음 좌표 + 고침' 으로 만든다
  places/lists/*.csv    공식 명단·노트·인기 목록·테마 목록 (id 를 키로 쓰는 층)
  places/manual/*.csv   수기 장소 표 원본 (장소를 넣은 출처 기록)
  places/review/*.csv   사람 판정 표
  places/web-layout.json 웹 파일 바이트 재현용 순서 예외 (과거 병합이 남긴 키 순서)
  data/mapping/cities.json 도시 등록부

표준 라이브러리만 쓴다(requirements.txt).
"""
import csv
import hashlib
import io
import json
import math
import os
import re
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLACES = os.path.join(ROOT, "places")
DERIVED = os.path.join(ROOT, "data", "derived")
CITIES = os.path.join(ROOT, "data", "mapping", "cities.json")

MASTER = os.path.join(PLACES, "master.csv")
DETAILS = os.path.join(PLACES, "details.jsonl")
ALIASES = os.path.join(PLACES, "aliases.csv")
FIXES = os.path.join(PLACES, "fixes.csv")
LISTS = os.path.join(PLACES, "lists")
MANUAL = os.path.join(PLACES, "manual")
REVIEW = os.path.join(PLACES, "review")
WEB_LAYOUT = os.path.join(PLACES, "web-layout.json")
SEED = os.path.join(PLACES, "seed.json")
ALLOW = os.path.join(PLACES, "allow")

STATUSES = ("active", "merged", "removed")

# id 꼴 (설계 ⑦). PoC 접두어는 새로 발급하지 않지만 기존 id 는 이 꼴 안에 있어야 한다
ID_PATTERNS = (
    re.compile(r"^(ro|nax|rs|ctt|ctu|na|kdx?|jdx?|bcx?|gjx?|gzx?|ywx?)[0-9]+[a-c]?$"),
    re.compile(r"^ctm[0-9a-f]{8}$"),
    re.compile(r"^pop[0-9]+$"),
    re.compile(r"^odii[0-9]+$"),
)


def valid_id(pid):
    return any(p.match(pid or "") for p in ID_PATTERNS)


def NFC(s):
    return unicodedata.normalize("NFC", s or "")


# ── master.csv ───────────────────────────────────────────────────────────
# 열 순서가 곧 파일 형식이다. 값의 뜻은 docs/contract.md 'places/' 절.
MASTER_COLUMNS = (
    "id", "status", "order", "block", "listNo", "n",
    "ko", "en", "nameEnSource", "locKo", "regionEn",
    "catApp", "lat0", "lng0", "min", "hrs", "open", "close",
    "yt", "youtubeId", "off", "k100", "un", "bf", "auto",
    "macro", "pickCity", "vz", "signgu", "contentId",
    "firstSeen", "removedReason", "removedAt", "removedIn",
    "originKind", "originFile", "originRow", "originCommit",
)
INT_COLS = ("order", "listNo", "n", "min", "open", "close", "originRow")
BOOL_COLS = ("yt", "off", "k100", "un", "bf", "auto")
NUM_COLS = ("lat0", "lng0")          # JSON 숫자 표기 그대로 둔다 (정수 36 과 36.0 을 가른다)


def _dec(col, raw):
    if col in INT_COLS:
        return int(raw) if raw != "" else None
    if col in BOOL_COLS:
        if raw not in ("true", "false"):
            raise ValueError(f"{col} 는 true/false 여야 합니다: {raw!r}")
        return raw == "true"
    if col in NUM_COLS:
        return json.loads(raw) if raw != "" else None
    return raw


def _enc(col, v):
    if v is None:
        return ""
    if col in BOOL_COLS:
        return "true" if v else "false"
    if col in NUM_COLS:
        return json_number(v)
    return str(v)


def read_csv_rows(path):
    # 웹에서 옮긴 표는 BOM 이 붙어 있기도 하다(utf-8-sig 가 떼어 준다)
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, columns, rows):
    """UTF-8(BOM 없음), LF, 최소 따옴표. 같은 행이면 같은 바이트."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([r.get(c, "") for c in columns])
    atomic_write(path, buf.getvalue().encode("utf-8"))


def rewrite_csv(path, rows):
    """이미 있는 표를 다시 쓴다. 머리행 열 순서·BOM·줄바꿈(CRLF·LF)을 원래 파일 그대로 지킨다.

    웹에서 옮긴 표(lists/notes.csv 등)는 CRLF·BOM 이 섞여 있다. 몇 행만 바꿨는데 파일 전체가
    바뀐 것으로 보이지 않게 한다.
    """
    raw = read_bytes(path)
    bom = raw.startswith(b"\xef\xbb\xbf")
    first = raw.split(b"\n", 1)[0]
    eol = "\r\n" if first.endswith(b"\r") else "\n"
    columns = next(csv.reader(io.StringIO(raw.decode("utf-8-sig").splitlines()[0])))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator=eol)
    w.writerow(columns)
    for r in rows:
        w.writerow([r.get(c, "") for c in columns])
    atomic_write(path, (b"\xef\xbb\xbf" if bom else b"") + buf.getvalue().encode("utf-8"))


def read_master(path=MASTER):
    rows = read_csv_rows(path)
    if rows and tuple(rows[0].keys()) != MASTER_COLUMNS:
        raise ValueError(f"{path}: 열이 다릅니다 {tuple(rows[0].keys())}")
    return [{c: _dec(c, r[c]) for c in MASTER_COLUMNS} for r in rows]


def write_master(rows, path=MASTER):
    write_csv(path, MASTER_COLUMNS,
              [{c: _enc(c, r.get(c)) for c in MASTER_COLUMNS} for r in rows])


# ── details.jsonl ────────────────────────────────────────────────────────
def read_details(path=DETAILS):
    """{id: 상세 dict}. 키 순서를 지킨다(웹 place-details.json 바이트 재현)."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            d = json.loads(line)
            pid = d.pop("id")
            if pid in out:
                raise ValueError(f"{path}:{n}: id 가 겹칩니다 {pid}")
            out[pid] = d
    return out


def write_details(details, order, path=DETAILS):
    lines = [json.dumps({"id": pid, **details[pid]}, ensure_ascii=False)
             for pid in order if pid in details]
    atomic_write(path, ("\n".join(lines) + "\n").encode("utf-8"))


# ── aliases.csv · fixes.csv ──────────────────────────────────────────────
ALIAS_COLUMNS = ("drop", "keep", "reason", "source", "decidedAt")
FIX_COLUMNS = ("fixId", "id", "field", "was", "set", "source", "evidence",
               "precision", "status", "decidedBy", "decidedAt", "review")
FIX_FIELDS = ("coord", "name", "region", "pickCity", "macro", "signgu", "cat",
              "badge", "text", "status")
FIX_STATUSES = ("seeded", "history", "accepted", "pending", "rejected", "superseded")
APPLIED = ("seeded", "accepted")     # 빌드가 적용하는 상태
# review: 사람 표본 확인 표시. needed = 아직 안 봄(값은 적용한다), done = 봤다. 빌드는 보지 않는다
FIX_REVIEWS = ("", "needed", "done")


def read_aliases(path=ALIASES):
    return read_csv_rows(path)


def read_fixes(path=FIXES):
    rows = read_csv_rows(path)
    for r in rows:
        r["fixId"] = int(r["fixId"])
        r["review"] = r.get("review") or ""
        r["was"] = json.loads(r["was"]) if r["was"] else None
        r["set"] = json.loads(r["set"]) if r["set"] else None
    return rows


def encode_fix(r):
    return {**r, "fixId": str(r["fixId"]),
            "was": json.dumps(r["was"], ensure_ascii=False) if r["was"] is not None else "",
            "set": json.dumps(r["set"], ensure_ascii=False) if r["set"] is not None else ""}


def write_fixes(rows, path=FIXES):
    write_csv(path, FIX_COLUMNS, [encode_fix(r) for r in rows])


# ── JSON 직렬화 (웹 파일과 같은 바이트) ──────────────────────────────────
def json_number(v):
    """JS 의 JSON.stringify 와 같은 숫자 표기. 위경도·정수 범위에서만 쓴다.

    파이썬 repr 와 JS 는 1e-7 같은 아주 작은 수와 1e21 이상에서 표기가 갈린다.
    그런 수가 들어오면 조용히 다른 바이트를 내지 말고 멈춘다.
    """
    if isinstance(v, bool):
        raise TypeError("bool 은 숫자가 아닙니다")
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError(f"유한하지 않은 수: {v}")
        if v == int(v) and abs(v) < 1e21:
            return str(int(v))      # JS 는 35.0 을 35 로 쓴다
        s = repr(v)
        if "e" in s or "E" in s:
            raise ValueError(f"지수 표기가 필요한 수는 다루지 않습니다: {v}")
        return s
    raise TypeError(f"숫자가 아닙니다: {v!r}")


def _js_numbers(o):
    """JSON.stringify 와 같은 숫자가 나오게 값을 맞춘 사본.

    json.dumps 는 정수값 float 를 37.0 으로 쓰지만 JS 는 37 로 쓴다. 그래서 정수값 float 는
    int 로 바꾼다(`place-fix --set '{"lat": 37.0, …}'` 가 웹 바이트를 조용히 바꾸지 않게).
    표기가 갈리는 수(1e-7 등)는 json_number 가 막는다.
    """
    if isinstance(o, dict):
        return {k: _js_numbers(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_js_numbers(v) for v in o]
    if isinstance(o, float):
        json_number(o)
        if o == int(o):
            return int(o)
    return o


def js_json(obj):
    """JSON.stringify(obj, null, 2) + '\\n' 과 같은 문자열."""
    return json.dumps(_js_numbers(obj), ensure_ascii=False, indent=2) + "\n"


def _width(s):
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def pretty_json(obj):
    """prettier(JSON, printWidth 80) 로 다듬은 파일과 같은 문자열.

    웹 regions.json 은 `npm run format` 을 거쳐 원시값 배열을 한 줄에 쓴다
    (["제주", "서귀포"]). 객체는 언제나 펼친다(원본이 JSON.stringify 로 펼쳐져 있다).
    """
    obj = _js_numbers(obj)

    def enc(v):
        return json.dumps(v, ensure_ascii=False)

    def fmt(v, ind, prefix_w, trail):
        sp = "  " * ind
        if isinstance(v, dict):
            if not v:
                return "{}"
            keys = list(v)
            out = []
            for i, k in enumerate(keys):
                last = i == len(keys) - 1
                head = "  " * (ind + 1) + enc(k) + ": "
                out.append(head + fmt(v[k], ind + 1, _width(head), 0 if last else 1)
                           + ("" if last else ","))
            return "{\n" + "\n".join(out) + "\n" + sp + "}"
        if isinstance(v, list):
            if not v:
                return "[]"
            if all(not isinstance(x, (dict, list)) for x in v):
                inline = "[" + ", ".join(enc(x) for x in v) + "]"
                if prefix_w + _width(inline) + trail <= 80:
                    return inline
            out = []
            for i, x in enumerate(v):
                last = i == len(v) - 1
                head = "  " * (ind + 1)
                out.append(head + fmt(x, ind + 1, _width(head), 0 if last else 1)
                           + ("" if last else ","))
            return "[\n" + "\n".join(out) + "\n" + sp + "]"
        return enc(v)

    return fmt(obj, 0, 0, 0) + "\n"


# ── 파일 쓰기·해시 ───────────────────────────────────────────────────────
def atomic_write(path, data):
    """임시 파일에 다 쓴 뒤 바꿔 끼운다. 중간에 끊겨도 반쪽 파일이 남지 않는다."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    with open(path, "rb") as f:
        return sha256_bytes(f.read())


# ── 거리 · id ─────────────────────────────────────────────────────────────
def meters(lat1, lng1, lat2, lng2):
    """하버사인 거리(m). 웹 add-manual-places.mjs meters 와 같은 식."""
    r = math.pi / 180
    a = (math.sin((lat2 - lat1) * r / 2) ** 2
         + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(a))


def manual_id(region, ko, n=0):
    """수기 장소 id. ctm + sha1(region|ko) 앞 8자(웹 add-manual-places.mjs manualId).

    원장과 겹치는 다른 장소면 n=1,2… 를 붙여 sha1(region|ko|n) 으로 다시 계산한다(설계 ⑤).
    """
    key = f"{region}|{ko}" if n == 0 else f"{region}|{ko}|{n}"
    return "ctm" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_cities(path=CITIES):
    return read_json(path)


def macro_of(cities):
    """{도시: 권역 key}"""
    return {c: r["key"] for r in cities["regions"] for c in r["cities"]}


def read_web_layout(path=WEB_LAYOUT):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)
