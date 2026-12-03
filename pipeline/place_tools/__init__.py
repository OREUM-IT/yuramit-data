# -*- coding: utf-8 -*-
"""장소 정본(places/)을 다루는 도구. 웹 scripts/*.mjs 와 analytics tools/*.py 를 옮긴 것이다.

  ledger  웹 전체 이력으로 id 원장을 다시 만들고 대조한다(얕은 클론이면 멈춘다)
  seed    웹·data·PoC 에서 places/ 와 data/mapping/cities.json 시작값을 뜬다(한 번만)
  add     수기 장소 표(CSV)를 원장에 더한다
  merge   같은 장소 두 id 를 합친다
  fix     고침 한 줄을 fixes.csv 에 더한다(was 는 지금 산출값으로 채운다)
  audit   불변식과 병합 후보를 점검한다
  android Android 앱 고침(좌표·글자·병합)을 판정해 흡수한다(8단계, 한 번)
"""
