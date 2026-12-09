"""Sankys · Colecciones generativas de la semana.

Cada lunes arma colecciones temáticas a partir del catálogo (feeds/productos.json, que genera seo_build.py):
  - de temporada según el calendario comercial peruano (Navidad, Año Nuevo, verano, clases, Madre, Padre,
    Fiestas Patrias, invierno, Cyber/Black Friday),
  - «Arma tu negocio» (heladería, juguería, panadería, pollería, bodega, snacks…), rotando cada semana,
  - «Regalos hasta S/ 200».
Solo productos disponibles y con foto; máximo 3 por subcategoría; el orden cambia cada semana (semilla = semana ISO).
Textos: plantillas propias; si existe el secreto GEMINI_API_KEY, Gemini los reescribe (si falla, quedan las plantillas).

Salida:
  feeds/colecciones.json   la tienda lo lee para mostrar «Colecciones de la semana»
  c/ y c/<slug>/           páginas estáticas (SEO/GEO) con ItemList; seo_build.py las suma al sitemap
"""
import datetime as dt
import json
import os
import random
import re
import shutil
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seo_build as sb  # noqa: E402

RAIZ = sb.RAIZ
POR_COL = 12
MAX_POR_CAT = 3

# (slug, título, emoji, texto, regex de inclusión, regex de exclusión, filtro extra)
TEMPORADA = {
    'navidad': ('Navidad en casa', '🎄', 'Lo que más se regala y se usa en la cena navideña: menaje, cuchillos, ollas y electrodomésticos.',
                r'olla|sart[eé]n|wok|cuchillo|bater[ií]a|vajilla|tetera|reposter|licuadora|batidora|horno|cafeter', r'industrial|inox|gastronorm'),
    'ano-nuevo': ('Fiesta de Año Nuevo', '🥂', 'Bebidas frías, hielo y cocina para recibir el año con la familia o en tu negocio.',
                  r'visicooler|friobar|hielo|refresquer|licuadora|cooler|dispensador', r''),
    'verano': ('Verano: frío que vende', '☀️', 'Helados, raspadillas, refrescos y frío para la temporada de más venta del año.',
               r'helad|raspadill|cremol|refresquer|visicooler|congelador|paleter|bingsu|exprimidor|extractor|hielo', r''),
    'clases': ('Regreso a clases', '🎒', 'Desayunos y loncheras más rápidos: sandwicheras, waffleras, licuadoras y menaje práctico.',
               r'waffl|wafle|panini|sandwich|licuadora|tetera|sart[eé]n|olla|cafeter', r'industrial'),
    'madre': ('Día de la Madre', '💐', 'Regalos útiles para mamá: menaje de calidad, ollas, sartenes y electrodomésticos.',
              r'olla|sart[eé]n|wok|bater[ií]a|vajilla|tetera|reposter|licuadora|cafeter|batidora', r'industrial|inox'),
    'padre': ('Día del Padre', '🔪', 'Para el papá que cocina o emprende: cuchillos, planchas, freidoras y café.',
              r'cuchillo|plancha|freidora|cafeter|caf[eé]|parrill', r''),
    'fiestas-patrias': ('Fiestas Patrias', '🇵🇪', 'Equipa tu cocina o tu negocio para la semana de más celebraciones: freidoras, línea caliente y frío.',
                        r'freidora|broster|l[ií]nea caliente|cocina industrial|visicooler|plancha|vitrina caliente', r''),
    'invierno': ('Invierno: lo caliente vende', '☕', 'Café, chocolate, hornos y línea caliente para los meses fríos.',
                 r'caf[eé]|chocolate|horno|l[ií]nea caliente|hervidor|percolador|tetera|olla|vitrina caliente', r''),
    'cyber': ('Cyber y Black Friday', '🏷️', 'Los equipos más buscados del catálogo para aprovechar la temporada de compras.',
              r'licuadora|horno|freidora|visicooler|cafeter|batidora|cuchillo|sart[eé]n', r''),
}
NEGOCIOS = [
    ('heladeria', 'Arma tu heladería', '🍦', 'Máquinas de helado soft y artesanal, conos y congeladoras exhibidoras para empezar o crecer.',
     r'helad|cono|paleter|bingsu|poza|congelador exhibidor', r''),
    ('jugueria-cafeteria', 'Arma tu juguería o cafetería', '🥤', 'Extractores, licuadoras, refresqueras y máquinas de café.',
     r'extractor|exprimidor|licuadora|refresquer|cremol|caf[eé]|dispensador', r''),
    ('panaderia', 'Arma tu panadería y pastelería', '🥐', 'Hornos, amasadoras, batidoras, laminadoras y vitrinas pasteleras.',
     r'horno|amasador|batidora|laminador|rebanador|divisora|pastel|reposter', r''),
    ('polleria-restaurante', 'Arma tu pollería o restaurante', '🍗', 'Freidoras, brosteras, cocinas industriales, línea caliente y procesamiento.',
     r'freidora|broster|cocina industrial|l[ií]nea caliente|plancha|desplumador|pelador de papa|picador de papa|gastronorm', r''),
    ('bodega-minimarket', 'Arma tu bodega o minimarket', '🏪', 'Visicoolers, congeladoras y vitrinas para exhibir y conservar.',
     r'visicooler|friobar|congeladora|conservadora|cooler|vitrina refrigerada', r''),
    ('snacks-eventos', 'Snacks para eventos y kioscos', '🍿', 'Pop corn, algodón de azúcar, crepes, waffles, hot dog y más para vender en eventos.',
     r'pop ?corn|algod|crep|waffl|wafle|donut|hot dog|barquill|chocolate', r''),
    ('carniceria-embutidos', 'Carnicería y embutidos', '🥩', 'Moledores, cortadores, embutidoras, empacadoras al vacío y frío.',
     r'moledor|cortador de (embutidos|huesos)|embutidor|vac[ií]o|formador de hamburguesas|sierra', r''),
]


def temporadas(hoy):
    """Temporadas activas (en orden de prioridad) para la semana que empieza en `hoy`."""
    a = hoy.year

    def domingo(mes, n):  # n-ésimo domingo del mes
        d = dt.date(a, mes, 1)
        d += dt.timedelta(days=(6 - d.weekday()) % 7)
        return d + dt.timedelta(weeks=n - 1)

    def entre(d1, d2):
        return d1 <= hoy <= d2 or d1 <= hoy + dt.timedelta(days=6) <= d2

    r = []
    if entre(dt.date(a, 12, 1), dt.date(a, 12, 25)):
        r.append('navidad')
    if entre(dt.date(a, 12, 20), dt.date(a, 12, 31)) or entre(dt.date(a, 1, 1), dt.date(a, 1, 6)):
        r.append('ano-nuevo')
    if hoy.month in (12, 1, 2, 3) and not (hoy.month == 12 and hoy.day < 10):
        r.append('verano')
    if entre(dt.date(a, 2, 15), dt.date(a, 3, 31)):
        r.append('clases')
    if entre(domingo(5, 2) - dt.timedelta(days=21), domingo(5, 2)):
        r.append('madre')
    if entre(domingo(6, 3) - dt.timedelta(days=21), domingo(6, 3)):
        r.append('padre')
    if entre(dt.date(a, 7, 1), dt.date(a, 7, 29)):
        r.append('fiestas-patrias')
    if hoy.month in (6, 7, 8):
        r.append('invierno')
    if entre(dt.date(a, 11, 1), dt.date(a, 11, 30)):
        r.append('cyber')
    return r


def elegir(ps, inc, exc, semilla, extra=None):
    ri, re_ = re.compile(inc, re.I), re.compile(exc, re.I) if exc else None
    cand = []
    for p in ps:
        t = f"{p['titulo']} {p['categoria']}"
        if ri.search(t) and not (re_ and re_.search(t)) and (extra is None or extra(p)):
            cand.append(p)
    rnd = random.Random(semilla)
    rnd.shuffle(cand)
    out, porcat = [], {}
    for p in cand:
        if porcat.get(p['categoria'], 0) >= MAX_POR_CAT:
            continue
        porcat[p['categoria']] = porcat.get(p['categoria'], 0) + 1
        out.append(p)
        if len(out) == POR_COL:
            break
    return out


def gemini(cols):
    """Reescribe título y texto con Gemini (opcional). Devuelve True si aplicó."""
    clave = os.environ.get('GEMINI_API_KEY', '').strip()
    if not clave:
        return False
    modelo = os.environ.get('GEMINI_MODELO', 'gemini-2.5-flash')
    pedido = [{'slug': c['slug'], 'titulo': c['titulo'], 'texto': c['texto'],
               'productos': [x['titulo'] for x in c['_p'][:6]]} for c in cols]
    prompt = ('Eres redactor comercial de una tienda online peruana (Sankys). Para cada colección, reescribe "titulo" '
              '(máx. 40 caracteres, sin emojis) y "texto" (máx. 160 caracteres, español de Perú, concreto, sin '
              'superlativos falsos, sin precios, sin inventar características). Devuelve SOLO un JSON: '
              '[{"slug":..., "titulo":..., "texto":...}].\n' + json.dumps(pedido, ensure_ascii=False))
    body = json.dumps({'contents': [{'parts': [{'text': prompt}]}],
                       'generationConfig': {'responseMimeType': 'application/json', 'temperature': 0.7}}).encode()
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent'
    try:
        req = urllib.request.Request(url, body, {'Content-Type': 'application/json', 'x-goog-api-key': clave})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode())
        res = json.loads(d['candidates'][0]['content']['parts'][0]['text'])
        nuevo = {x['slug']: x for x in res if isinstance(x, dict)}
        for c in cols:
            n = nuevo.get(c['slug']) or {}
            t, x = str(n.get('titulo') or '').strip(), str(n.get('texto') or '').strip()
            if 4 <= len(t) <= 50:
                c['titulo'] = t
            if 20 <= len(x) <= 200:
                c['texto'] = x
        return True
    except Exception as ex:  # sin IA: quedan las plantillas
        print('Gemini no disponible, se usan plantillas:', ex)
        return False


def main():
    hoy = dt.date.fromisoformat(os.environ['FECHA']) if os.environ.get('FECHA') else dt.date.today()
    lunes = hoy - dt.timedelta(days=hoy.weekday())
    anio, sem, _ = lunes.isocalendar()
    semilla = anio * 100 + sem
    MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
             'noviembre', 'diciembre']
    sb.HOY_TXT = f'{MESES[lunes.month - 1]} de {lunes.year}'
    d = json.load(open(os.path.join(RAIZ, 'feeds/productos.json'), encoding='utf-8'))
    ps = [p for p in d['productos'] if p.get('disponibilidad') == 'Disponible' and p.get('imagen')]
    if len(ps) < 20:
        raise SystemExit('Catálogo insuficiente: no se toca nada')

    cols = []

    def sumar(slug_, tit, emo, txt, inc, exc, extra=None, minimo=6):
        l = elegir(ps, inc, exc, f'{semilla}-{slug_}', extra)
        if len(l) >= minimo:
            cols.append({'slug': slug_, 'titulo': tit, 'emoji': emo, 'texto': txt, '_p': l})

    casa = lambda p: p['seccion'] == 'Hogar' or p['precio_pen_con_igv'] <= 600   # temporadas de regalo: menaje y equipos de casa
    for t in temporadas(lunes)[:2]:
        sumar(t, *TEMPORADA[t], casa if t in ('navidad', 'clases', 'madre', 'padre') else None)
    # 2 negocios por semana, rotando
    k = sem % len(NEGOCIOS)
    for n in (NEGOCIOS[k], NEGOCIOS[(k + 3) % len(NEGOCIOS)]):
        sumar(*n)
    sumar('regalos-200', 'Regalos hasta S/ 200', '🎁', 'Ideas útiles para regalar sin pasar de S/ 200 (IGV incluido).',
          r'.', r'industrial|inox|gastronorm|repuesto', lambda p: 0 < p['precio_pen_con_igv'] <= 200)
    if not cols:
        raise SystemExit('Sin colecciones esta semana')
    ia = gemini(cols)

    # ---------- Páginas estáticas c/ ----------
    base_c = os.path.join(RAIZ, 'c')
    if os.path.isdir(base_c):
        shutil.rmtree(base_c)   # cada semana se reemplazan (las de la semana pasada salen del sitemap)
    BASE, M = sb.BASE, sb.MARCA_SITIO
    rel_p = lambda url: '../../' + url.replace(BASE, '')
    for c in cols:
        ruta = f"c/{c['slug']}/"
        m_html, m_ld = sb.migas([('Inicio', ''), ('Colecciones', 'c/'), (c['titulo'], None)], 2)
        filas = ''.join(f'<tr><td><a href="{rel_p(x["url"])}">{sb.e(x["titulo"])}</a></td><td>{sb.e(x["marca"])}</td>'
                        f'<td>{sb.money(x["precio_pen_con_igv"])}</td></tr>' for x in c['_p'])
        cuerpo = (f'{m_html}<h1>{sb.e(c["titulo"])}</h1><p class="resumen"><strong>En resumen:</strong> {sb.e(c["texto"])} '
                  f'{len(c["_p"])} productos disponibles, precios con IGV de {sb.HOY_TXT}.</p>'
                  f'<table class="lista"><tr><th>Producto</th><th>Marca</th><th>Precio con IGV</th></tr>{filas}</table>'
                  f'<p class="cta"><a class="btn" href="../../#col={c["slug"]}">Ver la colección en la tienda</a></p>')
        il = {'@context': 'https://schema.org', '@type': 'ItemList', 'name': c['titulo'], 'description': c['texto'],
              'numberOfItems': len(c['_p']), 'itemListElement': [
                  {'@type': 'ListItem', 'position': i + 1, 'url': x['url'], 'name': x['titulo']} for i, x in enumerate(c['_p'])]}
        sb.escribir(ruta + 'index.html', sb.pagina(f'{c["titulo"]} | {M} Perú', f'{c["texto"]}'[:300], ruta, cuerpo,
                                                  [il, m_ld], c['_p'][0]['imagen'], 2))
    m_html, m_ld = sb.migas([('Inicio', ''), ('Colecciones', None)], 1)
    cuerpo = (f'{m_html}<h1>Colecciones de la semana · {M}</h1><p class="resumen">Selecciones temáticas que cambian cada '
              f'lunes. Semana del {lunes.strftime("%d/%m/%Y")}.</p><ul class="cats">' +
              ''.join(f'<li><a href="{c["slug"]}/">{sb.e(c["titulo"])}</a> <small>{len(c["_p"])}</small></li>' for c in cols) + '</ul>')
    sb.escribir('c/index.html', sb.pagina(f'Colecciones de la semana | {M}', 'Selecciones temáticas de productos que cambian cada lunes.',
                                          'c/', cuerpo, [m_ld], '', 1))

    sal = {'semana': f'{anio}-W{sem:02d}', 'desde': lunes.isoformat(), 'ia': ia,
           'colecciones': [{'slug': c['slug'], 'titulo': c['titulo'], 'emoji': c['emoji'], 'texto': c['texto'],
                            'ids': [x['id'] for x in c['_p']]} for c in cols]}
    sb.escribir('feeds/colecciones.json', json.dumps(sal, ensure_ascii=False, separators=(',', ':')))
    print(f"Colecciones {sal['semana']}: " + ' · '.join(f"{c['slug']} ({len(c['_p'])})" for c in cols) + (' · IA' if ia else ''))


if __name__ == '__main__':
    main()
