"""Ordinary pictures: does the matcher still treat them as it should?
usage: normal.py FOLDER PART PARTS [folder of match.py] ; FOLDER holds m_*.png (kept screens) and q_*.png (names ending 4 or more were never kept)

Each kept screen is shown as it is, as a small JPEG, and as a crop. Each never-kept screen is shown as it is and as a small JPEG.
Mark, written before the first run: every whole kept screen is found and called the same, at least 90% of crops are, and nothing the older matcher got right is now wrong."""
import glob, os, sys
sys.path[:0] = [sys.argv[4] if len(sys.argv) > 4 else '/app']; import cv2, numpy as np, match
from concurrent.futures import ThreadPoolExecutor
D, part, parts = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); cv2.setNumThreads(1); match.POOL = ThreadPoolExecutor(2); S = None
for j, f in enumerate(sorted(glob.glob(D + '/q_*.png'))):
    if j % parts != part: continue
    S = S or [match.Saved(os.path.basename(x)[2:-4], cv2.imread(x)) for x in sorted(glob.glob(D + '/m_*.png'))]
    n = os.path.basename(f)[2:-4]; kept = int(n[-1]) < 4; im = cv2.imread(D + '/m_%s.png' % n if kept else f); g = np.random.default_rng(5000 + j)
    small = cv2.imdecode(cv2.imencode('.jpg', cv2.resize(im, None, fx=(k := float(g.uniform(.6, 1.5))), fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC), [1, int(g.integers(60, 92))])[1], 1)
    w, h = int(g.uniform(.5, .9) * 1280), int(g.uniform(.5, .9) * 800); x, y = int(g.integers(0, 1280 - w)), int(g.integers(0, 800 - h)); shows = dict(whole=im, small=small)
    if kept: shows['crop'] = im[y:y + h, x:x + w]
    for how, pic in shows.items():
        r = match.find(pic, S); print('kept' if kept else 'never', how, n, r.get('key'), 'same' if r.get('same') else 'differs' if r['found'] else 'nothing', r.get('worst'), 'RIGHT' if r.get('key') == n else '', flush=True)
