# -*- coding: utf-8 -*-
"""코스 원천(places/courses.jsonl) → courses.json. PoC 레포(APP_REPO) 없이 돈다.

    python -m unittest tests.test_courses

  - 같은 원천과 같은 장소 정본이면 courses.json 이 커밋된 파일과 바이트까지 같다(설계 불변식 ⑥).
    장소를 합치거나 원천을 고쳤으면 `make courses` 를 돌리고 함께 커밋한다
  - 원천이 없거나 비었으면 courses.json 을 건드리지 않고 멈춘다(예전에는 APP_REPO 가 없으면
    빈 코스로 덮어쓰고 ZeroDivisionError 로 죽었다)
  - 원천은 장소 정본 빌드의 입력이 아니다(inputsSha 가 그대로라 소비자 DATA_VERSION 이 낡지 않는다)
"""
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from pipeline import common, courses, place_build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMITTED = os.path.join(ROOT, "data", "derived", "courses.json")


class CourseSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = courses.read_courses()

    def test_rebuilds_committed_courses_json(self):
        doc, _ = courses.build(self.source, common.load_places(), common.load_place_aliases())
        got = courses.dump(doc)
        with open(COMMITTED, "rb") as fh:
            want = fh.read()
        self.assertEqual(hashlib.sha256(got).hexdigest(), hashlib.sha256(want).hexdigest(),
                         "courses.json 이 코스 원천·장소 정본과 다르다 — make courses 를 돌리고 커밋한다")
        self.assertEqual(got, want)

    def test_source_shape(self):
        self.assertEqual([c["courseId"] for c in self.source],
                         ["kings-warden-route", "kpop-demon-hunters-route", "rescene-route",
                          "jeju-k-drama-route", "busan-cinema-route"])
        rows = [p for c in self.source for p in c["places"]]
        self.assertEqual(len(rows), 72)
        # 빈 문자열과 null 이 섞여 있어 CSV 로는 같은 바이트를 낼 수 없다(JSONL 인 까닭)
        self.assertEqual(sum(p["youtubeId"] == "" for p in rows), 1)
        self.assertEqual(sum(p["videoTitle"] is None for p in rows), 23)
        for p in rows:
            for k in ("nameKo", "nameEn", "hours", "sceneKo", "videoTitle"):
                if p[k]:
                    self.assertEqual(p[k], common.NFC(p[k]), (p["coursePlaceId"], k))
        with open(courses.SOURCE, encoding="utf-8") as fh:
            lines = [json.loads(l) for l in fh if l.strip()]
        self.assertTrue(all(list(r) == list(courses.COURSE_KEYS + courses.PLACE_KEYS) for r in lines))

    def test_not_a_place_build_input(self):
        rel = os.path.relpath(courses.SOURCE, ROOT).replace(os.sep, "/")
        self.assertEqual(rel, "places/courses.jsonl")
        self.assertNotIn(rel, place_build.input_paths(ROOT))
        man = json.load(open(os.path.join(ROOT, "data", "derived", "places.manifest.json"),
                             encoding="utf-8"))
        self.assertEqual(man["inputsSha"], place_build.inputs_sha(ROOT)[0])

    def test_no_app_repo(self):
        """파이프라인 공용 경로에 PoC 레포가 없다. legacy places.py 만 따로 둔다."""
        self.assertFalse(hasattr(common, "APP_REPO"))
        self.assertFalse(hasattr(common, "APP_HTML"))
        with open(courses.__file__, encoding="utf-8") as fh:
            self.assertNotIn("APP_REPO)", fh.read())


class CourseMainTest(unittest.TestCase):
    """main() 이 원천이 없거나 빌 때 courses.json 을 덮지 않는다. DERIVED 를 임시 폴더로 바꿔 본다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        derived = os.path.join(self.tmp, "derived")
        os.makedirs(derived)
        for name in ("places.json", "place-aliases.json", "courses.json"):
            shutil.copy(os.path.join(common.DERIVED, name), derived)
        self.dst = os.path.join(derived, "courses.json")
        with open(self.dst, "rb") as fh:
            self.before = fh.read()
        patches = [mock.patch.object(courses, "DERIVED", derived),
                   mock.patch.object(common, "DERIVED", derived)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_with(self, source):
        with mock.patch.object(courses, "SOURCE", source), \
                mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            courses.main()

    def assertUntouched(self):
        with open(self.dst, "rb") as fh:
            self.assertEqual(fh.read(), self.before)

    def test_missing_source_stops(self):
        with self.assertRaises(SystemExit):
            self.run_with(os.path.join(self.tmp, "nope.jsonl"))
        self.assertUntouched()

    def test_empty_source_stops(self):
        empty = os.path.join(self.tmp, "courses.jsonl")
        open(empty, "w").close()
        with self.assertRaises(SystemExit):
            self.run_with(empty)
        self.assertUntouched()

    def test_short_course_stops(self):
        short = os.path.join(self.tmp, "courses.jsonl")
        with open(courses.SOURCE, encoding="utf-8") as src, open(short, "w", encoding="utf-8") as out:
            out.writelines(src.readlines()[:2])          # 왕과 사는 남자 2곳뿐
        with self.assertRaises(SystemExit):
            self.run_with(short)
        self.assertUntouched()

    def test_writes_same_bytes(self):
        os.remove(self.dst)
        self.run_with(courses.SOURCE)
        with open(self.dst, "rb") as fh:
            self.assertEqual(fh.read(), self.before)
        self.assertFalse(os.path.exists(self.dst + ".tmp"))


if __name__ == "__main__":
    unittest.main()
