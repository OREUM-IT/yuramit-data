# -*- coding: utf-8 -*-
"""커밋된 장소 정본(places/)과 산출물(data/derived/)을 본다.

    python -m unittest tests.test_places_build

  - 정본이 불변식을 모두 통과한다(빌드가 실패하지 않는다)
  - [상태 분할] 원장 4,987 = 4,855 + 90 + 42 (시작값), MIN_EXPECTED
  - [결정성·출처] 같은 입력으로 두 번 빌드하면 바이트가 같고, manifest 의 해시가 실제 파일과 같다
  - 커밋된 산출물이 입력과 같다(`make places` 를 돌리고 커밋했다)
  - [시작값 동치] 시작값을 뜬 뒤 accepted 고침이 없으면 web/* 이 웹 파일과 바이트까지 같다
  - [원장 불감소] 기준 브랜치(develop)의 places.json·master.csv id 가 모두 원장에 있다
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from pipeline import place_build, place_model as pm, project
from pipeline.place_tools import data_version

ROOT = pm.ROOT


def sha(path):
    return pm.sha256_file(path)


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.rows, cls.inp = place_build.produce()
        cls.seed = pm.read_json(pm.SEED)

    def test_status_split_matches_seed(self):
        st = {}
        for r in self.rows:
            st[r["status"]] = st.get(r["status"], 0) + 1
        self.assertEqual(len(self.rows), sum(st.values()))
        c = self.seed["counts"]
        self.assertEqual((c["total"], c["active"], c["merged"], c["removed"]),
                         (4987, 4855, 90, 42))
        # 원장은 줄지 않는다: 지금 원장은 시작 원장보다 작을 수 없다
        self.assertGreaterEqual(len(self.rows), c["total"])
        self.assertGreaterEqual(st["active"], place_build.MIN_EXPECTED)

    def test_ids_are_unique_and_shaped(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([i for i in ids if not pm.valid_id(i)], [])

    def test_places_v2_shape(self):
        doc = json.loads(self.files["places.json"])
        self.assertEqual(doc["schemaVersion"], 2)
        self.assertEqual(doc["count"], sum(1 for p in doc["places"] if p["status"] == "active"))
        self.assertEqual(len(doc["places"]), len(self.rows))
        self.assertEqual(tuple(doc["places"][0])[:len(place_build.LEGACY_KEYS)],
                         place_build.LEGACY_KEYS)
        orders = [p["order"] for p in doc["places"]]
        self.assertEqual(orders, sorted(set(orders)))
        merged = [p for p in doc["places"] if p["status"] == "merged"]
        self.assertTrue(all(p["aliasOf"] for p in merged))
        removed = [p for p in doc["places"] if p["status"] == "removed"]
        self.assertTrue(all(p["removedReason"] and p["removedAt"] for p in removed))

    def test_existing_orders_are_kept(self):
        # data 38a55ba 의 order 0~3108 은 바꾸지 않는다. 시작값의 계약 필드가 그 커밋에서 왔다
        poc = [r for r in self.rows if r["originKind"] == "poc" and r["order"] < 3109]
        self.assertEqual(len(poc), 3109)

    def test_same_inputs_same_bytes(self):
        again, _, _ = place_build.produce()
        self.assertEqual({k: pm.sha256_bytes(v) for k, v in self.files.items()},
                         {k: pm.sha256_bytes(v) for k, v in again.items()})

    def test_cli_twice_gives_same_sha(self):
        outs = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                env = dict(os.environ, PLACES_BUILD_TIME="2026-12-02T00:00:00+00:00")
                env.pop("CI", None)
                subprocess.run([sys.executable, "-m", "pipeline.place_build", "--out", d],
                               cwd=ROOT, env=env, check=True, capture_output=True)
                outs.append({rel: sha(os.path.join(d, rel))
                             for rel in list(self.files) + ["places.manifest.json"]})
        self.assertEqual(outs[0], outs[1])

    def test_committed_outputs_match_inputs(self):
        stale = [rel for rel, b in self.files.items()
                 if pm.read_bytes(os.path.join(pm.DERIVED, rel)) != b]
        self.assertEqual(stale, [], "`make places` 를 돌리고 산출물을 같이 커밋하세요")

    def test_manifest_hashes_match_files(self):
        man = pm.read_json(os.path.join(pm.DERIVED, "places.manifest.json"))
        sha_now, items = place_build.inputs_sha(ROOT)
        self.assertEqual(man["inputsSha"], sha_now)
        self.assertEqual(man["inputs"], items)
        for rel, meta in man["files"].items():
            self.assertEqual(meta["sha256"], sha(os.path.join(ROOT, rel)), rel)
        self.assertEqual(set(man["files"]),
                         {f"data/derived/{k}" for k in self.files})
        self.assertEqual(man["counts"]["active"],
                         sum(1 for r in self.rows if r["status"] == "active"))
        self.assertNotIn("generatedAt", json.loads(self.files["places.json"]))

    def test_seed_equivalence_with_web(self):
        """[시작값 동치] 처음 좌표 + seeded 고침 = 웹 좌표, web/* = 웹 파일(바이트)."""
        later = [f for f in self.inp["fixes"] if f["status"] == "accepted"]
        if later:
            self.skipTest("시작값 뒤 accepted 고침이 있다 — 웹 CI 의 pull·diff 가 같은 성질을 본다")
        want = self.seed["web"]["projection"]
        got = {rel: pm.sha256_bytes(self.files[rel]) for rel in project.WEB_FILES}
        self.assertEqual(got, want)

    def test_web_files_cover_targets(self):
        self.assertEqual(set(project.WEB_FILES), set(project.WEB_TARGETS))

    def test_data_version_matches_files(self):
        """[소비자 고정] DATA_VERSION 의 sha 는 받은 파일로 다시 계산한 값과 같다."""
        man = pm.read_json(os.path.join(pm.DERIVED, "places.manifest.json"))
        for consumer in ("web", "analytics"):
            dv = data_version.data_version(man, consumer, "places-vTEST", "0" * 40)
            self.assertEqual(dv["inputsSha"], man["inputsSha"])
            self.assertEqual(data_version.check(dv, pm.DERIVED), [], consumer)
            bad = json.loads(json.dumps(dv))
            first = next(iter(bad["files"]))
            bad["files"][first]["sha256"] = "0" * 64
            self.assertEqual(data_version.check(bad, pm.DERIVED), [first])


def git(*args):
    r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


class LedgerGrowsTest(unittest.TestCase):
    """[원장 불감소] 기준 커밋의 장소 id 가 모두 지금 원장에 있다.

    기준: PLACES_BASE 환경변수, 없으면 origin/develop 과의 갈림점. 이력이 없으면(얕은 클론) 건너뛴다.
    """

    def base(self):
        ref = os.environ.get("PLACES_BASE")
        if ref:
            return ref
        for b in ("origin/develop", "develop"):
            mb = git("merge-base", "HEAD", b)
            if mb:
                return mb.strip()
        return None

    def test_base_ids_are_kept(self):
        ref = self.base()
        if not ref:
            self.skipTest("기준 커밋을 찾지 못했다(얕은 클론)")
        ids = {r["id"] for r in pm.read_master()}
        master = git("show", f"{ref}:places/master.csv")
        if master:
            old = {line.split(",", 1)[0] for line in master.splitlines()[1:] if line}
            self.assertEqual(sorted(old - ids), [])
        places = git("show", f"{ref}:data/derived/places.json")
        if places is None:
            self.skipTest(f"{ref} 에 places.json 이 없다")
        old = {p["id"] for p in json.loads(places)["places"]}
        self.assertEqual(sorted(old - ids), [], f"{ref} 의 장소 id 가 원장에서 빠졌다")


if __name__ == "__main__":
    unittest.main()
