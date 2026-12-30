import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, parse_qs, urlencode
from urllib.request import urlopen


YOUTUBE = ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com')
SHORT = ('youtu.be', 'www.youtu.be')


def video_url(value):
    try:
        parts = urlsplit(value if '://' in value else 'https://' + value)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https'):
        return None
    path = parts.path.strip('/')
    if host in SHORT:
        video = path
    elif host in YOUTUBE:
        if path == 'watch':
            video = parse_qs(parts.query).get('v', [''])[0]
        elif path.startswith(('shorts/', 'embed/', 'live/')):
            video = path.split('/', 1)[1]
        else:
            return None
    else:
        return None
    if re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
        return 'https://www.youtube.com/watch?v=' + video
    return None


def playlist_url(value):
    try:
        parts = urlsplit(value if '://' in value else 'https://' + value)
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https') or parts.hostname not in YOUTUBE + SHORT:
        return None
    if not video_url(value) and not (parts.hostname in YOUTUBE and parts.path.strip('/') == 'playlist'):
        return None
    key = parse_qs(parts.query).get('list', [''])[0]
    if re.fullmatch(r'[A-Za-z0-9_-]{2,128}', key):
        return 'https://www.youtube.com/playlist?list=' + key
    return None


def playlist_items(url):
    """Read playlist metadata only. Audio is handled later by the queue."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    options = dict(quiet=True, extract_flat=True, skip_download=True,
                   socket_timeout=15, retries=1, extractor_retries=1)
    try:
        with YoutubeDL(options) as client:
            data = client.extract_info(url, download=False)
            entries = list((data or {}).get('entries') or [])
    except DownloadError as exc:
        raise ValueError('Nie można odczytać playlisty. Sprawdź link, dostępność i połączenie.') from exc
    if not entries:
        raise ValueError('Playlista jest pusta lub niedostępna.')
    return entries


def video_metadata(url):
    # Do not resolve media streams just to label a card.
    address = 'https://www.youtube.com/oembed?' + urlencode({'url': url, 'format': 'json'})
    try:
        with urlopen(address, timeout=6) as response:
            data = json.load(response)
            return data.get('title') or url, data.get('author_name') or ''
    except (OSError, ValueError, AttributeError):
        return url, ''


def preview_links(text, expand=False):
    tracks = {}
    seen_lists = set()
    errors = []
    skipped = duplicates = 0
    for raw in text.split():
        video = video_url(raw)
        playlist = playlist_url(raw)
        if playlist and (expand or not video):
            if playlist in seen_lists:
                duplicates += 1
                continue
            seen_lists.add(playlist)
            try:
                entries = playlist_items(playlist)
            except ValueError as exc:
                errors.append(f'{playlist} — {exc}')
                continue
        elif video:
            entries = [{'id': video[-11:]}]
        else:
            errors.append(f'Niepoprawny link do YouTube — {raw[:160]}')
            continue
        for entry in entries:
            if (not entry or entry.get('availability') in ('private','premium_only','subscriber_only','needs_auth')
                    or entry.get('live_status') in ('is_live','is_upcoming')
                    or entry.get('is_live') or entry.get('is_upcoming')
                    or (entry.get('duration') or 0) > 900
                    or entry.get('title') in ('[Deleted video]', '[Private video]')):
                skipped += 1
                continue
            video_id = entry.get('id') or ''
            if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
                skipped += 1
                continue
            url = 'https://www.youtube.com/watch?v=' + video_id
            if url in tracks:
                duplicates += 1
                continue
            tracks[url] = {'url':url, 'title':entry.get('title'), 'duration':entry.get('duration'),
                           'artist':entry.get('artist') or entry.get('uploader') or entry.get('channel') or ''}
    missing = [item for item in tracks.values() if not item['title']]
    if missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for item, metadata in zip(missing, pool.map(video_metadata, [row['url'] for row in missing])):
                item['title'],item['artist'] = metadata
    return dict(tracks=list(tracks.values()), duplicates=duplicates, skipped=skipped, errors=errors)


def download(url, destination, report):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError

    def progress(event):
        if event['status'] == 'downloading':
            mb = event.get('downloaded_bytes', 0) / 1048576
            report(f'Pobieranie audio z YouTube · {mb:.1f} MB', 0)

    def validate(info, *, incomplete):
        if info.get('is_live') or info.get('is_upcoming'):
            return 'Wybierz zakończone nagranie.'
        if (info.get('duration') or 0) > 900:
            return 'Wybierz nagranie do 15 minut.'
        return None

    options = {
        'format': 'bestaudio/best',
        'outtmpl': str(destination),
        'noplaylist': True,
        'quiet': True,
        'js_runtimes': {'node': {}},
        'socket_timeout': 20,
        'retries': 2,
        'max_filesize': 150 * 1024**2,
        'match_filter': validate,
        'progress_hooks': [progress],
    }
    try:
        with YoutubeDL(options) as client:
            info = client.extract_info(url, download=True)
    except DownloadError as error:
        raise ValueError('YouTube nie udostępnił audio. Sprawdź link i połączenie lub wybierz plik z komputera.') from error
    if not info or not destination.is_file():
        raise ValueError('Wybierz dostępne nagranie do 15 minut i 150 MB, poza transmisją na żywo.')
    return info.get('title') or info['id']
