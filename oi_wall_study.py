"""OI "wall" test: kya Nifty option chain ka sabse zyada call OI (resistance) / put OI (support) strike agle din sach me rukta hai?

Data: NSE F&O bhavcopy (UDiFF, EOD OI per strike) + Nifty daily OHLC (Yahoo). Din D ke EOD OI se wall nikalo, din D+1 ke OHLC se check karo.
Pehle se tay tests (baad me badle nahi):
  A. Call wall = D ke close se upar, nearest expiry (kal ya uske baad), +-3% ke andar max call OI. Put wall waise hi neeche.
     "touch"  = D+1 ka high >= call wall (put: low <= wall)
     "reject" = touch hua par D+1 ka close wall ke neeche (put: upar) laut aaya
     Control  = wall ke aas-paas ke strikes (+-50, +-100): same distance ke aas-paas, par OI wall nahi.
  B. PCR (put OI / call OI, nearest expiry) tercile vs D+1 return.
  C. Spot ka wall se apeksha sthiti (put wall ke kitna paas) vs D+1 return.
Run: python3 oi_wall_study.py fetch   # data download (cache out/nifty_oi.json)
     python3 oi_wall_study.py         # analysis
"""
import csv
import datetime
import io
import json
import os
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

CACHE = 'out/nifty_oi.json'
UA = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.nseindia.com/'}


def nifty_daily(start='2024-07-01'):
    p1 = int(datetime.datetime.strptime(start, '%Y-%m-%d').timestamp())
    p2 = int(datetime.datetime.now().timestamp()) + 86400
    u = 'https://query2.finance.yahoo.com/v8/finance/chart/%5ENSEI?period1=' + str(p1) + '&period2=' + str(p2) + '&interval=1d'
    r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read())['chart']['result'][0]
    q = r['indicators']['quote'][0]
    out = {}
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    for i, t in enumerate(r['timestamp']):
        if q['close'][i] is None:
            continue
        d = datetime.datetime.fromtimestamp(t, ist).strftime('%Y-%m-%d')
        out[d] = [q['open'][i], q['high'][i], q['low'][i], q['close'][i]]
    return out


def fetch_day(d):
    u = 'https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_%s_F_0000.csv.zip' % d.replace('-', '')
    for _ in range(3):
        try:
            b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
            z = zipfile.ZipFile(io.BytesIO(b))
            txt = z.read(z.namelist()[0]).decode()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return d, None
        except Exception:
            pass
    else:
        return d, 'ERR'
    rows, spot = [], None
    for p in csv.reader(io.StringIO(txt)):
        if len(p) < 24 or p[4] != 'IDO' or p[7] != 'NIFTY':
            continue
        try:
            rows.append([p[9], float(p[11]), p[12], int(p[22]), int(p[23]), float(p[17])])
            spot = float(p[20])
        except ValueError:
            continue
    return d, {'S': spot, 'rows': rows}


def fetch():
    daily = nifty_daily()
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [d for d in sorted(daily) if d not in cache and d >= '2024-08-01']
    print('days to fetch', len(todo), flush=True)
    with ThreadPoolExecutor(8) as ex:
        for i, (d, v) in enumerate(ex.map(fetch_day, todo)):
            if v == 'ERR':
                continue
            cache[d] = v
            if i % 50 == 0:
                print(i, d, flush=True)
                json.dump(cache, open(CACHE, 'w'))
    json.dump(cache, open(CACHE, 'w'))
    print('done', len(cache))


def main():
    daily = nifty_daily()
    cache = json.load(open(CACHE))
    days = sorted(d for d in cache if cache[d] and cache[d]['rows'])
    recs = []
    for i, d in enumerate(days[:-1]):
        nd = days[i + 1]
        if nd not in daily:
            continue
        S = cache[d]['S']
        rows = cache[d]['rows']
        exps = sorted({r[0] for r in rows if r[0] > d})   # D se baad ka nearest expiry (aaj expire hone wala nahi)
        if not exps:
            continue
        e = exps[0]
        co = {r[1]: r[3] for r in rows if r[0] == e and r[2] == 'CE'}
        po = {r[1]: r[3] for r in rows if r[0] == e and r[2] == 'PE'}
        up = {k: v for k, v in co.items() if S * 1.0 < k <= S * 1.03}
        dn = {k: v for k, v in po.items() if S * 0.97 <= k < S}
        if not up or not dn:
            continue
        cw, pw = max(up, key=up.get), max(dn, key=dn.get)
        pcr = sum(po.values()) / max(1, sum(co.values()))
        o, h, l, c = daily[nd]
        recs.append(dict(d=d, nd=nd, S=S, cw=cw, pw=pw, pcr=pcr, o=o, h=h, l=l, c=c, ret=(c / S - 1) * 100, co=co, po=po))
    print('days analysed', len(recs), recs[0]['d'], '->', recs[-1]['d'])

    def stats(events):
        n = len(events)
        t = sum(1 for e in events if e[0])
        r = sum(1 for e in events if e[0] and e[1])
        return n, t, r

    def prop(k, n):
        if n == 0:
            return 'n/a'
        p = k / n
        se = (p * (1 - p) / n) ** 0.5
        return '%.1f%% (+-%.1f, %d/%d)' % (p * 100, 1.96 * se * 100, k, n)

    print('\n=== A. Resistance (call wall) vs aas-paas ke strikes ===')
    for name, side in (('CALL wall (resistance)', 'c'), ('PUT wall (support)', 'p')):
        W, C = [], []
        for r in recs:
            if side == 'c':
                wall = r['cw']
                ev = lambda K: (r['h'] >= K, r['c'] < K)
                ctrl = [wall + x for x in (-100, -50, 50, 100) if wall + x > r['S']]
            else:
                wall = r['pw']
                ev = lambda K: (r['l'] <= K, r['c'] > K)
                ctrl = [wall + x for x in (-100, -50, 50, 100) if wall + x < r['S']]
            W.append(ev(wall))
            C += [ev(k) for k in ctrl]
        nW, tW, rW = stats(W)
        nC, tC, rC = stats(C)
        print(name)
        print('  touch  rate  wall   :', prop(tW, nW))
        print('  touch  rate  control:', prop(tC, nC))
        print('  reject | touch wall   :', prop(rW, tW))
        print('  reject | touch control:', prop(rC, tC))

    print('\n=== B. PCR (nearest expiry OI) vs agla din ka return ===')
    srt = sorted(recs, key=lambda r: r['pcr'])
    n = len(srt)
    for nm, grp in (('low PCR (call-heavy)', srt[:n // 3]), ('mid PCR', srt[n // 3:2 * n // 3]), ('high PCR (put-heavy)', srt[2 * n // 3:])):
        rets = [r['ret'] for r in grp]
        m = sum(rets) / len(rets)
        sd = (sum((x - m) ** 2 for x in rets) / (len(rets) - 1)) ** 0.5
        up = sum(1 for x in rets if x > 0) / len(rets) * 100
        print('  %-22s PCR %.2f-%.2f  n=%d  avg ret %+.3f%% (se %.3f)  up-days %.0f%%' % (nm, grp[0]['pcr'], grp[-1]['pcr'], len(grp), m, sd / len(rets) ** 0.5, up))
    allr = [r['ret'] for r in recs]
    print('  all days avg %+.3f%%  up-days %.0f%%' % (sum(allr) / len(allr), sum(1 for x in allr if x > 0) / len(allr) * 100))

    print('\n=== C. Spot kis wall ke paas (put wall paas = bullish idea) vs agla din ===')
    for r in recs:
        r['pos'] = (r['S'] - r['pw']) / (r['cw'] - r['pw'])   # 0 = put wall pe, 1 = call wall pe
    srt = sorted(recs, key=lambda r: r['pos'])
    for nm, grp in (('put wall ke paas', srt[:n // 3]), ('beech', srt[n // 3:2 * n // 3]), ('call wall ke paas', srt[2 * n // 3:])):
        rets = [r['ret'] for r in grp]
        m = sum(rets) / len(rets)
        sd = (sum((x - m) ** 2 for x in rets) / (len(rets) - 1)) ** 0.5
        print('  %-18s pos %.2f-%.2f n=%d avg ret %+.3f%% (se %.3f) up-days %.0f%%' % (nm, grp[0]['pos'], grp[-1]['pos'], len(grp), m, sd / len(rets) ** 0.5, sum(1 for x in rets if x > 0) / len(rets) * 100))


if __name__ == '__main__':
    fetch() if len(sys.argv) > 1 and sys.argv[1] == 'fetch' else main()
