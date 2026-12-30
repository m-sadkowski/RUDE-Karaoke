"""Local lyrics-to-poster generator. SVG output contains only trusted geometry."""
import hashlib
import logging
import math
import random
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import meme_cover

MODEL = Path(__file__).parent / 'models' / 'covers'
# Bilingual anchors and two pairs of screen-print inks per subject.
THEMES = {
    'heart': ('Love, romance, heartbreak and longing for a kiss', 'Miłość, złamane serce, tęsknię za tobą i za pocałunkiem', 'ff859d e63432 ffad78 ff3957'),
    'city': ('City streets, concrete towers, blocks, neighborhood and money', 'Miasto, ulice, osiedle, bloki, pieniądze, życie w mieście', 'ffda25 f85420 85cdfa 5262ff'),
    'sea': ('Ocean waves, sea, sailing, water and beach', 'Fale oceanu, morze, woda, plaża i statki', '7de8e3 2354fa 83cdff 514af9'),
    'space': ('Moon, night sky, stars and dreams in outer space', 'Księżyc, noc, gwiazdy, kosmos i sny', 'bd9cff 5945f5 77dff8 6463fe'),
    'club': ('Music, a DJ, dancing in the club and a party', 'Muzyka, tańczymy w klubie, impreza, taniec i zabawa', 'd4f436 14b996 ff92f2 a854ee'),
    'storm': ('Thunder, rain, storms, fury, fight and fire', 'Burza, deszcz, błyskawice, gniew, walka i ogień', 'ffc039 ff492b c1a2ff 7033dd'),
    'flower': ('Flowers bloom, spring, garden, summer and nature', 'Kwitną kwiaty, lato, wiosna, przyroda i ogród', 'ffacbd fc541a cbf581 1cb880'),
    'eye': ('Eyes, tears, sadness, loneliness, fear, crying and pain', 'Oczy, łzy, smutek, samotność, strach, płacz i ból', 'a3b4ff 5148f5 7beac2 1874c9'),
    'road': ('A long road, driving a fast car, travel, freedom and escape', 'Daleka droga, samochód, podróż, wolność i ucieczka', 'ffb750 ff4934 97ebff 2083f5'),
    'peak': ('Mountains, the sun rises, hope, strength, victory and success', 'Góry, wschód słońca, nadzieja, siła i zwycięstwo', 'ffd863 ff6b44 adea86 1eb884'),
    'time': ('Time and memories of days gone by, years and childhood', 'Czas, wspomnienia dawnych dni, lata i dzieciństwo', 'ffcd93 ff6940 dba1ff 864aec'),
}


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as rt
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(MODEL / 'tokenizer.json'))
    tok.enable_truncation(max_length=128)
    tok.enable_padding(pad_id=tok.token_to_id('<pad>') or 0)
    options = rt.SessionOptions()
    options.intra_op_num_threads = 3
    model = rt.InferenceSession(str(MODEL / 'model.onnx'), options, providers=['CPUExecutionProvider'])

    def encode(strings):
        batch = tok.encode_batch(strings)
        ids = np.asarray([s.ids for s in batch], dtype=np.int64)
        mask = np.asarray([s.attention_mask for s in batch], dtype=np.int64)
        vectors = model.run(None, {'input_ids': ids, 'attention_mask': mask,
                                   'token_type_ids': np.zeros_like(ids)})[0]
        pooled = (vectors * mask[:, :, None]).sum(axis=1)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-8)

    anchors = encode([s for en, pl, _ in THEMES.values() for s in (en, pl)])
    return encode, anchors.reshape(len(THEMES), 2, -1)


def subject(text):
    words = text.split()
    # Sample the entire song, preserving recurring choruses without overweighting intros.
    parts = [' '.join(words[i:i+38]) for i in range(0, len(words), 38)]
    parts = [parts[i] for i in np.linspace(0, len(parts)-1, min(len(parts), 12), dtype=int)]
    try:
        encode, anchors = encoder()
        scores = (anchors @ encode(parts).T).max(axis=1)
        weights = scores.mean(axis=1) + .4 * scores.max(axis=1)
    except Exception:
        logging.exception('MiniLM unavailable. Run download_models.py. Using keyword artwork.')
        keywords = set(re.findall(r'\w{4,}', text.casefold()))
        weights = [len(keywords.intersection(re.findall(r'\w{4,}', (en+' '+pl).casefold())))
                   for en, pl, _ in THEMES.values()]
        if not any(weights):
            return random.Random(text).choice(list(THEMES))
    return list(THEMES)[int(np.argmax(weights))]


def artwork(theme, seed):
    rand = random.Random(seed)
    pick = rand.randint
    palette = THEMES[theme][2].split()
    i = rand.choice([0, 2])
    paper, ink = '#' + palette[i], '#' + palette[i+1]
    black, white = '#131315', '#fff6db'
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">',
           '<defs><pattern id="dot" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(32)">'
           '<circle cx="2" cy="2" r="1.25" fill="#121213"/></pattern></defs>']
    add = svg.append

    def path(d, color=black, attrs=''):
        add(f'<path fill="{color}" d="{d}" {attrs}/>')

    def disk(x, y, radius, color=black):
        add(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')

    def rect(x, y, w, h, color=black):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')

    def star(x, y, r, color):
        path(f'M{x} {y-r} q0 {r} {r} {r} q-{r} 0 -{r} {r} q0 -{r} -{r} -{r} q{r} 0 {r} -{r}', color)

    def rotate(angle):
        add(f'<g transform="rotate({angle} 256 256)">')

    dots = 'url(#dot)'
    rect(0, 0, 512, 512, paper)
    rotate(pick(-34, 34))
    x, y = pick(160, 340), pick(170, 300)
    disk(x, y, pick(175, 270), ink)
    disk(x+60, y+48, 225, dots)
    if rand.random() < .5:
        for i in range(9):
            rect(-128, 180+i*31, 800, i+1, paper)
    else:
        path('M-150 85H650L-150 245Z', white)
        path('M640 380H-90L640 255Z', ink)
    add('</g>')
    if theme in ('city', 'road', 'peak', 'sea'):
        disk(pick(185, 325), 162, pick(92, 136), white)
        for i in range(7):
            rect(0, 181+i*18, 512, 2+i, ink)
    if theme == 'city':
        for side in (-1, 1):
            add(f'<g transform="translate(256 0) scale({side} 1)">')
            for n in range(4):
                x = n*76-36
                y = pick(270, 370)-n*66
                add(f'<g transform="translate({x} {y}) skewY(-21) skewX(9)">')
                rect(0, 0, 91, 430)
                rect(0, 0, 16, 430, ink)
                rect(0, 0, 16, 430, dots)
                for k in range(15):
                    for j in range(3):
                        if rand.random() < .72:
                            rect(24+20*j, 13+27*k, 13, 12, rand.choice([white, paper, ink]))
                add('</g>')
            add('</g>')
    elif theme in ('road', 'peak'):
        for j, color in enumerate([ink, black]):
            ridge = [(x, pick(132, 268)+j*46+int(74*math.cos((x-256)/80))) for x in range(-40, 590, 60)]
            path('M-40 550 L'+' '.join(f'{x} {y}' for x, y in ridge)+' V550Z', color)
            for x, y in ridge:
                path(f'M{x} {y} l-57 118 18 -14 -18 98Z', dots if j == 0 else ink)
        if theme == 'road':
            path('M256 310L450 520H34Z', paper)
            path('M256 310L405 520H89Z')
            path('M256 325L266 520H240Z', white)
            for i in range(4):
                rect(230, 339+i*i*14, 50, 5+3*i)
    elif theme == 'sea':
        for k in range(6):
            y = 110+61*k
            x = pick(-170, -10)
            d = f'M{x} {y+110} q122 -8 181 -79 t148 7 q-62 -15 -63 33 q0 70 245 6 L560 545H-200Z'
            for shift, color in [(0, white), (9, black), (24, ink), (28, dots)]:
                path(d, color, f'transform="translate(0 {shift})"')
    else:
        rotate(pick(-22, 22))
        if theme == 'heart':
            heart = 'M256 460C223 409 32 306 46 171C56 67 183 32 256 140C336 27 473 78 466 187C457 300 308 398 256 460Z'
            path(heart, white, 'transform="translate(-10 -8)"')
            path(heart)
            path('M238 93L202 249L273 218L229 380L349 173L269 195L297 82Z', paper)
            path('M83 196Q112 90 193 122Q137 122 83 196Z', white)
        elif theme == 'space':
            disk(256, 256, 172)
            disk(287, 224, 135, paper)
            disk(265, 238, 141, dots)
            path('M-4 351Q258 318 516 161Q391 323 -4 351Z', black, 'stroke="#fff6db" stroke-width="9"')
        elif theme == 'club':
            disk(256, 256, 211)
            for n in range(85, 207, 10):
                add(f'<circle cx="256" cy="256" r="{n}" fill="none" stroke="{paper}" opacity=".28"/>')
            path('M256 256L81 170Q110 111 172 76Z M256 256L431 342Q402 401 340 436Z', dots, 'stroke="#fff6db" stroke-width="3"')
            disk(256, 256, 83, ink)
            disk(256, 256, 56, white)
            disk(256, 256, 13)
        elif theme == 'eye':
            path('M18 256Q245 -38 494 256Q256 525 18 256Z')
            path('M47 256Q254 45 465 256Q254 438 47 256Z', white)
            disk(256, 250, 96, ink)
            disk(256, 250, 94, dots)
            disk(256, 250, 60)
            disk(289, 222, 23, white)
            path('M282 371Q351 467 282 474Q214 467 282 371Z')
            for i in range(-3, 4):
                path('M246 141L256 39L266 141Z', black, f'transform="rotate({i*20} 256 300)"')
        elif theme == 'flower':
            count = pick(7, 11)
            for i in range(count):
                add(f'<ellipse cx="256" cy="143" rx="50" ry="104" fill="{black}" transform="rotate({360*i/count} 256 256)"/>')
            disk(256, 256, 78, white)
            disk(256, 256, 69, dots)
            disk(256, 256, 39, ink)
        elif theme == 'time':
            disk(256, 256, 199)
            disk(256, 256, 177, white)
            disk(256, 256, 141, paper)
            for i in range(12):
                path('M248 88h16v33h-16Z', black, f'transform="rotate({i*30} 256 256)"')
            path('M243 270V103H264V242L375 300L362 323Z')
            disk(256, 256, 23)
        else:
            bolt = 'M237 33H402L280 208L443 178L100 493L218 286L76 317Z'
            path(bolt, white, 'transform="translate(-16 -10)"')
            path(bolt)
        add('</g>')
    for x, y in [(pick(36, 124), pick(45, 98)), (pick(370, 460), pick(372, 465)), (436, 83)]:
        star(x, y, pick(21, 54), rand.choice([white, black]))
    add('</svg>')
    return ''.join(svg), [paper, ink]


def make_cover(folder, text, variant=0, report=None, *, retry=False, prepared=None):
    if meme_cover.available():
        try:
            return meme_cover.generate(folder, text, variant, report, prepared=prepared)
        except Exception as exc:
            logging.warning('Błąd okładki AI (%s)', type(exc).__name__)
            if retry:
                raise ValueError('Nie udało się wygenerować zdjęcia. Sprawdź modele i wolną pamięć GPU.') from exc
    elif retry:
        raise ValueError('Brak generatora zdjęć. Uruchom download_models.py i spróbuj ponownie.')
    # A missing model or failed render must not discard a completed audio import.
    theme = subject(text)
    seed = hashlib.sha256(f'{variant} {text}'.encode()).digest()
    image, palette = artwork(theme, seed)
    target = folder / 'cover.svg'
    pending = target.with_suffix('.tmp')
    pending.write_text(image, encoding='utf8')
    pending.replace(target)
    return dict(palette=palette, cover=variant+1, coverStyle='poster')
