from collections import Counter
from html.parser import HTMLParser
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parent
web = root.parent.parent/'web'
out = web/'out'
home = out/'index.html'
fixture = (root/'catalogo.json').read_bytes()
assert hashlib.sha256(fixture).hexdigest() == '42156a96f6d84325eb716a77133c555ef9f3fb78b62b69105a51db416bd5f7b3'
catalog = json.loads(fixture)
courses = catalog['courses']
institution = catalog['institution']
assert len(courses) == 2
fallback = 'Ruta de programa no válida'


class Document(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links, self.text, self.ld, self.scripts = [], [], [], []
        self.canonical, self.title, self.templates = [], [], []
        self.resources = []
        self.context = None
        self.raw = path.read_text()
        self.feed(self.raw)
        self.close()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        for key in ['src','href']:
            url = data.get(key) or ''
            if url.startswith('/_next/static/'):
                self.resources.append(unquote(urlsplit(url).path))
        if tag == 'a' and 'href' in data:
            self.links.append(data['href'])
        if tag == 'link' and data.get('rel') == 'canonical':
            self.canonical.append(data['href'])
        if tag == 'template' and 'data-dgst' in data:
            self.templates.append(data['data-dgst'])
        if tag == 'script':
            self.context = 'ld' if data.get('type') == 'application/ld+json' else 'script'
        if tag in ['style','title','body']:
            self.context = tag

    def handle_endtag(self, tag):
        if tag in ['style','title','script','body']:
            self.context = 'body' if tag != 'body' else None

    def handle_data(self, data):
        if self.context == 'ld':
            self.ld.append(json.loads(data))
        if self.context == 'script':
            self.scripts.append(data)
        if self.context == 'title':
            self.title.append(data)
        if self.context == 'body':
            self.text.append(data)

front = Document(home)
paths = sorted(out.rglob('*'))
assert all(not path.is_symlink() for path in paths)
assert not any('admin' in path.relative_to(out).parts for path in paths)
assert not (out/'admin').exists()
for name in ('index.html', 'courses/index.html', 'compare/index.html',
             'privacidad/index.html', 'terminos/index.html'):
    assert (out/name).is_file(), name
html = [path for path in paths if path.is_file() and path.suffix == '.html']
assert all(b'CA2_INTERNAL_SENTINEL' not in p.read_bytes() for p in html)
manifest = json.loads((web/'.next/prerender-manifest.json').read_text())
routes = {p for p in manifest['routes'] if p.startswith('/courses/')}
expected = {f"/courses/{institution['slug']}/{c['slug']}" for c in courses}
assert routes == expected, routes
log = sys.stdin.read().splitlines()
calls = Counter(line[len('fixture: '):] for line in log if line.startswith('fixture: /rest/v1/'))
assert set(calls) == {'/rest/v1/institutions','/rest/v1/courses_public_effective','/rest/v1/categories'}
assert any('Collecting page data using 1 worker' in line for line in log)
assert 'Next salida 0 señal null' in log
assert not any('fixture: solicitud no prevista' in line or 'Error generating static params' in line
               for line in log)
details = []
for c in courses:
    route = f"/courses/{institution['slug']}/{c['slug']}"
    assert manifest['routes'][route]['srcRoute'] == '/courses/[institution]/[slug]'
    assert any('● ' + route in line for line in log)
    detail = out/route[1:]/'index.html'
    page = Document(detail)
    checks = {
        'portada': home.is_file(),
        'detalle': detail.is_file(),
        'nombre_portada': c['name'] in front.raw and c['id'] in front.raw,
        'nombre_detalle': c['name'] in page.raw,
        'sin_fallback': fallback not in page.raw,
    }
    assert all(checks.values()), route
    ld, = page.ld
    metadata = {
        'titulo': page.title == [c['name'] + ' - ' + institution['name'] + ' | StudIAMatch'],
        'canonical': page.canonical == ['https://studiamatch.com' + route + '/'],
        'json_ld': ld['@type'] == 'Course' and ld['name'] == c['name']
            and ld['provider']['name'] == institution['name'] and ld['offers']['price'] == c['price_pen']
            and ld['offers']['priceCurrency'] == 'PEN' and ld['url'] == c['url'],
    }
    assert all(metadata.values()), route
    details.append({'ruta':route, 'id':c['id'], 'aserciones':checks, 'coincidencias':metadata})
resources = [url for page in html for url in Document(page).resources]
missing = [path for path in sorted(set(resources)) if not (out/path[1:]).is_file()]
assert not missing, missing
result = {
    'detalles':details, 'lecturas_en_memoria':calls,
    'export':{'archivos':sum(p.is_file() for p in paths), 'html':len(html),
              'admin_html':len([p for p in html if 'admin' in p.relative_to(out).parts]),
              'referencias_static':len(resources), 'faltantes':missing}
}
assert result['export']['admin_html'] == 0
files = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in paths if p.is_file()}
print(json.dumps({'resultado': result, 'archivos': files}, ensure_ascii=False))
