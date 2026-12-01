#!/usr/bin/env python3
"""Pre-built 8-week plans for Cycle AI Coach.
mode pw (power, %FTP) / np (heart rate, HRR fraction) x level x days(1..7).
Sessions are stored by slot (0..n-1); the app maps slots onto the selected weekdays in order."""
import json, math, sys

LV = {
 '입문': dict(ifr=(.65,.80), sMin=30, sMax=90, hiCap=90, baseMin=40, tssH=50, auH=28, hrrMax=.65, hiH=.60, hiShare=.20, hiMax=2, hiMin=0),
 '초급': dict(ifr=(.70,.85), sMin=60, sMax=120, hiCap=90, baseMin=70, tssH=55, auH=30, hrrMax=.85, hiH=.75, hiShare=.08, hiMax=1, hiMin=1),
 '중급': dict(ifr=(.75,.90), sMin=60, sMax=120, hiCap=90, baseMin=75, tssH=60, auH=32, hrrMax=.90, hiH=.75, hiShare=.10, hiMax=2, hiMin=1),
 '상급': dict(ifr=(.80,.95), sMin=60, sMax=180, hiCap=90, baseMin=90, tssH=65, auH=33, hrrMax=.95, hiH=.75, hiShare=.12, hiMax=3, hiMin=1),
}
LEVELS = list(LV)
WORK = ('SST', 'LT', 'OU', 'VO2', 'AC', 'NM')   # AC = L6 무산소 용량, NM = L7 신경근 스프린트

# ---------- metrics (same formulas as the app) ----------
def pw_expand(seg):
    o = []
    for s in seg:
        m, p = s['m'], s['p']
        if s['t'] in WORK and (s.get('n', 1) > 1 or s.get('rm', 0) > 0):
            for _ in range(s.get('n', 1)):
                o.append((s['t'], m, p))
                if s.get('rm', 0) > 0:
                    o.append(('OU' if s['t'] == 'OU' else 'r', s['rm'], s.get('rp', 50)))
        else:
            o.append((s['t'], m, p))
    return o

def pw_stat(seg):
    g = pw_expand(seg); m = sum(x[1] for x in g); t = sum(x[1] / 60 * (x[2] / 100) ** 2 * 100 for x in g)
    return m, round(t), (math.sqrt(t / (m / 60 * 100)) if m else 0)

def pw_if(seg):
    g = pw_expand(seg); m = sum(x[1] for x in g); a = sum(x[1] * x[2] * x[2] / 1e4 for x in g)
    return math.sqrt(a / m) if m else 0

def pw_hi(seg):
    return any(t in ('LT', 'OU', 'VO2', 'AC', 'NM') or (t != 'r' and p >= 95) for t, m, p in pw_expand(seg))

def hr_expand(seg):
    o = []
    for s in seg:
        for _ in range(s.get('n', 1)):
            o.append((s['t'], s['m'], s['h']))
            if s.get('rm', 0) > 0:
                o.append(('r', s['rm'], s['rh']))
    return o

def hr_stat(seg):
    g = hr_expand(seg); return sum(x[1] for x in g), sum(x[1] * x[2] for x in g)

def hr_high(seg, H):
    return sum(m for t, m, h in hr_expand(seg) if h > H)

# ---------- slot roles ----------
HI_POS = {1: {1: [0], 2: [0], 3: [1], 4: [1], 5: [1], 6: [2], 7: [2]},
          2: {2: [0], 3: [0, 2], 4: [0, 2], 5: [1, 3], 6: [1, 4], 7: [1, 4]},
          3: {7: [1, 3, 5]}}

def hi_count(L, n, lvl):
    if lvl == '입문':
        return 1 if n <= 3 else 2          # 스윗스팟 중심 세션(고강도 인터벌 아님)
    k = 1 if n <= 3 else 2 if n <= 6 else 3
    return min(L['hiMax'], k)

def roles(lvl, n, rec):
    L = LV[lvl]; r = ['normal'] * n
    if n >= 2:
        r[n - 1] = 'long'
    if rec:
        if n >= 3:
            r[0] = 'recovery'
        return cap_hard(r)
    k = hi_count(L, n, lvl)
    pos = HI_POS[k][n]
    for p in pos:
        r[p] = 'hi'
    if n >= 6:
        q = pos[0] + 1
        if r[q] == 'normal':
            r[q] = 'recovery'
    return cap_hard(r)

def cap_hard(r):
    # 고강도(스윗스팟·템포 포함)는 이틀 연속까지만 → 주 7회는 한 주 최대 4개. 넘치면 뒤쪽 일반 세션부터 지구력 라이딩으로
    lim = 4 if len(r) >= 7 else len(r)
    i = len(r) - 1
    while sum(x in ('hi', 'normal') for x in r) > lim and i >= 0:
        if r[i] == 'normal': r[i] = 'end'
        i -= 1
    return r

# ---------- text ----------
NOTE = {
 'SST': '역치 아래 강도에서 오래 버티는 능력 향상',
 'END': '유산소 기반과 지방 대사 능력 강화',
 'LONG': '장시간 유산소 지구력 강화',
 'REC': '피로 해소와 혈류 순환 촉진',
 'LT': '역치 부근에서 지속하는 능력 향상',
 'VO2': '최대 산소 섭취 능력 향상',
 'OU': '역치 전후 젖산 처리 능력 향상',
}

def describe(role, seg, mode):
    sst = [s for s in seg if s['t'] == 'SST']
    tot = (pw_stat(seg)[0] if mode == 'pw' else hr_stat(seg)[0])
    tot = int(round(tot))
    if role == 'recovery':
        return '회복 라이딩 %d분' % tot, '회복', NOTE['REC']
    if role == 'long':
        return 'ZONE2 장거리 %d분' % tot, '장거리', NOTE['LONG']
    if sst:
        s = sst[0]; k = sum(x.get('n', 1) for x in sst)
        return '스윗스팟 %d×%g분' % (k, s['m']), '스윗스팟', NOTE['SST']
    return '지구력 라이딩 %d분' % tot, '지구력', NOTE['END']

BLOCK_MAX = 20   # 지구력(ZONE2) 외 모든 인터벌: 쉬지 않고 이어지는 한 블록 최대 20분

def max_block(seg, mode):
    g = pw_expand(seg) if mode == 'pw' else hr_expand(seg)
    run = mx = 0
    for t, m, _ in g:
        if t in WORK: run += m; mx = max(mx, run)
        else: run = 0
    return mx

def fmt(m):
    return ('%d초' % round(m * 60)) if m < 1 else ('%g분' % m)

# ---------- power-mode session builders ----------
PZ2 = {'입문': 68, '초급': 70, '중급': 72, '상급': 73}
PSST = {'입문': 88, '초급': 90, '중급': 91, '상급': 92}
BLK = {'입문': [6, 8, 10, 12], '초급': [8, 10, 12, 15], '중급': [10, 12, 15, 20], '상급': [12, 15, 20]}

def pw_fill(lvl, head, tail, R, f, lo, hi, maxk=4, style='std'):
    """R분을 스윗스팟 블록(최대 20분) + ZONE2로 채워 IF를 [lo,hi] 안에서 f에 가깝게."""
    best = None
    opts = []
    for k in range(0, maxk + 1):
        for b in (BLK[lvl] if k else [0]):
            z = R - k * (b + 5)
            if z < 0 or (k and 0 < z < 5): continue
            for zp in ((PZ2[lvl], 75) if z else (PZ2[lvl],)):
                mid = []
                if k:
                    mid.append({'t': 'SST', 'm': b, 'p': PSST[lvl], 'n': k, 'rm': 5, 'rp': 55} if k > 1 else {'t': 'SST', 'm': b, 'p': PSST[lvl], 'rm': 5, 'rp': 55})
                if z: mid.append({'t': 'Z2', 'm': z, 'p': zp})
                opts.append((k + (zp == 75) * .5, mid))
    if lvl in ('중급', '상급'):  # ZONE2 5분으로 이어 붙인 스윗스팟 블록
        for k in range(2, 6):
            for b in (12, 15, 20):
                z = R - k * b - (k - 1) * 5
                if z < 0 or 0 < z < 5: continue
                mid = []
                for q in range(k):
                    mid.append({'t': 'SST', 'm': b, 'p': PSST[lvl]})
                    if q < k - 1: mid.append({'t': 'Z2', 'm': 5, 'p': 75})
                if z: mid.append({'t': 'Z2', 'm': z, 'p': PZ2[lvl]})
                opts.append((k + 1, mid))
    if R >= 8:  # 연속 스윗스팟 한 블록(최대 20분) + ZONE2
        for z in range(0, R - 7, 5):
            b = R - z
            if b > BLOCK_MAX: continue
            mid = [{'t': 'SST', 'm': b, 'p': PSST[lvl]}] + ([{'t': 'Z2', 'm': z, 'p': PZ2[lvl]}] if z else [])
            opts.append((3, mid))
    for pen, mid in opts:
        if style == 'late':   # 후반 스윗스팟: ZONE2를 먼저 타고 지친 상태에서 블록
            mid = [x for x in mid if x['t'] == 'Z2' and x['m'] > 5][-1:] + [x for x in mid if not (x['t'] == 'Z2' and x['m'] > 5)]
        seg = head + mid + tail
        x = pw_if(seg)
        if x < lo - 1e-9 or x > hi + 1e-9: continue
        sc = abs(x - f) + 0.004 * pen
        if best is None or sc < best[0]: best = (sc, seg)
    return best[1] if best else None

def pw_ladder(lvl, head, tail, R, lo, hi):
    """스윗스팟 래더: 88→90→92% 6분씩 이어 18분, 세트 사이 ZONE2 5분."""
    for k in (4, 3, 2, 1):
        z = R - k * 18 - (k - 1) * 5
        if z < 0 or 0 < z < 5: continue
        mid = []
        for q in range(k):
            mid += [{'t': 'SST', 'm': 6, 'p': 88}, {'t': 'SST', 'm': 6, 'p': 90}, {'t': 'SST', 'm': 6, 'p': 92}]
            if q < k - 1: mid.append({'t': 'Z2', 'm': 5, 'p': PZ2[lvl]})
        if z: mid.append({'t': 'Z2', 'm': z, 'p': PZ2[lvl]})
        seg = head + mid + tail; x = pw_if(seg)
        if lo - 1e-9 <= x <= hi + 1e-9: return seg, k
    return None, 0

def rest(m, p=50): return {'t': 'r', 'm': m, 'p': p}

# 고강도 세션 라이브러리 (파워). 각 함수: (진행 단계 s, 경력) → (구간, 제목, 초점, 목적)
def P_cruise(s, l):
    p = {'초급': 97, '중급': 98, '상급': 100}[l]; m = min(6 + s, 10 if l == '초급' else 12); n = 3 + (s >= 3)
    return [{'t': 'LT', 'm': m, 'p': p, 'n': n, 'rm': 3, 'rp': 55}], '크루즈 인터벌 %d×%d분' % (n, m), '역치', '역치 근처를 짧게 끊어 지속 능력 향상'
def P_lt2(s, l):
    m = min(12 + 2 * s, 20)
    return [{'t': 'LT', 'm': m, 'p': 100, 'n': 2, 'rm': 5, 'rp': 55}], '역치 2×%d분' % m, '역치', 'FTP 부근에서 오래 버티는 능력 향상'
def P_vo2(s, l):
    m = 3 if l == '초급' or s < 3 else 4; n = 4 + s // 3; p = {'초급': 110, '중급': 112, '상급': 115}[l]
    return [{'t': 'VO2', 'm': m, 'p': p, 'n': n, 'rm': m, 'rp': 50}], 'VO2max %d×%d분' % (n, m), 'VO2max', '최대 산소 섭취 능력 향상'
def P_3030(s, l):
    sets = 2; n = 8 + min(s, 4) if l != '초급' else 6 + min(s, 4); p = 110 if l == '초급' else 115
    seg = []
    for q in range(sets): seg += [{'t': 'VO2', 'm': .5, 'p': p, 'n': n, 'rm': .5, 'rp': 60}, rest(4)]
    return seg, '30-30 인터벌 %d세트(%d회)' % (sets, n), '30-30', 'VO2max 근처 시간을 짧은 반복으로 쌓기'
def P_3015(s, l):
    sets = 2 + (s >= 3); p = 118 if l == '중급' else 120
    seg = []
    for q in range(sets): seg += [{'t': 'VO2', 'm': .5, 'p': p, 'n': 13, 'rm': .25, 'rp': 50}, rest(3)]
    return seg, '30/15 마이크로 인터벌 %d세트' % sets, '마이크로', '짧은 회복으로 고강도 유지 시간 늘리기'
def P_crit(s, l):
    k = 2 + (s >= 4); n = min(10 + s, 15)
    seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': .25, 'p': 150, 'n': n, 'rm': .75, 'rp': 85}, rest(4)]
    return seg, '크리테리움 시뮬레이션 %d×%d분' % (k, n), '크리테리움', '코너 뒤 재가속을 반복하는 레이스 대응력'
def P_break(s, l):
    sets = 2 + (s >= 3); hold = min(6 + s, 12); p = 96 if l == '중급' else 98
    seg = []
    for q in range(sets): seg += [{'t': 'VO2', 'm': 1.5, 'p': 125}, {'t': 'LT', 'm': hold, 'p': p}, rest(5)]
    return seg, '어택 후 역치 유지 %d세트' % sets, '브레이크어웨이', '치고 나간 뒤 독주로 버티는 능력'
def P_hard(s, l):
    n = 4 + (s >= 3); seg = []
    for q in range(n): seg += [{'t': 'VO2', 'm': .5, 'p': 140}, {'t': 'VO2', 'm': 3, 'p': 108}, rest(3)]
    return seg, '하드 스타트 VO2max %d세트' % n, 'VO2max', '빠른 산소섭취 상승과 고강도 유지'
def P_oub(s, l):
    k = 2 + (s >= 2); n = 4 + (s >= 4); seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': 1, 'p': 106, 'n': n, 'rm': 2, 'rp': 92}, rest(5)]
    return seg, '오버언더 %d×%d분' % (k, n * 3), '오버언더', '역치 전후를 오가며 젖산 처리 능력 향상'
def P_pyr(s, l):
    p = 112 if l == '중급' else 115
    return [{'t': 'VO2', 'm': m, 'p': p, 'rm': m, 'rp': 50} for m in (1, 2, 3, 4, 3, 2, 1)], 'VO2max 피라미드 1-2-3-4-3-2-1분', 'VO2max', '단계별로 VO2max 자극 시간 쌓기'
def P_burst(s, l):
    k = 2; n = 6 + min(s, 2); seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': .25, 'p': 150, 'n': n, 'rm': 1.75, 'rp': 90}, rest(5)]
    return seg, '버스트 스윗스팟 %d×%d분' % (k, n * 2), '버스트', '지속 페이스 중 가속에 대응하는 능력'

# --- 1~4주: 기본 원칙 세션 (LT·OU·VO2max, SST는 일반 세션) ---
def B_lt(s, l):
    if l == '상급':
        m = min(15 + 2 * s, 20)
        return [{'t': 'LT', 'm': m, 'p': 100, 'n': 2, 'rm': 5, 'rp': 55}], '역치(L4) 2×%d분' % m, '역치', 'FTP 부근에서 오래 버티는 능력 향상'
    m = min(10 + s, 12)
    return [{'t': 'LT', 'm': m, 'p': 98, 'n': 3, 'rm': 5, 'rp': 55}], '역치(L4) 3×%d분' % m, '역치', 'FTP 부근에서 오래 버티는 능력 향상'
def B_ou(s, l):
    k = 2 + (s >= 2); seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': 1, 'p': 105, 'n': 4, 'rm': 2, 'rp': 95}, rest(5)]
    return seg, '오버언더 %d×12분' % k, '오버언더', '역치 전후를 오가며 젖산 처리 능력 향상'
def B_vo2(s, l):
    m = 3 if s < 2 else 4; n = 5; p = 112 if l == '중급' else 115
    return [{'t': 'VO2', 'm': m, 'p': p, 'n': n, 'rm': m, 'rp': 50}], 'VO2max(L5) %d×%d분' % (n, m), 'VO2max', '최대 산소 섭취 능력 향상'

# --- 5~8주: Allen·Coggan 『Training and Racing with a Power Meter』 파워 레벨(L1~L7) 응용 세션 ---
def A_ac(s, l):
    n = 6 + (s >= 5)
    if l == '중급':
        return [{'t': 'AC', 'm': 1, 'p': 130, 'n': n, 'rm': 4, 'rp': 50}], '무산소 용량(L6) %d×1분' % n, '무산소', '짧고 강한 어택을 반복하는 능력'
    seg = [{'t': 'SST', 'm': 15, 'p': 92}, rest(4, 55), {'t': 'AC', 'm': 1, 'p': 140, 'n': n, 'rm': 3, 'rp': 60}]
    return seg, '스윗스팟 + 무산소 용량(L6) %d×1분' % n, '무산소', '지친 상태에서 강한 어택을 반복하는 능력'
def A_nm(s, l):
    p = 200 if l == '중급' else 230; seg = []
    for q in range(2):
        seg += [{'t': 'SST', 'm': 12, 'p': 91 if l == '중급' else 92}, {'t': 'NM', 'm': .25, 'p': p, 'n': 4, 'rm': 1.75, 'rp': 65}, rest(4, 55)]
    return seg, '스윗스팟 + 신경근 스프린트(L7) 2세트', '스프린트', '지속 페이스 뒤 최대 가속력 향상'
def A_mb(s, l):
    k = 2 + (s >= 5) + (l == '상급'); seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': .25, 'p': 150, 'n': 20, 'rm': .25, 'rp': 50}, rest(5)]
    return seg, '마이크로버스트 15/15 %d×10분' % k, '마이크로버스트', '반복 가속 뒤 빠르게 회복하는 능력'
def A_tb(s, l):
    k = 2; seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': .25, 'p': 150, 'n': 8, 'rm': 1.75, 'rp': 85}, rest(5)]
    return seg, '템포 + 버스트 %d×16분' % k, '템포 버스트', '일정한 페이스 중 반복 가속에 대응'
def A_ah(s, l):
    sets = 2 + (s >= 5); hold = 8 + (s >= 5) * 2; seg = []
    for q in range(sets): seg += [{'t': 'AC', 'm': 1, 'p': 130 if l == '중급' else 135}, {'t': 'LT', 'm': hold, 'p': 95}, rest(5)]
    return seg, '어택 앤 홀드 %d세트' % sets, '어택 앤 홀드', '치고 나간 뒤 역치로 버티는 능력'
def A_hill(s, l):
    n = 6 + (s >= 5); p = 120 if l == '중급' else 125
    return [{'t': 'VO2', 'm': 2, 'p': p, 'n': n, 'rm': 3, 'rp': 50}], '힐 리피트(L5~L6) %d×2분' % n, '힐 리피트', '짧은 오르막을 반복해 오르는 능력'
def A_crit(s, l):
    k = 2 + (s >= 5); seg = []
    for q in range(k): seg += [{'t': 'OU', 'm': .25, 'p': 150, 'n': 12, 'rm': .75, 'rp': 85}, rest(4)]
    return seg, '크리테리움 시뮬레이션 %d×12분' % k, '크리테리움', '코너 뒤 재가속을 반복하는 레이스 대응력'

PW_BASIC = {'중급': [B_lt, B_ou, B_vo2], '상급': [B_lt, B_ou, B_vo2]}
PW_BOOK = {'중급': [A_ah, A_mb, A_ac, A_tb, A_hill, A_nm, A_crit], '상급': [A_ah, A_mb, A_ac, A_crit, A_hill, A_nm, A_tb]}

PW_LIB = {'초급': [P_cruise, P_vo2, P_3030],
          '중급': [P_cruise, P_3015, P_oub, P_break, P_crit, P_hard, P_pyr, P_burst, P_vo2],
          '상급': [P_break, P_3015, P_crit, P_lt2, P_oub, P_hard, P_3030, P_pyr, P_burst]}

class PwSess:
    def __init__(self, lvl, role, w, j, s, style=0, used=None, wk=0):
        self.lvl, self.role, self.L = lvl, role, LV[lvl]
        L = self.L; lo, hi = L['ifr']
        used = used if used is not None else set()
        self.kind = {'long': 'z2', 'end': 'z2', 'recovery': 'recovery'}.get(role, 'normal')
        self.lo = 0 if self.kind != 'normal' else lo
        self.hi = hi
        self.dmin = L['sMin']
        self.dmax = min(L['hiCap'], L['sMax']) if role == 'hi' and L['hiMin'] else L['sMax']
        if role == 'recovery': self.dmax = min(self.dmax, 90)   # 회복 라이딩은 90분까지
        self.f = {'hi': lo + .06, 'normal': lo + .05, 'long': .70, 'end': .70, 'recovery': .57}[role]
        if lvl == '입문' and role == 'hi': self.f = .74
        if lvl == '입문' and role == 'normal': self.f = .69
        self.style = ['std', 'late', 'ladder'][style % 3] if lvl != '입문' else ['std', 'late'][style % 2]
        if lvl in ('중급', '상급') and wk < 4: self.style = 'std'
        self.main = None; self.meta = None
        if role == 'hi' and L['hiMin']:
            lib = PW_LIB[lvl] if lvl not in PW_BASIC else (PW_BASIC[lvl] if wk < 4 else PW_BOOK[lvl])
            ok = None
            for q in range(len(lib)):   # 같은 주 중복 금지, 어떤 길이로도 IF 범위를 못 맞추면 다음 세션으로
                fn = lib[(w + q) % len(lib)]
                self.main = fn(s, lvl)
                if any(self._b(d) for d in range(self.dmin, self.dmax + 1, 5)):
                    if ok is None: ok = (fn, self.main)
                    if fn.__name__ not in used: ok = (fn, self.main); break
            used.add(ok[0].__name__); self.main = ok[1]
        self.d = self.dmin
    def build(self): return self._b(self.d)
    def _b(self, d):
        lvl = self.lvl
        if self.role == 'recovery':
            self.meta = None
            return [{'t': 'w', 'm': 10, 'p': 55}, {'t': 'Z2', 'm': d - 20, 'p': 60}, {'t': 'c', 'm': 10, 'p': 50}]
        if self.role in ('long', 'end'):
            self.meta = None
            wm = 15 if d >= 60 else 10
            return [{'t': 'w', 'm': wm, 'p': 60}, {'t': 'Z2', 'm': d - wm - 10, 'p': PZ2[lvl] + (1 if lvl != '입문' else 0)}, {'t': 'c', 'm': 10, 'p': 50}]
        wm = 15 if d >= 60 else 10
        head = [{'t': 'w', 'm': wm, 'p': 62}]
        tail = [{'t': 'c', 'm': 10, 'p': 50}]
        if self.main:
            segs, title, focus, note = self.main
            if lvl in ('중급', '상급'): head = [{'t': 'w', 'm': wm, 'p': 65}]
            reps = sum(x[1] for x in pw_expand(segs))
            R = d - wm - 10 - reps
            if R < 0: return None
            if R != int(R) or R % 5:   # 자투리 분은 워밍업에 붙여 5분 단위 유지
                extra = R - (int(R) // 5) * 5
                head[0] = dict(head[0], m=round(wm + extra, 2)); R = (int(R) // 5) * 5
            self.meta = (title, focus, note)
            return pw_fill(lvl, head + segs, tail, int(R), self.f, self.lo, self.hi, maxk=2)
        R = d - wm - 10
        if self.style == 'ladder':
            seg, k = pw_ladder(lvl, head, tail, R, self.lo, self.hi)
            if seg:
                self.meta = ('스윗스팟 래더 %d세트' % k, '래더', '강도를 단계적으로 올리며 지속 능력 향상'); return seg
        seg = pw_fill(lvl, head, tail, R, self.f, self.lo, self.hi, maxk=4, style=self.style)
        self.meta = None
        if seg and self.style == 'late' and any(x['t'] == 'SST' for x in seg) and seg[1]['t'] == 'Z2':
            k = sum(x.get('n', 1) for x in seg if x['t'] == 'SST')
            self.meta = ('후반 스윗스팟 %d블록' % k, '후반 지속', '지친 상태에서 페이스를 유지하는 능력')
        return seg
    def load(self, seg): return pw_stat(seg)[1]

# ---------- heart-rate session builders ----------
HZ2 = {'입문': .55, '초급': .58, '중급': .60, '상급': .61}
HSST = {'입문': .63, '초급': .70, '중급': .70, '상급': .71}

def hrest(m): return {'t': 'r', 'm': m, 'h': .45}

# 고강도 세션 라이브러리 (심박). budget = 이 세션의 HRR 0.75 초과 시간 상한(분)
def H_cruise(s, l, B):
    n = 3 + (s >= 3); m = min(6 + s, 8)
    while n * m > B and m > 2: m -= 1
    while n * m > B and n > 2: n -= 1
    return [{'t': 'LT', 'm': m, 'h': .80, 'n': n, 'rm': 3, 'rh': .45}], '크루즈 인터벌 %d×%d분' % (n, m), '역치', '역치 근처를 짧게 끊어 지속 능력 향상', n * m
def H_vo2(s, l, B):
    h = .85 if l == '초급' else .88 if l == '중급' else .90; m = 3; n = 4 + s // 3
    while n * m > B and n > 2: n -= 1
    while n * m > B and m > 1: m -= 1
    return [{'t': 'VO2', 'm': m, 'h': h, 'n': n, 'rm': 3, 'rh': .45}], 'VO2max %d×%d분' % (n, m), 'VO2max', '최대 산소 섭취 능력 향상', n * m
def H_break(s, l, B):
    sets = 2 + (s >= 3); hold = min(5 + s, 10)
    while sets * (2 + hold) > B and hold > 2: hold -= 1
    while sets * (2 + hold) > B and sets > 1: sets -= 1
    seg = []
    for q in range(sets): seg += [{'t': 'VO2', 'm': 2, 'h': .88 if l == '중급' else .90}, {'t': 'LT', 'm': hold, 'h': .80}, hrest(4)]
    return seg, '어택 앤 홀드 %d세트' % sets, '어택 앤 홀드', '치고 나간 뒤 역치로 버티는 능력', sets * (2 + hold)
def H_pyr(s, l, B):
    steps = [2, 3, 4, 3, 2]
    while sum(steps) > B and len(steps) > 3: steps = steps[1:-1]
    if sum(steps) > B: steps = [1, 2, 1] if B >= 4 else [1, 1]
    seg = [{'t': 'VO2', 'm': m, 'h': .88 if l == '중급' else .90, 'rm': m, 'rh': .45} for m in steps]
    return seg, 'VO2max 피라미드 %s분' % '-'.join(map(str, steps)), 'VO2max', '단계별로 VO2max 자극 시간 쌓기', sum(steps)
def H_prog(s, l, B):
    sets = 2; lt = 5
    while sets * lt > B and lt > 1: lt -= 1
    seg = []
    for q in range(sets): seg += [{'t': 'SST', 'm': 10, 'h': .70}, {'t': 'LT', 'm': lt, 'h': .80}, hrest(5)]
    return seg, '스윗스팟→역치 %d세트' % sets, '프로그레션', '지속 강도에서 역치로 끌어올리는 능력', sets * lt

HR_BASIC = {'중급': [H_cruise, H_vo2], '상급': [H_cruise, H_vo2]}
HR_BOOK = {'중급': [H_break, H_prog, H_pyr], '상급': [H_break, H_pyr, H_prog]}
HR_LIB = {'초급': [H_cruise, H_vo2],
          '중급': [H_cruise, H_break, H_vo2, H_prog, H_pyr],
          '상급': [H_break, H_cruise, H_pyr, H_prog, H_vo2]}

class HrSess:
    def __init__(self, lvl, role, w, j, s, style=0, wk=0):
        self.lvl, self.role, self.L = lvl, role, LV[lvl]
        L = self.L; self.wk = wk
        self.kind = {'long': 'z2', 'end': 'z2', 'recovery': 'recovery'}.get(role, 'normal')
        self.dmin = L['sMin']
        self.dmax = min(L['hiCap'], L['sMax']) if role == 'hi' and L['hiMin'] else L['sMax']
        if role == 'recovery': self.dmax = min(self.dmax, 90)   # 회복 라이딩은 90분까지
        self.zh = HZ2[lvl] if role != 'recovery' else .50
        self.zmax = .58 if lvl == '입문' else .68
        self.zmin = .50 if role == 'normal' else .46
        if role == 'recovery': self.zmax = .55; self.zmin = .40
        self.w, self.j, self.s = w, j, s
        self.style = ['std', 'late', 'ladder'][style % 3] if lvl != '입문' else 'std'
        if lvl in ('중급', '상급') and wk < 4: self.style = 'std'
        self.budget = 99
        self.sstk = 0
        if role == 'normal' and lvl != '입문':
            self.sstk = 2 + (1 if s >= 3 else 0)
        if role == 'hi' and lvl == '입문':
            self.sstk = 2
        self.meta = None
        self.d = self.dmin
    def main(self):
        if self.role != 'hi' or not self.L['hiMin']: return None
        lib = HR_LIB[self.lvl] if self.lvl not in HR_BASIC else (HR_BASIC[self.lvl] if self.wk < 4 else HR_BOOK[self.lvl])
        return lib[self.w % len(lib)](self.s, self.lvl, self.budget)
    def build(self):
        d, lvl = self.d, self.lvl
        zh = round(self.zh, 2); self.meta = None
        if self.role == 'recovery':
            return [{'t': 'w', 'm': 10, 'h': .45}, {'t': 'Z2', 'm': d - 20, 'h': min(zh, .55)}, {'t': 'c', 'm': 10, 'h': .40}]
        wm = 15 if d >= 60 else 10
        head = [{'t': 'w', 'm': wm, 'h': .45}]
        tail = [{'t': 'c', 'm': 10, 'h': .40}]
        if self.role in ('long', 'end'):
            return head + [{'t': 'Z2', 'm': d - wm - 10, 'h': zh}] + tail
        mid = []
        R = d - wm - 10
        mm = self.main()
        if mm:
            segs, title, focus, note, _ = mm
            mid += segs; R -= sum(x[1] for x in hr_expand(segs)); self.meta = (title, focus, note)
        k = self.sstk
        if k and self.style == 'ladder' and not mm:
            sets = k - 1
            while sets and R - sets * 18 - sets * 5 < 0: sets -= 1
            if sets:
                for q in range(sets):
                    mid += [{'t': 'SST', 'm': 6, 'h': .66}, {'t': 'SST', 'm': 6, 'h': .70}, {'t': 'SST', 'm': 6, 'h': .73}, hrest(5)]
                R -= sets * 23; k = 0
                self.meta = ('스윗스팟 래더 %d세트' % sets, '래더', '강도를 단계적으로 올리며 지속 능력 향상')
        if k:
            b = 10 + 2 * self.s if lvl != '입문' else 8
            b = min(b, BLOCK_MAX)
            if lvl == '입문':
                b = max(3, min(b, int(self.budget // k)))
            while k and R - k * (b + 5) < 0:
                if b > 6: b -= 2
                else: k -= 1
            if k:
                mid.append({'t': 'SST', 'm': b, 'h': HSST[lvl], 'n': k, 'rm': 5, 'rh': .45} if k > 1 else {'t': 'SST', 'm': b, 'h': HSST[lvl], 'rm': 5, 'rh': .45})
                R -= k * (b + 5)
        if R < 0: return None
        if R != int(R):
            ex = R - int(R); head = [{'t': 'w', 'm': round(wm + ex, 2), 'h': .45}]; R = int(R); wm = head[0]['m']
        if 0 < R < 5 and mid:   # 짧은 자투리는 워밍업에 붙임
            head = [{'t': 'w', 'm': wm + R, 'h': .45}]; R = 0
        if R:
            z = {'t': 'Z2', 'm': R, 'h': zh}
            if self.style == 'late' and not mm:
                mid.insert(0, z)
                if any(x['t'] == 'SST' for x in mid):
                    kk = sum(x.get('n', 1) for x in mid if x['t'] == 'SST')
                    self.meta = ('후반 스윗스팟 %d블록' % kk, '후반 지속', '지친 상태에서 페이스를 유지하는 능력')
            else:
                mid.append(z)
        return head + mid + tail
    def load(self, seg): return hr_stat(seg)[1]

# ---------- weekly solver ----------
WEIGHT = {'long': 1.9, 'end': 1.2, 'normal': 1.0, 'hi': .75, 'recovery': .6}

def solve_week(S, T, tol, mode):
    def total():
        out = 0
        for x in S:
            seg = x.build()
            if seg is None: return None
            out += x.load(seg)
        return out
    # ensure buildable at dmin
    for x in S:
        while x.build() is None and x.d < x.dmax: x.d += 5
        if x.build() is None: raise RuntimeError('unbuildable ' + x.role)
    for rnd in range(30):
        cur = total()
        # grow
        while cur < T:
            cand = []
            for x in S:
                d0 = x.d; nd = None
                for dd in range(d0 + 5, x.dmax + 1, 5):
                    x.d = dd
                    if x.build() is not None: nd = dd; break
                x.d = d0
                if nd: cand.append((x, nd))
            if not cand: break
            x, nd = min(cand, key=lambda c: (c[0].d / WEIGHT[c[0].role]))
            prev = cur; d0 = x.d; x.d = nd; cur = total()
            if cur >= T and abs(prev - T) < abs(cur - T):
                x.d = d0; cur = prev; break
        if abs(cur - T) <= T * tol: return cur
        if cur < T:   # need more intensity
            bumped = False
            for x in S:
                if mode == 'pw' and x.role in ('normal', 'hi') and x.f < x.hi - .03:
                    x.f += .02; bumped = True
                if mode == 'np' and x.role != 'recovery' and x.zh < x.zmax - 1e-9:
                    x.zh = min(x.zmax, x.zh + .02); bumped = True
            if not bumped and mode == 'np':
                for x in S:
                    if x.role in ('hi', 'normal') and x.lvl != '입문' and x.sstk < 3:
                        x.sstk += 1; bumped = True
            if not bumped: return cur
        else:         # too much at minimum durations: shrink
            shr = False
            for x in S:
                if x.d - 5 >= x.dmin:
                    x.d -= 5
                    if x.build() is None: x.d += 5
                    else: shr = True
            if not shr:
                for x in S:
                    if mode == 'pw' and x.role in ('normal', 'hi') and x.f > x.lo + .02:
                        x.f -= .02; shr = True
                    if mode == 'np' and x.zh > x.zmin + 1e-9:
                        x.zh = max(x.zmin, x.zh - .02); shr = True
                if not shr and mode == 'np':
                    for x in S:
                        if x.role == 'normal' and x.sstk:
                            x.sstk -= 1; shr = True; break
                if not shr:
                    for x in S:
                        if x.role == 'normal':
                            x.role = x.kind = 'recovery'; x.d = max(x.dmin, x.d)
                            if mode == 'pw': x.lo = 0; x.f = .57
                            else: x.zh = .50; x.zmax = .55; x.sstk = 0; x.zmin = .40
                            shr = True; break
                if not shr and len(S) > 1:
                    for x in S:
                        if x.role == 'recovery':
                            S.remove(x); shr = True; break
                if not shr: return cur
    return total()

def fine_tune_hr(S, T, tol):
    """Adjust Z2 HRR (0.01) and durations (1 min) to land within tol."""
    for _ in range(400):
        cur = sum(x.load(x.build()) for x in S)
        if abs(cur - T) <= T * tol: return cur
        best = None
        for x in S:
            for dz, dd in ((.01, 0), (-.01, 0), (0, 1), (0, -1)):
                z0, d0 = x.zh, x.d
                nz, nd = round(z0 + dz, 2), d0 + dd
                if not (x.zmin - 1e-9 <= nz <= x.zmax + 1e-9 and x.dmin <= nd <= x.dmax): continue
                x.zh, x.d = nz, nd
                seg = x.build()
                if seg is not None:
                    v = abs(sum(y.load(y.build()) for y in S) - T)
                    if best is None or v < best[0]: best = (v, x, nz, nd)
                x.zh, x.d = z0, d0
        if best is None or best[0] >= abs(cur - T): return cur
        _, x, x.zh, x.d = best
    return sum(x.load(x.build()) for x in S)

# ---------- plan ----------
def is_intro(l): return l == '입문'
def no_rec(l, n): return n <= 2 or is_intro(l)
def base_f(l, n): return .78 if (n <= 2 and not is_intro(l)) else 1

def phases(l, n, mode):
    nr = no_rec(l, n); o = []
    for i in range(8):
        if mode == 'pw':
            ph = ('기초' if i < 3 else '빌드') if nr else '회복주' if i == 3 else ('테이퍼' if i == 7 else '기초' if i < 3 else '빌드')
        else:
            ph = ('기초 부하' if i < 3 else '점진 부하') if nr else '회복주' if i == 3 else ('테이퍼' if i == 7 else '기초 부하' if i < 3 else '지구력 부하')
        o.append(ph)
    return o

def goal_of(ph, l):
    if ph in ('회복주',): return '회복과 피로 감소'
    if ph == '테이퍼': return '피로를 줄이고 컨디션 끌어올리기'
    if ph.startswith('기초'): return '유산소 기반과 스윗스팟 적응' if l != '입문' else '유산소 기반 다지기'
    return ('역치·고강도 비중 늘리기' if l != '입문' else '지구력과 스윗스팟 시간 늘리기')

def make_plan(mode, l, n):
    L = LV[l]; nr = no_rec(l, n); f = base_f(l, n); PH = phases(l, n, mode)
    weeks = []; s_load = 0
    loads = []; hseq = 0; nseq = 0
    for i in range(8):
        rec = PH[i] in ('회복주', '테이퍼')
        rl = roles(l, n, rec)
        if not rec: s_load += 1
        s = min(6, s_load - 1)
        if mode == 'pw':
            t = [n * L['baseMin'] / 60 * L['tssH'] * f]
            for k in range(1, 8):
                t.append(t[k-1] * 1.08 if nr else t[2] * .6 if k == 3 else t[2] * .98 if k == 4 else t[6] * .6 if k == 7 else t[k-1] * 1.08)
            T = t[i]
            hj = 0; S = []; used = set()
            for r in rl:
                S.append(PwSess(l, r, hseq, hj, s, nseq, used, i)); hseq += r == 'hi'; nseq += r == 'normal'
            got = solve_week(S, T, .04, 'pw')
            act = sum(x.load(x.build()) for x in S)
            tgt = {'tss': T, 'phase': PH[i], 'rec': rec, 'rate': L['tssH'], 'factor': f}
            if abs(act - T) > T * .10:
                tgt['rule'] = T; tgt['tss'] = act; tgt['capped'] = True
        else:
            base = n * L['baseMin'] / 60 * L['auH'] * f
            if nr: T = base if i == 0 else loads[i-1] * 1.08
            else: T = base if i == 0 else loads[2] * .6 if i == 3 else loads[2] * .98 if i == 4 else loads[6] * .6 if i == 7 else loads[i-1] * 1.08
            hj = 0; S = []
            for r in rl:
                S.append(HrSess(l, r, hseq, hj, s, nseq, i)); hseq += r == 'hi'; nseq += r == 'normal'
            for it in range(12):
                solve_week(S, T, .01, 'np'); got = fine_tune_hr(S, T, .008)
                segs = [x.build() for x in S]
                mins = sum(hr_stat(g)[0] for g in segs)
                high = sum(hr_high(g, L['hiH']) for g in segs)
                if high <= mins * L['hiShare'] * .97: break
                for x in S:
                    if x.role == 'hi':
                        x.budget = max(2, (x.budget if x.budget < 99 else high / max(1, sum(1 for y in S if y.role == 'hi'))) * .8)
            act = sum(x.load(x.build()) for x in S)
            tgt = {'load': T, 'minutes': T / .5}
            if abs(act - T) > T * .03:
                tgt = {'load': act, 'minutes': act / .5, 'rule': T, 'capped': True}
        sessions = []
        for k, x in enumerate(S):
            seg = x.build()
            title, focus, note = x.meta if (x.meta and x.role not in ('recovery', 'long', 'end')) else describe(x.role, seg, mode)
            assert max_block(seg, mode) <= BLOCK_MAX + 1e-9, (mode, l, n, i, title)
            sessions.append({'slot': k, 'kind': x.kind, 'title': title, 'focus': focus, 'note': note, 'seg': seg})
        if mode == 'np':
            loads.append(sum(hr_stat(g['seg'])[1] for g in sessions))
        wk = {'week': i + 1, 'phase': PH[i], 'goal': goal_of(PH[i], l), 'sessions': sessions}
        wk['tssTarget' if mode == 'pw' else 'hrrTarget'] = tgt
        weeks.append(wk)
    return {'weeks': weeks}

def clean(o):
    if isinstance(o, float):
        return round(o, 4)
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list): return [clean(v) for v in o]
    return o

if __name__ == '__main__':
    out = {'pw': {}, 'np': {}}
    for mode in ('pw', 'np'):
        for l in LEVELS:
            out[mode][l] = {}
            for n in range(1, 8):
                out[mode][l][str(n)] = make_plan(mode, l, n)
    json.dump(clean(out), open(sys.argv[1], 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('ok')
