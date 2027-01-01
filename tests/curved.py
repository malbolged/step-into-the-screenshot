"""Computer-made phone photos of a CURVED monitor: does the matcher still say the right thing?
usage: curved.py FOLDER PART PARTS [folder of match.py] ; FOLDER holds m_*.png (kept screens) and q_*.png (what was photographed; names ending 4 or more were never kept)

Mark, written before the first run: of the kept screens at least 90% are found and called the same, and no never-kept screen is called the same."""
import glob, os, sys
sys.path[:0] = [sys.argv[4] if len(sys.argv) > 4 else '/app', '/tests']; import cv2, numpy as np, match, phone
from concurrent.futures import ThreadPoolExecutor
D, part, parts = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); cv2.setNumThreads(1); match.POOL = ThreadPoolExecutor(2)
S = None
for j, f in enumerate(sorted(glob.glob(D + '/q_*.png'))):
    if j % parts != part: continue
    S = S or [match.Saved(os.path.basename(x)[2:-4], cv2.imread(x)) for x in sorted(glob.glob(D + '/m_*.png'))]
    n = os.path.basename(f)[2:-4]; c = float(np.random.default_rng(7000 + j).uniform(.15, .55)); kind = 'kept' if int(n[-1]) < 4 else 'never'
    p = '/tmp/curved_%s.jpg' % n
    if not os.path.exists(p): cv2.imwrite('/tmp/tmp_%s.jpg' % n, phone.photo(cv2.imread(f), 7000 + j, c)[0], [1, 95]); os.rename('/tmp/tmp_%s.jpg' % n, p)
    r = match.find(cv2.imread(p), S); says = 'same' if r.get('same') else 'differs' if r['found'] else 'nothing'
    print(kind, n, r.get('key'), says, r.get('worst'), 'curve %.2f' % c, 'RIGHT' if r.get('key') == n else '', flush=True)
