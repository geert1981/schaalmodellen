"""Tests voor het importeren van modelpakketten, in tijdelijke mappen; de echte collectie wordt niet gebruikt."""
from email import policy
from email.parser import BytesParser
import io
import json
import os
from pathlib import Path
import stat
import threading
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image

import bijwerken as b
import miniaturen
import modelpakket
import server
import test_inventaris as base

PACKAGE_ID = '7e84c0d0-cb90-4b79-8ac6-5a3f2a94f143'


def image(fmt='JPEG', size=(64, 48), colour=(200, 30, 30)):
    buffer = io.BytesIO()
    Image.new('RGB', size, colour).save(buffer, fmt)
    return buffer.getvalue()


def package(**changes):
    result = {
        'format': 'schaalmodellen-modelpakket', 'schema_version': 1, 'package_id': PACKAGE_ID,
        'model': {'merk': 'Alfa Romeo', 'model_uitvoering': 'Giulia Sprint GT', 'bouwjaar': '1963', 'merk_modelauto': 'Norev',
                  'artikelnummer': '00123', 'conditie': 'zeer goed', 'schaal': '1:18', 'oplage': None, 'locatie': '12', 'doos': 'ja',
                  'vraagprijs_zonder_doos': 45, 'vraagprijs_met_doos': 55.5, 'vraagprijs_met_doos_als_nieuw': None,
                  'status_2dehands': 'Nog te plaatsen', 'opmerking': 'Linkerspiegel ontbreekt.', 'chatgpt_url': 'https://chatgpt.com/c/test',
                  'tekst_zoekertje': 'Alfa Romeo Giulia – 1:18\n<b>geen HTML</b>'},
        'fotos': [{'bestand': 'fotos/01-overzicht.jpg', 'omschrijving': 'Overzicht'},
                  {'bestand': 'fotos/02-achterzijde.png', 'omschrijving': 'Achterzijde'},
                  {'bestand': 'fotos/03-bodemplaat.jpg', 'omschrijving': None}],
        'waarschuwingen': ['Foto 4 uit de chat was niet beschikbaar.'],
    }
    result.update(changes)
    return result


PHOTOS = {'fotos/01-overzicht.jpg': image(colour=(10, 10, 200)), 'fotos/02-achterzijde.png': image('PNG', colour=(10, 200, 10)), 'fotos/03-bodemplaat.jpg': image(colour=(200, 200, 10))}


def make_zip(content=None, files=None, *, raw_json=None, compression=zipfile.ZIP_DEFLATED, extra=()):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=compression) as archive:
        if raw_json is not None or content is not False:
            archive.writestr('model.json', raw_json if raw_json is not None else json.dumps(content or package(), ensure_ascii=False))
        for name, raw in (PHOTOS if files is None else files).items():
            archive.writestr(name, raw)
        for info, raw in extra:
            archive.writestr(info, raw)
    return buffer.getvalue()


class PackageTests(unittest.TestCase):
    setUp = base.InventoryTests.setUp
    stop_server = base.InventoryTests.stop_server
    request = base.InventoryTests.request
    post = base.InventoryTests.post
    state_change = base.InventoryTests.state_change

    def headers(self, content_type, revision=None):
        return {'Content-Type': content_type, 'Origin': self.origin, 'X-Inventaris-Token': self.http.token, 'X-Inventaris-Revision': revision or server.revision(self.directory)}

    def preview(self, raw):
        status, body = self.request('POST', '/api/import/preview', raw, self.headers('application/zip'))
        if status != 200:
            return status, json.loads(body), {}
        # Zelfde verwerking als response.formData() in de browser.
        message = BytesParser(policy=policy.default).parsebytes(b'Content-Type: multipart/form-data; boundary=' + body.split(b'\r\n', 1)[0][2:] + b'\r\n\r\n' + body)
        parts = {part.get_param('name', header='content-disposition'): part.get_payload(decode=True) for part in message.iter_parts()}
        return status, json.loads(parts.pop('result')), parts

    def form_metadata(self, result, parts, request_id='import-1', **changes):
        """Wat de pagina na de voorvertoning naar /api/models stuurt."""
        fields = result['fields']
        uploads, photos = {}, []
        for index, photo in enumerate(p for p in result['photos'] if 'part' in p):
            uploads['photo_' + str(index)] = parts[photo['part']]
            photos.append({'upload': 'photo_' + str(index)})
        metadata = {'id': '', 'requestId': request_id, 'values': [''] + [fields[str(i)] for i in range(1, 15)], 'note': fields['note'], 'chatUrl': fields['chatUrl'], 'ad': fields['ad'], 'photos': photos, 'confirmDuplicate': True, 'packageId': result['packageId']}
        metadata.update(changes)
        return metadata, uploads

    def model(self, key):
        return next(r for r in b.load_local(self.directory)['models'] if r['values'][0] == key)

    def files(self):
        return sorted(str(p.relative_to(self.directory)) for p in self.directory.rglob('*') if p.is_file() and 'backups' not in p.parts)

    # 1. Geldig pakket
    def test_valid_package_fields_photo_order_and_persistence(self):
        status, result, parts = self.preview(make_zip())
        self.assertEqual(status, 200, result)
        self.assertEqual(result['fieldErrors'], [])
        self.assertEqual(result['fields']['6'], 'Zeer goed')
        self.assertEqual(result['fields']['10'], 'Ja')
        self.assertEqual(result['fields']['9'], '12')
        self.assertEqual([p['bestand'] for p in result['photos']], list(PHOTOS))
        self.assertEqual([p['omschrijving'] for p in result['photos']], ['Overzicht', 'Achterzijde', ''])
        self.assertEqual(result['exportWarnings'], ['Foto 4 uit de chat was niet beschikbaar.'])
        self.assertEqual([parts[p['part']] for p in result['photos']], list(PHOTOS.values()))
        metadata, uploads = self.form_metadata(result, parts)
        status, response = self.post(metadata, uploads)
        self.assertEqual(status, 200, response)
        key = response['id']
        self.assertTrue(key.startswith('W-'))
        # Herladen en herstarten: gegevens, foto's en volgorde blijven correct.
        b.main(self.directory)
        server.rebuild(self.directory)
        record = self.model(key)
        self.assertEqual(record['packageId'], PACKAGE_ID)
        self.assertEqual(record['values'][1:6], ['Alfa Romeo', 'Giulia Sprint GT', 1963, 'Norev', '00123'])
        self.assertEqual(record['values'][9:14], ['12', 'Ja', 45.0, 55.5, 'Onbekend'])
        self.assertEqual(record['note'], 'Linkerspiegel ontbreekt.')
        self.assertEqual(record['extra']['ad'], 'Alfa Romeo Giulia – 1:18\n<b>geen HTML</b>')
        self.assertEqual(record['extra']['chatUrl'], 'https://chatgpt.com/c/test')
        stored = record['extra']['photos']
        self.assertEqual([(self.directory / p).read_bytes() for p in stored], list(PHOTOS.values()))
        self.assertTrue(stored[1].endswith('.png'))
        for path in stored:
            self.assertEqual(self.request('GET', '/' + path)[0], 200)
        snapshot = b.snapshot(self.directory)
        self.assertEqual(next(r for r in snapshot['records'] if r['values'][0] == key)['extra']['photos'][0], stored[0])

    # 2. Onbekende en bijzondere waarden
    def test_unknown_values_stay_unknown(self):
        model = {'merk': 'Ford', 'model_uitvoering': 'Thunderbird', 'bouwjaar': '1960–1965', 'artikelnummer': '000789', 'conditie': None,
                 'schaal': None, 'doos': 'Onbekend', 'vraagprijs_zonder_doos': None, 'vraagprijs_met_doos': 0, 'opmerking': '', 'status_2dehands': '  '}
        status, result, parts = self.preview(make_zip(package(model=model, fotos=[]), files={}))
        self.assertEqual(status, 200, result)
        self.assertEqual(result['fieldErrors'], [])
        self.assertEqual(result['fields']['7'], '')   # geen automatische 1:18
        self.assertEqual(result['fields']['11'], '')  # null wordt geen 0
        self.assertEqual(result['fields']['12'], '0')
        metadata, uploads = self.form_metadata(result, parts)
        metadata['chatUrl'] = 'https://chatgpt.com/c/ingevuld'
        metadata['values'][9] = '7'
        status, response = self.post(metadata, uploads)
        self.assertEqual(status, 200, response)
        values = self.model(response['id'])['values']
        self.assertEqual(values[3], '1960–1965')
        self.assertEqual(values[5], '000789')
        self.assertEqual(values[6:8], ['Onbekend', 'Onbekend'])
        self.assertEqual(values[10:15], ['Onbekend', 'Onbekend', 0.0, 'Onbekend', 'Onbekend'])
        self.assertEqual(self.model(response['id'])['extra']['photos'], [])

    # 3. Ongeldige inhoud
    def test_refused_packages(self):
        cases = [
            (make_zip(False), 'model.json ontbreekt.'),
            (b'geen zip', 'Dit is geen geldig ZIP-bestand.'),
            (make_zip(raw_json='{"format": '), 'model.json bevat geen geldige JSON.'),
            (make_zip(raw_json='{"format": "a", "format": "b"}'), 'meer dan één keer'),
            (make_zip(raw_json=json.dumps(package()).replace('45', 'NaN')), 'ongeldige getalwaarde'),
            (make_zip(package(schema_version=2)), 'Deze pakketversie wordt niet ondersteund.'),
            (make_zip(package(schema_version='1')), 'Deze pakketversie wordt niet ondersteund.'),
            (make_zip(package(schema_version=True)), 'Deze pakketversie wordt niet ondersteund.'),
            (make_zip(package(format='iets anders')), 'geen schaalmodellen-modelpakket'),
            (make_zip(package(package_id='1234')), 'geen geldige UUID'),
            (make_zip(package(package_id=PACKAGE_ID.upper())), 'geen geldige UUID'),
            (make_zip(package(model=[])), 'model ontbreekt'),
            (make_zip(package(fotos=[{'bestand': 'fotos/a.jpg'}] * 21)), 'meer dan 20'),
            (make_zip(package(fotos=[{'bestand': 'fotos/01-overzicht.jpg'}, {'bestand': 'fotos/01-overzicht.jpg'}])), 'meer dan één keer'),
            (make_zip(package(waarschuwingen='tekst')), 'waarschuwingen'),
        ]
        before = self.files()
        for raw, message in cases:
            with self.subTest(message=message):
                status, result, _ = self.preview(raw)
                self.assertEqual(status, 422, result)
                self.assertTrue(result['refused'])
                self.assertIn(message, result['error'])
        self.assertEqual(self.files(), before)

    def test_field_errors_photo_errors_and_warnings(self):
        model = {**package()['model'], 'conditie': 'Nieuwstaat', 'vraagprijs_zonder_doos': '75,50', 'vraagprijs_met_doos': 12.345, 'artikelnummer': 123,
                 'chatgpt_url': 'chatgpt.com/c/x', 'status_2dehands': 'Te koop', 'doos': 'misschien', 'opmerking': 'x' * 10001, 'nr': 'W-123'}
        fotos = package()['fotos'] + [{'bestand': 'fotos/04-ontbreekt.jpg', 'extra': 1}]
        files = {**PHOTOS, 'fotos/03-bodemplaat.jpg': b'\xff\xd8\xff' + b'geen foto', 'fotos/niet-vermeld.jpg': PHOTOS['fotos/01-overzicht.jpg']}
        status, result, parts = self.preview(make_zip(package(model=model, fotos=fotos, extra_key=1), files=files))
        self.assertEqual(status, 200, result)
        errors = {e['key']: e for e in result['fieldErrors']}
        self.assertEqual(set(errors), {'conditie', 'vraagprijs_zonder_doos', 'vraagprijs_met_doos', 'artikelnummer', 'chatgpt_url', 'status_2dehands', 'doos', 'opmerking'})
        self.assertEqual(errors['conditie']['reason'], 'De opgegeven conditie komt niet voor in de keuzelijst.')
        self.assertEqual(errors['conditie']['original'], '"Nieuwstaat"')
        self.assertEqual(result['fields']['6'], '')
        self.assertEqual(result['fields']['11'], '')
        self.assertEqual(result['fields']['5'], '')
        # Te lange tekst wordt niet afgekapt maar volledig doorgegeven, met de grens.
        self.assertEqual(errors['opmerking']['kind'], 'tooLong')
        self.assertEqual(errors['opmerking']['maximum'], 10000)
        self.assertEqual(len(result['fields']['note']), 10001)
        photos = {p['bestand']: p for p in result['photos']}
        self.assertIn('ontbreekt', photos['fotos/04-ontbreekt.jpg']['error'])
        self.assertIn('geen leesbare afbeelding', photos['fotos/03-bodemplaat.jpg']['error'])
        self.assertNotIn('part', photos['fotos/03-bodemplaat.jpg'])
        warnings = ' '.join(result['warnings'])
        for text in ('"nr"', '"extra_key"', '"extra"', 'fotos/niet-vermeld.jpg staat niet in fotos'):
            self.assertIn(text, warnings)
        self.assertEqual(len(parts), 2)
        # Ook bij opslaan controleert de server opnieuw: een ongeldige keuze of te lange tekst wordt geweigerd.
        metadata, uploads = self.form_metadata(result, parts)
        metadata['values'][6] = 'Nieuwstaat'
        self.assertEqual(self.post(metadata, uploads)[0], 400)
        metadata['values'][6] = ''
        self.assertEqual(self.post(metadata, uploads)[0], 400)  # opmerking te lang
        metadata['note'] = 'Ingekort.'
        metadata['values'][10] = 'misschien'
        self.assertEqual(self.post(metadata, uploads)[0], 400)
        self.assertEqual(b.load_local(self.directory)['models'], [])

    # 4. Bestandsveiligheid
    def test_unsafe_archive_members_are_refused(self):
        symlink = zipfile.ZipInfo('fotos/link.jpg')
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        backslash = make_zip(files={**PHOTOS, 'fotosXa.jpg': PHOTOS['fotos/01-overzicht.jpg']}).replace(b'fotosXa.jpg', b'fotos\\a.jpg')
        cases = [
            make_zip(files={'../buiten.jpg': PHOTOS['fotos/01-overzicht.jpg']}),
            make_zip(files={'/absoluut.jpg': PHOTOS['fotos/01-overzicht.jpg']}),
            make_zip(files={'C:/windows.jpg': PHOTOS['fotos/01-overzicht.jpg']}),
            backslash,
            make_zip(extra=[(symlink, 'fotos/01-overzicht.jpg')]),
            make_zip(files={**PHOTOS, 'FOTOS/01-OVERZICHT.JPG': b'x'}),
            make_zip(package(fotos=[{'bestand': '../model.json'}])),
            make_zip(files={f'fotos/{i}.txt': b'x' for i in range(50)}),
        ]
        for raw in cases:
            with self.subTest(raw=raw[:60]):
                status, result, _ = self.preview(raw)
                self.assertEqual(status, 422, result)
        self.assertFalse((self.directory.parent / 'buiten.jpg').exists())

    def test_size_limits_use_real_uncompressed_size(self):
        bomb = b'\xff\xd8\xff' + b'\0' * (15 * 1024 * 1024)  # comprimeert tot enkele KB
        status, result, parts = self.preview(make_zip(files={**PHOTOS, 'fotos/03-bodemplaat.jpg': bomb}))
        self.assertEqual(status, 200)
        self.assertIn('groter dan 15 MB', result['photos'][2]['error'])
        big = b'\xff\xd8\xff' + b'\0' * (13 * 1024 * 1024)
        fotos = [{'bestand': f'fotos/{i}.jpg'} for i in range(6)]
        status, result, _ = self.preview(make_zip(package(fotos=fotos), files={f'fotos/{i}.jpg': big for i in range(6)}))
        self.assertEqual(status, 422)
        self.assertIn('samen groter dan 75 MB', result['error'])

    def test_image_content_checks(self):
        jpeg = PHOTOS['fotos/01-overzicht.jpg']
        frames = [Image.new('P', (8, 8), i) for i in range(3)]
        gif = io.BytesIO()
        frames[0].save(gif, 'GIF', save_all=True, append_images=frames[1:])
        self.assertEqual(modelpakket.check_image(gif.getvalue()), '.gif')
        too_many = io.BytesIO()
        frames = [Image.new('P', (2, 2), i % 256) for i in range(modelpakket.MAX_FRAMES + 1)]
        frames[0].save(too_many, 'GIF', save_all=True, append_images=frames[1:], optimize=False, disposal=2)
        wide = io.BytesIO()
        Image.new('1', (modelpakket.MAX_SIDE + 1, 1)).save(wide, 'PNG')
        webp = io.BytesIO()
        Image.new('RGB', (8, 8)).save(webp, 'WEBP')
        self.assertEqual(modelpakket.check_image(webp.getvalue()), '.webp')
        for raw, message in [(jpeg[:len(jpeg) // 2], 'geen leesbare afbeelding'), (b'GIF89a' + jpeg[6:], 'Foto'),
                             (wide.getvalue(), 'te groot'), (b'tekst', 'geen JPG'), (too_many.getvalue(), 'meer dan 300 beelden')]:
            with self.subTest(message=message):
                with self.assertRaises(ValueError) as caught:
                    modelpakket.check_image(raw, 'Foto')
                self.assertIn(message, str(caught.exception))

    def test_manual_upload_is_checked_by_server_too(self):
        metadata = base.InventoryTests.metadata(self)
        status, response = self.post(metadata, {'photo_0': b'\x89PNG\r\n\x1a\n' + b'kapot'})
        self.assertEqual(status, 400)
        self.assertIn('geen leesbare afbeelding', response['error'])
        big = b'\xff\xd8\xff' + b'\0' * (13 * 1024 * 1024)
        uploads = {f'photo_{i}': big for i in range(6)}
        status, response = self.post({**metadata, 'photos': [{'upload': f'photo_{i}'} for i in range(6)]}, uploads)
        self.assertEqual(status, 400)
        self.assertIn('75 MB', response['error'])
        self.assertEqual(b.load_local(self.directory)['models'], [])
        self.assertFalse((self.directory / 'fotos' / 'web').exists() and any((self.directory / 'fotos' / 'web').iterdir()))
        # Een geldige foto wordt ongewijzigd bewaard.
        status, response = self.post(metadata, {'photo_0': PHOTOS['fotos/01-overzicht.jpg']})
        self.assertEqual(status, 200, response)
        self.assertEqual((self.directory / self.model(response['id'])['extra']['photos'][0]).read_bytes(), PHOTOS['fotos/01-overzicht.jpg'])

    # 5. Annuleren: de voorvertoning schrijft niets
    def test_preview_writes_nothing(self):
        before, revision = self.files(), server.revision(self.directory)
        self.assertEqual(self.preview(make_zip())[0], 200)
        self.assertEqual(self.files(), before)
        self.assertEqual(server.revision(self.directory), revision)

    # 6. Opslagfouten
    def test_failure_before_commit_leaves_nothing(self):
        status, result, parts = self.preview(make_zip())
        metadata, uploads = self.form_metadata(result, parts)
        original = server.atomic_write
        def failing(path, content):
            if path.name == b.LOCAL_FILE:
                raise OSError('schijf vol')
            return original(path, content)
        before = self.files()
        with patch.object(server, 'atomic_write', failing):
            status, response = self.post(metadata, uploads)
        self.assertEqual(status, 500)
        self.assertNotIn('ok', response)
        self.assertEqual(b.load_local(self.directory)['models'], [])
        self.assertEqual(self.files(), before)

    def test_failure_after_commit_keeps_model_and_photos(self):
        status, result, parts = self.preview(make_zip())
        metadata, uploads = self.form_metadata(result, parts)
        original = server.atomic_write
        def failing(path, content):
            if path.name == 'index.html':
                raise OSError('vergrendeld')
            return original(path, content)
        with patch.object(server, 'atomic_write', failing), patch.object(miniaturen, 'ensure_for_data', side_effect=RuntimeError('miniatuur')):
            status, response = self.post(metadata, uploads)
        self.assertEqual(status, 200, response)
        self.assertIn('opgeslagen als ' + response['id'], response['warning'])
        record = self.model(response['id'])
        self.assertEqual([(self.directory / p).read_bytes() for p in record['extra']['photos']], list(PHOTOS.values()))
        server.rebuild(self.directory)
        self.assertIn(response['id'], (self.directory / 'index.html').read_text(encoding='utf-8'))

    # 7. Dubbele verwerking
    def test_same_package_or_repeated_request_never_creates_two_models(self):
        status, result, parts = self.preview(make_zip())
        metadata, uploads = self.form_metadata(result, parts)
        revision = server.revision(self.directory)
        status, response = self.post(metadata, uploads, revision=revision)
        self.assertEqual(status, 200)
        key = response['id']
        # Het antwoord bereikte de browser niet: hetzelfde verzoek komt opnieuw met de oude revisie.
        status, again = self.post(metadata, uploads, revision=revision)
        self.assertEqual((status, again.get('id'), again.get('alreadySaved')), (200, key, True))
        # Hetzelfde pakket opnieuw kiezen of opnieuw opslaan met een nieuw formulier.
        status, refused, _ = self.preview(make_zip())
        self.assertEqual(status, 422)
        self.assertIn('al geïmporteerd als ' + key, refused['error'])
        status, refused = self.post({**metadata, 'requestId': 'import-2'}, uploads)
        self.assertEqual(status, 400)
        self.assertIn('al geïmporteerd', refused['error'])
        self.assertEqual(len(b.load_local(self.directory)['models']), 1)
        self.assertEqual(len(list((self.directory / 'fotos' / 'web').iterdir())), 3)

    def test_concurrent_saves_of_one_package(self):
        status, result, parts = self.preview(make_zip())
        revision = server.revision(self.directory)
        statuses = []
        def save(request_id):
            metadata, uploads = self.form_metadata(result, parts, request_id=request_id)
            statuses.append(self.post(metadata, uploads, revision=revision)[0])
        threads = [threading.Thread(target=save, args=('gelijktijdig-' + str(i),)) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(statuses.count(200), 1, statuses)
        self.assertEqual(len(b.load_local(self.directory)['models']), 1)
        self.assertEqual(len(list((self.directory / 'fotos' / 'web').iterdir())), 3)

    def test_package_id_survives_edit_status_delete_and_restore(self):
        status, result, parts = self.preview(make_zip())
        metadata, uploads = self.form_metadata(result, parts)
        key = self.post(metadata, uploads)[1]['id']
        record = self.model(key)
        edit = {'id': key, 'identity': record['values'][1:6], 'values': [str(v) for v in record['values']], 'note': 'Gewijzigd', 'ad': '', 'photos': [{'path': p} for p in record['extra']['photos']], 'confirmDuplicate': True}
        self.assertEqual(self.post(edit, {})[0], 200)
        self.assertEqual(self.model(key)['packageId'], PACKAGE_ID)
        status, _ = self.request('POST', '/api/status', json.dumps({'id': key, 'identity': record['values'][1:6], 'status': 'Online'}), self.headers('application/json'))
        self.assertEqual(status, 200)
        status, _ = self.request('POST', '/api/box', json.dumps({'id': key, 'identity': record['values'][1:6], 'box': 'Nee'}), self.headers('application/json'))
        self.assertEqual(status, 200)
        self.assertEqual(self.model(key)['packageId'], PACKAGE_ID)
        record = next(r for r in b.snapshot(self.directory)['records'] if r['values'][0] == key)
        self.assertEqual(self.state_change(record)[0], 200)
        archived = b.load_local(self.directory)['archived_models'][0]
        self.assertEqual(archived['packageId'], PACKAGE_ID)
        status, refused, _ = self.preview(make_zip())
        self.assertEqual(status, 422)
        self.assertIn('prullenbak', refused['error'])
        self.assertEqual(self.state_change({**record, 'origin': 'local'}, restore=True)[0], 200)
        self.assertEqual(self.model(key)['packageId'], PACKAGE_ID)

    # Status Verkocht
    def test_sold_requires_explicit_date_and_confirmation(self):
        model = {**package()['model'], 'status_2dehands': 'verkocht'}
        status, result, parts = self.preview(make_zip(package(model=model)))
        self.assertEqual(result['fields']['14'], 'Verkocht')
        self.assertEqual(result['fields']['9'], '12')  # locatie blijft zichtbaar in de voorvertoning
        metadata, uploads = self.form_metadata(result, parts)
        self.assertEqual(self.post(metadata, uploads)[0], 400)
        self.assertEqual(self.post({**metadata, 'confirmSale': True, 'sale': {'price': '', 'date': ''}}, uploads)[0], 400)
        self.assertEqual(self.post({**metadata, 'confirmSale': False, 'sale': {'price': '', 'date': '2026-12-01'}}, uploads)[0], 400)
        status, response = self.post({**metadata, 'confirmSale': True, 'sale': {'price': '', 'date': '2026-12-01'}}, uploads)
        self.assertEqual(status, 200, response)
        self.assertEqual(self.model(response['id'])['values'][9], 'Onbekend')
        self.assertEqual(b.load_local(self.directory)['sales'][response['id']], {'identity': None, 'price': None, 'date': '2026-12-01'})

    # Voorbeeldpakket uit de repository
    def test_repository_example_package_imports(self):
        raw = (Path(server.CODE_DIR) / 'voorbeeld' / 'modelpakket-voorbeeld.zip').read_bytes()
        status, result, parts = self.preview(raw)
        self.assertEqual(status, 200, result)
        self.assertEqual((result['fieldErrors'], result['warnings']), ([], []))
        self.assertTrue(all('part' in p for p in result['photos']))
        metadata, uploads = self.form_metadata(result, parts)
        # Het voorbeeld heeft geen ChatGPT URL en geen locatie: die zijn verplicht vóór opslaan.
        self.assertEqual(self.post(metadata, uploads)[1]['error'], 'Vul de ChatGPT URL in.')
        metadata['chatUrl'] = 'https://chatgpt.com/c/voorbeeld'
        self.assertEqual(self.post(metadata, uploads)[1]['error'], 'Vul de locatie in.')
        metadata['values'][9] = '7'
        status, response = self.post(metadata, uploads)
        self.assertEqual(status, 200, response)
        self.assertEqual(self.model(response['id'])['values'][5], '00123')

    # Geldig pakket nabij de totale fotogrens, tot en met opslaan en herladen
    @unittest.skipIf(os.environ.get('SNELLE_TESTS'), 'grote pakkettest overgeslagen')
    def test_package_near_total_photo_limit(self):
        files, fotos = {}, []
        for index in range(5):
            buffer = io.BytesIO()
            Image.frombytes('RGB', (2000, 2500), os.urandom(2000 * 2500 * 3)).save(buffer, 'PNG', compress_level=0)
            name = f'fotos/{index:02d}.png'
            files[name] = buffer.getvalue()
            fotos.append({'bestand': name})
        total = sum(map(len, files.values()))
        self.assertGreater(total, 70 * 1024 * 1024)
        self.assertLess(total, modelpakket.MAX_PHOTO_TOTAL)
        raw = make_zip(package(fotos=fotos), files=files, compression=zipfile.ZIP_STORED)
        status, result, parts = self.preview(raw)
        self.assertEqual(status, 200, result)
        metadata, uploads = self.form_metadata(result, parts)
        status, response = self.post(metadata, uploads)
        self.assertEqual(status, 200, response)
        b.main(self.directory)
        server.rebuild(self.directory)
        stored = self.model(response['id'])['extra']['photos']
        self.assertEqual([(self.directory / p).read_bytes() for p in stored], list(files.values()))


if __name__ == '__main__':
    unittest.main()
