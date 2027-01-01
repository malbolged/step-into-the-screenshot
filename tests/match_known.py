"""Checks app/match.py on the emulated phone photos made during research (12 kinds of screen)."""
import glob, os, sys, time
sys.path.insert(0, '/app'); import cv2, match
root, part, parts = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); cv2.setNumThreads(2)
for d in sorted(glob.glob(root + '/*/')):
    files = sorted(glob.glob(d + 'p_*.jpg'))[part::parts]
    if not files: continue
    S = [match.Saved(os.path.basename(f)[2:-4], cv2.imread(f)) for f in sorted(glob.glob(d + 'm_*.png'))]
    for f in files:
        n = os.path.basename(f)[2:-4]; t = time.time(); r = match.find(cv2.imread(f), S); kind = 'saved' if int(n[-1]) < 4 else 'never'
        print(kind, os.path.basename(d[:-1]), n, r.get('key'), 'same' if r.get('same') else 'differs' if r['found'] else 'nothing', r.get('worst'), '%.1fs' % (time.time() - t), 'RIGHT' if r.get('key') == n else '', flush=True)
