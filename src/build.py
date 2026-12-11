"""Builds the profile README and its images from takramerdesigns.com's type and colours.

Run from the repo root:
  python3 -m venv /tmp/ftv && /tmp/ftv/bin/pip install fonttools brotli uharfbuzz
  /tmp/ftv/bin/python -I src/build.py

Only the hero and the screenshot frames are images. Every other word is README text, because
GitHub's README column runs from 293 to 846 px and text baked into an image shrinks with it.
"""
import base64, io, re, subprocess, tempfile
from pathlib import Path
from xml.sax.saxutils import escape
from fontTools.ttLib import TTFont
from fontTools import subset
import uharfbuzz as hb

SRC = Path(__file__).parent
OUT = SRC.parent / 'assets'
ASSETS = SRC.parent.parent / 'takd/site/src/assets'
# Fonts come from the site checkout, not this repo: Endless is licensed for the site, so this public
# repo carries only the glyph subsets baked into each SVG.
FONT_DIR = SRC.parent.parent / 'takd/site/public/fonts'

# takd/site/src/styles/site.css tokens. Dark values are new: the site has no dark mode.
THEMES = {
    'light': dict(ground='#F6F6F3', ink='#141414', soft='#504E4A', dim='#6D6B67', line='#1414142E'),
    'dark': dict(ground='#1C1C1B', ink='#F6F6F3', soft='#BDBBB6', dim='#9A9893', line='#F6F6F338'),
}
SIGNAL = '#EF5714'
FONTS = {'display': 'Endless-Regular', 'sans': 'Geist-Regular'}


def _load(name):
    t = TTFont(FONT_DIR / f'{name}.woff2')
    buf = io.BytesIO()
    t.flavor = None  # HarfBuzz cannot read woff2; hand it the decoded sfnt
    t.save(buf)
    return t, hb.Font(hb.Face(buf.getvalue()))


TT, HB = {}, {}
for k, v in FONTS.items():
    TT[k], HB[k] = _load(v)
UPM = {k: t['head'].unitsPerEm for k, t in TT.items()}


def width(text, font, size, track=0.0):
    """Shaped width with kerning, as the browser sets it. track is letter-spacing in user units."""
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(HB[font], buf, {'kern': True, 'liga': True})
    return sum(g.x_advance for g in buf.glyph_positions) * size / UPM[font] + track * len(text)


def lsb(ch, font, size):
    """Left side bearing of a glyph, so a line can hang its first letter on the edge."""
    return TT[font]['hmtx'][TT[font].getBestCmap()[ord(ch)]][1] * size / UPM[font]


def endless_track(size, scale):
    # The site's --tr-endless, 0.01em + max(0px, (40px - 1em) * 0.03), worked out at the size the
    # image shows at (size * scale px) and turned back into user units.
    px = size * scale
    return (0.01 * px + max(0.0, (40 - px) * 0.03)) / scale


def font_css(used):
    css = []
    for key, chars in used.items():
        if not chars:
            continue
        opts = subset.Options()
        opts.flavor = 'woff2'
        opts.layout_features = ['kern', 'liga']
        f = TTFont(FONT_DIR / f'{FONTS[key]}.woff2')
        sub = subset.Subsetter(opts)
        sub.populate(text=''.join(sorted(chars)))
        sub.subset(f)
        buf = io.BytesIO()
        f.flavor = 'woff2'
        f.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        css.append(f"@font-face{{font-family:p-{key};src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return ''.join(css)


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.title, self.parts = w, h, title, []
        self.used = {k: set() for k in FONTS}

    def text(self, x, y, s, font, size, fill, anchor='start', track=0.0, spans=None):
        self.used[font].update(s if spans is None else ''.join(t for t, _ in spans))
        ls = f' letter-spacing="{track:.2f}"' if track else ''
        body = escape(s) if spans is None else ''.join(f'<tspan fill="{c}">{escape(t)}</tspan>' for t, c in spans)
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="p-{font}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"{ls}>{body}</text>')

    def frame(self, color):
        # A 1 px hairline at any scale: a 2 px non-scaling stroke on the image edge, whose outer half the
        # image clips, so the inner half lands on whole pixels. Drawn last so nothing covers it.
        self.parts.append(f'<rect width="{self.w}" height="{self.h}" fill="none" stroke="{color}" stroke-width="2" vector-effect="non-scaling-stroke"/>')

    def save(self, name):
        doc = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img">'
               f'<title>{escape(self.title)}</title><style>{font_css(self.used)}</style>{"".join(self.parts)}</svg>')
        (OUT / name).write_text(doc)


def logo(svg, x, y, h, fill):
    shapes = ''.join(re.findall(r'<(?:polygon|path)[^>]*/>', (SRC / 'takd-logo.svg').read_text()))
    svg.parts.append(f'<g transform="translate({x} {y}) scale({h / 227.5:.5f})" fill="{fill}">{shapes}</g>')


# --- Hero -------------------------------------------------------------------------------------------
# The home page's sentence word for word, highlights where the site puts them (index.astro).
# "He turns" is one token: the site binds it with a no-break space.
HERO = [('Thomas is a', 'ink'), ('legally\u00a0blind', 'dim'), ('brand and product designer for ministry, finance and tech.', 'ink'),
        ('He turns complex data and busy info into', 'ink'), ('clear, personal screens', 'dim'),
        ('for real people, then', 'ink'), ('builds them in code', 'dim')]
WORDS = [(w.replace(' ', ' '), c) for run, c in HERO for w in run.split(' ')]

# Two layouts. GitHub's README column (measured 10 December) is the window less 82 px under 768,
# 398-641 px from 768 to 1011, and 578-846 px from 1012. Phone covers windows under 480 (columns
# 293-397); wide covers the rest (398-846). Type shows at size / W of the column: phone 21-29 px,
# wide 20-42 px, so the jump at 480 is 29 to 20, not the 50 to 25 the first cut had.
LAYOUTS = {
    'wide': dict(W=1200, P=56, size=60, scale=0.55),
    'phone': dict(W=800, P=40, size=58, scale=0.42),
}


def balance(words, size, track, max_w):
    """Fewest lines that fit, then the break set with the least raggedness (sum of squared slack),
    the last line included, as text-wrap: balance does. Keeps a stub off the first line."""
    n = len(words)
    w = [[0.0] * (n + 1) for _ in range(n + 1)]
    for i in range(n):
        for j in range(i + 1, n + 1):
            w[i][j] = width(' '.join(x for x, _ in words[i:j]), 'display', size, track) - track
    INF = (10 ** 9, 0.0)
    best = [INF] * (n + 1)  # best[i] = (lines, cost) for words[i:]
    nxt = [n] * (n + 1)
    best[n] = (0, 0.0)
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, n + 1):
            if w[i][j] > max_w:
                break
            lines, cost = best[j]
            cand = (lines + 1, cost + (max_w - w[i][j]) ** 2)
            if cand < best[i]:
                best[i], nxt[i] = cand, j
    out, i = [], 0
    while i < n:
        out.append(words[i:nxt[i]])
        i = nxt[i]
    return out


def hero(theme, layout):
    # The logo and the sentence only. The small labels the first cuts carried shrank to 10 px in
    # GitHub's narrow column; that copy lives in the README text instead.
    t, L = THEMES[theme], LAYOUTS[layout]
    W, P, size = L['W'], L['P'], L['size']
    track = 0.01 * size  # the home sentence (.role) keeps 0.01em at every size, not --tr-endless
    lead = round(size * 1.1)  # the site's 1.1
    lines = balance(WORDS, size, track, W - 2 * P)
    cap = 0.7 * size
    logo_h = 0.6 * size
    top = P + logo_h + lead + cap  # a line of air under the logo, then the first cap height
    last = top + lead * (len(lines) - 1)
    tail = ' '.join(w for w, _ in lines[-1])
    drop = 0.22 * size if set(tail) & set('gjpqy,') else 0  # room for a descender only if the line has one
    H = round(last + drop + P)  # then the same P as the top and side
    svg = Svg(W, H, 'Thomas Kramer, brand and product designer who builds what he designs')
    svg.parts.append(f'<rect width="{W}" height="{H}" fill="{t["ground"]}"/>')
    logo(svg, P, P, logo_h, t['ink'])
    y = top
    for ln in lines:
        spans = []
        for i, (wd, c) in enumerate(ln):  # merge neighbours of one colour so spaces stay inside a run
            piece = ('' if i == 0 else ' ') + wd
            if spans and spans[-1][1] == t[c]:
                spans[-1] = (spans[-1][0] + piece, t[c])
            else:
                spans.append((piece, t[c]))
        full = ''.join(x for x, _ in spans)
        x = P - lsb(full[0], 'display', size)  # hang the side bearing so the stem meets the edge
        svg.text(x, y, full, 'display', size, t['ink'], track=track, spans=spans)
        end = x + width(full, 'display', size, track) - track  # no letter-space after the last letter
        y += lead
    s = 0.146 * size  # the site's point: a signal square 0.146em wide, 0.033em after the last letter
    svg.parts.append(f'<rect x="{end + 0.033 * size:.1f}" y="{last - s:.1f}" width="{s:.1f}" height="{s:.1f}" fill="{SIGNAL}"/>')
    svg.frame(t['line'])
    svg.save(f'hero-{theme}{"-m" if layout == "phone" else ""}.svg')
    return len(lines)


# --- Screenshot frames ------------------------------------------------------------------------------
def jpeg(src, w=1600):
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'x.jpg'
        subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '74', '--resampleWidth', str(w),
                        str(src), '--out', str(out)], check=True, capture_output=True)
        return base64.b64encode(out.read_bytes()).decode()


def shot(theme, slug, title, data):
    # The case study's thumbnail on a mat, so no screen content runs into the frame, with the site's
    # hairline round the whole. The mat is the site's --mat in light and the hero ground in dark.
    W, M = 1600, 64
    IW = W - 2 * M
    IH = round(IW * 2 / 3)
    H = IH + 2 * M
    svg = Svg(W, H, title)
    mat = '#EEECE7' if theme == 'light' else THEMES['dark']['ground']
    svg.parts.append(f'<rect width="{W}" height="{H}" fill="{mat}"/>')
    svg.parts.append(f'<image href="data:image/jpeg;base64,{data}" x="{M}" y="{M}" width="{IW}" height="{IH}" preserveAspectRatio="xMidYMid slice"/>')
    svg.frame(THEMES[theme]['line'])
    svg.save(f'shot-{slug}-{theme}.svg')


# Grace One: the hero still (the case study cover). Nydex: the backtest screen cut from the laptop
# mockup, sidebar and browser bar trimmed so the app fills 3:2.
SHOTS = [('grace-one-church', 'Grace One Church website', ASSETS / 'covers/grace-one-church.jpg'),
         ('underline', 'Underline, briefs on SEC filings', ASSETS / 'thumbs/underline.jpg'),
         ('nydex', 'Nydex trading workstation', SRC / 'nydex-backtest.jpg')]

DARK = '(prefers-color-scheme: dark)'
PHONE = '(max-width: 479px)'


def picture(m):
    # [[file|href|alt]] in README.src.md becomes a link around a <picture>.
    # Source order is set by GitHub's themed-picture script (read from github.com, 10 December): in
    # "auto" it leaves media alone; when a signed-in user forces a theme, it switches every source whose
    # media names prefers-color-scheme: dark to "all" (forced dark) or "not all" (forced light), and the
    # first match wins. So the wide dark source goes first: forced dark then falls back to the wide hero
    # rather than the phone one, and forced light falls through to the light sources.
    f, href, alt = m.group(1).split('|')
    a = lambda v: f'assets/{f}-{v}.svg'
    if (OUT / f'{f}-light-m.svg').exists():
        srcs = (f'<source media="(min-width: 480px) and {DARK}" srcset="{a("dark")}">'
                f'<source media="{PHONE} and {DARK}" srcset="{a("dark-m")}">'
                f'<source media="{PHONE}" srcset="{a("light-m")}">')
    else:
        srcs = f'<source media="{DARK}" srcset="{a("dark")}">'
    return f'<a href="{href}"><picture>{srcs}<img alt="{escape(alt)}" src="{a("light")}" width="100%"></picture></a>'


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob('*.svg'):
        old.unlink()
    n = {}
    for theme in THEMES:
        n = {lay: hero(theme, lay) for lay in LAYOUTS}
    for slug, title, src in SHOTS:
        data = jpeg(src)
        for theme in THEMES:
            shot(theme, slug, title, data)
    readme = re.sub(r'\[\[(.+?)\]\]', picture, (SRC / 'README.src.md').read_text())
    (SRC.parent / 'README.md').write_text(readme)
    print(f'hero lines {n}; wrote {len(list(OUT.glob("*.svg")))} SVGs and README.md')
