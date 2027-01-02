"""Run with python -m unittest tests.test_market from the repository root."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from market import build


class IndustryTest(unittest.TestCase):
    def test_all_icons_are_categorized(self):
        names = {path.stem for path in (build.HERE / 'entries').glob('*.json')}
        categories = json.loads((build.HERE / 'industries.json').read_text(), object_pairs_hook=build.once)
        self.assertEqual(set(categories), names)
        self.assertTrue(all(isinstance(keys, list) and keys for keys in categories.values()))
        self.assertEqual({key for keys in categories.values() for key in keys},
                         {key for group in build.INDUSTRIES.values() for key in group.split()})

    def test_overlapping_industries_and_mascot_filter(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(build, 'HERE', Path(folder)), \
                patch.object(build, 'ROOT', Path(folder)), patch.object(build, 'paper', return_value='#ffffff'):
            sets = Path(folder, 'source', 'sets')
            sets.mkdir(parents=True)
            (sets / '17-software.txt').write_text('@Care|health\nexam|wig|*c 50 50 24 w\n')
            (sets / '16-mascots.txt').write_text('@Assistants|ai\nfox|nod|*c 50 50 30 w\n')
            data = Path(folder, 'industries.json')
            data.write_text('{"exam":["dental","hospital"],"tooth":["dental"],"fox":["ai"]}')
            Path(folder, 'template.html').write_text('<!--INDUSTRIES--><!--TOPICS--><!--CARDS-->')
            entries = [dict(name=n, title=n, author='InkHop', about=n, words=['mascot'],
                            path=f'market/entries/{n}.webp') for n in ('exam', 'tooth', 'fox')]
            page = build.page(entries)
            self.assertIn('<option value="dental">Dental (2)</option>', page)
            self.assertIn('data-w="mascot @latest" data-i="dental hospital"', page)
            self.assertIn('data-w="mascot" data-i="dental"', page)
            self.assertIn('data-w="mascot @latest @mascots" data-i="ai"', page)
            self.assertEqual(page.count('<article '), 3)
            self.assertNotIn('@mascots', build.page(entries[:1]))
            self.assertIn('href="../market/entries/fox.webp" download', page)
            entries[1]['path'] = 'icons/tooth/tooth.webp'
            hosted = build.page(entries, showcase=True)
            for entry in entries:
                self.assertIn('href="https://github.com/varunmoka28/inkhop/blob/main/' + entry['path'] + '"', hosted)
            self.assertNotIn(' download', hosted)
            self.assertEqual(hosted.count('>Copy link</button>'), 3)
            for keys in (['bad/key'], ['ai', 'ai']):
                data.write_text(json.dumps({'fox': keys}))
                with self.subTest(keys=keys), self.assertRaisesRegex(ValueError, 'industry'):
                    build.page(entries)
