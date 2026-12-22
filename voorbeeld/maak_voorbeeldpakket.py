"""Maak voorbeeld/modelpakket-voorbeeld.zip opnieuw aan (demonstratiegegevens, geen echte inventaris).

    python voorbeeld/maak_voorbeeldpakket.py
"""
import io
import json
import pathlib
import zipfile

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
TARGET = HERE / 'modelpakket-voorbeeld.zip'
STAMP = (2026, 1, 1, 12, 0, 0)

PACKAGE = {
    'format': 'schaalmodellen-modelpakket',
    'schema_version': 1,
    'package_id': '00000000-0000-4000-8000-000000000001',
    'model': {
        'merk': 'Voorbeeldmerk',
        'model_uitvoering': 'Voorbeeldmodel Coupé (demonstratie)',
        'bouwjaar': '1960–1965',
        'merk_modelauto': 'Voorbeeldfabrikant',
        'artikelnummer': '00123',
        'conditie': 'Zeer goed',
        'schaal': '1:18',
        'oplage': None,
        'locatie': None,
        'doos': 'onbekend',
        'vraagprijs_zonder_doos': 45,
        'vraagprijs_met_doos': None,
        'vraagprijs_met_doos_als_nieuw': None,
        'status_2dehands': 'Nog te plaatsen',
        'opmerking': 'Demonstratiepakket: niet opslaan in de echte inventaris.',
        'chatgpt_url': None,
        'tekst_zoekertje': None,
    },
    'fotos': [
        {'bestand': 'fotos/01-overzicht.jpg', 'omschrijving': 'Overzicht'},
        {'bestand': 'fotos/02-achterzijde.jpg', 'omschrijving': 'Achterzijde'},
        {'bestand': 'fotos/03-bodemplaat.jpg', 'omschrijving': 'Bodemplaat'},
    ],
    'waarschuwingen': ['Voorbeeld: een vierde foto uit de chat was niet beschikbaar.'],
}


def photo(label, colour):
    image = Image.new('RGB', (480, 320), colour)
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 150, 420, 230), fill=(240, 240, 240))
    draw.ellipse((100, 200, 170, 270), fill=(30, 30, 30))
    draw.ellipse((310, 200, 380, 270), fill=(30, 30, 30))
    draw.text((20, 20), 'VOORBEELD - ' + label, fill=(255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=85)
    return buffer.getvalue()


def build():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(zipfile.ZipInfo('model.json', STAMP), json.dumps(PACKAGE, ensure_ascii=False, indent=2) + '\n')
        for item, colour in zip(PACKAGE['fotos'], [(40, 90, 140), (140, 60, 40), (70, 110, 60)]):
            archive.writestr(zipfile.ZipInfo(item['bestand'], STAMP), photo(item['omschrijving'], colour))
    return buffer.getvalue()


if __name__ == '__main__':
    TARGET.write_bytes(build())
    print('Gemaakt:', TARGET)
