# -*- coding: utf-8 -*-
"""12단계가 판정표에서 지운 관광안내소 주소 글이 돌아오지 않는지 본다.

    python -m unittest tests.test_places_address_text
    YURAMIT_ANDROID_DIR=<1a77e1f 가 든 yuramit-android 클론> python -m unittest tests.test_places_address_text

8단계 글자 판정표 places/review/android-text-fixes.csv 의 번역표 translations/addresses.en.json 36행은 target·keys 에
Android 고침이 새 키로 넣은 관광안내소 한국어 주소 글을 적었다(12단계 판정표 android-locations.csv 는 처음부터 그
칸을 비웠다). 36행 모두 그 번역표 고침이나 같은 주소를 planner/tic.json 에 넣은 고침이 Overture 장소를 근거로 썼고
주소를 Overture 에서 옮겼는지 대조만 했는지 기록하지 않아, 일부는 Overture 주소 원문일 수 있다. CLAUDE.md 1번
(Overture 주소 원문을 옮기지 않는다)과 사용자 결정 D7(12단계로 이 레포 NOTICE 에 새로 드는 것은 대조한 도시 중심
3곳뿐)대로 12단계는 그 글을 지웠다: 흡수 도구(place_tools.android)가 그 행의 target·name·keys 를 비워 쓰고, 8단계
재현(docs/pipeline.md)으로 판정표를 다시 만들었다. NOTICE 는 다시 '좌표 값만' 이고 이력 문단 하나만 둔다(이 72칸,
그리고 공식 출처 재확인으로 바꾼 글 12개가 develop ffc3c9e 까지의 정본·산출물에 있었음 — tests.test_places_official_text).

시험은 그 글을 담지 않고 글마다 SHA-256 만 둔다: NFC 로 바꾼 글에서 한글·숫자·하이픈 조각(TOKEN)을 뽑아 빈칸
하나로 이은 꼴의 해시다. 파일은 조각 4~6개(SPAN)를 이은 꼴마다 해시해 견주므로, 조각 사이의 따옴표·쉼표·줄바꿈과
JSON·CSV 꼴에 상관없이 그 글이 다시 들어오면 잡는다. JSON 이 한글을 \\uXXXX 로 적어도(ensure_ascii) 풀어서 본다.
  - ONLY_FROM_FIXES 33개: Android 고침 말고는 이 레포에 출처가 없던 글. 추적 파일 어디에도 없어야 한다
  - ALSO_PUBLIC 3개: 웹 공개 데이터에서 받은 장소 주소(places/details.jsonl)와 같은 글. 그 장소 파일과 산출물에만
    있다(판정표에는 없다). 이 3개가 details.jsonl 에서 잡히는지로 검출기가 도는 것도 본다
  - 두 판정표의 주소 행 target·name·keys 는 빈칸이고, 도구가 그 행을 커밋된 행과 같게 쓴다
  - 도구의 쓰기 전 검사(overture_only_text · overture_text_cells)가 Overture 를 근거로 쓴 고침만이 넣은 글이 판정표
    식별 칸(target·name·keys·note)에 든 것을 잡는다
  - NOTICE·README·docs/contract.md·api/main.py 가 '좌표 값만'(1,192 = 693 + 499, 대조한 도시 중심 3곳)을 적고,
    NOTICE·README 는 이력 문단 하나(8단계 판정표 36행 72칸과 공식 출처 재확인으로 바꾼 글 12개)를 적는다
  - YURAMIT_ANDROID_DIR 이 있으면 8단계 재현을 임시 폴더에서 돌려 판정표·places/·산출물이 문서대로인지 본다
    (CI 에는 Android 레포(private)가 없어 건너뛴다)
"""
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unicodedata
import unittest

from pipeline import place_model as pm
from pipeline.place_tools import android

ADDRESS_TABLE = android.ADDRESS_KEY_TABLE          # translations/addresses.en.json
ROWS = 36                                          # 그 번역표의 8단계 판정표 행
SHEETS = ("android-fixes.csv", "android-text-fixes.csv", "android-locations.csv")
TOKEN = re.compile(r"[0-9가-힣-]+")
SPAN = (4, 5, 6)                                   # 지운 글은 조각 4~6개
# NOTICE 이력이 함께 적는 것: 12단계가 공식 출처로 다시 확인해 바꾼 글 값 수와, 그 글이 남은 develop 의 마지막 커밋
# (tests.test_places_official_text DROPPED 가 그 글의 해시다)
RECHECK_DROPPED, RECHECK_DEVELOP = 12, "ffc3c9e"
# 지운 글의 SHA-256(글 대신). Android 고침 말고는 출처가 없던 33개
ONLY_FROM_FIXES = frozenset({
    "0a0fb8a655076754c18186b5f47f6a885aee4bcbfe7498958d7362700f66d756",
    "0f2e13847b9b3e1f5b95c1a8048a05fb9976d5aa81aa08ffc255a671f5fd5110",
    "1c1065367076924110c9132d82e506ed1feac53b23290243f3ccecbdea28ba97",
    "219ed80ef86a8ad6ab20cfe8090c2d9c7515abc46030ee1680ac91f0c73af022",
    "255c30d1da677babc72075f109845c0fc3ffd807736639f18fd5986980553b19",
    "29f591f50edad0820f0e68512520c8120de0bcedaaa12e3950af5f348ebeca79",
    "32b686dcff5c2a9eef9ff543efc35a2768b8e6c991e0b099add86451ec333340",
    "3732095a92001ac6f76d0e641f15d8eb6be3fde4f3604c361743888bf309cd78",
    "3a6598a0f74927e691e7b26f12009fb4d8179cd851199e081192268531c99d09",
    "4807ba754ade6908cb8ee1a044ef25eed8e7c0c622191385bd9a47fa6a718018",
    "5805ed490db31c971d8aba0a920bd5f4610aec8dd1134470e26f916bc26b8c17",
    "5aabd9d32b76ccba825824d92c6cfffe69c0d551da0b2181a65df56911a4a5c8",
    "6596f4fabfb8b4f20ea8bb77e96f3960b7eb626d63f7e0c29b9412c666877060",
    "6bba4eb3d4f9b57064b6c4e5be49c084c70a13fd8c159615f585a3cabc7352aa",
    "704dc69bb08353ab60c55eaa9a908df58be67dc2933e7e9e007000282a087830",
    "71d9f5825c3a2ac8dcb5a7c075bbdd911ae2f81c911469c17c24b413bf51c90e",
    "79baa1378374cc97dc176ad2fa53bbd4ac85d6b3a7f174eb806a0ac39d483dc9",
    "7c44e9703d2dc29d64bae381b5105873ddcc94b03c6535418f233533f34582eb",
    "818216bf5b235a2f0ffcbe83fb4df1a780094941e0c0d4ee278ddf90658b9da1",
    "827195622c0d179ba48e204aeea25643fd1203bae166cddb689fab5aaf63d9d4",
    "971565050b01e40ce62baef88c19ab9c5455e7853319f86cb6a3e14c3ae4307f",
    "9d4a9ac7ba83df0a28741440c1f0a8b4a5010648b73abf5bbc385310576bc75d",
    "9e31254f8340ac4fd8898b990b1977944cb67c5d0c750a30e0a0203c55a5e687",
    "9f7bba9801b9da8d962de7a72d65c845331c1e4ef4726b69e4adce0d455f4081",
    "ace5fbb80bd28bc1776f6b18a6662cd195cced9fc7db4f193664e3354b703c0e",
    "b05fcbd1f3db80e11e05f5efd431cb0fa0c70b23993b8616b29ee42141f889cb",
    "c24abe1b6d9d3c717ae49b6e285dece397d2341a681a97a9b13bf03115e9da96",
    "cf3efcbafe2072b64ced89585be75986136b1aabcd98e7fb6c5025380c426931",
    "d3484515ef759c516ecaf0c0b5e4e8ec488136d26ce5da3602926bb6548b5fd3",
    "d9668a6ba5794f8a058246b6b80471408d3e6c2471eabdcc830db89e610bcc9f",
    "dae355d529cb2cccf9873e30a04bb5d04edf08fcf8eb564d7e00555c6ae15c82",
    "f1f96886614697d98fee759c42dde95a377b6c425ca9850bee8804b5bfeed752",
    "ff6b818fd3112b6c7a5551b0461d74d9c2f2f6594ec016824f82d6b25866b91b",
})
# 웹 공개 데이터에서 받은 장소 주소와 같은 3개(places/details.jsonl 과 그 산출물에 있다)
ALSO_PUBLIC = frozenset({
    "65c95740920cae10f6f6ba731bb3fd59bb0031f4e7f56ddf73ca20ce49fa5f07",
    "77f04918940a1ca8cf137f2b82234abbc624bd72bedc019e0c7ef000972b6cc7",
    "f78e878b4af229c240dbb678d808cf98bc99ee678d0bec5d0ed35f3a992d8d10",
})
REMOVED = ONLY_FROM_FIXES | ALSO_PUBLIC
PUBLIC_HOME = {"places/details.jsonl", "data/derived/places.json",
               "data/derived/web/planner/place-details.json", "data/derived/analytics/tour-places.csv"}
# 8단계 재현(docs/pipeline.md 'Android 앱 고침 흡수')
STEP8_INPUTS, ANDROID_REF, ABSORB_DATE = "262ad91", "1a77e1f", "2026-12-03"
STEP12_INPUTS = {"data/mapping/cities.json"}       # 재현 뒤 HEAD 와 다른 입력(12단계 도시 3곳·note)
STEP12_OUTPUTS = {"web/planner/regions.core.json", "places.manifest.json"}


def digest(text):
    return hashlib.sha256(" ".join(TOKEN.findall(unicodedata.normalize("NFC", text))).encode("utf-8")).hexdigest()


JSON_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")


def unescape_json(text):
    """JSON 의 \\uXXXX 이스케이프(ensure_ascii 로 쓴 한글 등)를 글자로 푼다. 이스케이프가 없으면 그대로다."""
    return JSON_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)


def removed_text_in(text, digests=REMOVED):
    """text 에 든 지운 글의 해시 집합(글은 돌려주지 않는다). \\uXXXX 로 적은 JSON 도 풀어서 본다."""
    plain = unescape_json(text)
    toks = TOKEN.findall(unicodedata.normalize("NFC", text if plain == text else text + "\n" + plain))
    found = set()
    for i in range(len(toks)):
        for n in SPAN:
            if i + n > len(toks):
                break
            h = hashlib.sha256(" ".join(toks[i:i + n]).encode("utf-8")).hexdigest()
            if h in digests:
                found.add(h)
    return found


def tracked_files(test):
    """git 이 추적하는 파일 중 디스크에 있는 것. git 이 없으면 CI 에서는 실패하고, 아니면 건너뛴다."""
    r = None
    try:
        r = subprocess.run(["git", "-C", pm.ROOT, "ls-files", "-z"], capture_output=True)
    except OSError:
        pass
    if r is None or r.returncode != 0:
        if os.environ.get("CI"):
            test.fail("CI 에서 git ls-files 를 돌리지 못했다(추적 파일 목록이 없으면 지운 글을 찾을 수 없다)")
        test.skipTest("git 체크아웃이 아니라 추적 파일 목록을 구할 수 없다")
    rels = sorted(filter(None, r.stdout.decode("utf-8").split("\0")))
    return [rel for rel in rels if os.path.isfile(os.path.join(pm.ROOT, *rel.split("/")))]


def read_text(*parts):
    with open(os.path.join(pm.ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return " ".join(text.split())


class RemovedAddressTextTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheets = {}
        for name in SHEETS:
            with open(os.path.join(pm.REVIEW, name), encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                cls.sheets[name] = (reader.fieldnames, list(reader))

    def test_detector_finds_the_text_in_any_layout(self):
        """검출기가 도는지 본다. 웹 공개 데이터에서 받은 같은 주소 3개는 places/details.jsonl 에서 잡히고, 가짜 글은
        JSON 따옴표·CSV 칸·줄바꿈 사이에 있어도, JSON 이 \\uXXXX 로 적어도(ensure_ascii) 잡힌다."""
        self.assertEqual((len(ONLY_FROM_FIXES), len(ALSO_PUBLIC), len(REMOVED)), (33, 3, ROWS))
        self.assertEqual(removed_text_in(read_text("places", "details.jsonl")), ALSO_PUBLIC)
        fake = digest("가상도 시험시 가상로 12-3")
        escaped = json.dumps({"가상도 시험시 가상로 12-3": "x"})       # ensure_ascii: {"\\uac00\\uc0c1\\ub3c4 ..."
        self.assertNotIn("가상", escaped)
        for text in ('{"가상도 시험시 가상로 12-3":"x"}', 'a,"가상도 시험시\n가상로 12-3",b', "가상도 시험시 가상로 12-3",
                     escaped, json.dumps(["가상도 시험시", "가상로 12-3"]), json.dumps({"a": "가상도 시험시 가상로 12-3"})):
            self.assertEqual(removed_text_in(text, {fake}), {fake}, text)
        self.assertEqual(removed_text_in("가상도 시험시 가상로 12-4", {fake}), set())
        self.assertEqual(removed_text_in(json.dumps("가상도 시험시 가상로 12-4"), {fake}), set())
        self.assertEqual(unescape_json('"\\ud55c\\uAE00 ok"'), '"한글 ok"')

    def test_blanked_cells_are_empty_in_all_sheets(self):
        """번역표 주소 36행의 target·name·keys 가 8단계 글자 판정표와 12단계 판정표 모두 빈칸이다. 좌표 판정표에는
        그 번역표 행이 없다. 두 표는 같은 고침 번호(row)로 그 행을 찾는다."""
        _, text = self.sheets["android-text-fixes.csv"]
        _, loc = self.sheets["android-locations.csv"]
        _, coord = self.sheets["android-fixes.csv"]
        text = [r for r in text if r["file"] == ADDRESS_TABLE]
        loc = [r for r in loc if r["file"] == ADDRESS_TABLE]
        self.assertEqual((len(text), len(loc)), (ROWS, ROWS))
        self.assertEqual([r["row"] for r in loc], [r["row"] for r in text])
        self.assertEqual({r["sheet"] for r in loc}, {"android-text-fixes.csv"})
        for sheet, rows in (("android-text-fixes.csv", text), ("android-locations.csv", loc)):
            for r in rows:      # 실패해도 칸 이름만 보인다(글을 시험 기록에 남기지 않는다)
                self.assertEqual([k for k in ("target", "name", "keys") if r[k]], [], (sheet, r["row"]))
        self.assertEqual([r["row"] for r in coord if r["file"] == ADDRESS_TABLE], [])

    def test_removed_text_is_in_no_review_sheet(self):
        """지운 글 36개가 places/review/ 의 어느 판정표·어느 칸에도 없다."""
        for name in sorted(os.listdir(pm.REVIEW)):
            self.assertEqual(len(removed_text_in(read_text("places", "review", name))), 0, name)

    def test_removed_text_is_nowhere_else(self):
        """추적 파일 전체에서: Android 고침에서만 온 33개는 어디에도 없고, 웹 공개 장소 주소와 같은 3개는 그 장소
        파일(places/details.jsonl)과 그 산출물에만 있다."""
        found = {}
        for rel in tracked_files(self):
            try:
                text = read_text(*rel.split("/"))
            except UnicodeDecodeError:
                continue
            for h in removed_text_in(text):
                found.setdefault(h, set()).add(rel)
        only = sorted({rel for h, files in found.items() if h in ONLY_FROM_FIXES for rel in files})
        self.assertEqual(only, [])
        self.assertEqual(set(found), ALSO_PUBLIC)
        for h, files in sorted(found.items()):
            self.assertIn("places/details.jsonl", files)
            self.assertLessEqual(files, PUBLIC_HOME)

    def test_tool_writes_the_committed_address_rows(self):
        """도구 출력 = 커밋된 판정표: 흡수 도구(judge_text → text_table)가 번역표 주소 행을 쓰는 꼴이 커밋된 36행과
        칸마다 같다(target·name·keys 빈칸). 키 글은 가짜다 — 도구는 그 글을 판정표에 쓰지 않는다."""
        columns, rows = self.sheets["android-text-fixes.csv"]
        self.assertEqual(columns, list(android.ANDROID_TEXT_COLUMNS))
        committed = [r for r in rows if r["file"] == ADDRESS_TABLE]
        fake = {"file": ADDRESS_TABLE, "set": {"가상도 시험시 가상로 1": "1 Gasang-ro"}, "why": "Overture 시험"}
        n = max(int(r["row"]) for r in committed)
        tool = android.text_table(android.judge_text({"details": {}}, {}, [dict(fake) for _ in range(n)], {}))
        by_row = {str(r["row"]): {k: str(v) for k, v in r.items()} for r in tool}
        for r in committed:     # 다른 칸 이름만 보인다
            self.assertEqual([k for k in columns if by_row[r["row"]][k] != r[k]], [], r["row"])

    def test_tool_refuses_overture_only_text_in_identity_cells(self):
        """쓰기 전 검사: Overture 를 근거로 쓴 고침만이 넣은 글(웹 공개 사본·정본 이름에 없는 것)이 판정표 식별 칸에
        들면 그 칸을 짚는다. 주소 행은 비워 쓰므로 짚지 않고, 웹 공개 사본에 있는 글과 Overture 를 쓰지 않은 고침의
        글은 새 글이 아니다."""
        addr = {"file": ADDRESS_TABLE, "set": {"가상도 시험시 가상로 1": "1 Gasang-ro"}, "why": "Overture 시험"}
        name = {"file": "translations/names.en.json", "set": {"가상 안내소": "Gasang Center"}, "why": "overture 시험"}
        plain = {"file": "translations/names.en.json", "set": {"다른 안내소": "Other Center"}, "why": "카카오 시험"}
        out = {"coord": [], "text": android.judge_text({"details": {}}, {}, [addr, name, plain], {})}
        new = android.overture_only_text(out, {"translations/names.en.json": "{}"}, set())
        self.assertEqual(new, {"가상도 시험시 가상로 1", "1 Gasang-ro", "가상 안내소", "Gasang Center"})
        self.assertEqual(android.overture_text_cells(out, new),
                         [("android-text-fixes.csv", 2, "target"), ("android-text-fixes.csv", 2, "keys")])
        public = {"translations/names.en.json": '{"가상 안내소": "Gasang Center"}'}
        self.assertEqual(android.overture_text_cells(out, android.overture_only_text(out, public, set())), [])
        self.assertEqual(android.overture_text_cells(out, android.overture_only_text(out, {}, {"가상 안내소"})), [])
        nested = {"file": "planner/tic.json", "match": {"name": "x"}, "was": {"addr": None},
                  "set": {"addr": {"ko": ["가상 새 주소"]}}, "why": "Overture 시험"}
        out2 = {"coord": [], "text": android.judge_text({"details": {}}, {}, [nested], {})}
        self.assertEqual(android.overture_only_text(out2, {}, set()), {"가상 새 주소"})

    def test_notice_and_readme_say_coordinates_only_plus_history(self):
        """[D7] NOTICE(영어 본문·한국어 요약)·README·docs/contract.md·api/main.py 가 '좌표 값만' 을 적는다: 장소 고침
        1,192행 = 점 좌표 693 + 대조 499, 그리고 대조만 한 도시 중심 3곳. NOTICE·README 는 이력 문단 하나에 지운 주소
        글(8단계 판정표 36행 72칸. 12단계 판정표는 처음부터 그 칸을 비웠다)과, 12단계가 공식 출처로 다시 확인해 바꾼 글
        값 12개(develop ffc3c9e 까지 places/fixes.csv·places/details.jsonl·data/derived/ 에 있었다)를 적고 그 이전 커밋에
        표기를 적용한다. 지운 글은 어디에도 없다. 그 12개가 ffc3c9e 의 그 자리에만 있었는지는
        tests.test_places_official_text 가 본다."""
        notice = read_text("NOTICE")
        readme = read_text("README.md")
        for name, text in (("NOTICE", notice), ("README.md", readme)):
            self.assertEqual(len(removed_text_in(text)), 0, name)
        en, ko = (flat(part) for part in notice.split("한국어 요약"))
        scope = en.split("© Overture Maps Foundation")[0]
        cells = 2 * ROWS
        self.assertIn("This repository redistributes coordinate values that come from Overture Maps data. "
                      "The notice below applies to those values", scope)
        self.assertNotIn("android-text-fixes.csv", scope)
        for s in ("Coordinate values (latitude and longitude) only. No Overture names, addresses, categories "
                  "or other attributes were copied.",
                  "1,192 of the 1,207 absorbed Android coordinate fixes", "693 fixes use an Overture place point",
                  "499 fixes were only checked", "the city-center coordinates of 3 cities (Yesan, Sinan and Ansan)",
                  "All 3 were only checked against Overture places",
                  f"History: before step 12, `target` and `keys` of the {ROWS} rows for "
                  "translations/addresses.en.json in the review sheet places/review/android-text-fixes.csv "
                  f"({cells} cells) held Korean address text of tourist information centers that Android fixes "
                  "whose evidence used Overture places had put in, some of which may be Overture address text; "
                  f"step 12 emptied those {cells} cells (no other cell held such text).",
                  f"Also, from the absorption of the Android fixes on 2026-12-03 until step 12 re-checked them "
                  f"against official sources on 2026-12-09 (on develop, up to commit {RECHECK_DEVELOP}), "
                  "places/fixes.csv, places/details.jsonl and the outputs built from them under data/derived/ "
                  f"(which consumers copied and the data API served) held {RECHECK_DROPPED} text values that may "
                  "have been Overture names or addresses: 2 English place names and the Korean and English text of "
                  "5 place details, which the absorption took from Android text fixes whose evidence (or that of an "
                  "Android fix with the same text) used Overture places. Step 12 replaced them with values based "
                  "on official sources. Earlier commits of this repository still contain both kinds of text, and "
                  "this notice covers them there."):
            self.assertIn(s, en)
        self.assertEqual(en.count("History:"), 1)
        self.assertNotIn("android-locations.csv", en.split("History:")[1])
        # 이력은 'What changed' 끝 문단이다(적용 범위·'What was taken' 은 좌표 값만)
        self.assertNotIn(RECHECK_DEVELOP, en.split("History:")[0])
        self.assertNotIn("text values", en.split("History:")[0])
        for s in ("possibly some address text", "part of which may come from", "Address text:"):
            self.assertNotIn(s, en)
        before, history = ko.split("이력:")
        self.assertNotIn("android-text-fixes.csv", before)
        self.assertIn("옮긴 것은 좌표 값뿐이다 (이름·주소·카테고리 없음).", before)
        for s in (f" 12단계 전에는 판정표 places/review/android-text-fixes.csv 의 번역표 translations/addresses.en.json "
                  f"{ROWS}행 target·keys({cells}칸)에 Overture 장소를 근거로 쓴 Android 고침이 넣은 관광안내소 한국어 "
                  "주소 글(일부는 Overture 주소 원문일 수 있다)이 있었으나, 12단계에서 그 "
                  f"{cells}칸을 모두 비웠다(그 밖에 그런 글이 든 칸은 없다).",
                  " 또 2026-12-03 Android 고침 흡수부터 12단계가 공식 출처로 다시 확인한 2026-12-09 까지(develop "
                  f"에서는 커밋 {RECHECK_DEVELOP} 까지) places/fixes.csv·places/details.jsonl 과 그것으로 만든 "
                  "data/derived/ 산출물(소비자가 복사하고 data API 가 주었다)에 Overture 이름·주소일 수 있었던 글 값 "
                  f"{RECHECK_DROPPED}개(영어 장소 이름 2개, 상세 글 5개의 한국어·영어 글)가 있었다.",
                  "12단계에서 공식 출처에 따른 값으로 바꿨다. 이 두 가지 글이 남은 이 레포의 이전 커밋에는 이 "
                  "표기를 적용한다."):
            self.assertIn(s, history)
        self.assertEqual(ko.count("이력:"), 1)
        self.assertNotIn("android-locations.csv", history)
        self.assertNotIn(RECHECK_DEVELOP, before)
        rd = flat(readme)
        for s in ("가져온 것(좌표 값만. 이름·주소·카테고리 없음)", "옮긴 것은 위 좌표 값뿐이다",
                  f"- 이력: 12단계 전에는 8단계 글자 판정표 `places/review/android-text-fixes.csv` 의 번역표 "
                  f"`addresses.en.json` {ROWS}행 `target`·`keys`({cells}칸)에",
                  f"{cells}칸을 모두 비웠다(그 밖에 그런 글이 든 칸은 없다).",
                  "또 8단계 흡수부터 12단계의 공식 출처 재확인(2026-12-09)까지(develop 에서는 커밋 "
                  f"`{RECHECK_DEVELOP}` 까지) `places/fixes.csv`·`places/details.jsonl` 과 `data/derived/` 산출물(웹·"
                  "analytics 가 복사하고 data API 가 주었다)에 Overture 이름·주소일 수 있었던 글 값 "
                  f"{RECHECK_DROPPED}개(영어 이름 2 · 상세 글 5개의 한국어·영어 10)가 있었다.",
                  "이 두 가지 글이 남은 이 레포의 이전 커밋에는 `NOTICE` 를 적용한다",
                  f"공식 출처 재확인 전 정본·산출물에 있던 글 값 {RECHECK_DROPPED}개의 이력(위)"):
            self.assertIn(s, rd)
        self.assertEqual(rd.count("- 이력: 12단계 전에는"), 1)
        self.assertNotIn("이전 판", rd)
        self.assertNotIn("예외는 위 8단계 판정표의 관광안내소 주소 글", rd)
        (row,) = [line for line in readme.splitlines() if line.startswith("| Overture Maps Foundation |")]
        self.assertNotIn("android-text-fixes.csv", row)
        (covers,) = [line for line in read_text("docs", "contract.md").splitlines()
                     if line.startswith("| `sources[].covers` |")]
        self.assertIn("이름·주소·카테고리는 옮기지 않았다", covers)
        self.assertNotIn("android-text-fixes.csv", covers)
        api = re.sub(r'"\s*\n\s*"', "", read_text("api", "main.py"))
        self.assertIn("Only coordinate values were taken: no Overture names, addresses, categories or other "
                      "attributes.", api)
        self.assertNotIn("android-text-fixes", api)

    @unittest.skipUnless(os.environ.get("YURAMIT_ANDROID_DIR"),
                         "YURAMIT_ANDROID_DIR(1a77e1f 가 든 yuramit-android 클론)가 없다 — CI 에는 없다")
    def test_step8_reproduction_gives_the_documented_diff(self):
        """docs/pipeline.md 의 8단계 재현을 임시 폴더에서 돈다: 추적 파일을 옮기고 places/·cities.json 을 흡수 전
        입력(262ad91)으로 덮은 뒤, 지금 도구로 1a77e1f 를 --date 2026-12-03 으로 흡수하고 산출물을 만든다. 판정표를
        포함한 places/ 는 바이트까지 지금과 같고, 다른 것은 12단계 차이(cities.json · regions.core.json ·
        manifest)뿐이다."""
        clone = os.environ["YURAMIT_ANDROID_DIR"]
        files = tracked_files(self)
        try:
            archive = subprocess.run(["git", "-C", pm.ROOT, "archive", "--format=tar", STEP8_INPUTS, "places",
                                      "data/mapping/cities.json"], capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            self.skipTest(f"흡수 전 입력 커밋 {STEP8_INPUTS} 을 읽지 못했다(얕은 클론)")
        with tempfile.TemporaryDirectory() as tmp:
            for rel in files:
                dst = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(pm.ROOT, *rel.split("/")), dst)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
                tf.extractall(tmp, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
            env = {k: v for k, v in os.environ.items() if k not in ("CI", "PLACES_BUILD_TIME")}
            for cmd in (["-m", "pipeline.place_tools.android", "--android", clone, "--ref", ANDROID_REF,
                         "--date", ABSORB_DATE, "--apply"], ["-m", "pipeline.place_build"]):
                r = subprocess.run([sys.executable, *cmd], cwd=tmp, env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-1500:])
            changed = set()
            for rel in files:
                if rel.startswith(("places/", "data/mapping/", "data/derived/")):
                    with open(os.path.join(pm.ROOT, *rel.split("/")), "rb") as a, \
                            open(os.path.join(tmp, *rel.split("/")), "rb") as b:
                        if a.read() != b.read():
                            changed.add(rel)
            self.assertEqual(changed, STEP12_INPUTS | {f"data/derived/{p}" for p in STEP12_OUTPUTS})
            extra = []
            for d, _, names in os.walk(os.path.join(tmp, "places")):
                for n in names:
                    rel = os.path.relpath(os.path.join(d, n), tmp).replace(os.sep, "/")
                    if rel not in files:
                        extra.append(rel)
            self.assertEqual(extra, [])


if __name__ == "__main__":
    unittest.main()
