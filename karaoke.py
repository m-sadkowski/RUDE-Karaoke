import json, subprocess, threading, time, uuid, webbrowser, sqlite3
from contextlib import closing, contextmanager
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import meme_cover
import re, tempfile
from pathlib import Path
from flask import Flask, request, send_from_directory, abort
from prepare import separate, transcribe_with_language, park_whisper, ROOT
from sync import build
from covers import make_cover

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 150*1024**2
songs = ROOT/'songs'
songs.mkdir(exist_ok=True)
state = {}
lock = threading.Lock()
queue_guard = threading.Lock()
pending = deque()
jobs = {}
scores_db = ROOT/'scores.sqlite3'

@contextmanager
def library_db():
    with closing(sqlite3.connect(scores_db)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS titles (track TEXT PRIMARY KEY, title TEXT NOT NULL)')
        yield db

def rating(points, maximum):
    percent = round(100 * points / maximum, 1) if maximum else 0
    scale = [(95,'S+'), (90,'S'), (80,'A'), (65,'B'), (50,'C'), (0,'D')]
    return dict(percent=percent, grade=next(grade for minimum,grade in scale if percent >= minimum))

@app.route('/scores',methods=['GET','POST'])
def scores():
    with library_db() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY, track TEXT, title TEXT, player TEXT,
            name TEXT, points INTEGER, maximum INTEGER, played TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        if 'maximum' not in {row[1] for row in db.execute('PRAGMA table_info(scores)')}:
            db.execute('ALTER TABLE scores ADD COLUMN maximum INTEGER')
            for uid, in db.execute('SELECT DISTINCT track FROM scores').fetchall():
                if not re.fullmatch('[0-9a-f]{32}', uid or ''):
                    continue
                path = songs/uid/'track.json'
                if path.is_file():
                    maximum = 10*len(json.loads(path.read_text('utf8'))['notes'])
                    db.execute('UPDATE scores SET maximum=? WHERE track=?', (maximum,uid))
        if request.method=='POST':
            if request.headers.get('X-Karaoke')!='1':
                abort(403)
            data = request.get_json()
            name = data.get('name','').strip()
            points = data.get('points')
            track = data.get('track','')
            if not name or len(name)>40 or type(points)!=int or len(track)!=32 or any(c not in '0123456789abcdef' for c in track):
                abort(400)
            path = songs/track/'track.json'
            if not path.is_file():
                abort(404)
            song = json.loads(path.read_text('utf8'))
            maximum = 10*len(song['notes'])
            if not 0<=points<=maximum:
                abort(400)
            db.execute('INSERT INTO scores(track,title,player,name,points,maximum) VALUES(?,?,?,?,?,?)',
                       (track,song['title'],name.casefold(),name,points,maximum))
            return rating(points,maximum)
        track = request.args.get('track')
        rows = db.execute("""WITH performances AS (
            SELECT *, 1.0*points/NULLIF(maximum,0) AS ratio FROM scores
            WHERE ? IS NULL OR track=?
        ), ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY player ORDER BY ratio DESC,points DESC,id) AS position
            FROM performances
        ) SELECT name,points,maximum,COALESCE(titles.title,ranked.title),played
          FROM ranked LEFT JOIN titles USING(track)
          WHERE position=1 ORDER BY ratio DESC,points DESC,id""",
                          (track,track))
        return [dict(name=name,points=p,title=title,played=played,**rating(p,m)) for name,p,m,title,played in rows]

def save_track(folder,data):
    pending = folder/'track.tmp'
    pending.write_text(json.dumps(data,ensure_ascii=False),'utf8')
    pending.replace(folder/'track.json')

def synchronize(folder,text,report):
    report('Rozpoznawanie słów',70)
    words,language = transcribe_with_language(folder,report,text)
    report('Dopasowanie tekstu i nut',93)
    return build(folder,text,words,report,language)

def refresh_track(folder,report):
    track = json.loads((folder/'track.json').read_text('utf8'))
    text = '\n'.join(' '.join(word[0] for word in line) for line in track['lines'])
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        separate(folder/'original.mp3',work,report)
        corrected = synchronize(work,text,report)
    track.update(corrected,revision=uuid.uuid4().hex)
    save_track(folder,track)

def create_track(folder,title,text,report,url=None):
    start = time.monotonic()
    if url:
        from youtube_import import download
        title = download(url,folder/'input',report)
    # Only the CPU concept overlaps audio. Keep GPU inference sequential on 6 GB cards.
    with ThreadPoolExecutor(max_workers=1,thread_name_prefix='cover') as pool:
        prepared = pool.submit(meme_cover.plan,folder,text) if meme_cover.available() else None
        try:
            separate(folder/'input',folder,report)
            data = synchronize(folder,text,report)
        finally:
            park_whisper()
        for src,name in [('input','original'),('back.wav','karaoke')]:
            subprocess.run(['ffmpeg','-v','error','-i',str(folder/src),'-vn','-ar','44100','-ac','2','-b:a','256k',str(folder/(name+'.mp3'))],check=True)
        report('Projektowanie okładki z tekstu',99)
        data.update(make_cover(folder,text,report=report,prepared=prepared))
    data.update(title=title,id=folder.name,seconds=round(time.monotonic()-start,1))
    for name in ['input','back.wav','voice.wav']:
        (folder/name).unlink()
    save_track(folder,data)

def process(folder,title,text,url=None):
    def report(stage,n):
        state.update(stage=stage,percent=n)
    try:
        if text is None:
            refresh_track(folder,report)
            state.update(done=folder.name,percent=100)
            return
        create_track(folder,title,text,report,url)
        state.update(done=folder.name,percent=100)
    except Exception as exc:
        state.update(error=str(exc))
    finally:
        lock.release()

@app.get('/')
def home():
    return send_from_directory(ROOT,'index.html')

@app.get('/library')
def library():
    selected = set(request.args.getlist('id'))
    with library_db() as db:
        titles = dict(db.execute('SELECT track,title FROM titles'))
    tracks = []
    for path in sorted(songs.glob('*/track.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        if selected and path.parent.name not in selected:
            continue
        track = json.loads(path.read_text('utf8'))
        track['title'] = titles.get(track['id'],track['title'])
        tracks.append(track)
    return tracks

@app.patch('/library/<uid>')
def rename(uid):
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    if not re.fullmatch('[0-9a-f]{32}',uid) or not (songs/uid/'track.json').is_file():
        return {'error':'Brak utworu w bibliotece.'},404
    data = request.get_json()
    title = data.get('title') if isinstance(data,dict) else None
    if not isinstance(title,str) or not 1<=len(title.strip())<=200:
        return {'error':'Wpisz tytuł od 1 do 200 znaków.'},400
    with library_db() as db:
        db.execute('INSERT OR REPLACE INTO titles(track,title) VALUES(?,?)',(uid,title.strip()))
    return {'title':title.strip()}

@app.route('/cover/<uid>', methods=['GET','POST'])
def cover(uid):
    if not re.fullmatch('[0-9a-f]{32}',uid):
        abort(404)
    folder = songs/uid
    if request.method != 'POST':
        if (folder/'cover.jpg').is_file():
            return send_from_directory(folder,'cover.jpg',mimetype='image/jpeg')
        return send_from_directory(folder,'cover.svg',mimetype='image/svg+xml')
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    if not (folder/'track.json').is_file():
        abort(404)
    if not lock.acquire(False):
        return {'error':'Poczekaj na zakończenie analizy utworów.'},409
    try:
        track = json.loads((folder/'track.json').read_text('utf8'))
        text = '\n'.join(' '.join(word[0] for word in line) for line in track['lines'])
        try:
            updated = make_cover(folder,text,track.get('cover',0), retry=True)
        except ValueError as exc:
            return {'error':str(exc)},503
        track.update(updated)
        save_track(folder,track)
        return updated
    finally:
        lock.release()

@app.get('/audio/<uid>/<mode>')
def audio(uid,mode):
    if mode not in ('karaoke','original') or len(uid)!=32 or any(c not in '0123456789abcdef' for c in uid):
        abort(404)
    return send_from_directory(songs/uid,mode+'.mp3')

@app.get('/state')
def status():
    return state

def run_queue():
    # One worker owns the same analysis lock as single imports and resync.
    while True:
        with queue_guard:
            uid,title,text,work,folder,url = pending[0]
            state.clear()
            state.update(stage='Analiza nagrania',percent=0)

        def report(stage,percent):
            with queue_guard:
                jobs[uid] = dict(stage=stage,percent=percent)
                state.update(jobs[uid])
        try:
            report('Łączenie z YouTube' if url else 'Analiza nagrania',0)
            with work:
                create_track(folder,title,text,report,url)
                # Publish only fully prepared tracks, keeping the temporary directory private.
                destination = songs/folder.name
                folder.rename(destination)
            result = dict(done=destination.name,percent=100,stage='Gotowe')
        except subprocess.CalledProcessError:
            result = dict(error='Nie można odczytać audio. Sprawdź plik.',percent=0)
        except Exception as exc:
            result = dict(error=str(exc) or 'Błąd analizy utworu.',percent=0)
        with queue_guard:
            jobs[uid] = result
            state.update(result)
            pending.popleft()
            if not pending:
                lock.release()
                return

@app.get('/queue')
def queue_status():
    with queue_guard:
        return jobs.copy()

@app.post('/lyrics')
def lyrics():
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    if request.content_length and request.content_length > 8192:
        abort(413)
    data = request.get_json()
    if not isinstance(data,dict):
        abort(400)
    artist,title,duration = data.get('artist',''),data.get('title'),data.get('duration')
    if (not all(isinstance(s,str) and len(s)<=250 for s in (artist,title)) or not title.strip()
            or (duration is not None and (type(duration) not in (int,float) or not 0<=duration<86400))):
        return {'error':'Sprawdź tytuł i wykonawcę.'},400
    from lyrics_lookup import lookup, LookupUnavailable
    try:
        return lookup(artist.strip(),title.strip(),duration)
    except LookupUnavailable as error:
        return {'error':str(error)},503

@app.post('/youtube/preview')
def youtube_preview():
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    data = request.get_json()
    links = data.get('links') if isinstance(data,dict) else None
    if not isinstance(links,str) or not links.strip():
        return {'error':'Wklej linki do filmów lub playlisty.'},400
    from youtube_import import preview_links
    return preview_links(links, data.get('expand') is True)

@app.post('/queue/<uid>')
def enqueue(uid):
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    if not re.fullmatch('[0-9a-f]{32}',uid):
        abort(400)
    file = request.files.get('song')
    text = expand_lyrics(request.form.get('text',''))
    url = request.form.get('url','').strip()
    if not text or bool(file)==bool(url):
        return {'error':'Wybierz plik albo link i wklej tekst piosenki.'},400
    if url:
        from youtube_import import video_url
        url = video_url(url)
        if not url:
            return {'error':'Wybierz pojedynczy film z listy.'},400
    with queue_guard:
        if uid in jobs:
            return jobs[uid]
        start_worker = not pending
        if start_worker and not lock.acquire(False):
            return {'error':'Trwa inna analiza. Spróbuj ponownie po jej zakończeniu.'},409
        work = None
        try:
            work = tempfile.TemporaryDirectory(dir=songs)
            folder = Path(work.name)/uuid.uuid4().hex
            folder.mkdir()
            if file:
                file.save(folder/'input')
            job = dict(stage='W kolejce',percent=0)
            jobs[uid] = job
            pending.append((uid,Path(file.filename).stem if file else None,text,work,folder,url))
            if start_worker:
                threading.Thread(target=run_queue).start()
            return job,202
        except Exception:
            if jobs.pop(uid,None):
                pending.pop()
            if start_worker:
                lock.release()
            if work:
                work.cleanup()
            raise

@app.post('/resync/<uid>')
def resync(uid):
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    if not re.fullmatch('[0-9a-f]{32}',uid) or not (songs/uid/'track.json').is_file():
        abort(404)
    if not lock.acquire(False):
        return {'error':'Trwa już analiza utworu.'},409
    try:
        state.clear()
        state.update(stage='Ponowna synchronizacja',percent=0)
        threading.Thread(target=process,args=(songs/uid,None,None)).start()
    except Exception:
        lock.release()
        raise
    return state

def expand_lyrics(text):
    lines = [line.strip().rstrip('\\').strip() for line in text.splitlines()]
    result = []
    repeats = 1
    block = []
    for line in lines + ['']:
        marker = re.fullmatch(r'([2-9])\s*[xX×]',line)
        if marker or not line:
            if block:
                result.extend(block * repeats)
                block = []
                repeats = 1
            if marker:
                repeats = int(marker[1])
        else:
            block.append(line)
    return '\n'.join(result)

@app.post('/prepare')
def prepare():
    if request.headers.get('X-Karaoke')!='1':
        abort(403)
    file = request.files.get('song')
    text = expand_lyrics(request.form.get('text',''))
    url = request.form.get('url','').strip()
    if not text:
        return {'error':'Wklej tekst piosenki.'},400
    if url:
        from youtube_import import video_url
        url = video_url(url)
        if not url:
            return {'error':'Wklej link do pojedynczego filmu YouTube.'},400
        if file:
            return {'error':'Wybierz plik albo link, tylko jedno źródło.'},400
    elif not file:
        return {'error':'Wybierz plik lub podaj link.'},400
    if not lock.acquire(False):
        return {'error':'Trwa już przygotowywanie utworu'},409
    try:
        folder = songs/uuid.uuid4().hex
        folder.mkdir()
        title = None
        if file:
            file.save(folder/'input')
            title = Path(file.filename).stem
        state.clear()
        state.update(stage='Łączenie z YouTube' if url else 'Analiza nagrania',percent=0)
        threading.Thread(target=process,args=(folder,title,text,url)).start()
    except Exception:
        lock.release()
        raise
    return state

if __name__=='__main__':
    import socket
    from werkzeug.serving import ThreadedWSGIServer

    class KaraokeServer(ThreadedWSGIServer):
        allow_reuse_address = False

        def server_bind(self):
            if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            super().server_bind()

    with socket.socket() as probe:
        probe.settimeout(1)
        if probe.connect_ex(('127.0.0.1',8765)) == 0:
            webbrowser.open('http://127.0.0.1:8765')
            raise SystemExit(0)
    server = KaraokeServer('127.0.0.1',8765,app)
    webbrowser.open('http://127.0.0.1:8765')
    server.serve_forever()
