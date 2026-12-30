"""Text-only lookup by artist and song title. Never accepts audio or a provider URL."""
import json
import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class LookupUnavailable(Exception):
    pass


_gate = threading.Lock()
_next = 0.0


def fetch(query):
    global _next
    with _gate:
        delay = _next - time.monotonic()
        if delay > 3:
            raise LookupUnavailable('Limit zapytań LRCLIB. Spróbuj ponownie za chwilę.')
        if delay > 0:
            time.sleep(delay)
        _next = time.monotonic() + 1.4
    request = Request('https://lrclib.net/api/search?' + urlencode(query),
                      headers={'User-Agent':'RUDE-Karaoke/1.0 (Windows desktop app)', 'Accept':'application/json'})
    try:
        with urlopen(request, timeout=8) as response:
            rows = json.loads(response.read(3_000_000))
            if not isinstance(rows, list):
                raise ValueError('bad response')
            return rows
    except HTTPError as error:
        if error.code == 429:
            wait = error.headers.get('Retry-After', '60')
            with _gate:
                _next = time.monotonic() + (min(300, int(wait)) if wait.isdecimal() else 60)
            raise LookupUnavailable('Limit zapytań LRCLIB. Spróbuj ponownie za chwilę.') from error
        if error.code == 404:
            return []
        raise LookupUnavailable('LRCLIB nie odpowiada. Spróbuj ponownie.') from error
    except (OSError, ValueError, HTTPException) as error:
        raise LookupUnavailable('Nie można połączyć się z LRCLIB. Sprawdź połączenie.') from error


def key(value):
    decomposed = unicodedata.normalize('NFKD', value.casefold().replace('ł','l'))
    return ''.join(ch for ch in decomposed if ch.isalnum())


def core_title(title):
    title = re.sub(r'\s*[\[(](?:feat\.?|ft\.?|prod\.?)\s+[^)\]]+[\])]', '', title, flags=re.I)
    title = re.sub(r'\s*(?:[-–—]|\()\s*(?:\d{4}\s*)?remaster(?:ed)?(?:\s*\d{4})?\)?\s*$', '', title, flags=re.I)
    return key(title)


def artists(value):
    return [key(part) for part in re.split(r'\s+(?:x|&|feat\.?|ft\.?|and|vs\.?)\s+|[,;]',value,flags=re.I)
            if key(part)]


def plain_text(record):
    plain = record.get('plainLyrics')
    source = plain if isinstance(plain,str) and plain.strip() else record.get('syncedLyrics')
    if not isinstance(source,str) or len(source) > 50000:
        return ''
    lines = []
    for line in source.splitlines():
        line = re.sub(r'\[\d+:\d+(?:[.:]\d+)?\]|<\d+:\d+(?:[.:]\d+)?>', '', line).strip()
        if not line or re.fullmatch(r'\[.*?\]|♪+|♫+',line):
            continue
        lines.append(line)
    return '\n'.join(lines) if len(lines) >= 2 else ''


@lru_cache(maxsize=128)
def records(artist, title, window):
    query = {'track_name':title}
    if artist:
        query['artist_name'] = artist
    rows = fetch(query)
    if not rows and artist:
        # A playlist may list collaborators differently than the provider.
        first = re.split(r'\s+(?:x|&|feat\.?|ft\.?|i|and|vs\.?)\s+|[,;]', artist, flags=re.I)[0].strip()
        if first and first != artist:
            rows = fetch({'track_name':title, 'artist_name':first})
        else:
            rows = fetch({'q':artist+' '+title})
    return rows


def lookup(artist, title, duration=None):
    rows = records(artist, title, int(time.monotonic()//900))
    target, singer = core_title(title), key(artist)
    candidates = []
    for row in rows:
        if not isinstance(row,dict) or row.get('instrumental'):
            continue
        name, who = row.get('trackName'), row.get('artistName')
        if not isinstance(name,str) or not isinstance(who,str) or not isinstance(row.get('id'),int):
            continue
        words = plain_text(row)
        if not words:
            continue
        title_score = SequenceMatcher(None,target,core_title(name)).ratio()
        artist_score = SequenceMatcher(None,singer,key(who)).ratio() if singer else 0
        credited = artists(who)
        same = bool(singer) and (artist_score == 1 or (credited and credited[0]==singer)
                                 or (credited and credited==artists(artist)))
        if title_score < .62 or (singer and not same and artist_score < .40):
            continue
        length = row.get('duration')
        seconds = round(length) if isinstance(length,(int,float)) and 0<length<86400 else 0
        gap = abs(seconds-duration) if seconds and duration else None
        match = same and title_score == 1 and (gap is None or gap <= max(9,duration*.06))
        rank = title_score*4 + (1 if same else artist_score)*2 - (min(gap/40,1) if gap is not None else .25)
        candidates.append((match,rank,dict(artist=who,title=name,seconds=seconds,lyrics=words,
                                           source='https://lrclib.net/api/get/'+str(row['id']))))
    found, seen = [], set()
    for match, _, item in sorted(candidates,key=lambda v:v[:2],reverse=True):
        identity = key(item['lyrics'])
        if identity and identity not in seen:
            seen.add(identity)
            found.append((match,item))
    auto = bool(found and found[0][0] and (len(found)==1 or not found[1][0]))
    return dict(auto=auto, choices=[item for _,item in found[:5]])
