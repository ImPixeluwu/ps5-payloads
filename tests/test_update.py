import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import update_payloads as up

ELF = b'\x7fELF payload'
SHA = hashlib.sha256(ELF).hexdigest()
A = 'https://github.com/Alice/Tool'
B = 'https://github.com/bob/tool'


def release(url, tag='v1', names=('tool.elf',), **extra):
    return {'tag_name': tag, 'published_at': '2026-01-02T03:04:05Z', 'assets': [
        {'name': n, 'browser_download_url': f'{url}/releases/download/{tag}/{n}', **extra} for n in names]}


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.previous = Path.cwd()
        self.temporary = tempfile.TemporaryDirectory()
        os.chdir(self.temporary.name)
        Path('sources').mkdir()
        Path('README.md').write_text('top\n<!-- PAYLOADS_START -->\nold\n<!-- PAYLOADS_END -->\nend\n')
        self.releases = {}
        self.fetch = mock.Mock(return_value=ELF)
        # Simulated failures must not show up as real warnings in GitHub Actions.
        for target in (mock.patch.dict(os.environ, {'GITHUB_ACTIONS': ''}),
                       mock.patch.object(up, 'fetch', self.fetch),
                       mock.patch.object(up, 'set_icon'),
                       mock.patch.object(up, 'get_description', return_value='from repo'),
                       mock.patch.object(up, 'get_release', self.release)):
            target.start()
            self.addCleanup(target.stop)

    def tearDown(self):
        os.chdir(self.previous)
        self.temporary.cleanup()

    def release(self, source):
        value = self.releases.get(source['url'])
        if value is None:
            raise OSError('unreachable')
        return value

    def run_update(self, text):
        Path('sources/payloads.toml').write_text(text)
        up.update()
        return json.loads(Path('payloads_v2.json').read_text())['payloads']

    def test_links_to_upstream_with_computed_checksum(self):
        self.releases[A] = release(A)
        entry, = self.run_update(f'["{A}"]\n')
        self.assertEqual(entry['url'], f'{A}/releases/download/v1/tool.elf')
        self.assertEqual(entry['checksum'], SHA)
        self.assertEqual((entry['id'], entry['filename'], entry['description']),
                         ('tool', 'tool_v1.elf', 'from repo'))
        self.assertIn('**Tool**', Path('README.md').read_text())
        self.assertTrue(Path('_site/index.html').exists())
        self.assertTrue(Path('_site/payloads_v2.json').exists())

    def test_failure_keeps_previous_entry_and_removal_drops_it(self):
        self.releases[A] = release(A)
        before = self.run_update(f'["{A}"]\n')
        self.releases.clear()
        self.assertEqual(self.run_update(f'["{A}"]\n["{B}"]\n'), before)
        self.assertEqual(self.run_update(''), [])

    def test_replaced_file_under_same_tag_is_hashed_again(self):
        self.releases[A] = release(A, digest=f'sha256:{SHA}')
        self.run_update(f'["{A}"]\n')
        self.fetch.reset_mock()
        self.run_update(f'["{A}"]\n')
        self.fetch.assert_not_called()
        new = ELF + b'2'
        self.fetch.return_value = new
        self.releases[A] = release(A, digest='sha256:' + hashlib.sha256(new).hexdigest())
        entry, = self.run_update(f'["{A}"]\n')
        self.assertEqual(entry['checksum'], hashlib.sha256(new).hexdigest())

    def test_non_elf_content_is_rejected(self):
        self.releases[A] = release(A)
        self.fetch.return_value = b'<html>'
        self.assertEqual(self.run_update(f'["{A}"]\n'), [])

    def test_pick_asset(self):
        assets = [{'name': n} for n in ('a-ps4.elf', 'a-debug.elf', 'a-prospero.elf', 'a.zip', 'a.bin')]
        self.assertEqual(up.pick_asset(assets)['name'], 'a-prospero.elf')
        self.assertEqual(up.pick_asset(assets, 'debug')['name'], 'a-debug.elf')
        for bad in (lambda: up.pick_asset(assets, 'nothing'), lambda: up.pick_asset(assets[3:])):
            self.assertRaises(up.SourceError, bad)

    def test_same_repo_name_gets_distinct_ids(self):
        self.releases = {A: release(A), B: release(B)}
        self.assertEqual({p['id'] for p in self.run_update(f'["{A}"]\n["{B}"]\n')}, {'tool', 'tool-bob'})

    def test_invalid_sources_stop_the_run(self):
        for text in ('["not a url"]\n', f'["{A}"]\ntypo = "x"\n', f'["{A}"]\nid = "Bad Id"\n',
                     f'["{A}"]\nasset_pattern = "("\n', f'["{A}"]\nskip = "yes"\n'):
            with self.assertRaises(SystemExit):
                self.run_update(text)

    def test_lists_merge_under_own_entries_and_survive_outages(self):
        self.releases = {A: release(A), B: release(B)}
        Path('sources/lists.toml').write_text('[other]\nurl = "https://x.test/list.json"\n')
        listing = json.dumps({'payloads': [
            {'name': 'Theirs', 'category': 'Games', 'source': f'{A}/releases'},
            {'name': 'Bob', 'source': f'{B}/releases'}]}).encode()
        self.fetch.side_effect = lambda url, *a: listing if 'x.test' in url else ELF
        own = f'["{A}"]\nname = "Mine"\n'
        names = [p['name'] for p in self.run_update(own)]
        self.assertEqual(names, ['Bob', 'Mine'])

        def offline(url, *a):
            if 'x.test' in url:
                raise OSError('down')
            return ELF
        self.fetch.side_effect = offline
        self.assertEqual([p['name'] for p in self.run_update(own)], names)
        self.assertEqual([p['name'] for p in self.run_update(own + f'["{B}"]\nskip = true\n')], ['Mine'])

    def test_harvest_text_lists(self):
        found = up.harvest('see github:Bob/tool and https://github.com/Alice/Tool/releases '
                           'https://raw.githubusercontent.com/x/y/z')
        self.assertEqual(set(found), {'github.com/bob/tool', 'github.com/alice/tool'})

    def test_page_escapes_upstream_text(self):
        self.releases[A] = release(A)
        self.run_update(f'["{A}"]\ndescription = "<script>x</script>"\n')
        self.assertNotIn('<script>', Path('_site/index.html').read_text())


class ReleaseTests(unittest.TestCase):
    def test_prereleases_pick_the_latest_published_not_the_first_listed(self):
        listed = [{'tag_name': tag, 'draft': draft, 'published_at': at} for tag, draft, at in (
            ('v1-beta.12', True, None),
            ('v1-beta.9', False, '2026-11-29T16:30:00Z'),
            ('v1-beta.8', False, '2026-11-29T12:30:00Z'),
            ('v1-beta.11', False, '2026-11-29T22:50:00Z'),
            ('v1-beta.10', False, '2026-11-29T21:00:00Z'))]
        with mock.patch.object(up, 'api', return_value=listed):
            self.assertEqual(up.get_release({'url': A, 'track_prerelease': True})['tag_name'], 'v1-beta.11')
        with mock.patch.object(up, 'api', return_value=[]):
            self.assertRaises(up.SourceError, up.get_release, {'url': A, 'track_prerelease': True})


if __name__ == '__main__':
    unittest.main()
