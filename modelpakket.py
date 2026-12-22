"""Modelpakket importeren: één ZIP met model.json en foto's lezen en controleren.

Dit module schrijft niets weg. Het levert een invoervoorstel voor het bestaande
formulier; definitief opslaan gebeurt via server.save_model. Het formaat staat
beschreven in MODELPAKKET.md.
"""
import io
import json
import math
import re
import stat
import warnings
import zipfile

FORMAT = 'schaalmodellen-modelpakket'
SCHEMA_VERSION = 1

MAX_PACKAGE = 80 * 1024 * 1024        # gelijk aan de uploadgrens van de server
MAX_ENTRIES = 50
MAX_JSON = 1024 * 1024
MAX_PHOTOS = 20
MAX_PHOTO = 15 * 1024 * 1024
MAX_PHOTO_TOTAL = 75 * 1024 * 1024
MAX_NAME = 255
MAX_WARNING = 2000
MAX_WARNINGS = 100

MAX_SIDE = 20000
MAX_PIXELS = 100_000_000
MAX_FRAMES = 300
MAX_TOTAL_PIXELS = 400_000_000

CONDITIONS = ['Nieuw', 'Als nieuw', 'Zeer goed', 'Goed', 'Redelijk', 'Beschadigd']
STATUSES = ['Nog te plaatsen', 'Online', 'Gereserveerd', 'Verkocht']
BOXES = {'ja': 'Ja', 'nee': 'Nee', 'onbekend': 'Onbekend'}
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')

# Uitwisselingssleutel -> (appveld, label, soort, maximumlengte)
FIELDS = [
    ('merk', 1, 'Merk (echte auto)', 'text', 10000),
    ('model_uitvoering', 2, 'Model / uitvoering', 'text', 10000),
    ('bouwjaar', 3, 'Bouwjaar (echte auto)', 'text', 10000),
    ('merk_modelauto', 4, 'Merk modelauto (fabrikant)', 'text', 10000),
    ('artikelnummer', 5, 'Modelnr. / artikelnummer', 'text', 10000),
    ('conditie', 6, 'Conditie', 'condition', None),
    ('schaal', 7, 'Schaal', 'text', 10000),
    ('oplage', 8, 'Oplage', 'text', 10000),
    ('locatie', 9, 'Locatie', 'text', 10000),
    ('doos', 10, 'Doos (ja/nee/onbekend)', 'box', None),
    ('vraagprijs_zonder_doos', 11, 'Vraagprijs zonder doos', 'price', None),
    ('vraagprijs_met_doos', 12, 'Vraagprijs met doos', 'price', None),
    ('vraagprijs_met_doos_als_nieuw', 13, 'Vraagprijs met doos als nieuw', 'price', None),
    ('status_2dehands', 14, '2dehands (status zoekertje)', 'status', None),
    ('opmerking', 'note', 'Opmerking', 'text', 10000),
    ('chatgpt_url', 'chatUrl', 'ChatGPT URL', 'url', 2000),
    ('tekst_zoekertje', 'ad', 'Tekst voor het zoekertje', 'text', 100000),
]
TOP_KEYS = {'format', 'schema_version', 'package_id', 'model', 'fotos', 'waarschuwingen'}
PHOTO_KEYS = {'bestand', 'omschrijving'}
IMAGE_TYPES = {'.jpg': ('JPEG', 'image/jpeg'), '.png': ('PNG', 'image/png'), '.gif': ('GIF', 'image/gif'), '.webp': ('WEBP', 'image/webp')}
EXTENSIONS = {'.jpg': '.jpg', '.jpeg': '.jpg', '.png': '.png', '.gif': '.gif', '.webp': '.webp'}


class PackageError(ValueError):
    """Het pakket is structureel ongeldig of onveilig en wordt geweigerd."""


def image_extension(raw):
    if raw.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if raw.startswith((b'GIF87a', b'GIF89a')):
        return '.gif'
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return '.webp'
    raise ValueError('Gebruik JPG-, PNG-, WebP- of GIF-foto’s.')


def check_image(raw, name='Een foto'):
    """Controleer type en leesbaarheid van alle beeldgegevens; het bestand zelf blijft ongewijzigd.

    Elk beeld van een animatie (GIF, WebP, APNG) wordt afzonderlijk gedecodeerd.
    Geeft de extensie terug waaronder de app het bestand bewaart.
    """
    try:
        extension = image_extension(raw)
    except ValueError:
        raise ValueError(name + ' is geen JPG-, PNG-, WebP- of GIF-afbeelding.') from None
    try:
        from PIL import Image
    except ImportError:
        raise ValueError('Pillow ontbreekt. Installeer requirements.txt om foto’s te kunnen opslaan.') from None
    # Telefoons bewaren JPG soms als MPO (JPEG met extra beelden); dat blijft een gewone JPG.
    expected = {'.jpg': ('JPEG', 'MPO')}.get(extension, (IMAGE_TYPES[extension][0],))
    try:
        with warnings.catch_warnings():
            # De eigen grenzen hieronder zijn strenger dan de standaardwaarschuwing van Pillow.
            warnings.simplefilter('ignore', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in expected:
                    raise ValueError(name + ' heeft een inhoud die niet bij het bestandstype past.')
                frames = getattr(image, 'n_frames', 1)
                if frames > MAX_FRAMES:
                    raise ValueError(f'{name} heeft meer dan {MAX_FRAMES} beelden.')
                total = 0
                for index in range(frames):
                    if index:
                        image.seek(index)
                    width, height = image.size
                    if width < 1 or height < 1 or max(width, height) > MAX_SIDE or width * height > MAX_PIXELS:
                        raise ValueError(f'{name} is te groot: maximaal {MAX_SIDE} pixels per zijde en {MAX_PIXELS // 1_000_000} megapixel.')
                    total += width * height
                    if total > MAX_TOTAL_PIXELS:
                        raise ValueError(f'{name} bevat samen meer dan {MAX_TOTAL_PIXELS // 1_000_000} megapixel aan beelden.')
                    image.load()
    except Image.DecompressionBombError:
        raise ValueError(f'{name} is te groot: maximaal {MAX_PIXELS // 1_000_000} megapixel.') from None
    except ValueError as exc:
        if str(exc).startswith(name):
            raise
        raise ValueError(name + ' is geen leesbare afbeelding.') from None
    except Exception:
        raise ValueError(name + ' is geen leesbare afbeelding.') from None
    return extension


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackageError('model.json bevat de sleutel "' + key + '" meer dan één keer.')
        result[key] = value
    return result


def _no_constants(name):
    raise PackageError('model.json bevat een ongeldige getalwaarde (' + name + ').')


def _shown(value):
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 300 else text[:300] + '…'


def safe_name(name):
    """Een archiefpad moet relatief zijn en binnen het pakket blijven."""
    if not name or len(name) > MAX_NAME or '\x00' in name or '\\' in name or ':' in name or name.startswith('/'):
        return False
    parts = name.rstrip('/').split('/')
    return all(part not in ('', '.', '..') for part in parts)


def _is_unknown(value):
    return value is None or (isinstance(value, str) and (not value.strip() or value.strip().casefold() == 'onbekend'))


def read_fields(model, conditions):
    """Zet modelgegevens om naar formulierwaarden. Ongeldige waarden worden niet ingevuld maar gemeld."""
    fields, errors, warnings_ = {}, [], []
    allowed_conditions = {c.casefold(): c for c in conditions}
    for key, target, label, kind, maximum in FIELDS:
        if key not in model or _is_unknown(model[key]):
            fields[str(target)] = ''
            continue
        value = model[key]

        def error(reason, too_long=False):
            item = {'field': str(target), 'key': key, 'label': label, 'original': _shown(value), 'reason': reason, 'kind': 'tooLong' if too_long else 'invalid'}
            if too_long:
                item['maximum'] = maximum
            errors.append(item)
            fields[str(target)] = value if too_long else ''

        if kind in ('text', 'url'):
            if not isinstance(value, str):
                error('Dit gegeven moet tekst zijn (tussen aanhalingstekens), bijvoorbeeld "' + (str(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else '…') + '".')
                continue
            value = value.strip()
            if len(value) > maximum:
                error(f'De tekst is {len(value)} tekens lang; maximaal {maximum} tekens zijn toegestaan. Pas de tekst zelf aan.', too_long=True)
                continue
            if kind == 'url' and not re.fullmatch(r'https://\S+', value):
                error('Een ChatGPT URL moet beginnen met https:// en mag geen spaties bevatten.')
                continue
            fields[str(target)] = value
        elif kind in ('condition', 'status', 'box'):
            choices = {'condition': allowed_conditions, 'status': {s.casefold(): s for s in STATUSES}, 'box': BOXES}[kind]
            if not isinstance(value, str) or value.strip().casefold() not in choices:
                hint = {'condition': 'De opgegeven conditie komt niet voor in de keuzelijst.', 'status': 'De opgegeven status komt niet voor in de keuzelijst (Nog te plaatsen, Online, Gereserveerd, Verkocht).', 'box': 'Gebruik "ja", "nee" of "onbekend".'}[kind]
                error(hint)
                continue
            chosen = choices[value.strip().casefold()]
            fields[str(target)] = '' if chosen == 'Onbekend' else chosen
        elif kind == 'price':
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                error('Een prijs moet een getal zijn (bijvoorbeeld 75.5) of null, geen tekst.')
                continue
            if not math.isfinite(value) or value < 0 or value > 10_000_000:
                error('Een prijs moet nul of hoger zijn.')
                continue
            if abs(value * 100 - round(value * 100)) > 1e-6:
                error('Een prijs mag hoogstens twee decimalen hebben.')
                continue
            fields[str(target)] = ('%.2f' % value).rstrip('0').rstrip('.')
    for key in model:
        if key not in {f[0] for f in FIELDS}:
            warnings_.append('Onbekend gegeven "' + key + '" in model wordt niet overgenomen: ' + _shown(model[key]))
    return fields, errors, warnings_


def _read_member(archive, info, limit):
    if info.file_size > limit:
        raise OverflowError
    with archive.open(info) as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise OverflowError
    return raw


def find_package(local, package_id):
    """Zoek een al opgeslagen model met dit pakket-ID: (nummer, titel, in prullenbak) of None."""
    for archived, records in ((False, local.get('models', [])), (True, local.get('archived_models', []))):
        for record in records:
            if record.get('packageId') == package_id:
                return str(record['values'][0]), str(record['values'][1]) + ' ' + str(record['values'][2]), archived
    return None


def already_imported_message(found):
    key, title, archived = found
    if archived:
        return 'Dit pakket is al geïmporteerd als ' + key + ' (' + title + '). Dat model staat in de prullenbak; herstel het via Prullenbak.'
    return 'Dit pakket is al geïmporteerd als ' + key + ' (' + title + ').'


def read_package(raw, *, conditions=CONDITIONS, local=None):
    """Lees een modelpakket. PackageError: weigeren. Anders een voorstel met fouten en waarschuwingen."""
    if len(raw) > MAX_PACKAGE:
        raise PackageError('Het pakket is groter dan 80 MB.')
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
        infos = archive.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, OSError, EOFError):
        raise PackageError('Dit is geen geldig ZIP-bestand.') from None
    with archive:
        if len(infos) > MAX_ENTRIES:
            raise PackageError(f'Het pakket bevat meer dan {MAX_ENTRIES} onderdelen.')
        members, seen = {}, set()
        for info in infos:
            name = info.filename
            if not safe_name(info.orig_filename) or not safe_name(name):
                raise PackageError('Het pakket bevat een onveilige bestandsnaam: ' + _shown(info.orig_filename))
            if info.flag_bits & 0x1:
                raise PackageError('Het pakket bevat versleutelde bestanden.')
            mode = info.external_attr >> 16
            kind = stat.S_IFMT(mode)
            if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise PackageError('Het pakket bevat een symbolische link of een ander onveilig onderdeel: ' + name)
            folded = name.rstrip('/').casefold()
            if folded in seen:
                raise PackageError('Het pakket bevat dubbele of conflicterende bestandsnamen: ' + name)
            seen.add(folded)
            if info.is_dir():
                continue
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise PackageError('Het pakket gebruikt een niet-ondersteunde compressie (' + name + ').')
            members[name] = info
        if 'model.json' not in members:
            raise PackageError('model.json ontbreekt.')
        try:
            text = _read_member(archive, members['model.json'], MAX_JSON).decode('utf-8-sig')
        except OverflowError:
            raise PackageError('model.json is groter dan 1 MB.') from None
        except UnicodeDecodeError:
            raise PackageError('model.json is geen geldige UTF-8-tekst.') from None
        except (zipfile.BadZipFile, OSError, EOFError, ValueError):
            raise PackageError('model.json kan niet worden gelezen.') from None
        try:
            package = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
        except PackageError:
            raise
        except (json.JSONDecodeError, RecursionError):
            raise PackageError('model.json bevat geen geldige JSON.') from None
        if not isinstance(package, dict):
            raise PackageError('model.json moet één JSON-object zijn.')
        if package.get('format') != FORMAT:
            raise PackageError('Dit is geen schaalmodellen-modelpakket (format ontbreekt of klopt niet).')
        version = package.get('schema_version')
        if type(version) is not int or version != SCHEMA_VERSION:
            raise PackageError('Deze pakketversie wordt niet ondersteund.')
        package_id = package.get('package_id')
        if not isinstance(package_id, str) or not UUID.fullmatch(package_id):
            raise PackageError('package_id ontbreekt of is geen geldige UUID (kleine letters, bijvoorbeeld 7e84c0d0-cb90-4b79-8ac6-5a3f2a94f143).')
        if local is not None:
            found = find_package(local, package_id)
            if found:
                raise PackageError(already_imported_message(found))
        model = package.get('model')
        if not isinstance(model, dict):
            raise PackageError('model ontbreekt of is geen JSON-object.')
        photos = package.get('fotos')
        if not isinstance(photos, list):
            raise PackageError('fotos ontbreekt of is geen lijst.')
        if len(photos) > MAX_PHOTOS:
            raise PackageError(f'Het pakket vermeldt meer dan {MAX_PHOTOS} foto’s.')
        export_warnings = package.get('waarschuwingen', [])
        if not isinstance(export_warnings, list) or len(export_warnings) > MAX_WARNINGS or not all(isinstance(w, str) and len(w) <= MAX_WARNING for w in export_warnings):
            raise PackageError(f'waarschuwingen moet een lijst met tekst zijn (hoogstens {MAX_WARNINGS} meldingen van {MAX_WARNING} tekens).')
        warnings_ = ['Onbekend onderdeel "' + key + '" in model.json wordt niet overgenomen.' for key in package if key not in TOP_KEYS]
        fields, field_errors, field_warnings = read_fields(model, conditions)
        warnings_ += field_warnings
        result_photos, listed, total = [], set(), 0
        for index, item in enumerate(photos):
            if not isinstance(item, dict) or not isinstance(item.get('bestand'), str):
                raise PackageError(f'Foto {index + 1} in fotos heeft geen geldige "bestand".')
            name = item['bestand']
            description = item.get('omschrijving')
            if description is not None and (not isinstance(description, str) or len(description) > MAX_WARNING):
                raise PackageError('De omschrijving van ' + _shown(name) + ' moet tekst zijn (hoogstens 2000 tekens) of null.')
            for key in item:
                if key not in PHOTO_KEYS:
                    warnings_.append('Onbekend gegeven "' + key + '" bij foto ' + name + ' wordt niet overgenomen.')
            if not safe_name(name) or name.endswith('/'):
                raise PackageError('Foto ' + _shown(name) + ' heeft een onveilig of ongeldig pad.')
            if name.casefold() in listed:
                raise PackageError('Foto ' + name + ' staat meer dan één keer in fotos.')
            listed.add(name.casefold())
            entry = {'bestand': name, 'omschrijving': (description or '').strip()}
            info = members.get(name)
            if info is None:
                entry['error'] = 'De foto ' + name + ' ontbreekt in het pakket.'
                result_photos.append(entry)
                continue
            try:
                data = _read_member(archive, info, MAX_PHOTO)
            except OverflowError:
                entry['error'] = 'De foto ' + name + ' is groter dan 15 MB.'
                result_photos.append(entry)
                continue
            except (zipfile.BadZipFile, OSError, EOFError, ValueError):
                entry['error'] = 'De foto ' + name + ' kan niet uit het pakket worden gelezen (beschadigd).'
                result_photos.append(entry)
                continue
            total += len(data)
            if total > MAX_PHOTO_TOTAL:
                raise PackageError('De foto’s zijn samen groter dan 75 MB.')
            try:
                extension = check_image(data, 'De foto ' + name)
            except ValueError as exc:
                entry['error'] = str(exc)
                result_photos.append(entry)
                continue
            suffix = '.' + name.rsplit('.', 1)[-1].casefold() if '.' in name.rsplit('/', 1)[-1] else ''
            if EXTENSIONS.get(suffix) != extension:
                warnings_.append('De foto ' + name + ' is een ' + IMAGE_TYPES[extension][0] + '-afbeelding; de bestandsnaam heeft een andere extensie.')
            entry.update(type=IMAGE_TYPES[extension][1], size=len(data), data=data)
            result_photos.append(entry)
        for name in members:
            if name != 'model.json' and name.casefold() not in listed:
                warnings_.append('Het bestand ' + name + ' staat niet in fotos en wordt niet geïmporteerd.')
        if not fields['1'] or not fields['2']:
            warnings_.append('Merk en/of model / uitvoering ontbreken; vul ze in vóór opslaan.')
    return {'packageId': package_id, 'fields': fields, 'fieldErrors': field_errors, 'photos': result_photos, 'warnings': warnings_, 'exportWarnings': export_warnings}


def check_saved_values(values, conditions):
    """Hercontrole bij definitief opslaan van een geïmporteerd model (waarden na normalize_values)."""
    allowed = {c.casefold() for c in conditions}
    if values[6] != 'Onbekend' and str(values[6]).casefold() not in allowed:
        raise ValueError('De opgegeven conditie komt niet voor in de keuzelijst.')
    if values[10] not in ('Ja', 'Nee', 'Onbekend'):
        raise ValueError('Kies Ja, Nee of Onbekend voor de doos.')
    if values[14] != 'Onbekend' and values[14] not in STATUSES:
        raise ValueError('Kies een geldige status voor het zoekertje.')


def multipart_response(result):
    """Maak een multipart/form-data-antwoord: JSON plus de echte fotobestanden, zonder Base64."""
    import secrets
    boundary = 'modelpakket-' + secrets.token_hex(16)
    body = bytearray()
    public = {k: v for k, v in result.items() if k != 'photos'}
    public['photos'] = []
    files = []
    for index, photo in enumerate(result['photos']):
        item = {k: v for k, v in photo.items() if k != 'data'}
        if 'data' in photo:
            item['part'] = 'photo_' + str(index)
            files.append((item['part'], photo))
        public['photos'].append(item)
    def part(headers, raw):
        body.extend(('--' + boundary + '\r\n' + headers + '\r\n\r\n').encode('utf-8'))
        body.extend(raw)
        body.extend(b'\r\n')
    part('Content-Disposition: form-data; name="result"\r\nContent-Type: application/json; charset=utf-8', json.dumps(public, ensure_ascii=False).encode('utf-8'))
    for name, photo in files:
        filename = re.sub(r'[^A-Za-z0-9._-]', '_', photo['bestand'].rsplit('/', 1)[-1])[:100] or 'foto'
        part(f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\nContent-Type: {photo["type"]}', photo['data'])
    body.extend(('--' + boundary + '--\r\n').encode('utf-8'))
    return bytes(body), 'multipart/form-data; boundary=' + boundary
