#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Apps Script(hanja_apps-script.gs) 로직 검증 — 구글 없이 QuickJS + 가짜 시트로 돌립니다.

- 가짜 SpreadsheetApp(hanja_state 탭) 위에서 doGet/doPost 를 실제로 실행
- 암호 검증(맞음/틀림), ping · pull · push · sync, JSONP callback 응답
- 두 기기 상태의 **합집합 병합**(배운 한자가 지워지지 않음), 퀴즈 correct 우선, offset 은 최근 것

실행: python3 tools/test_appsscript.py
"""
import json
import sys
from pathlib import Path

import quickjs

ROOT = Path(__file__).resolve().parent.parent
GS = Path('/workspace/downloads/hanja_apps-script.gs')

STUB = r"""
// ── 가짜 구글 환경 ─────────────────────────────────────────
function FakeSheet(name){
  this.name = name; this.rows = [];
}
FakeSheet.prototype.getLastRow = function(){ return this.rows.length; };
FakeSheet.prototype.setFrozenRows = function(){};
FakeSheet.prototype.clearContents = function(){ this.rows = []; };
FakeSheet.prototype.getRange = function(r, c, nr, nc){
  var sh = this;
  return {
    setValues: function(vals){
      for (var i = 0; i < vals.length; i++){
        var row = sh.rows[r - 1 + i] || [];
        for (var j = 0; j < vals[i].length; j++) row[c - 1 + j] = vals[i][j];
        sh.rows[r - 1 + i] = row;
      }
    },
    getValues: function(){
      var out = [];
      for (var i = 0; i < nr; i++){
        var row = sh.rows[r - 1 + i] || [];
        var line = [];
        for (var j = 0; j < nc; j++) line.push(row[c - 1 + j] === undefined ? '' : row[c - 1 + j]);
        out.push(line);
      }
      return out;
    }
  };
};
var __sheets = {};
var SpreadsheetApp = {
  getActiveSpreadsheet: function(){ return SS; },
  openById: function(){ return SS; }
};
var SS = {
  getName: function(){ return '테스트 시트'; },
  getSheetByName: function(n){ return __sheets[n] || null; },
  insertSheet: function(n){ var s = new FakeSheet(n); __sheets[n] = s; return s; }
};
var ContentService = {
  MimeType: { JSON: 'application/json', JAVASCRIPT: 'application/javascript' },
  createTextOutput: function(text){
    return { text: text, mime: '', setMimeType: function(m){ this.mime = m; return this; } };
  }
};
var Session = { getScriptTimeZone: function(){ return 'Asia/Seoul'; } };
var Utilities = { formatDate: function(){ return '2026-12-13'; } };
var LockService = { getScriptLock: function(){ return { tryLock: function(){ return true; }, releaseLock: function(){} }; } };
var Logger = { log: function(){} };
"""

check_rows = []


def check(name, ok, **data):
    check_rows.append({'name': name, 'ok': bool(ok), **data})
    if not ok:
        print('FAIL', name, json.dumps(data, ensure_ascii=False))


def main():
    src = GS.read_text(encoding='utf-8')
    ctx = quickjs.Context()
    ctx.eval(STUB)
    ctx.eval(src)
    check('스크립트 로드', True)
    check('SYNC_KEY 기본 1004', ctx.eval('SYNC_KEY') == '1004', got=ctx.eval('SYNC_KEY'))
    check('시트 탭 이름 hanja_state', ctx.eval('SHEET_STATE') == 'hanja_state')

    # 1) 처음 ping — 시트가 없어도 탭을 만들고 답한다
    r = ctx.eval("doGet({parameter:{action:'ping', key:'1004'}}).text")
    o = json.loads(r)
    check('핑 — 첫 연결', o.get('ok') is True and o.get('keyed') is True and o.get('learned') == 0, got=o)
    check('핑 — 탭 자동 생성', ctx.eval("Object.keys(__sheets).indexOf('hanja_state') >= 0"))

    # 2) 암호 틀림
    o = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'9999'}}).text"))
    check('암호 틀림 거절', o.get('ok') is False and o.get('error') == 'key', got=o)
    o = json.loads(ctx.eval("doPost({postData:{contents:JSON.stringify({action:'push', key:'', learnedChars:['氣']})}}).text"))
    check('암호 없이 push 거절', o.get('ok') is False and o.get('error') == 'key', got=o)

    # 3) A 기기 push
    a_state = {"v": 2, "at": 1000, "date": "2026-12-13", "seen": ["氣"], "offset": 0,
               "learnedChars": ["氣"], "learned": {"공기": True},
               "learnedDays": {"2026-12-13": {"n": 1, "chars": ["氣"], "at": 1000}},
               "quizHistory": {"2026-12-13": {"answered": {"공기": "wrong"}, "correct": 0, "wrong": 1, "total": 3, "finished": False, "at": 1000}}}
    body = json.dumps({"action": "push", "key": "1004", "sentAt": 1200, "state": a_state}, ensure_ascii=False)
    ctx.eval(f"var __b = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__b}}).text"))
    check('A 기기 push', o.get('ok') is True and o.get('learned') == 1, got=o)

    # 4) B 기기 — 다른 기록만 가진 상태를 sync (서버가 합집합)
    b_state = {"v": 2, "at": 2000, "date": "2026-12-13", "seen": ["空"], "offset": 1,
               "learnedChars": ["空"], "learned": {"기온": True},
               "learnedDays": {"2026-12-12": {"n": 1, "chars": ["空"], "at": 2000}},
               "quizHistory": {"2026-12-13": {"answered": {"공기": "correct"}, "correct": 1, "wrong": 0, "total": 3, "finished": True, "at": 2000}}}
    body = json.dumps({"action": "sync", "key": "1004", "sentAt": 2200, "state": b_state}, ensure_ascii=False)
    ctx.eval(f"var __b2 = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__b2}}).text"))
    check('B 기기 sync', o.get('ok') is True and o.get('learned') == 2, got=o)

    # 5) pull — 합쳐진 상태
    r = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text"))
    st = r.get('state') or {}
    check('pull — 배운 한자 합집합', sorted(st.get('learnedChars') or []) == ['氣', '空'], got=st.get('learnedChars'))
    check('pull — 배운 어휘 합집합', sorted(st.get('learned') or {}) == ['공기', '기온'], got=st.get('learned'))
    check('pull — 날짜별 기록 둘 다', sorted(st.get('learnedDays') or {}) == ['2026-12-12', '2026-12-13'], got=st.get('learnedDays'))
    q = (st.get('quizHistory') or {}).get('2026-12-13') or {}
    check('pull — 퀴즈 correct 우선', q.get('answered', {}).get('공기') == 'correct' and q.get('correct') == 1, got=q)
    check('pull — offset 은 최근(B) 것', st.get('offset') == 1, got=st.get('offset'))
    check('pull — learnedDays 글자 합집합', '氣' in st['learnedDays']['2026-12-13']['chars'])

    # 6) ping — 배운 한자 수 · updatedAt
    o = json.loads(ctx.eval("doGet({parameter:{action:'ping', key:'1004'}}).text"))
    check('핑 — 배운 한자 2자', o.get('learned') == 2 and o.get('updatedAt', 0) > 0, got=o)

    # 6b) 학습 기록 초기화(resetAt) — 시트의 옛 기록까지 비워진다
    reset_state = {"v": 2, "at": 5000, "date": "2026-12-14", "resetAt": 5000, "seen": [],
                   "learnedChars": [], "learned": {}, "learnedDays": {}, "quizHistory": {}}
    body = json.dumps({"action": "push", "key": "1004", "sentAt": 5000, "state": reset_state}, ensure_ascii=False)
    ctx.eval(f"var __r0 = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__r0}}).text"))
    check('초기화 push — 0자', o.get('ok') is True and o.get('learned') == 0, got=o)
    st = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text")).get('state') or {}
    check('초기화 — 시트도 0자', not (st.get('learnedChars') or []) and not (st.get('learnedDays') or {}),
          got={'chars': st.get('learnedChars'), 'days': st.get('learnedDays')})
    check('초기화 — resetAt 남음', st.get('resetAt') == 5000, got=st.get('resetAt'))

    # 6c) 옛 기기가 옛 기록(3자)을 다시 push 해도 되살아나지 않는다
    old_state = {"v": 2, "at": 4000, "date": "2026-12-13", "seen": ["氣"], "offset": 0,
                 "learnedChars": ["氣", "空", "溫"], "learned": {"공기": True, "온도": True},
                 "learnedDays": {"2026-12-13": {"n": 1, "chars": ["氣", "空", "溫"], "at": 4000}},
                 "quizHistory": {}}
    body = json.dumps({"action": "push", "key": "1004", "sentAt": 4000, "state": old_state}, ensure_ascii=False)
    ctx.eval(f"var __r1 = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__r1}}).text"))
    check('초기화 뒤 옛 기록 push — 0자 유지', o.get('ok') is True and o.get('learned') == 0, got=o)
    st = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text")).get('state') or {}
    check('초기화 뒤 옛 3자 — 부활 없음', not (st.get('learnedChars') or []), got=st.get('learnedChars'))

    # 6d) 초기화 뒤에 새로 배운 기록은 정상으로 합쳐진다
    new_state = {"v": 2, "at": 6000, "date": "2026-12-14", "resetAt": 5000, "seen": ["空"],
                 "learnedChars": ["空"], "learned": {"공기": True},
                 "learnedDays": {"2026-12-14": {"n": 2, "chars": ["空"], "words": ["공기"], "at": 6000}},
                 "quizHistory": {"2026-12-14": {"answered": {"공기": "correct"}, "correct": 1, "wrong": 0, "total": 3, "finished": True, "at": 6000}}}
    body = json.dumps({"action": "sync", "key": "1004", "sentAt": 6000, "state": new_state}, ensure_ascii=False)
    ctx.eval(f"var __r2 = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__r2}}).text"))
    check('초기화 뒤 새 기록 — 1자', o.get('ok') is True and o.get('learned') == 1, got=o)
    st = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text")).get('state') or {}
    check('초기화 뒤 새 기록 — 날짜별 words 도 저장', (st.get('learnedDays') or {}).get('2026-12-14', {}).get('words') == ['공기'],
          got=(st.get('learnedDays') or {}).get('2026-12-14'))

    # 6e) 일부러 뺀 한자(purged) — 다른 기기가 다시 보내도 합치지 않는다
    purge_state = {"v": 2, "at": 7000, "date": "2026-12-14", "resetAt": 5000, "seen": [],
                   "learnedChars": ["氣"], "learned": {"기온": True}, "purged": {"氣": 7000},
                   "learnedDays": {"2026-12-13": {"n": 1, "chars": ["氣"], "at": 7000}}, "quizHistory": {}}
    body = json.dumps({"action": "push", "key": "1004", "sentAt": 7000, "state": purge_state}, ensure_ascii=False)
    ctx.eval(f"var __r3 = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__r3}}).text"))
    check('뺀 한자(purged) — 시트에서도 빠짐', o.get('ok') is True and o.get('learned') == 1, got=o)
    st = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text")).get('state') or {}
    check('뺀 한자 — 空 만 남음', sorted(st.get('learnedChars') or []) == ['空'] or st.get('learnedChars') == ['空'],
          got=st.get('learnedChars'))
    check('뺀 한자 — purged 표시 저장', (st.get('purged') or {}).get('氣') == 7000, got=st.get('purged'))
    check('뺀 한자 — 그 날 기록도 빠짐', '2026-12-13' not in (st.get('learnedDays') or {}), got=st.get('learnedDays'))

    # 6f) r7 — 뺀 표시(purged)보다 나중에 다시 배운 기록이 있으면 뺀 표시를 푼다 + 퀴즈 items 보존
    r7_reset = {"v": 2, "at": 8000, "date": "2026-12-15", "resetAt": 8000, "seen": [],
                "learnedChars": [], "learned": {}, "learnedDays": {}, "quizHistory": {}, "purged": {}}
    ctx.eval("var __r7a = %s;" % json.dumps(json.dumps({"action": "push", "key": "1004", "sentAt": 8000,
                                                              "state": r7_reset}, ensure_ascii=False)))
    ctx.eval("doPost({postData:{contents:__r7a}}).text")
    # 옛 기기가 옛 잔재(氣·溫)를 뺀 상태 — 시트에 purged 가 남는다
    r7_purged = {"v": 2, "at": 8100, "date": "2026-12-15", "resetAt": 8000, "seen": [],
                 "learnedChars": [], "learned": {}, "learnedDays": {}, "quizHistory": {},
                 "purged": {"氣": 8100, "溫": 8100}}
    ctx.eval("var __r7b = %s;" % json.dumps(json.dumps({"action": "push", "key": "1004", "sentAt": 8100,
                                                          "state": r7_purged}, ensure_ascii=False)))
    ctx.eval("doPost({postData:{contents:__r7b}}).text")
    # 아이 탭이 오늘 溫 퀴즈를 끝내고 올린 기록 (at 8200 > purged 8100)
    r7_items = [{"n": 1, "id": "온도", "w": "온도", "h": "溫度", "s": "과학", "e": "온도계로 재어 보았어요.",
                 "build": [{"c": "溫", "hun": "따뜻할", "eum": "온"}, {"c": "度", "hun": "법도", "eum": "도"}],
                 "options": [{"w": "온도", "m": "따뜻한 정도"}, {"w": "수온", "m": "물의 따뜻한 정도"},
                             {"w": "온실", "m": "식물을 기르는 방"}, {"w": "보온", "m": "따뜻함을 지킴"}],
                 "answer": 0, "picks": [0]}]
    r7_new = {"v": 2, "at": 8200, "date": "2026-12-15", "resetAt": 8000, "seen": ["溫"],
              "learnedChars": ["溫"], "learned": {"온도": True}, "purged": {"氣": 8100, "溫": 8100},
              "learnedDays": {"2026-12-15": {"n": 3, "chars": ["溫"], "words": ["온도"], "at": 8200}},
              "quizHistory": {"2026-12-15": {"answered": {"온도": "correct"}, "correct": 1, "wrong": 0,
                                              "total": 3, "finished": True, "at": 8200, "items": r7_items}}}
    ctx.eval("var __r7c = %s;" % json.dumps(json.dumps({"action": "push", "key": "1004", "sentAt": 8200,
                                                          "state": r7_new}, ensure_ascii=False)))
    o = json.loads(ctx.eval("doPost({postData:{contents:__r7c}}).text"))
    check('r7 — 다시 배운 한자 1자', o.get('ok') is True and o.get('learned') == 1, got=o)
    st = json.loads(ctx.eval("doGet({parameter:{action:'pull', key:'1004'}}).text")).get('state') or {}
    check('r7 — 나중에 배운 溫 은 purged 에서 풀림', '溫' not in (st.get('purged') or {}), got=st.get('purged'))
    check('r7 — 옛 잔재 氣 는 계속 막힘', '氣' in (st.get('purged') or {}), got=st.get('purged'))
    check('r7 — learnedChars 에 溫', st.get('learnedChars') == ['溫'], got=st.get('learnedChars'))
    check('r7 — learnedDays[12-15] 살아 있음',
          (st.get('learnedDays') or {}).get('2026-12-15', {}).get('chars') == ['溫'], got=st.get('learnedDays'))
    q = (st.get('quizHistory') or {}).get('2026-12-15') or {}
    check('r7 — quizHistory.items 보존(3문제 복기)', len(q.get('items') or []) == 1 and
          (q.get('items') or [{}])[0].get('picks') == [0], got=q.get('items'))
    check('r7 — 퀴즈 3/3 유지', q.get('finished') is True and q.get('total') == 3, got=q)

    # 7) JSONP callback
    res = ctx.eval("doGet({parameter:{action:'ping', key:'1004', callback:'__cb1'}})")
    out = ctx.get('__cb1' in ctx.get('String') and res) if False else res
    text = ctx.eval("doGet({parameter:{action:'ping', key:'1004', callback:'__cb1'}}).text")
    check('JSONP callback 응답', text.startswith('__cb1({') and text.endswith('});'), got=text[:40])
    check('JSONP MIME', ctx.eval("doGet({parameter:{action:'ping', key:'1004', callback:'__cb1'}}).mime") == 'application/javascript')

    # 8) 알 수 없는 action
    o = json.loads(ctx.eval("doGet({parameter:{action:'nope', key:'1004'}}).text"))
    check('모르는 action 거절', o.get('ok') is False and o.get('error') == 'unknown_action', got=o)

    # 9) 아주 큰 상태 → 셀 한도 안으로 줄여 저장
    many = {"action": "push", "key": "1004", "sentAt": 3000,
            "state": {"learnedChars": ["氣"], "quizHistory": {"2026-12-13": {"answered": {"가" * 3000 + str(i): "correct" for i in range(20)}, "correct": 20, "total": 20}}}}
    body = json.dumps(many, ensure_ascii=False)
    ctx.eval(f"var __big = {json.dumps(body)};")
    o = json.loads(ctx.eval("doPost({postData:{contents:__big}}).text"))
    stored = ctx.eval("__sheets['hanja_state'].rows[1][1]")
    check('큰 상태도 저장', o.get('ok') is True, got=o)
    check('셀 한도 45,000자 이내', len(stored) <= 45000, length=len(stored))

    ok = sum(1 for c in check_rows if c['ok'])
    print(f"{ok}/{len(check_rows)} 통과")
    return 0 if ok == len(check_rows) else 1


if __name__ == '__main__':
    sys.exit(main())
