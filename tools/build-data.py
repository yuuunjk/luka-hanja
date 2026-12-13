#!/usr/bin/env python3
"""초3 교과서 어휘 한자 데이터 빌드/검증 스크립트.

tools/source.json(직접 큐레이션한 한자·어휘)을 읽어
data/hanja-vocab.json(앱이 쓰는 내장 데이터)을 만들고,
훈음·한자 표기·예문·중복을 검사해 보고서를 낸다.

훈음 출처: 낱말상자 사전의 한국어문회 배정한자 자료(work/dictionary-repo/js/data-hanja.js)
         + tools/source.json의 수동 훈음(교과서식 표기)
"""
import json, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DICT_SRC = ROOT.parent / "dictionary-repo" / "js" / "data-hanja.js"

# 사전 데이터에서 뽑은 훈음이 교과서 표기와 다른 글자는 직접 고친다.
HUN_OVERRIDE = {
    "空": ("빌", "공"),      # 빌 공
    "地": ("땅", "지"),      # 땅 지  (사전: 따 지)
    "則": ("법", "칙"),      # 법 칙  (사전: 법칙 칙)
    "點": ("점", "점"),
    "數": ("셈", "수"),
    "生": ("날", "생"),
    "育": ("기를", "육"),
    "民": ("백성", "민"),
    "史": ("역사", "사"),
    "彙": ("모을", "휘"),
    "傘": ("우산", "산"),
    "蒸": ("찔", "증"),
    "貯": ("쌓을", "저"),
    "朗": ("밝을", "랑"),
    "豫": ("미리", "예"),
    "謝": ("사례할", "사"),
    "彙 ": ("모을", "휘"),
    "稱": ("일컬을", "칭"),
    "舊": ("옛", "구"),
    "戚": ("겨레", "척"),
    "脈": ("줄기", "맥"),
    "産": ("낳을", "산"),
    "僕": ("종", "복"),
    "綜": ("모을", "종"),
    "暗": ("어두울", "암"),
    "測": ("잴", "측"),
    "証": ("증거", "증"),
    "契": ("맺을", "계"),
    "締": ("맺을", "체"),
    "適": ("맞을", "적"),
    "當": ("마땅", "당"),
    "確": ("굳을", "확"),
    "認": ("알", "인"),
    "識": ("알", "식"),
    "觀": ("볼", "관"),
    "察": ("살필", "찰"),
    "環": ("고리", "환"),
    "境": ("지경", "경"),
    "維": ("맬", "유"),
    "持": ("가질", "지"),
    "象": ("코끼리", "상"),
    "像": ("모양", "상"),
    "豫": ("미리", "예"),
    "參": ("참여할", "참"),
    "與": ("더불", "여"),
    "擧": ("들", "거"),
    "校": ("학교", "교"),
    # 2바퀴 추가 어휘에서 처음 쓰는 글자
    "車": ("수레", "차"),    # 사전: 수레 거 → 교과서 표기
    "常": ("항상", "상"),    # 사전: 떳떳할 상 → 상온·항상
    "旗": ("깃발", "기"),    # 사전: 기 기 → 뜻이 드러나게
}


def load_dict():
    src = DICT_SRC.read_text(encoding="utf-8")
    pat = re.compile(r'\{c:"(.)",h:"([^"]*)",e:"([^"]*)"')
    d = {}
    for m in pat.finditer(src):
        c, h, e = m.groups()
        d[c] = (h, e)
    return d


def hangul_jamo(s):
    """한글 음절을 (초성, 중성, 종성) 인덱스 튜플로."""
    out = []
    for ch in s:
        code = ord(ch) - 0xAC00
        if 0 <= code < 11172:
            out.append((code // 588, (code % 588) // 28, code % 28))
        else:
            out.append(None)
    return out


def stem_ok(word, example):
    """예문이 어휘를 (조사가 붙은 형태로라도) 담고 있는지 느슨하게 확인."""
    if word in example:
        return True
    # 마지막 글자 받침 유무에 따른 조사 결합 형태까지는 word 자체가 들어 있어야 한다.
    return word[:-1] in example if len(word) > 1 else False


def main():
    src = json.loads((ROOT / "tools" / "source.json").read_text(encoding="utf-8"))
    dct = load_dict()
    problems = []
    notes = []

    days = src["days"]
    hanja_by_char = {h["c"]: h for h in src["hanja"]}
    day_chars = [c for d in days for c in d["h"]]

    # 1) 기본 수량
    if len(days) < 20:
        problems.append(f"일차가 {len(days)}일치로 20일치 미만")
    if len(day_chars) != len(set(day_chars)):
        problems.append("여러 날에 같은 한자가 중복 배치됨")
    if set(day_chars) != set(hanja_by_char):
        problems.append(f"days와 hanja 목록 불일치: {set(day_chars) ^ set(hanja_by_char)}")

    words = src["words"]
    by_hanja = {}
    for w in words:
        by_hanja.setdefault(w["h"], []).append(w)

    # 2) 한자별 어휘 3~6개 — 앞 3개는 1바퀴(1~66일차) 고정, 뒤는 2바퀴부터
    for c, h in hanja_by_char.items():
        n = len(by_hanja.get(c, []))
        if n < 3 or n > 6:
            problems.append(f"{c}: 어휘 {n}개 (3~6개 필요)")

    # 3) 어휘 표기·훈음
    readings_cache = {}
    for w in words:
        c = w["h"]
        j = w["j"]
        if c not in j:
            problems.append(f"{w['w']}({j}): 대표 한자 {c}가 어휘 표기에 없음")
        if len(j) != len(set(j)) and len(j) > 1:
            pass
        for ch in j:
            if ch not in readings_cache:
                readings_cache[ch] = HUN_OVERRIDE.get(ch) or dct.get(ch)
            if readings_cache[ch] is None:
                problems.append(f"{w['w']}({j}): '{ch}' 훈음 자료 없음")
        # 글자 수와 한글 음절 수
        if len(j) != len(w["w"]):
            notes.append(f"글자수 다름: {w['w']}({len(w['w'])}) / {j}({len(j)})")

    # 4) 예문
    for w in words:
        ex = w["e"]
        if not stem_ok(w["w"], ex):
            problems.append(f"{w['w']}: 예문에 어휘가 없음 — {ex}")
        if not (ex.endswith("요.") or ex.endswith("요?") or ex.endswith("요!")):
            problems.append(f"{w['w']}: 예문이 해요체로 끝나지 않음 — {ex}")
        if len(ex) > 46:
            notes.append(f"예문 김({len(ex)}자): {w['w']} — {ex}")

    # 5) 중복 어휘
    seen = {}
    for w in words:
        seen.setdefault(w["w"], []).append(w["h"])
    for word, hs in seen.items():
        if len(hs) > 1:
            problems.append(f"어휘 중복: {word} ({', '.join(hs)})")

    unique_words = len(seen)
    print(f"한자 {len(hanja_by_char)}자 · 어휘 항목 {len(words)}개 · 고유 어휘 {unique_words}개 · "
          f"주제 묶음 {len(days)}개 → 하루 1자 {len(days) * 3}일치")
    if len(hanja_by_char) < 60 or unique_words < 320:
        problems.append(f"수량 미달: 한자 {len(hanja_by_char)}자, 고유 어휘 {unique_words}개(320개 이상 필요)")

    # 5-1) 1바퀴 어휘 순서 고정 — 각 한자의 앞 3개가 1바퀴 때와 같아야 Day 1~66 이 흔들리지 않는다.
    snap_path = ROOT / "tools" / "cycle1-words.json"
    if not snap_path.exists():
        problems.append("tools/cycle1-words.json 이 없어 1바퀴 어휘 순서를 확인할 수 없음")
    else:
        snap = json.loads(snap_path.read_text(encoding="utf-8"))["hanja"]
        for row in snap:
            c, want = row["c"], row["words"]
            got = [w["w"] for w in by_hanja.get(c, [])][:3]
            if got != want:
                problems.append(f"{c}: 1바퀴 어휘 순서가 바뀜 — {got} / 기대 {want}")

    # 6) 어휘 한글 ↔ 한자음 대조 (표기 오류 점검용, 참고)
    mism = []
    for w in words:
        syl = w["w"]
        j = w["j"]
        if len(syl) != len(j):
            continue
        readings = []
        for ch in j:
            r = readings_cache.get(ch)
            readings.append(r[1] if r else "?")
        joined = "".join(readings)
        # 숫자(數字)처럼 사이시옷이 붙는 말은 음이 달라진다 → 받침 차이만 허용
        if joined == syl:
            continue
        a, b = hangul_jamo(syl), hangul_jamo(joined)
        ok = True
        for x, y in zip(a, b):
            if x is None or y is None:
                continue
            if x[0] != y[0] or x[1] != y[1]:
                ok = False
        mism.append((syl, j, joined, "받침만 다름" if ok else "음 다름"))
    if mism:
        print("\n[참고] 한글 표기와 한자음이 다른 어휘")
        for row in mism:
            print("  ", row)

    # 7) 출력 데이터 — 원본의 주제 묶음(3자)을 '하루 1자' 일차로 펼친다
    out_days = []
    day_no = 0
    for d in days:
        for c in d["h"]:
            day_no += 1
            out_days.append({"n": day_no, "t": d["t"], "hanja": [c]})

    out_hanja = []
    day_no = 0
    for d in days:
        for c in d["h"]:
            day_no += 1
            h = hanja_by_char[c]
            hun, eum = h.get("hun"), h.get("eum")
            if not hun or not eum:
                hun, eum = readings_cache.get(c, ("?", "?"))
            out_hanja.append({
                "c": c,
                "hun": hun,
                "eum": eum,
                "core": h["core"],
                "day": day_no,
                "words": [],
            })

    index = {h["c"]: h for h in out_hanja}
    for w in words:
        h = index[w["h"]]
        build = []
        for ch in w["j"]:
            r = readings_cache[ch]
            build.append({"c": ch, "hun": r[0], "eum": r[1]})
        h["words"].append({
            "w": w["w"],
            "h": w["j"],
            "s": w["s"],
            "m": w["m"],
            "e": w["e"],
            "build": build,
        })

    data = {
        "name": "하늘천 따지",
        "version": "1.1.0",
        "description": "초3 교과서 어휘로 익히는 한자",
        "source": "초등 3학년 국어·사회·과학·수학 교과서에 자주 나오는 한자 어휘를 직접 골라 정리",
        "subjects": ["국어", "사회", "과학", "수학"],
        "days": out_days,
        "hanja": out_hanja,
        "totals": {
            "dayCount": len(out_days),
            "hanjaCount": len(out_hanja),
            "wordCount": sum(len(h["words"]) for h in out_hanja),
            "cycle1WordCount": sum(len(h["words"][:3]) for h in out_hanja),
            "uniqueWordCount": len(seen),
        },
    }

    # 8) 데이터 자체 검사 — 하루 1자
    for d in out_days:
        if len(d["hanja"]) != 1:
            problems.append(f"{d['n']}일차: 한자 {len(d['hanja'])}자 (1자 필요)")
    if len(out_days) != len(out_hanja):
        problems.append(f"일차 {len(out_days)}개 / 한자 {len(out_hanja)}자 불일치")
    for h in out_hanja:
        if not 3 <= len(h["words"]) <= 6:
            problems.append(f"{h['c']}: 출력 어휘 수 {len(h['words'])} (3~6개)")
    for h in out_hanja:
        chars = {x["c"] for x in h["words"][0]["build"]}
        pass

    dest = ROOT / "data" / "hanja-vocab.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n저장: {dest} ({dest.stat().st_size:,} bytes)")

    if notes:
        print("\n[참고]", len(notes), "건")
        for n in notes[:40]:
            print("  ", n)
    if problems:
        print("\n[문제]", len(problems), "건")
        for p in problems:
            print("  ", p)
        sys.exit(1)
    print("\n검증 통과: 문제 0건")


if __name__ == "__main__":
    main()
