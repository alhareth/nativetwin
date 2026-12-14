import math

SCALED_DISCOUNT_FROM_LINRGB = [[0.001200833568784504, 0.002389694492170889, 0.0002795742885861124], [0.0005891086651375999, 0.0029785502573438758, 0.0003270666104008398], [0.00010146692491640572, 0.0005364214359186694, 0.0032979401770712076]]
LINRGB_FROM_SCALED_DISCOUNT = [[1373.2198709594231, -1100.4251190754821, -7.278681089101213], [-271.815969077903, 559.6580465940733, -32.46047482791194], [1.9622899599665666, -57.173814538844006, 308.7233197812385]]
CRITICAL_PLANES = [0.015176349177441876, 0.045529047532325624, 0.07588174588720938, 0.10623444424209313, 0.13658714259697685, 0.16693984095186062, 0.19729253930674434, 0.2276452376616281, 0.2579979360165119, 0.28835063437139563, 0.3188300904430532, 0.350925934958123, 0.3848314933096426, 0.42057480301049466, 0.458183274052838, 0.4976837250274023, 0.5391024159806381, 0.5824650784040898, 0.6277969426914107, 0.6751227633498623, 0.7244668422128921, 0.775853049866786, 0.829304845476233, 0.8848452951698498, 0.942497089126609, 1.0022825574869039, 1.0642236851973577, 1.1283421258858297, 1.1946592148522128, 1.2631959812511864, 1.3339731595349034, 1.407011200216447, 1.4823302800086415, 1.5599503113873272, 1.6398909516233677, 1.7221716113234105, 1.8068114625156377, 1.8938294463134073, 1.9832442801866852, 2.075074464868551, 2.1693382909216234, 2.2660538449872063, 2.36523901573795, 2.4669114995532007, 2.5710888059345764, 2.6777882626779785, 2.7870270208169257, 2.898822059350997, 3.0131901897720907, 3.1301480604002863, 3.2497121605402226, 3.3718988244681087, 3.4967242352587946, 3.624204428461639, 3.754355295633311, 3.887192587735158, 4.022731918402185, 4.160988767090289, 4.301978482107941, 4.445716283538092, 4.592217266055746, 4.741496401646282, 4.893568542229298, 5.048448422192488, 5.20615066083972, 5.3666897647573375, 5.5300801301023865, 5.696336044816294, 5.865471690767354, 6.037501145825082, 6.212438385869475, 6.390297286737924, 6.571091626112461, 6.7548350853498045, 6.941541251256611, 7.131223617812143, 7.323895587840543, 7.5195704746346665, 7.7182615035334345, 7.919981813454504, 8.124744458384042, 8.332562408825165, 8.543448553206703, 8.757415699253682, 8.974476575321063, 9.194643831691977, 9.417930041841839, 9.644347703669503, 9.873909240696694, 10.106627003236781, 10.342513269534024, 10.58158024687427, 10.8238400726681, 11.069304815507364, 11.317986476196008, 11.569896988756009, 11.825048221409341, 12.083451977536606, 12.345119996613247, 12.610063955123938, 12.878295467455942, 13.149826086772048, 13.42466730586372, 13.702830557985108, 13.984327217668513, 14.269168601521828, 14.55736596900856, 14.848930523210871, 15.143873411576273, 15.44220572664832, 15.743938506781891, 16.04908273684337, 16.35764934889634, 16.66964922287304, 16.985093187232053, 17.30399201960269, 17.62635644741625, 17.95219714852476, 18.281524751807332, 18.614349837764564, 18.95068293910138, 19.290534541298456, 19.633915083172692, 19.98083495742689, 20.331304511189067, 20.685334046541502, 21.042933821039977, 21.404114048223256, 21.76888489811322, 22.137256497705877, 22.50923893145328, 22.884842241736916, 23.264076429332462, 23.6469514538663, 24.033477234264016, 24.42366364919083, 24.817520537484558, 25.21505769858089, 25.61628489293138, 26.021211842414342, 26.429848230738664, 26.842203703840827, 27.258287870275353, 27.678110301598522, 28.10168053274597, 28.529008062403893, 28.96010235337422, 29.39497283293396, 29.83362889318845, 30.276079891419332, 30.722335150426627, 31.172403958865512, 31.62629557157785, 32.08401920991837, 32.54558406207592, 33.010999283389665, 33.4802739966603, 33.953417292456834, 34.430438229418264, 34.911345834551085, 35.39614910352207, 35.88485700094671, 36.37747846067349, 36.87402238606382, 37.37449765026789, 37.87891309649659, 38.38727753828926, 38.89959975977785, 39.41588851594697, 39.93615253289054, 40.460400508064545, 40.98864111053629, 41.520882981230194, 42.05713473317016, 42.597404951718396, 43.141702194811224, 43.6900349931913, 44.24241185063697, 44.798841244188324, 45.35933162437017, 45.92389141541209, 46.49252901546552, 47.065252796817916, 47.64207110610409, 48.22299226451468, 48.808024568002054, 49.3971762874833, 49.9904556690408, 50.587870934119984, 51.189430279724725, 51.79514187861014, 52.40501387947288, 53.0190544071392, 53.637271562750364, 54.259673423945976, 54.88626804504493, 55.517063457223934, 56.15206766869424, 56.79128866487574, 57.43473440856916, 58.08241284012621, 58.734331877617365, 59.39049941699807, 60.05092333227251, 60.715611475655585, 61.38457167773311, 62.057811747619894, 62.7353394731159, 63.417162620860914, 64.10328893648692, 64.79372614476921, 65.48848194977529, 66.18756403501224, 66.89098006357258, 67.59873767827808, 68.31084450182222, 69.02730813691093, 69.74813616640164, 70.47333615344107, 71.20291564160104, 71.93688215501312, 72.67524319850172, 73.41800625771542, 74.16517879925733, 74.9167682708136, 75.67278210128072, 76.43322770089146, 77.1981124613393, 77.96744375590167, 78.74122893956174, 79.51947534912904, 80.30219030335869, 81.08938110306934, 81.88105503125999, 82.67721935322541, 83.4778813166706, 84.28304815182372, 85.09272707154808, 85.90692527145302, 86.72564993000343, 87.54890820862819, 88.3767072518277, 89.2090541872801, 90.04595612594655, 90.88742016217518, 91.73345337380438, 92.58406282226491, 93.43925555268066, 94.29903859396902, 95.16341895893969, 96.03240364439274, 96.9059996312159, 97.78421388448044, 98.6670533535366, 99.55452497210776]

SRGB_TO_XYZ = [[0.41233895, 0.35762064, 0.18051042], [0.2126, 0.7152, 0.0722], [0.01932141, 0.11916382, 0.95034478]]
WHITE_POINT_D65 = [95.047, 100.0, 108.883]
Y_FROM_LINRGB = [0.2126, 0.7152, 0.0722]


def js_round(x):
    return math.floor(x + 0.5)


def clamp(lo, hi, x):
    return lo if x < lo else hi if x > hi else x


def sanitize_deg(d):
    d = math.fmod(d, 360.0)
    return d + 360.0 if d < 0 else d


def signum(x):
    return -1 if x < 0 else 0 if x == 0 else 1


def matmul(row, m):
    return [row[0] * m[i][0] + row[1] * m[i][1] + row[2] * m[i][2] for i in range(3)]


def argb_from_rgb(r, g, b):
    return (255 << 24) | ((r & 255) << 16) | ((g & 255) << 8) | (b & 255)


def rgb(argb):
    return (argb >> 16) & 255, (argb >> 8) & 255, argb & 255


def linearized(c):
    n = c / 255.0
    return n / 12.92 * 100.0 if n <= 0.040449936 else ((n + 0.055) / 1.055) ** 2.4 * 100.0


def delinearized(c):
    n = c / 100.0
    d = n * 12.92 if n <= 0.0031308 else 1.055 * math.pow(n, 1.0 / 2.4) - 0.055
    return clamp(0, 255, js_round(d * 255.0))


def argb_from_linrgb(l):
    return argb_from_rgb(delinearized(l[0]), delinearized(l[1]), delinearized(l[2]))


def lab_f(t):
    e, k = 216.0 / 24389.0, 24389.0 / 27.0
    return t ** (1.0 / 3.0) if t > e else (k * t + 16) / 116


def lab_invf(ft):
    e, k = 216.0 / 24389.0, 24389.0 / 27.0
    ft3 = ft * ft * ft
    return ft3 if ft3 > e else (116 * ft - 16) / k


def y_from_lstar(l):
    return 100.0 * lab_invf((l + 16.0) / 116.0)


def lstar_from_y(y):
    return lab_f(y / 100.0) * 116.0 - 16.0


def xyz_from_argb(argb):
    r, g, b = rgb(argb)
    return matmul([linearized(r), linearized(g), linearized(b)], SRGB_TO_XYZ)


def lstar_from_argb(argb):
    return 116.0 * lab_f(xyz_from_argb(argb)[1] / 100.0) - 16.0


def argb_from_lstar(l):
    c = delinearized(y_from_lstar(l))
    return argb_from_rgb(c, c, c)


class ViewingConditions:
    def __init__(self):
        wp = WHITE_POINT_D65
        la = (200.0 / math.pi) * y_from_lstar(50.0) / 100.0
        bg, surround = 50.0, 2.0
        rW = wp[0] * 0.401288 + wp[1] * 0.650173 + wp[2] * -0.051461
        gW = wp[0] * -0.250268 + wp[1] * 1.204414 + wp[2] * 0.045854
        bW = wp[0] * -0.002079 + wp[1] * 0.048952 + wp[2] * 0.953127
        f = 0.8 + surround / 10.0
        lerp = lambda a, b, t: (1.0 - t) * a + t * b
        c = lerp(0.59, 0.69, (f - 0.9) * 10.0) if f >= 0.9 else lerp(0.525, 0.59, (f - 0.8) * 10.0)
        d = clamp(0.0, 1.0, f * (1.0 - (1.0 / 3.6) * math.exp((-la - 42.0) / 92.0)))
        self.nc = f
        self.rgbD = [d * (100.0 / rW) + 1.0 - d, d * (100.0 / gW) + 1.0 - d, d * (100.0 / bW) + 1.0 - d]
        k = 1.0 / (5.0 * la + 1.0)
        k4 = k ** 4
        k4F = 1.0 - k4
        self.fl = k4 * la + 0.1 * k4F * k4F * (5.0 * la) ** (1.0 / 3.0)
        self.n = y_from_lstar(bg) / wp[1]
        self.z = 1.48 + math.sqrt(self.n)
        self.nbb = 0.725 / self.n ** 0.2
        self.ncb = self.nbb
        fac = [((self.fl * self.rgbD[i] * w) / 100.0) ** 0.42 for i, w in enumerate((rW, gW, bW))]
        ra = [(400.0 * x) / (x + 27.13) for x in fac]
        self.aw = (2.0 * ra[0] + ra[1] + 0.05 * ra[2]) * self.nbb
        self.c = c
        self.fLRoot = self.fl ** 0.25


VC = ViewingConditions()


def cam16(argb):
    vc = VC
    r, g, b = rgb(argb)
    rl, gl, bl = linearized(r), linearized(g), linearized(b)
    x = 0.41233895 * rl + 0.35762064 * gl + 0.18051042 * bl
    y = 0.2126 * rl + 0.7152 * gl + 0.0722 * bl
    z = 0.01932141 * rl + 0.11916382 * gl + 0.95034478 * bl
    rC = 0.401288 * x + 0.650173 * y - 0.051461 * z
    gC = -0.250268 * x + 1.204414 * y + 0.045854 * z
    bC = -0.002079 * x + 0.048952 * y + 0.953127 * z
    adapted = []
    for i, comp in enumerate((rC, gC, bC)):
        dv = vc.rgbD[i] * comp
        af = ((vc.fl * abs(dv)) / 100.0) ** 0.42
        adapted.append((signum(dv) * 400.0 * af) / (af + 27.13))
    rA, gA, bA = adapted
    a = (11.0 * rA + -12.0 * gA + bA) / 11.0
    bb = (rA + gA - 2.0 * bA) / 9.0
    u = (20.0 * rA + 20.0 * gA + 21.0 * bA) / 20.0
    p2 = (40.0 * rA + 20.0 * gA + bA) / 20.0
    hue = sanitize_deg(math.atan2(bb, a) * 180.0 / math.pi)
    ac = p2 * vc.nbb
    j = 100.0 * (ac / vc.aw) ** (vc.c * vc.z)
    hp = hue + 360 if hue < 20.14 else hue
    e_hue = 0.25 * (math.cos(hp * math.pi / 180.0 + 2.0) + 3.8)
    p1 = (50000.0 / 13.0) * e_hue * vc.nc * vc.ncb
    t = (p1 * math.sqrt(a * a + bb * bb)) / (u + 0.305)
    alpha = t ** 0.9 * (1.64 - 0.29 ** vc.n) ** 0.73
    return hue, alpha * math.sqrt(j / 100.0), j


def _sanitize_rad(a):
    return math.fmod(a + math.pi * 8, math.pi * 2)


def _true_delin(c):
    n = c / 100.0
    d = n * 12.92 if n <= 0.0031308 else 1.055 * math.pow(n, 1.0 / 2.4) - 0.055
    return d * 255.0


def _chrom_adapt(c):
    af = abs(c) ** 0.42
    return signum(c) * 400.0 * af / (af + 27.13)


def _hue_of(lin):
    sd = matmul(lin, SCALED_DISCOUNT_FROM_LINRGB)
    rA, gA, bA = (_chrom_adapt(x) for x in sd)
    return math.atan2((rA + gA - 2.0 * bA) / 9.0, (11.0 * rA + -12.0 * gA + bA) / 11.0)


def _cyclic(a, b, c):
    return _sanitize_rad(b - a) < _sanitize_rad(c - a)


def _set_coord(src, coord, tgt, axis):
    t = (coord - src[axis]) / (tgt[axis] - src[axis])
    return [src[i] + (tgt[i] - src[i]) * t for i in range(3)]


def _nth_vertex(y, n):
    kR, kG, kB = Y_FROM_LINRGB
    ca = 0.0 if n % 4 <= 1 else 100.0
    cb = 0.0 if n % 2 == 0 else 100.0
    if n < 4:
        g, b = ca, cb
        r = (y - g * kG - b * kB) / kR
        return [r, g, b] if 0.0 <= r <= 100.0 else [-1.0, -1.0, -1.0]
    if n < 8:
        b, r = ca, cb
        g = (y - r * kR - b * kB) / kG
        return [r, g, b] if 0.0 <= g <= 100.0 else [-1.0, -1.0, -1.0]
    r, g = ca, cb
    b = (y - r * kR - g * kG) / kB
    return [r, g, b] if 0.0 <= b <= 100.0 else [-1.0, -1.0, -1.0]


def _bisect_segment(y, target):
    left = right = [-1.0, -1.0, -1.0]
    lh = rh = 0.0
    init, uncut = False, True
    for n in range(12):
        mid = _nth_vertex(y, n)
        if mid[0] < 0:
            continue
        mh = _hue_of(mid)
        if not init:
            left = right = mid
            lh = rh = mh
            init = True
            continue
        if uncut or _cyclic(lh, mh, rh):
            uncut = False
            if _cyclic(lh, target, mh):
                right, rh = mid, mh
            else:
                left, lh = mid, mh
    return left, right


def _bisect_limit(y, target):
    left, right = _bisect_segment(y, target)
    lh = _hue_of(left)
    for axis in range(3):
        if left[axis] != right[axis]:
            if left[axis] < right[axis]:
                lp = math.floor(_true_delin(left[axis]) - 0.5)
                rp = math.ceil(_true_delin(right[axis]) - 0.5)
            else:
                lp = math.ceil(_true_delin(left[axis]) - 0.5)
                rp = math.floor(_true_delin(right[axis]) - 0.5)
            for _ in range(8):
                if abs(rp - lp) <= 1:
                    break
                mp = math.floor((lp + rp) / 2.0)
                mid = _set_coord(left, CRITICAL_PLANES[mp], right, axis)
                mh = _hue_of(mid)
                if _cyclic(lh, target, mh):
                    right, rp = mid, mp
                else:
                    left, lh, lp = mid, mh, mp
    return [(left[i] + right[i]) / 2 for i in range(3)]


def _inv_chrom_adapt(adapted):
    a = abs(adapted)
    base = max(0, 27.13 * a / (400.0 - a))
    return signum(adapted) * base ** (1.0 / 0.42)


def _find_by_j(hr, chroma, y):
    vc = VC
    j = math.sqrt(y) * 11.0
    t_inner = 1 / (1.64 - 0.29 ** vc.n) ** 0.73
    e_hue = 0.25 * (math.cos(hr + 2.0) + 3.8)
    p1 = e_hue * (50000.0 / 13.0) * vc.nc * vc.ncb
    hs, hc = math.sin(hr), math.cos(hr)
    for rnd in range(5):
        jn = j / 100.0
        alpha = 0.0 if chroma == 0.0 or j == 0.0 else chroma / math.sqrt(jn)
        t = (alpha * t_inner) ** (1.0 / 0.9)
        ac = vc.aw * jn ** (1.0 / vc.c / vc.z)
        p2 = ac / vc.nbb
        gamma = 23.0 * (p2 + 0.305) * t / (23.0 * p1 + 11 * t * hc + 108.0 * t * hs)
        a, b = gamma * hc, gamma * hs
        rA = (460.0 * p2 + 451.0 * a + 288.0 * b) / 1403.0
        gA = (460.0 * p2 - 891.0 * a - 261.0 * b) / 1403.0
        bA = (460.0 * p2 - 220.0 * a - 6300.0 * b) / 1403.0
        lin = matmul([_inv_chrom_adapt(rA), _inv_chrom_adapt(gA), _inv_chrom_adapt(bA)], LINRGB_FROM_SCALED_DISCOUNT)
        if lin[0] < 0 or lin[1] < 0 or lin[2] < 0:
            return 0
        fnj = Y_FROM_LINRGB[0] * lin[0] + Y_FROM_LINRGB[1] * lin[1] + Y_FROM_LINRGB[2] * lin[2]
        if fnj <= 0:
            return 0
        if rnd == 4 or abs(fnj - y) < 0.002:
            if lin[0] > 100.01 or lin[1] > 100.01 or lin[2] > 100.01:
                return 0
            return argb_from_linrgb(lin)
        j = j - (fnj - y) * j / (2 * fnj)
    return 0


def solve(hue, chroma, lstar):
    if chroma < 0.0001 or lstar < 0.0001 or lstar > 99.9999:
        return argb_from_lstar(lstar)
    hue = sanitize_deg(hue)
    hr = hue / 180 * math.pi
    y = y_from_lstar(lstar)
    exact = _find_by_j(hr, chroma, y)
    if exact != 0:
        return exact
    return argb_from_linrgb(_bisect_limit(y, hr))


class Hct:
    def __init__(self, argb):
        self.argb = argb & 0xFFFFFFFF
        self.hue, self.chroma, _ = cam16(self.argb)
        self.tone = lstar_from_argb(self.argb)

    @staticmethod
    def of(hue, chroma, tone):
        return Hct(solve(hue, chroma, tone))


class TonalPalette:
    def __init__(self, hue, chroma, key=None):
        self.hue, self.chroma = hue, chroma
        self._cache = {}
        self.key = key

    @staticmethod
    def from_argb(argb):
        h = Hct(argb)
        return TonalPalette(h.hue, h.chroma, h)

    def tone(self, t):
        if t not in self._cache:
            if t == 99 and 105 <= self.hue < 125:
                a, b = rgb(self.tone(98)), rgb(self.tone(100))
                self._cache[t] = argb_from_rgb(*(js_round((a[i] + b[i]) / 2) for i in range(3)))
            else:
                self._cache[t] = solve(self.hue, self.chroma, t)
        return self._cache[t]


def ratio_of_ys(y1, y2):
    hi, lo = max(y1, y2), min(y1, y2)
    return (hi + 5.0) / (lo + 5.0)


def ratio_of_tones(a, b):
    return ratio_of_ys(y_from_lstar(clamp(0.0, 100.0, a)), y_from_lstar(clamp(0.0, 100.0, b)))


def lighter(tone, ratio):
    if tone < 0.0 or tone > 100.0:
        return -1.0
    dy = y_from_lstar(tone)
    ly = ratio * (dy + 5.0) - 5.0
    real = ratio_of_ys(ly, dy)
    if real < ratio and abs(real - ratio) > 0.04:
        return -1
    v = lstar_from_y(ly) + 0.4
    return -1 if v < 0 or v > 100 else v


def darker(tone, ratio):
    if tone < 0.0 or tone > 100.0:
        return -1.0
    ly = y_from_lstar(tone)
    dy = ((ly + 5.0) / ratio) - 5.0
    real = ratio_of_ys(ly, dy)
    if real < ratio and abs(real - ratio) > 0.04:
        return -1
    v = lstar_from_y(dy) - 0.4
    return -1 if v < 0 or v > 100 else v


def lighter_unsafe(tone, ratio):
    v = lighter(tone, ratio)
    return 100.0 if v < 0.0 else v


def darker_unsafe(tone, ratio):
    v = darker(tone, ratio)
    return 0.0 if v < 0.0 else v


def foreground_tone(bg, ratio):
    lt, dt = lighter_unsafe(bg, ratio), darker_unsafe(bg, ratio)
    lr, dr = ratio_of_tones(lt, bg), ratio_of_tones(dt, bg)
    if js_round(bg) < 60.0:
        negligible = abs(lr - dr) < 0.1 and lr < ratio and dr < ratio
        return lt if lr >= ratio or lr >= dr or negligible else dt
    return dt if dr >= ratio or dr >= lr else lt


def curve(low, normal, medium, high):
    def get(level):
        lerp = lambda a, b, t: (1.0 - t) * a + t * b
        if level <= -1.0:
            return low
        if level < 0.0:
            return lerp(low, normal, level + 1)
        if level < 0.5:
            return lerp(normal, medium, level / 0.5)
        if level < 1.0:
            return lerp(medium, high, (level - 0.5) / 0.5)
        return high
    return get


C_ON_BG = curve(3, 3, 4.5, 7)
C_TEXT = curve(4.5, 7, 11, 21)
C_ACCENT = curve(3, 4.5, 7, 7)
C_CONTAINER = curve(1, 1, 3, 4.5)
C_ON_CONTAINER = curve(3, 4.5, 7, 11)
C_SUBTEXT = curve(3, 4.5, 7, 11)


def _role(pal, tone, bg=False, back=None, second=None, cc=None, pair=None):
    return {"pal": pal, "tone": tone, "bg": bg, "back": back, "second": second, "cc": cc, "pair": pair}


def _lv(light, dark):
    return lambda s: dark if s.dark else light


def _curve_tone(light, dark):
    return lambda s: (dark(s.contrast) if callable(dark) else dark) if s.dark else (light(s.contrast) if callable(light) else light)


def _highest(s):
    return "surfaceBright" if s.dark else "surfaceDim"


ROLES = {
    "background": _role("n", _lv(98, 6), bg=True),
    "onBackground": _role("n", _lv(10, 90), back=lambda s: "background", cc=C_ON_BG),
    "surface": _role("n", _lv(98, 6), bg=True),
    "surfaceDim": _role("n", _curve_tone(curve(87, 87, 80, 75), 6), bg=True),
    "surfaceBright": _role("n", _curve_tone(98, curve(24, 24, 29, 34)), bg=True),
    "surfaceContainerLowest": _role("n", _curve_tone(100, curve(4, 4, 2, 0)), bg=True),
    "surfaceContainerLow": _role("n", _curve_tone(curve(96, 96, 96, 95), curve(10, 10, 11, 12)), bg=True),
    "surfaceContainer": _role("n", _curve_tone(curve(94, 94, 92, 90), curve(12, 12, 16, 20)), bg=True),
    "surfaceContainerHigh": _role("n", _curve_tone(curve(92, 92, 88, 85), curve(17, 17, 21, 25)), bg=True),
    "surfaceContainerHighest": _role("n", _curve_tone(curve(90, 90, 84, 80), curve(22, 22, 26, 30)), bg=True),
    "onSurface": _role("n", _lv(10, 90), back=_highest, cc=C_TEXT),
    "surfaceVariant": _role("nv", _lv(90, 30), bg=True),
    "onSurfaceVariant": _role("nv", _lv(30, 80), back=_highest, cc=C_SUBTEXT),
    "inverseSurface": _role("n", _lv(20, 90), bg=True),
    "inverseOnSurface": _role("n", _lv(95, 20), back=lambda s: "inverseSurface", cc=C_TEXT),
    "outline": _role("nv", _lv(50, 60), back=_highest, cc=curve(1.5, 3, 4.5, 7)),
    "outlineVariant": _role("nv", _lv(80, 30), back=_highest, cc=curve(1, 1, 3, 4.5)),
    "shadow": _role("n", lambda s: 0),
    "scrim": _role("n", lambda s: 0),
    "surfaceTint": _role("p", _lv(40, 80), bg=True),
    "inversePrimary": _role("p", _lv(80, 40), back=lambda s: "inverseSurface", cc=C_ACCENT),
}

for _k, _p in (("primary", "p"), ("secondary", "s"), ("tertiary", "t"), ("error", "e")):
    _cap = _k[0].upper() + _k[1:]
    _pair = (_k + "Container", _k, 10, "nearer", False)
    ROLES[_k] = _role(_p, _lv(40, 80), bg=True, back=_highest, cc=C_ACCENT, pair=_pair)
    ROLES["on" + _cap] = _role(_p, _lv(100, 20), back=(lambda k: lambda s: k)(_k), cc=C_TEXT)
    ROLES[_k + "Container"] = _role(_p, _lv(90, 30), bg=True, back=_highest, cc=C_CONTAINER, pair=_pair)
    ROLES["on" + _cap + "Container"] = _role(_p, _lv(30, 90), back=(lambda k: lambda s: k + "Container")(_k), cc=C_ON_CONTAINER)

for _k, _p in (("primary", "p"), ("secondary", "s"), ("tertiary", "t")):
    _cap = _k[0].upper() + _k[1:]
    _pair = (_k + "Fixed", _k + "FixedDim", 10, "lighter", True)
    ROLES[_k + "Fixed"] = _role(_p, lambda s: 90.0, bg=True, back=_highest, cc=C_CONTAINER, pair=_pair)
    ROLES[_k + "FixedDim"] = _role(_p, lambda s: 80.0, bg=True, back=_highest, cc=C_CONTAINER, pair=_pair)
    ROLES["on" + _cap + "Fixed"] = _role(_p, lambda s: 10.0, back=(lambda k: lambda s: k + "FixedDim")(_k), second=(lambda k: lambda s: k + "Fixed")(_k), cc=C_TEXT)
    ROLES["on" + _cap + "FixedVariant"] = _role(_p, lambda s: 30.0, back=(lambda k: lambda s: k + "FixedDim")(_k), second=(lambda k: lambda s: k + "Fixed")(_k), cc=C_SUBTEXT)


class Scheme:
    def __init__(self, primary, dark=False, contrast=0.0, secondary=None, tertiary=None):
        self.source = Hct(primary)
        self.dark, self.contrast = dark, contrast
        h = self.source.hue
        self.pal = {
            "p": TonalPalette(h, 36.0),
            "s": TonalPalette.from_argb(secondary) if secondary is not None else TonalPalette(h, 16.0),
            "t": TonalPalette.from_argb(tertiary) if tertiary is not None else TonalPalette(sanitize_deg(h + 60.0), 24.0),
            "n": TonalPalette(h, 6.0),
            "nv": TonalPalette(h, 8.0),
            "e": TonalPalette(25.0, 84.0),
        }
        self._tones = {}

    def tone(self, name):
        if name not in self._tones:
            self._tones[name] = self._calc(name)
        return self._tones[name]

    def argb(self, name):
        return self.pal[ROLES[name]["pal"]].tone(self.tone(name))

    def hex(self, name):
        return "#%06X" % (self.argb(name) & 0xFFFFFF)

    def all(self):
        return {k: self.hex(k) for k in ROLES}

    def _calc(self, name):
        s, c = self, ROLES[name]
        dec = s.contrast < 0
        if c["pair"]:
            a, b, delta, pol, together = c["pair"]
            a_near = pol == "nearer" or (pol == "lighter" and not s.dark) or (pol == "darker" and s.dark)
            near, far = (a, b) if a_near else (b, a)
            am_near = name == near
            exp = 1 if s.dark else -1
            nr, fr = ROLES[near], ROLES[far]
            n_t, f_t = nr["tone"](s), fr["tone"](s)
            if c["back"] and nr["cc"] and fr["cc"]:
                bg = self.tone(c["back"](s))
                nc, fc = nr["cc"](s.contrast), fr["cc"](s.contrast)
                if ratio_of_tones(bg, n_t) < nc:
                    n_t = foreground_tone(bg, nc)
                if ratio_of_tones(bg, f_t) < fc:
                    f_t = foreground_tone(bg, fc)
                if dec:
                    n_t, f_t = foreground_tone(bg, nc), foreground_tone(bg, fc)
            if (f_t - n_t) * exp < delta:
                f_t = clamp(0, 100, n_t + delta * exp)
                if (f_t - n_t) * exp < delta:
                    n_t = clamp(0, 100, f_t - delta * exp)
            if 50 <= n_t < 60:
                if exp > 0:
                    n_t = 60
                    f_t = max(f_t, n_t + delta * exp)
                else:
                    n_t = 49
                    f_t = min(f_t, n_t + delta * exp)
            elif 50 <= f_t < 60:
                if together:
                    if exp > 0:
                        n_t = 60
                        f_t = max(f_t, n_t + delta * exp)
                    else:
                        n_t = 49
                        f_t = min(f_t, n_t + delta * exp)
                else:
                    f_t = 60 if exp > 0 else 49
            return n_t if am_near else f_t
        ans = c["tone"](s)
        if not c["back"] or not c["cc"]:
            return ans
        bg = self.tone(c["back"](s))
        want = c["cc"](s.contrast)
        if ratio_of_tones(bg, ans) < want:
            ans = foreground_tone(bg, want)
        if dec:
            ans = foreground_tone(bg, want)
        if c["bg"] and 50 <= ans < 60:
            ans = 49 if ratio_of_tones(49, bg) >= want else 60
        if not c["second"]:
            return ans
        t1, t2 = bg, self.tone(c["second"](s))
        up, lo = max(t1, t2), min(t1, t2)
        if ratio_of_tones(up, ans) >= want and ratio_of_tones(lo, ans) >= want:
            return ans
        lo_opt, dk_opt = lighter(up, want), darker(lo, want)
        avail = [x for x in (lo_opt, dk_opt) if x != -1]
        if js_round(t1) < 60 or js_round(t2) < 60:
            return 100 if lo_opt < 0 else lo_opt
        if len(avail) == 1:
            return avail[0]
        return 0 if dk_opt < 0 else dk_opt


def parse_hex(h):
    h = h.strip().lstrip("#")
    if len(h) != 6:
        raise ValueError("expected #RRGGBB")
    return 0xFF000000 | int(h, 16)


def to_hex(argb):
    return "#%06X" % (argb & 0xFFFFFF)


def ratio_of_argb(a, b):
    return ratio_of_tones(lstar_from_argb(a), lstar_from_argb(b))


def readable_tone(argb, bg_argb, ratio=4.5):
    pal = TonalPalette.from_argb(argb)
    bg = lstar_from_argb(bg_argb)
    t = js_round(foreground_tone(bg, ratio))
    step = -1 if bg > 50 else 1
    while 0 < t < 100 and ratio_of_argb(pal.tone(t), bg_argb) < ratio:
        t += step
    return to_hex(pal.tone(t))


def contrast_check(seed_hex):
    seed = parse_hex(seed_hex)
    out = []
    for label, bg in (("light", 0xFFFFFFFF), ("dark", 0xFF000000)):
        r = ratio_of_argb(seed, bg)
        if r < 4.5:
            out.append({"on": label, "color": seed_hex.upper(), "ratio": math.floor(r * 100) / 100, "suggest": readable_tone(seed, bg)})
    return out


def theme(theme_spec):
    p = theme_spec.get("primary")
    if not p:
        return None
    kw = {}
    for k in ("secondary", "tertiary"):
        if theme_spec.get(k):
            kw[k] = parse_hex(theme_spec[k])
    seed = parse_hex(p)
    light, dark = Scheme(seed, False, **kw), Scheme(seed, True, **kw)
    warn = []
    for k in ("primary", "secondary", "tertiary"):
        if theme_spec.get(k):
            for w in contrast_check(theme_spec[k]):
                w["role"] = k
                warn.append(w)
    for sch, mode in ((light, "light"), (dark, "dark")):
        for fg, bg in (("onPrimary", "primary"), ("onSecondary", "secondary"), ("onTertiary", "tertiary"),
                       ("onSurface", "surface"), ("onPrimaryContainer", "primaryContainer")):
            r = ratio_of_tones(sch.tone(fg), sch.tone(bg))
            if r < 4.5:
                warn.append({"pair": f"{fg}/{bg}", "mode": mode, "ratio": round(r, 2)})
    return {"light": light.all(), "dark": dark.all(), "warnings": warn}


PRESETS = [
    ("Ocean", "#1565C0"), ("Forest", "#2E7D32"), ("Sunset", "#E65100"), ("Berry", "#AD1457"),
    ("Violet", "#6750A4"), ("Teal", "#00897B"), ("Cocoa", "#795548"), ("Slate", "#546E7A"),
    ("Coral", "#FF7043"), ("Gold", "#F9A825"),
]
