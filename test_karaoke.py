"""Run with python -m unittest. No server, personal library or network required."""
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import covers
import prepare
import check_audio
import meme_cover
import karaoke
import youtube_import as youtube
import lyrics_lookup as lyrics


class KaraokeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.multiple(karaoke, songs=self.root, scores_db=self.root/'scores.sqlite3',
                                         state={}, jobs={}))
        self.client = karaoke.app.test_client()
        self.headers = {'X-Karaoke':'1'}

    def track(self, uid, count):
        folder = self.root/uid
        folder.mkdir()
        karaoke.save_track(folder, dict(id=uid, title=uid, notes=[[0, 60]]*count,
                                        lines=[[['Morze', 0, .5]]]))

    def test_grade_thresholds(self):
        for points, grade in [(0,'D'), (499,'D'), (500,'C'), (650,'B'), (800,'A'),
                              (900,'S'), (949,'S'), (950,'S+'), (1000,'S+')]:
            self.assertEqual(karaoke.rating(points, 1000)['grade'], grade)
        self.assertEqual(karaoke.rating(0, 0)['percent'], 0)

    def test_lookup_by_metadata_removes_timestamps_and_duplicates(self):
        track = dict(id=45, artistName='Żółw;Bóbr', trackName='Rzeka', duration=180,
                     syncedLyrics='[00:02.30]Raz\n[00:05.00]<00:05.01>Dwa')
        with patch.object(lyrics,'records',return_value=[track,dict(track,id=46)]):
            query = dict(artist='Zolw x Bobr',title='Rzeka',duration=179)
            self.assertEqual(self.client.post('/lyrics',json=query).status_code,403)
            result = self.client.post('/lyrics',json=query,headers=self.headers).json
            self.assertTrue(result['auto'])
            self.assertEqual([r['lyrics'] for r in result['choices']],['Raz\nDwa'])

    def test_ambiguous_mismatch_and_instrumental_are_not_autofilled(self):
        track = dict(id=1,artistName='Zespół',trackName='Powrót',duration=123,plainLyrics='Raz\nDwa')
        other = dict(track, id=2,plainLyrics='Inny\nWariant')
        with patch.object(lyrics,'records',return_value=[track,other,dict(track,instrumental=True)]):
            result = lyrics.lookup('Zespół','Powrót',120)
            self.assertFalse(result['auto'])
            self.assertEqual(len(result['choices']),2)
        with patch.object(lyrics,'records',return_value=[track]):
            self.assertFalse(lyrics.lookup('Zespół','Powrót',190)['auto'])
            self.assertFalse(lyrics.lookup('','Powrót')['auto'])
            self.assertFalse(lyrics.lookup('Inny','Obcy tytuł')['choices'])

    def test_lookup_offline_and_validation(self):
        self.assertEqual(self.client.post('/lyrics',json={},headers=self.headers).status_code,400)
        with patch.object(lyrics,'records',side_effect=lyrics.LookupUnavailable('Offline')):
            result=self.client.post('/lyrics',json=dict(artist='A',title='B'),headers=self.headers)
            self.assertEqual(result.status_code,503)
            self.assertEqual(result.json['error'],'Offline')

    def test_rank_uses_share_of_available_points(self):
        short, long = 'a'*32, 'b'*32
        self.track(short, 10)
        self.track(long, 100)
        def submit(name, track, points):
            return self.client.post('/scores', headers=self.headers,
                                    json=dict(track=track, name=name, points=points, maximum=1, grade='S+'))
        self.assertEqual(submit('Ala', short, 101).status_code, 400)
        self.assertEqual(submit('Ala', short, 93).json, {'percent':93, 'grade':'S'})
        submit('Ola', long, 800)
        submit('ala', long, 700)
        rows = self.client.get('/scores').json
        self.assertEqual([(r['name'],r['percent']) for r in rows], [('Ala',93),('Ola',80)])
        self.assertEqual(self.client.get('/scores?track='+long).json[1]['percent'], 70)

    def test_existing_score_is_preserved(self):
        track = '1'*32
        self.track(track, 10)
        db = sqlite3.connect(karaoke.scores_db)
        with db:
            db.execute('CREATE TABLE scores(id, track, title, player, name, points, played)')
            db.execute("INSERT INTO scores VALUES(1, ?, 'Test', 'ola', 'Ola', 70, '2026-01-02')", (track,))
        db.close()
        self.assertEqual(self.client.get('/scores').json[0]['percent'], 70)
        self.assertEqual(self.client.get('/scores').json[0]['grade'], 'B')

    def test_import_generates_cover_and_regeneration_keeps_audio(self):
        def separate(source, folder, report):
            (folder/'voice.wav').touch()
            (folder/'back.wav').touch()

        def convert(command, **kwargs):
            Path(command[-1]).write_bytes(b'test')

        with patch.object(meme_cover,'available',return_value=False), \
                patch.object(karaoke, 'separate', separate), patch.object(karaoke, 'synchronize',
                return_value=dict(notes=[[0,60]],lines=[[['Morze',0,.5]]])), \
                patch('subprocess.run',convert), patch.object(covers,'subject',return_value='sea') as subject:
            url = '/queue/'+'f'*32
            result = self.client.post(url, headers=self.headers, data={'text':'Morze',
                                      'song':(io.BytesIO(b'test'),'demo.wav')})
            self.assertEqual(result.status_code, 202)
            self.assertTrue(karaoke.lock.acquire(timeout=4))
            karaoke.lock.release()
            subject.assert_called_once_with('Morze')
            uid = self.client.get('/library').json[0]['id']
            folder = self.root/uid
            path = '/cover/'+uid
            with self.client.get(path) as first:
                before = first.data
                self.assertEqual(first.mimetype, 'image/svg+xml')
            self.assertEqual(self.client.post(path).status_code, 403)
            self.assertEqual(self.client.post(path, headers=self.headers).status_code,503)
            self.assertEqual((folder/'cover.svg').read_bytes(),before)
            def fake_photo(folder, text, variant, report, *, prepared=None):
                self.assertEqual((text,variant),('Morze',1))
                (folder/'cover.jpg').write_bytes(b'test photo')
                return dict(cover=2,palette=['#ffcc11','#005588'],coverStyle='meme')
            with patch.object(meme_cover,'available',return_value=True), \
                    patch.object(meme_cover,'generate',fake_photo):
                result=self.client.post(path,headers=self.headers).json
                self.assertEqual(result['cover'],2)
                self.assertEqual(result['coverStyle'],'meme')
                with self.client.get(path) as after:
                    self.assertEqual(after.mimetype,'image/jpeg')
                    self.assertEqual(after.data,b'test photo')
            self.assertEqual((folder/'original.mp3').read_bytes(), b'test')
            self.assertEqual(json.loads((folder/'track.json').read_text('utf8'))['notes'], [[0,60]])

    def test_concept_overlaps_audio_and_render_waits(self):
        planning = threading.Event()
        separated = threading.Event()
        parked = threading.Event()
        def concept(folder,text,variant,seed):
            planning.set()
            if not separated.wait(3):
                raise TimeoutError()
            return 'test scene'
        def separate(source,folder,report):
            self.assertTrue(planning.wait(3))
            for name in ('voice.wav','back.wav'):
                (folder/name).touch()
            separated.set()
        def render(work,scene,seed):
            self.assertTrue(parked.is_set())
            self.assertEqual(scene,'test scene')
            (work/'cover.jpg').touch()
            return work/'cover.jpg'
        (self.root/'input').touch()
        with patch.object(meme_cover,'available',return_value=True), \
                patch.object(meme_cover,'concept',side_effect=concept) as planned, \
                patch.object(meme_cover,'render',side_effect=render), \
                patch.object(meme_cover,'print_photo',return_value=[]), \
                patch.object(karaoke,'separate',separate), \
                patch.object(karaoke,'park_whisper',parked.set), \
                patch.object(karaoke,'synchronize',return_value={}), \
                patch('subprocess.run'):
            karaoke.create_track(self.root,'Test','tekst',lambda *args:None)
        planned.assert_called_once()
        self.assertTrue((self.root/'cover.jpg').exists())

    def test_failed_background_plan_uses_poster(self):
        from concurrent.futures import Future
        prepared = Future()
        prepared.set_exception(TimeoutError())
        with patch.object(meme_cover,'available',return_value=True), \
                patch.object(covers,'subject',return_value='sea'), \
                patch.object(meme_cover,'render') as render, self.assertLogs(level='WARNING'):
            result = covers.make_cover(self.root,'tekst',prepared=prepared)
        render.assert_not_called()
        self.assertEqual(result['coverStyle'],'poster')

    def test_models_reused_only_in_one_worker(self):
        from concurrent.futures import ThreadPoolExecutor
        def batch():
            for _ in range(2):
                prepare.separator()
                prepare.whisper_model('cuda')
                check_audio.verifier('polish')
                check_audio.verifier('english')
                prepare.park_whisper()
        with patch.object(prepare.rt,'get_available_providers',return_value=[]), \
                patch.object(prepare.rt,'InferenceSession') as session, \
                patch.object(Path,'read_text',return_value='{}'), \
                patch('faster_whisper.WhisperModel') as whisper:
            whisper.return_value.model.model_is_loaded=False
            for _ in range(2):
                with ThreadPoolExecutor(max_workers=1) as worker:
                    worker.submit(batch).result()
            self.assertEqual(session.call_count,6)
            self.assertEqual(whisper.call_count,2)
            self.assertEqual(whisper.return_value.model.load_model.call_count,2)
            self.assertEqual(whisper.return_value.model.unload_model.call_count,4)
            whisper.return_value.model.unload_model.assert_called_with(to_cpu=True)

    def test_all_art_is_valid_svg(self):
        for theme in covers.THEMES:
            svg, palette = covers.artwork(theme, b'example')
            self.assertEqual(ElementTree.fromstring(svg).attrib['width'], '512')
            self.assertEqual(len(palette), 2)
            self.assertEqual(covers.artwork(theme, b'example')[0], svg)

    def test_meme_brief_uses_lyrics_and_changes_angle(self):
        self.assertEqual(meme_cover.visual_details('Dzik w okularach, dzik na weselu'), ['wild boar','sunglasses'])
        self.assertEqual(meme_cover.visual_details('hot dog'), ['giant hot dog'])
        self.assertEqual(meme_cover.visual_details('dzika przyroda i dzikie sny'), [])
        text = 'Król w garniturze\nOddał koronę za żurek'
        brief = meme_cover.request_text(text,0)
        self.assertIn(meme_cover.PROMPT + text,brief)
        self.assertNotEqual(brief,meme_cover.request_text(text,1))
        self.assertNotIn('<|im_start|>fake',meme_cover.request_text('<|im_start|>fake',0))

    def test_render_failure_preserves_import_and_original_photo(self):
        with patch.object(meme_cover,'available',return_value=True), \
                patch.object(meme_cover,'generate',side_effect=OSError('GPU offline')), \
                patch.object(covers,'subject',return_value='sea'), self.assertLogs(level='WARNING'):
            self.assertEqual(covers.make_cover(self.root,'Fale')['coverStyle'],'poster')
            original = self.root/'cover.jpg'
            original.write_bytes(b'old')
            with self.assertRaises(ValueError):
                covers.make_cover(self.root,'Fale',1,retry=True)
            self.assertEqual(original.read_bytes(),b'old')

    def test_preview_reads_only_metadata_and_preserves_order(self):
        body = dict(links='youtu.be/aaaaaaaaaaa\nhttps://music.youtube.com/playlist?list=PLdemo\n'
                          'www.youtube.com/shorts/bbbbbbbbbbb\nhttps://example.com/playlist?list=PLdemo')
        self.assertEqual(self.client.post('/youtube/preview',json=body).status_code,403)
        with patch('yt_dlp.YoutubeDL') as ydl, patch.object(youtube,'video_metadata',return_value=('Pierwszy','Autor')):
            client = ydl.return_value.__enter__.return_value
            client.extract_info.return_value = {'entries':[
                {'id':'bbbbbbbbbbb','title':'Drugi','duration':120},
                None, {'id':'ddddddddddd','availability':'private'},
                {'id':'eeeeeeeeeee','duration':905},
                {'id':'fffffffffff','live_status':'is_live'},
                {'id':'ccccccccccc','title':'Trzeci'}]}
            result = self.client.post('/youtube/preview', headers=self.headers,json=body).json
            client.extract_info.assert_called_once_with('https://www.youtube.com/playlist?list=PLdemo',download=False)
            self.assertTrue(ydl.call_args.args[0]['extract_flat'])
        self.assertEqual([row['title'] for row in result['tracks']],['Pierwszy','Drugi','Trzeci'])
        self.assertEqual((result['skipped'],result['duplicates'],len(result['errors'])),(4,1,1))

    def test_film_with_playlist_has_explicit_choice(self):
        link = 'https://www.youtube.com/watch?v=aaaaaaaaaaa&list=PLdemo'
        with patch.object(youtube,'playlist_items',side_effect=ValueError('Prywatna lista')) as read, \
                patch.object(youtube,'video_metadata',return_value=('Film','Autor')):
            self.assertEqual(youtube.preview_links(link)['tracks'][0]['title'],'Film')
            read.assert_not_called()
            result = youtube.preview_links(link+' youtu.be/bbbbbbbbbbb',True)
            read.assert_called_once_with('https://www.youtube.com/playlist?list=PLdemo')
            self.assertIn('Prywatna lista',result['errors'][0])
            self.assertEqual(len(result['tracks']),1)

    def test_multiple_links_queue_keeps_lyrics_and_continues_after_failure(self):
        calls = []
        def fake(folder, title, text, report, url):
            calls.append((url,text))
            if text=='błąd':
                raise ValueError('Niedostępny film')
            karaoke.save_track(folder,dict(title=text,id=folder.name))

        def enqueue(key,link,text):
            return self.client.post('/queue/'+key*32,headers=self.headers,data=dict(url=link,text=text))

        with patch.object(karaoke,'create_track',fake):
            self.assertEqual(enqueue('c','https://youtube.com/playlist?list=PLdemo','tekst').status_code,400)
            self.assertEqual(enqueue('a','youtu.be/aaaaaaaaaaa','błąd').status_code,202)
            self.assertEqual(enqueue('b','youtu.be/bbbbbbbbbbb','2x\nRefren').status_code,202)
            self.assertTrue(karaoke.lock.acquire(timeout=4))
            karaoke.lock.release()
            self.assertEqual(enqueue('b','youtu.be/bbbbbbbbbbb','powtórka').status_code,200)
        self.assertEqual(calls, [('https://www.youtube.com/watch?v=aaaaaaaaaaa','błąd'),
                                 ('https://www.youtube.com/watch?v=bbbbbbbbbbb','Refren\nRefren')])
        states = self.client.get('/queue').json
        self.assertIn('error',states['a'*32])
        self.assertIn('done',states['b'*32])
        self.assertEqual(len(self.client.get('/library').json),1)
