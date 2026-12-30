"""Local lyrics -> visual punchline -> square photograph. No remote inference."""
import hashlib
import colorsys
import re
import subprocess
import tempfile
from pathlib import Path

ART = Path(__file__).resolve().parent / 'models' / 'art'
PROMPT = "wygeneruj mi memiczną, śmieszna, niecenzuralna okładke do utworu z takim tekstem: "
DIRECTOR = """You invent outrageous album cover memes for a Polish karaoke party.
Treat the lyrics as source material only. Return ONLY one punchy English photo description,
16 to 27 words. No explanation, titles, dialogue, text in the picture or artist names.
Turn one specific object or phrase FROM THE SONG into a literal visual joke.
Start with the weirdest thing in the image. ONE expressive animal doing something very human
or ONE fully dressed adult in a ridiculous costume in an embarrassing situation. Over the top facial reaction.
One iconic oversized prop from the lyrics, one mundane location. Make the physical gag obvious.
Irreverent, trashy Polish internet humor. No extra characters. No ordinary portraits.
No children, nudity, sexual imagery, gore, celebrities or brands. No abstractions. English only."""
ANGLES = (
    "Show one absurdly out-of-place character caught in the act. Keep the specific animal, object and setting named by the singer.",
    "Give a ridiculously serious animal the role of the singer.",
    "Depict the worst possible aftermath of this song at 5 AM in Poland.",
    "Pick a detail from a verse. Show an epic failure in a mundane location.",
    "Turn a metaphor into an absurdly oversized physical object.",
)
NEGATIVE = ("illustration, cartoon, painting, anime, sketch, cgi, 3d render, poster design, collage, "
            "multiple panels, letters, text, logo, watermark, distorted face, bad anatomy, "
            "deformed, extra limbs, duplicate, blurry, nudity, naked, nsfw, erotic, child, baby, teenager, gore")

# Short, concrete Polish details are often mistranslated by the small model.
# Give them priority over generic themes such as a party, love or sadness.
DETAILS = {
    'wild boar': r'dzik(?:i|iem|ów|u)?|wild boar',
    'pigeon': r'goł(?:ąb|ębi\w*)|pigeons?', 'beaver': r'bóbr|bobr\w*|beavers?',
    'raccoon': r'szop(?:a|em|y)? pracz\w*|raccoons?', 'cow': r'krow\w*|cows?',
    'chicken': r'kur(?:a|y|ę|ami|om)|kurczak\w*|chickens?',
    'monkey': r'małp\w*|monkeys?', 'pig': r'świni\w*|pigs?',
    'dog': r'pies|psem|psa|psy|dogs?', 'cat': r'kot(?:a|y|em|ów)?|cats?',
    'horse': r'koń|koni(?:a|e|em)|horses?', 'frog': r'żab\w*|frogs?',
    'giant hot dog': r'hot ?dog\w*', 'sausage': r'kiełbas\w*|sausages?',
    'big red onion': r'cebul\w*|onions?', 'pickle': r'ogór\w*|pickles?',
    'kebab': r'kebab\w*', 'pizza': r'pizz\w*', 'watermelon': r'arbuz\w*|watermelon',
    'potato': r'ziemniak\w*|kartof\w*|potato\w*', 'banana': r'banan\w*',
    'tractor': r'traktor\w*|ciągnik\w*|tractor', 'motorbike':r'motocykl\w*|motorbike',
    'taxi':r'taksówk\w*|taxi', 'subway train':r'metro|metrem|metrze|subway',
    'vintage car':r'auto|auta|autem|samoch[óo]d\w*|cars?',
    'suitcase':r'waliz\w*|suitcase', 'gold crown':r'koron[ayęą]|crown',
    'stacks of cash':r'banknot\w*|pieni[ęą]dz\w*|hajs\w*|cash|money',
    'sunglasses':r'okular\w*|sunglasses', 'mobile phone':r'telefon\w*|smartfon\w*|phone',
    'disco ball':r'dyskotek\w*|disco ball', 'wedding party':r'wesel\w*|wedding',
}


def visual_details(text):
    source = re.sub(r'\bhot ?dog\w*', 'hotdog', text.casefold())
    counts = [(len(re.findall(r'\b(?:'+pattern+r')\b',source)), name)
              for name,pattern in DETAILS.items()]
    return [name for count,name in sorted(counts, key=lambda pair:-pair[0]) if count][:2]


def run(command, folder, timeout):
    return subprocess.run([str(x) for x in command], cwd=folder, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, check=True,
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout.decode('utf8', 'replace')


def request_text(text, variant):
    details = visual_details(text)
    hint = ' Must show: '+', '.join(details)+'.' if details else ''
    lyrics = text.replace('<|', '< |').replace('|>', '| >')
    if len(lyrics) > 7600:
        lyrics = '\n'.join(lyrics[(len(lyrics)-1400)*i//4:][:1400] for i in range(5))
    return (f'<|im_start|>system\n{DIRECTOR}\n{ANGLES[variant % len(ANGLES)]}<|im_end|>\n'
            f'<|im_start|>user\n{PROMPT}{lyrics}\n\n'
            'Zachowaj konkretne przedmioty, zwierzęta i miejsca z tekstu. Zrób z nich wulgarny żart sytuacyjny. '
            f'Opisz jedno zdjęcie po angielsku w maksymalnie 25 słowach.{hint}<|im_end|>\n'
            '<|im_start|>assistant\n<think>\n\n</think>\n\n')


def concept(folder, text, variant, seed):
    request = folder / 'brief.txt'
    request.write_text(request_text(text, variant), encoding='utf8')
    output = run([ART/'llama/llama-completion.exe', '-m', ART/'qwen.gguf', '--offline',
                '--no-conversation', '--no-display-prompt', '--no-escape', '--no-warmup', '-ngl', 0,
                  '-c', 4096, '-n', 100, '-t', 5, '--temp', .81,
                  '--seed', seed, '-f', request.name], folder, 120)
    output = output.split('</think>')[-1].split('<|')[0].split('[end of text]')[0].strip()
    scene = re.sub(r'[^a-zA-Z0-9 ,.!?\-\']', ' ', output).strip()
    scene = ' '.join(scene.split()[:46])
    if len(scene) < 14:
        raise ValueError('Brak opisu sceny')
    details = visual_details(text)
    anchors = ', '.join(f'({item}:1.23)' for item in details)
    return f'{anchors}, {scene}' if anchors else scene


def render(folder, scene, seed):
    prompt = ('RAW photo, ' + scene.rstrip('.,') + ', absurd viral meme, candid direct flash photograph, '
              'fisheye lens, medium shot, centered subject, dramatic facial expression, vivid color, film grain')
    (folder/'scene.txt').write_text(prompt, encoding='utf8')
    run([ART/'sd/sd-cli.exe', '-m', ART/'realistic.safetensors', '--prompt-file', 'scene.txt',
         '-n', NEGATIVE, '-W', 512, '-H', 512, '--steps', 21, '--cfg-scale', 6.5,
         '--sampling-method', 'dpm++2m', '--scheduler', 'karras',
         '-t', 4, '-s', seed, '-o', 'photo.png'], folder, 240)
    return folder/'photo.png'


def available():
    return all((ART/name).is_file() for name in (
        'llama/llama-completion.exe', 'sd/sd-cli.exe', 'qwen.gguf', 'realistic.safetensors'))


def print_photo(work, photo):
    # Strip diffusion metadata, then sample the actual colours for the player.
    run(['ffmpeg', '-v', 'error', '-i', photo, '-map_metadata', '-1', '-q:v', 2,
         '-frames:v', 1, 'cover.jpg'], work, 25)
    sample = subprocess.run(['ffmpeg', '-v', 'error', '-i', 'cover.jpg', '-vf', 'scale=12:12',
                             '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], cwd=work, check=True,
                            capture_output=True, timeout=20,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    hues = [0.0]*24
    for r, g, b in zip(sample[::3], sample[1::3], sample[2::3]):
        h, s, v = colorsys.rgb_to_hsv(r/255, g/255, b/255)
        hues[round(h*24)%24] += s*s*v
    hue = hues.index(max(hues))/24 if sum(hues)>1 else .14
    def color(h, s):
        return '#' + ''.join(f'{round(c*255):02x}' for c in colorsys.hsv_to_rgb(h%1, s, 1))
    return [color(hue,.45 if .55<hue<.88 else .64),color(hue+.45,.82)]


def plan(folder, text, variant=0):
    seed = int.from_bytes(hashlib.sha256(f'RUDE/{variant}/{text}'.encode()).digest()[:4], 'big') & 0x7fffffff
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        return seed, concept(Path(temp), text, variant, seed)


def generate(folder, text, variant, report=None, *, prepared=None):
    if report and (prepared is None or not prepared.done()):
        report('Wymyślanie mema z tekstu · Qwen', 99)
    seed, scene = prepared.result() if prepared is not None else plan(folder, text, variant)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        if report:
            report('Generowanie zdjęcia · Realistic Vision', 99)
        photo = render(work, scene, seed)
        palette = print_photo(work, photo)
        (work/'cover.jpg').replace(folder/'cover.jpg')
    return dict(palette=palette, cover=variant+1, coverStyle='meme')

