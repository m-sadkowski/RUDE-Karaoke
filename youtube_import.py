import re
from urllib.parse import urlsplit, parse_qs


def video_url(value):
    try:
        parts = urlsplit(value if '://' in value else 'https://' + value)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https'):
        return None
    path = parts.path.strip('/')
    if host in ('youtu.be', 'www.youtu.be'):
        video = path
    elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'):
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
