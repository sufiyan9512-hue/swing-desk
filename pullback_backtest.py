"""Pullback-in-uptrend backtest: 1000+ liquid NSE stocks, ~7 saal daily (Yahoo). Entry = agle din ka open, stop = 2 ATR, exit = 5 din ka close.
Cost 0.25% round trip. Survivorship bias hai (aaj ke liquid stocks) = result thoda ZYADA achha dikhta hai."""
import concurrent.futures as cf
import json
import pickle
import os
import sys
import urllib.request

import numpy as np
import pandas as pd

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', 'bt_cache.pkl')
COST = 0.0025


def fetch(s):
    try:
        u = 'https://query2.finance.yahoo.com/v8/finance/chart/%s.NS?range=7y&interval=1d' % s.replace('&', '%26')
        r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25).read().decode())['chart']['result'][0]
        q = r['indicators']['quote'][0]
        df = pd.DataFrame({'o': q['open'], 'h': q['high'], 'l': q['low'], 'c': q['close'], 'v': q['volume']},
                          index=pd.to_datetime(r['timestamp'], unit='s').normalize()).dropna()
        return s, df if len(df) > 300 else None
    except Exception:
        return s, None


def load():
    if os.path.exists(CACHE):
        return pickle.load(open(CACHE, 'rb'))
    syms = list(json.load(open('docs/live_base.json'))['syms'])
    with cf.ThreadPoolExecutor(20) as ex:
        data = {s: d for s, d in ex.map(fetch, syms) if d is not None}
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    pickle.dump(data, open(CACHE, 'wb'))
    return data


def run(df, mode, hold=5):
    c, h, l, o = df.c.values, df.h.values, df.l.values, df.o.values
    s = df.c
    e20, e50 = s.ewm(span=20, adjust=False).mean().values, s.ewm(span=50, adjust=False).mean().values
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn)).values
    pc = s.shift(1).values
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    atr = pd.Series(tr).rolling(14).mean().values
    hi10 = pd.Series(h).rolling(10).max().values
    val = (df.v * df.c).rolling(20).mean().values / 1e7
    uptrend = (e20 > e50) & (c > e50)
    pull = (c / hi10 - 1) * 100
    near = (c / e20 - 1) * 100
    if mode == 'pullback':
        sig = uptrend & (pull <= -3) & (pull >= -9) & (rsi >= 38) & (rsi <= 58) & (near >= -1) & (near <= 6)
    elif mode == 'uptrend_nopull':
        sig = uptrend & (pull > -3)
    else:
        sig = np.ones(len(c), bool)
    sig &= (val >= 3) & ~np.isnan(atr)
    out = []
    i = 60
    n = len(c)
    while i < n - hold - 1:
        if sig[i]:
            ent = o[i + 1]
            risk = 2 * atr[i]
            if risk <= 0 or abs(ent / c[i] - 1) > 0.04:
                i += 1
                continue
            stop = ent - risk
            ex = c[i + hold]
            for j in range(i + 1, i + 1 + hold):
                if l[j] <= stop:
                    ex = min(stop, o[j]) if o[j] < stop else stop
                    break
            r = (ex - ent) / risk - COST * ent / risk
            out.append((df.index[i + 1], r, (ex / ent - 1) * 100 - COST * 100))
            i += hold + 1
        else:
            i += 1
    return out


def summarize(name, res):
    if not res:
        print(name, 'no trades')
        return
    r = np.array([x[1] for x in res])
    p = np.array([x[2] for x in res])
    yrs = pd.Series(r, index=[x[0].year for x in res])
    print('%-26s n %6d | win %4.1f%% | avg R %+.3f | avg %% %+.2f | total R %+.0f' % (name, len(r), 100 * (r > 0).mean(), r.mean(), p.mean(), r.sum()))
    print('    saal-wise avg R:', ' '.join('%d:%+.2f(%d)' % (y, g.mean(), len(g)) for y, g in yrs.groupby(level=0)))
    se = r.std() / np.sqrt(len(r))
    print('    t-stat %.1f (avg R / std err)' % (r.mean() / se if se else 0))


def main():
    data = load()
    print(len(data), 'stocks, data', min(d.index[0] for d in data.values()).date(), '->', max(d.index[-1] for d in data.values()).date())
    for mode, nm in [('pullback', 'PULLBACK in uptrend'), ('uptrend_nopull', 'uptrend, NO pullback'), ('all', 'sab din (random entry)')]:
        res = []
        for s, df in data.items():
            res += run(df, mode)
        summarize(nm, res)


if __name__ == '__main__':
    main()
