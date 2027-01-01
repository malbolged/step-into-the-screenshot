"""Which saved moment does this picture show?

Plain picture comparison, no AI model and no hidden tag. A picture can be a screenshot, a crop, a resized
copy or a phone photo of the screen.

 1. find      distinctive points shared with the saved screens
 2. straighten  fit exactly what a camera does: tilt (8 numbers), lens bend (3 numbers)
                and the bend of a curved monitor (4 numbers), never a free stretch
 3. relight   undo colour cast, uneven light and soft glare
 4. compare   the answer is the moment whose WORST spot fits best; spots that do not fit are reported
"""
import os, time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

W, H = 1280, 800
LIMIT = 0.80          # worst spot at or above this: "something is different here"
SIFT = cv2.SIFT_create(5000)
POOL = ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 1))


def _max(x): return cv2.max(cv2.max(x[..., 0], x[..., 1]), x[..., 2])        # much faster than x.max(2)
def _sum(x): return cv2.transform(x, np.ones((1, 3), np.float32))


class Saved:
    """a saved screen, with its distinctive points worked out once"""
    def __init__(self, key, image):
        self.key, self.png = key, cv2.imencode('.png', image)[1]        # kept packed: about 1 MB a moment instead of 7
        k, d = cv2.SIFT_create(5000).detectAndCompute(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), None)
        self.d = None if d is None else d.astype(np.uint8)              # SIFT's numbers are whole and below 256, so nothing is lost
        self.p = np.float32([x.pt for x in k]) if k else np.zeros((0, 2), np.float32)

    @property
    def im(self): return cv2.imdecode(self.png, 1)

    @property
    def g(self): return cv2.cvtColor(self.im, cv2.COLOR_BGR2GRAY)


# ---------------------------------------------------------------- 1. find
def _shrink(q):
    s = 1900 / max(q.shape[:2])
    return cv2.resize(q, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else q


def _rough(kq, dq, r):
    if r.d is None or len(r.p) < 12:
        return 0, None
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(dq, r.d.astype(np.float32), k=2)
    g = [p[0] for p in pairs if len(p) == 2 and p[0].distance < .8 * p[1].distance]
    if len(g) < 12:
        return 0, None
    h, ok = cv2.findHomography(np.float32([kq[a.queryIdx].pt for a in g]), r.p[[a.trainIdx for a in g]], cv2.RANSAC, 4)
    return (0, None) if h is None else (int(ok.sum()), h)


# ---------------------------------------------------------------- 2. straighten
def _cam(p, X, c, S):
    t = X[:, 0] - W / 2000; z = t * t          # a curved monitor: its sides come forward (z) and look narrower (x)
    x = X[:, 0] - p[13] * z * t / 6; z = z - p[13] * z * z / 12
    d = p[6] * x + p[7] * X[:, 1] + 1 + p[12] * z
    u = np.stack([(p[0] * x + p[1] * X[:, 1] + p[2] + p[10] * z) / d, (p[3] * x + p[4] * X[:, 1] + p[5] + p[11] * z) / d], 1) - c / S
    r = (u * u).sum(1, keepdims=True)
    return (u * (1 + p[8] * r + p[9] * r * r + p[14] * r * r * r) + c / S) * S


def _fit(X, Y, p, c, S, scale, Xe=None, Ye=None, Ne=None):
    """X lands on Y; Xe lies on a straight edge, so only its distance across that edge (direction Ne in the photo) counts"""
    m = len(X); X = X / 1000
    if Xe is not None: X, Y = np.concatenate([X, Xe / 1000]), np.concatenate([Y, Ye])
    N = len(X); J = np.zeros((m * 2 + N - m, 15))

    def flat(e): return e.ravel() if N == m else np.concatenate([e[:m].ravel(), (e[m:] * Ne).sum(1)])
    for _ in range(25):
        v = _cam(p, X, c, S) - Y; e = flat(v)
        n = np.sqrt((v[:m] * v[:m]).sum(1))
        w = 1 / (1 + (np.concatenate([np.repeat(n, 2), e[2 * m:]]) / scale) ** 2) ** 2
        for i in range(15):
            q = p.copy(); q[i] += 1e-6
            J[:, i] = flat((_cam(q, X, c, S) - Y - v) / 1e-6)
        A = J.T @ (J * w[:, None])
        A += np.diag(np.diag(A) * 1e-4 + 1e-12)
        g = J.T @ (w * e)
        for i, k in ((8, 1e1), (9, 1e2), (10, 1e1), (11, 1e1), (12, 1e1), (13, 1e1), (14, 1e2)):
            A[i, i] += k; g[i] += k * p[i]
        s = np.linalg.solve(A, g); p = p - s
        if np.abs(s).max() < 1e-6:
            break
    return p, n


def _edges(g):
    """places on long straight edges (window frames, table lines), spread over the screen -> [(points, lies flat?)]"""
    out = []
    for flat in (True, False):
        a = g if flat else g.T; d = np.abs(cv2.boxFilter(cv2.Sobel(a, cv2.CV_32F, 0, 1, ksize=3), -1, (41, 1))); h, w = a.shape
        d[(d < cv2.dilate(d, np.ones((9, 1)))) | (d < 40)] = 0; d[:12] = 0; d[-12:] = 0; pts = []
        for x in range(24, w - 23, 32):
            y = np.argsort(-d[:, x])[:14]; y = y[d[y, x] > 0]; pts.append(np.stack([np.full(len(y), x), y], 1))
        out.append((np.concatenate(pts), flat))
    return out


def _slide(a, b, pts, reach):
    """how far has each flat edge moved up or down between a and b? -> (shift, sure of it)"""
    half = 9; A, B = (cv2.boxFilter(x.astype(np.float32), -1, (41, 1)) for x in (a, b)); h = a.shape[0]
    x, y = pts[:, 0], pts[:, 1]; rows = np.arange(-half, half + 1); pa = A[np.clip(y[:, None] + rows, 0, h - 1), x[:, None]]
    pa = pa - pa.mean(1, keepdims=True); na = np.sqrt((pa * pa).sum(1)) + 1e-3; C = []
    for s in range(-reach, reach + 1):
        q = B[np.clip(y[:, None] + rows + s, 0, h - 1), x[:, None]]; q = q - q.mean(1, keepdims=True); C.append((pa * q).sum(1) / na / (np.sqrt((q * q).sum(1)) + 8))
    C = np.stack(C, 1); i = C.argmax(1); k = np.arange(len(C)); best = C[k, i]; ok = (i > 0) & (i < 2 * reach) & (best > .75)
    far = np.abs(np.arange(C.shape[1])[None] - i[:, None]) > 3; ok &= best > np.where(far, C, -1).max(1) + .08       # a second place that fits as well: do not guess
    j = np.clip(i, 1, 2 * reach - 1); l, m, r = C[k, j - 1], C[k, j], C[k, j + 1]
    return i - reach + np.where(ok, .5 * (l - r) / np.minimum(l - 2 * m + r, -1e-6), 0), ok


# the camera formula is worked out every 8 pixels and filled in between, which is exact to a few thousandths of a pixel
def _between(m):
    k = np.arange(8, dtype=np.float32) / 8
    m = (m[:, :-1, None] * (1 - k) + m[:, 1:, None] * k).reshape(len(m), W)
    return (m[:-1, None] * (1 - k)[:, None] + m[1:, None] * k[:, None]).reshape(H, W)


_GRID = np.stack(np.meshgrid(np.arange(0, W + 1, 8), np.arange(0, H + 1, 8)), -1).reshape(-1, 2).astype(np.float64) / 1000


def _straighten(q, h, r):
    qh, qw = q.shape[:2]
    c, S = np.array([qw / 2, qh / 2]), qw / 2
    hi = np.linalg.inv(h); hi /= hi[2, 2]
    p = np.array([hi[0, 0] * 1000 / S, hi[0, 1] * 1000 / S, hi[0, 2] / S, hi[1, 0] * 1000 / S, hi[1, 1] * 1000 / S,
                  hi[1, 2] / S, hi[2, 0] * 1000, hi[2, 1] * 1000, 0, 0, 0, 0, 0, 0, 0])
    eq = cv2.createCLAHE(3, (8, 8)).apply

    def warp():
        m = np.ascontiguousarray(_cam(p, _GRID, c, S).T.reshape(2, H // 8 + 1, W // 8 + 1), np.float32)
        x, y = map(_between, m)
        return cv2.remap(q, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT), (x > 2) & (y > 2) & (x < qw - 3) & (y < qh - 3)

    P = cv2.goodFeaturesToTrack(cv2.GaussianBlur(r.g, (0, 0), 1), 3000, .004, 6)
    a = eq(cv2.GaussianBlur(r.g, (0, 0), 1))
    lines = _edges(r.g); good = 0
    for win, scale in ((31, 3), (21, 2.5), (21, 1.5), (15, 1.2), (15, 1)):
        b = eq(cv2.cvtColor(warp()[0], cv2.COLOR_BGR2GRAY)); k = dict(winSize=(win, win), maxLevel=2)
        t, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, P, None, **k)
        u, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, t, None, **k)
        ok = (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.abs(u - P).max((1, 2)) < .3) & (np.abs(t - P).max((1, 2)) < win)
        if ok.sum() < 25:
            return 0, None, None
        Xe, Ye, Ne = [], [], []
        for pts, flat in lines:
            d, sure = _slide(a, b, pts, win // 2) if flat else _slide(a.T, b.T, pts, win // 2)
            x = pts[sure].astype(float); d = d[sure]; across, along = np.array([[0, 1.], [1., 0]]) if flat else np.array([[1., 0], [0, 1.]])
            x = x if flat else x[:, ::-1]; to = x + d[:, None] * across; T = _cam(p, (to + along) / 1000, c, S) - _cam(p, (to - along) / 1000, c, S)
            Xe.append(x); Ye.append(_cam(p, to / 1000, c, S)); Ne.append(np.stack([-T[:, 1], T[:, 0]], 1) / np.sqrt((T * T).sum(1, keepdims=True)))
        p, n = _fit(P[ok, 0].astype(float), _cam(p, t[ok, 0].astype(float) / 1000, c, S), p, c, S, scale, *map(np.concatenate, (Xe, Ye, Ne)))
        good = ok.sum() / (.3 + np.median(n))
    return (good, *warp())


# ---------------------------------------------------------------- 3. relight
def _wide(x, sg):
    a = cv2.resize(x, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(a, (0, 0), sg / 8), (W, H), interpolation=cv2.INTER_LINEAR)


def _relight(w, ref, cov, sg=110):
    """smooth gain and offset; places that differ get no say in it"""
    m = cov.astype(np.float32)[..., None]
    for limit in (60, 35, 25):
        n = _wide(np.repeat(m, 3, 2), sg) + 1e-3
        mw, mr = _wide(w * m, sg) / n, _wide(ref * m, sg) / n
        v, c = _wide(w * w * m, sg) / n - mw * mw, _wide(w * ref * m, sg) / n - mw * mr
        L = (w - mw) * np.clip(c / (v + 15), .4, 3.5) + mr
        m = (cov & (cv2.GaussianBlur(_max(cv2.absdiff(L, ref)), (0, 0), 2) < limit)).astype(np.float32)[..., None]
    return np.clip(L, -20, 275).astype(np.float32)


# ---------------------------------------------------------------- 4. compare
def _roll(a, dx, dy):
    return np.roll(a, (dy, dx), (0, 1))


SHIFTS = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def _blur_of(L, R, cov):
    """how soft is the picture? judged on edges only"""
    edge = cov & (_max(cv2.morphologyEx(R, cv2.MORPH_GRADIENT, np.ones((3, 3)))) > 25)
    if not edge.any():
        return 1.
    a = cv2.GaussianBlur(L, (0, 0), .8)

    def miss(s):
        B = cv2.GaussianBlur(R, (0, 0), s); best = None
        for dx, dy in SHIFTS:
            d = _max(cv2.absdiff(a, _roll(B, dx, dy))); t = cv2.boxFilter(d, -1, (17, 9))
            if best is None: best, bt = d, t
            else:
                u = t < bt; best, bt = np.where(u, d, best), np.minimum(t, bt)
        return float(np.median(best[edge]))
    return min((.8, 1, 1.2, 1.5, 1.9), key=miss)


def _misfit(w, cov, R, sg):
    """map of how badly each word-sized spot fits, whatever contrast glare left it. 0 fits, 1 and up does not"""
    Rb = cv2.GaussianBlur(R, (0, 0), sg)
    L = _relight(cv2.GaussianBlur(_relight(w, R, cov), (0, 0), .8), Rb, cov, 30)
    hp = lambda x: x - cv2.GaussianBlur(x, (0, 0), 9)
    box = lambda x: cv2.boxFilter(x, -1, (15, 9))
    A, B = hp(L), hp(Rb); va, vb = box(_sum(A * A)), box(_sum(B * B)); left = None
    for dx, dy in SHIFTS:
        b, v2 = _roll(B, dx, dy), _roll(vb, dx, dy); c = box(_sum(A * b))
        k = np.clip(c / (v2 + 30), .45, 1.6); r = np.maximum(va - 2 * k * c + k * k * v2, 0)
        if left is None: left, V = r, np.maximum(va, v2)
        else:
            u = r < left; left = np.where(u, r, left); V = np.where(u, np.maximum(va, v2), V)
    left = np.maximum(left - float(np.median(left[cov])), 0)
    frac = left / (V + 1000)
    return np.minimum(frac / .4, np.sqrt(left) * frac / 15) * cov


def _spots(m, limit):
    """boxes round the places that do not fit, worst first"""
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate((m >= limit).astype(np.uint8), np.ones((9, 25))), None, 8)
    out = [(float(m[lab == i].max()), [int(v) for v in st[i][:4]]) for i in range(1, min(n, 200))]
    return [b for _, b in sorted(out, key=lambda t: -t[0])[:6]]


T = {}


def find(picture, saved):
    """-> dict(found, key, same, worst, spots, seen, view) ; view is the picture straightened to the screen"""
    if picture is None or not saved:
        return dict(found=False)
    t0 = time.time(); q = _shrink(picture)
    if min(q.shape[:2]) < 40:
        return dict(found=False)
    kq, dq = cv2.SIFT_create(5000).detectAndCompute(cv2.GaussianBlur(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), (0, 0), .8), None)
    if dq is None or len(kq) < 12:
        return dict(found=False)
    if len(kq) > 3600:                                   # the 3600 clearest points are plenty to rank the moments
        i = np.argsort([-k.response for k in kq])[:3600]; kq, dq = [kq[j] for j in i], dq[i]
    rough = list(POOL.map(lambda r: _rough(kq, dq, r), saved))
    T['rank'] = time.time() - t0; order = sorted(range(len(saved)), key=lambda i: -rough[i][0])
    starts = [i for i in order[:4] if rough[i][0] >= 15]

    def start(i):
        try: return (*_straighten(q, rough[i][1], saved[i]), i)
        except (np.linalg.LinAlgError, cv2.error): return 0, None, None, i
    done = [d for d in POOL.map(start, starts) if d[0] > 0]
    if not done:
        return dict(found=False)
    T['straighten'] = time.time() - t0; _, w, cov0, base = max(done, key=lambda d: d[0])
    w = w.astype(np.float32)
    safe = cv2.erode(cov0.astype(np.uint8), np.ones((37, 45)), borderValue=0) > 0
    if safe.mean() < .03:
        return dict(found=False)
    R0 = saved[base].im.astype(np.float32); L0 = _relight(w, R0, safe); sg = _blur_of(L0, R0, safe)
    near = [i for i in order if rough[i][0] >= .3 * rough[order[0]][0]]
    a = cv2.GaussianBlur(L0, (0, 0), .8)

    def quick(i):
        d = _max(cv2.absdiff(a, cv2.GaussianBlur(saved[i].im.astype(np.float32), (0, 0), sg)))
        return float(cv2.boxFilter(np.minimum(d, 80), -1, (15, 9))[safe].mean())
    near = sorted(zip(POOL.map(quick, near), near))[:4]
    near = [i for _, i in (near[:1] if near[0][0] < 1 else near)]        # a clean screenshot needs no second opinion
    maps = list(POOL.map(lambda i: _misfit(w, safe, saved[i].im.astype(np.float32), sg), near))
    T['compare'] = time.time() - t0; worst = [float(m.max()) for m in maps]
    # near-ties (a caret, a clock) are settled by the overall difference: `near` is already in that order
    low = min(worst); j = next(k for k, v in enumerate(worst) if v <= max(low * 1.05, .25))
    m = maps[j]
    fits = float((m[safe] < LIMIT).mean())
    if fits < .80:
        return dict(found=False)
    view = np.clip(_relight(w, saved[near[j]].im.astype(np.float32), cov0), 0, 255).astype(np.uint8)
    view[~cov0] = (saved[near[j]].im[~cov0] * .25).astype(np.uint8)
    return dict(found=True, key=saved[near[j]].key, same=worst[j] < LIMIT, worst=round(worst[j], 2),
                spots=_spots(m, LIMIT), seen=round(float(cov0.mean()), 2), view=view)
