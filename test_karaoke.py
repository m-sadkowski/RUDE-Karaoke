"""Run with python -m unittest. No server, personal library or network required."""
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import covers
import karaoke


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

        with patch.object(karaoke, 'separate', separate), patch.object(karaoke, 'synchronize',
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
            self.assertEqual(self.client.post(path, headers=self.headers).json['cover'], 2)
            with self.client.get(path) as after:
                self.assertNotEqual(before, after.data)
            self.assertEqual((folder/'original.mp3').read_bytes(), b'test')
            self.assertEqual(json.loads((folder/'track.json').read_text('utf8'))['notes'], [[0,60]])

    def test_all_art_is_valid_svg(self):
        for theme in covers.THEMES:
            svg, palette = covers.artwork(theme, b'example')
            self.assertEqual(ElementTree.fromstring(svg).attrib['width'], '512')
            self.assertEqual(len(palette), 2)
            self.assertEqual(covers.artwork(theme, b'example')[0], svg)
