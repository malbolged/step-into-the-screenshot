import sys, time, cv2; sys.path.insert(0, '/app'); import match, glob, cProfile, pstats
S = [match.Saved(f, cv2.imread(f)) for f in sorted(glob.glob('/data/moments/*/screen.png'))]; q = S[-1].im; S = (S * 12)[:40]
for n in (1, 2, 4, 20):
    cv2.setNumThreads(n); t = time.time(); r = match.find(q, S); print(len(S), 'moments, cv threads', n, round(time.time() - t, 2), 's', r['same'], {k: round(v, 2) for k, v in match.T.items()})
class Fake:
    def map(s, f, *a): return list(map(f, *a))
match.POOL = Fake(); p = cProfile.Profile(); p.enable(); match.find(q, S[:4]); p.disable(); pstats.Stats(p).sort_stats('tottime').print_stats(10)
