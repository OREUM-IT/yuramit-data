# -*- coding: utf-8 -*-
"""커밋된 장소 정본(places/)과 산출물(data/derived/)을 본다.

    python -m unittest tests.test_places_build

  - 정본이 불변식을 모두 통과한다(빌드가 실패하지 않는다)
  - [상태 분할] 원장 4,987 = 4,855 + 90 + 42 (시작값), MIN_EXPECTED
  - [결정성·출처] 같은 입력으로 두 번 빌드하면 바이트가 같고, manifest 의 해시가 실제 파일과 같다
  - 커밋된 산출물이 입력과 같다(`make places` 를 돌리고 커밋했다)
  - [시작값 동치] 입력이 시작값 그대로(seed.json inputsSha)면 web/* 이 웹 파일과 바이트까지 같다
  - [원장 불감소·id 불변] 시작 원장 4,987행의 id 순서·order 가 그대로다(seed.json ledger, git 없이)
  - [원장 불감소] 기준 커밋(CI 는 PR 의 기준 브랜치 끝)의 places.json·master.csv id 가 모두 원장에
    있고, master.csv 에 있던 행의 order 가 그대로다
"""
import csv
import io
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
        """[시작값 동치] 처음 좌표 + seeded 고침 = 웹 좌표, web/* = 웹 파일(바이트).

        입력이 시작값을 뜬 직후 그대로(seed.json inputsSha)일 때만 본다. place-add·merge·fix 나
        popularity 갱신처럼 정상 작업으로 입력이 바뀌면 웹 파일과 달라지는 것이 맞다. 그 뒤로는
        웹 CI 의 '태그로 다시 pull → diff 0' 이 같은 성질을 본다.
        """
        sha_now, _ = place_build.inputs_sha(ROOT)
        if sha_now != self.seed["inputsSha"]:
            self.skipTest(f"입력이 시작값 뒤 바뀌었다(inputsSha {sha_now[:12]} ≠ 시작값 "
                          f"{self.seed['inputsSha'][:12]}) — 웹 CI 의 pull·diff 가 같은 성질을 본다")
        want = self.seed["web"]["projection"]
        got = {rel: pm.sha256_bytes(self.files[rel]) for rel in project.WEB_FILES}
        diff = sorted(rel for rel in set(want) | set(got) if want.get(rel) != got.get(rel))
        self.assertEqual(diff, [], "입력이 시작값 그대로인데 웹 투영이 시작 시점 웹 파일과 다르다")

    def test_seed_ledger_prefix_is_unchanged(self):
        """[원장 불감소·id 불변] 시작 원장(master.csv 앞 4,987행)의 id·순서·order 가 그대로다.

        git 이력이 없어도(얕은 체크아웃) 돈다. 행을 지우고 다른 id 로 새로 넣는 바꿔치기도 잡는다.
        idsSha256 은 웹 data.test.ts 의 SEED.sha256 과 같은 값이다.
        """
        from pipeline.place_tools import seed
        led = self.seed["ledger"]
        master = pm.read_master()
        self.assertGreaterEqual(len(master), led["count"])
        head = seed.ledger_digest(master[:led["count"]])
        self.assertEqual(head["idsSha256"], led["idsSha256"],
                         "시작 원장의 id 가 바뀌었거나 순서가 바뀌었다(id 는 바꾸지 않고 새 행은 끝에 붙인다)")
        self.assertEqual(head["orderSha256"], led["orderSha256"], "시작 원장 행의 order 가 바뀌었다")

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
    """[원장 불감소] 기준 커밋의 장소 id 가 모두 지금 원장에 있고, 있던 행의 order 가 그대로다.

    기준: PLACES_BASE 환경변수(CI 는 PR 머지 커밋의 첫 부모, 곧 기준 브랜치 끝을 받아 넘긴다.
    .github/workflows/ci.yml '기준 커밋 받기'), 없으면 origin/develop 과의 갈림점.
    CI 에서 기준을 못 구하면 실패한다 — 건너뛰면 id 를 바꿔도 CI 가 통과한다. 로컬의 얕은
    클론에서만 건너뛴다(그래도 test_seed_ledger_prefix_is_unchanged 는 돈다).
    """

    def base(self):
        ref = os.environ.get("PLACES_BASE")
        if ref:
            commit = git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            if not commit:
                self.fail(f"PLACES_BASE={ref} 커밋이 이 클론에 없다. "
                          f"`git fetch --depth=1 origin {ref}` 로 받은 뒤 돌린다")
            return commit.strip()
        for b in ("origin/develop", "develop"):
            mb = git("merge-base", "HEAD", b)
            if mb:
                return mb.strip()
        if os.environ.get("CI"):
            self.fail("CI 에서 기준 커밋을 찾지 못했다. ci.yml '기준 커밋 받기' 단계가 PLACES_BASE 를 "
                      "넘겨야 한다(얕은 체크아웃에서는 갈림점을 구할 수 없다)")
        self.skipTest("기준 커밋을 찾지 못했다(얕은 클론). PLACES_BASE=<커밋> 으로 줄 수 있다")

    def test_base_ids_are_kept(self):
        ref = self.base()
        rows = pm.read_master()
        order = {r["id"]: r["order"] for r in rows}
        seen = 0
        master = git("show", f"{ref}:places/master.csv")
        if master is not None:
            seen += 1
            old = list(csv.DictReader(io.StringIO(master)))
            self.assertEqual(sorted({r["id"] for r in old} - set(order)), [],
                             f"{ref[:12]} 의 places/master.csv id 가 원장에서 빠졌다")
            moved = [f"{r['id']}: {r['order']} → {order[r['id']]}" for r in old
                     if r["id"] in order and str(order[r["id"]]) != r["order"]]
            self.assertEqual(moved, [], f"{ref[:12]} 에 있던 행의 order 가 바뀌었다")
        places = git("show", f"{ref}:data/derived/places.json")
        if places is not None:
            seen += 1
            old = {p["id"] for p in json.loads(places)["places"]}
            self.assertEqual(sorted(old - set(order)), [],
                             f"{ref[:12]} 의 data/derived/places.json id 가 원장에서 빠졌다")
        if not seen:
            self.fail(f"{ref[:12]} 에 places/master.csv 도 data/derived/places.json 도 없다")


if __name__ == "__main__":
    unittest.main()
