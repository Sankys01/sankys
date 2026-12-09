"""Sankys · Generador SEO + GEO (búsqueda clásica, IAs y agentes de compra).

Crea páginas HTML estáticas (sin JavaScript) que Google, Bing, ChatGPT, Gemini, Claude y Perplexity
pueden leer y citar:
  p/<id>/            ficha por producto (Product + Offer + BreadcrumbList en JSON-LD, resumen citable)
  s/                 índice de secciones (hub interno)
  s/<seccion>/       sección (Hogar, Tecnología, Industria, Emprendedores)
  s/<seccion>/<cat>/ subcategoría con tabla comparativa (ItemList)
  sitemap.xml        todas las URLs con fecha (lastmod)
  feeds/google.tsv   feed Google Merchant Center · feeds/meta.tsv feed Meta (Facebook/Instagram/WhatsApp)
  feeds/productos.json  feed JSON abierto (agentes / ChatGPT cuando aprueben el feed ACP)
  llms.txt           índice en Markdown para modelos de lenguaje
Variables de entorno: SITIO_BASE (URL pública) y SITIO_MARCA (nombre comercial).
Precios al público (PVP con IGV) y feeds de Google/Meta.

Uso:  python scripts/seo_build.py [archivo.json]   (sin argumento: descarga la API de config.js)
"""
import datetime as dt
import html
import json
import os
import re
import sys
import shutil
import unicodedata
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.environ.get('SITIO_BASE', 'https://sankys01.github.io/sankys/')
MARCA_SITIO = os.environ.get('SITIO_MARCA', 'Sankys')
SECCIONES = [
    ('Hogar', 'Cocina, menaje y electrodomésticos para casa'),
    ('Tecnología', 'Equipos y accesorios tecnológicos'),
    ('Industria', 'Equipamiento comercial e industrial: frío, calor, panadería y maquinaria'),
    ('Emprendedores', 'Máquinas para iniciar o crecer tu negocio: helados, snacks, bebidas y más'),
]
R_HOGAR = re.compile(r'^(oster|gibson|mr\.? ?coffee)$', re.I)
R_TEC = re.compile(r'tecnolog|celular|laptop|computad|tablet|televis|smart ?tv|audio|parlante|aud[ií]fono', re.I)
R_EMP = re.compile(r'helado|cono|paleter|bingsu|raspadill|cremol|refresquer|pop ?corn|algod|crep|waffl|wafle|panini|donut|hot dog|chocolate|barquill|sellador de vasos|deshidrat|caf[eé]|combo|hielo gourmet|exprimidor|extractor|ca[ñn]a', re.I)
DISP = {'Activo': ('InStock', 'Disponible', 'in_stock'),
        'Próximo ingreso': ('BackOrder', 'Próximo ingreso', 'backorder'),
        'Agotado': ('OutOfStock', 'Agotado', 'out_of_stock')}

e = lambda s: html.escape(str(s or ''), quote=True)


def slug(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-') or 'x'


def seccion(p):
    fija = next((n for n, _ in SECCIONES if slug(n) == slug(p.get('seccion') or '')), None)
    if fija:
        return fija
    if p.get('familia') == 'MENAJE' or R_HOGAR.match(p.get('marca') or ''):
        return 'Hogar'
    if R_TEC.search((p.get('categoria') or '') + ' ' + (p.get('familia') or '')):
        return 'Tecnología'
    if R_EMP.search(p.get('categoria') or ''):
        return 'Emprendedores'
    return 'Industria'


def money(n):
    return 'S/ {:,.2f}'.format(float(n or 0))


def cargar():
    if len(sys.argv) > 1:
        return json.load(open(sys.argv[1], encoding='utf-8'))
    cfg = open(os.path.join(RAIZ, 'config.js'), encoding='utf-8').read()
    api = re.search(r"api:\s*'([^']+)'", cfg).group(1)
    with urllib.request.urlopen(api + '?accion=productos', timeout=120) as r:
        d = json.loads(r.read().decode('utf-8'))
    if not d.get('ok'):
        raise SystemExit('API sin datos')
    return d


def foto(p, espejo):
    for u in [p.get('foto')] + list(p.get('fotos') or []):
        if not u:
            continue
        m = re.search(r'/d/([\w-]{20,})|[?&]id=([\w-]{20,})', u)
        i = m and (m.group(1) or m.group(2))
        if i and i in espejo:
            return BASE + 'assets/d/' + i + '.webp'
        if i:
            return 'https://lh3.googleusercontent.com/d/' + i + '=w1000'
        return u
    return ''


def pagina(titulo, desc, ruta, cuerpo, jsonld, img='', nivel=1):
    rel = '../' * nivel
    ld = '\n'.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False) + '</script>' for x in jsonld)
    return f'''<!doctype html>
<html lang="es-PE"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titulo)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{BASE}{ruta}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">
<meta property="og:type" content="website"><meta property="og:site_name" content="{MARCA_SITIO}">
<meta property="og:title" content="{e(titulo)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{BASE}{ruta}">{f'<meta property="og:image" content="{e(img)}">' if img else ''}
<meta property="og:locale" content="es_PE"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{rel}assets/icon-32.png"><link rel="stylesheet" href="{rel}seo.css">
{ld}
</head><body>
<header><a class="logo" href="{rel}">{MARCA_SITIO}</a> <nav><a href="{rel}s/">Secciones</a> · <a href="{rel}c/">Colecciones</a> · <a href="{rel}">Catálogo interactivo</a> · <a href="https://www.youtube.com/channel/UCgdLai7Q6Rw1BjujAqD9WQg" rel="noopener">YouTube</a></nav></header>
<main>{cuerpo}</main>
<footer>{MARCA_SITIO} · Perú · Precios en soles con IGV · {HOY_TXT}</footer>
</body></html>'''


def migas(items, nivel):
    rel = '../' * nivel
    html_ = ' › '.join(f'<a href="{rel}{r}">{e(n)}</a>' if r is not None else e(n) for n, r in items)
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i + 1, 'name': n, **({'item': BASE + r} if r is not None else {})}
        for i, (n, r) in enumerate(items)]}
    return f'<nav class="migas">{html_}</nav>', ld


def escribir(ruta, contenido):
    f = os.path.join(RAIZ, ruta)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    try:
        if open(f, encoding='utf-8').read() == contenido:
            return False
    except FileNotFoundError:
        pass
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(contenido)
    return True


def fecha(ruta, cambio, hoy):
    return hoy if cambio or ruta not in PREV else dt.date.fromisoformat(PREV[ruta])


def main():
    global HOY_TXT
    d = cargar()
    cfg = d.get('config') or {}
    wa = re.sub(r'\D', '', str(cfg.get('whatsapp') or ''))
    hoy = dt.date.today()
    MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre']
    HOY_TXT = f"{MESES[hoy.month - 1]} de {hoy.year}"
    # lastmod previo: una URL solo cambia de fecha si su contenido cambió
    global PREV
    try:
        PREV = dict(re.findall(r'<loc>' + re.escape(BASE) + r'([^<]*)</loc><lastmod>([^<]+)</lastmod>',
                               open(os.path.join(RAIZ, 'sitemap.xml'), encoding='utf-8').read()))
    except Exception:
        PREV = {}
    try:
        espejo = set(json.load(open(os.path.join(RAIZ, 'assets/d/index.json'))))
    except Exception:
        espejo = set()
    ps = [p for p in d.get('productos', []) if p.get('estado') != 'Oculto' and float(p.get('pvp') or 0) > 0]
    if not ps:
        raise SystemExit('Sin productos: no se toca nada')
    for p in ps:
        p['_s'] = seccion(p)
        p['_cat'] = p.get('categoria') or 'Otros'
        p['_url'] = f"p/{slug(p['id'])}/"
        p['_img'] = foto(p, espejo)
    org = {'@type': 'Organization', 'name': MARCA_SITIO, 'url': BASE, 'logo': BASE + 'assets/icon-192.png',
           'areaServed': 'PE', 'sameAs': ['https://www.youtube.com/channel/UCgdLai7Q6Rw1BjujAqD9WQg'], 'contactPoint': {'@type': 'ContactPoint', 'contactType': 'sales',
                                               'telephone': '+' + wa, 'availableLanguage': 'es'}}
    urls = [('', hoy)]

    # ---------- Fichas de producto ----------
    for p in ps:
        s, cat = p['_s'], p['_cat']
        sec_r, cat_r = f's/{slug(s)}/', f's/{slug(s)}/{slug(cat)}/'
        disp = DISP.get(p.get('estado'), DISP['Activo'])
        marca = p.get('marca') or ''
        nombre = p.get('nombre') or p['id']
        resumen = (p.get('descripcion') or '').strip() or (
            f"{nombre.rstrip('. ')}{', marca ' + marca if marca else ''}. Categoría {cat} ({s}).")
        desc = (f"{nombre} · {money(p['pvp'])} con IGV · {disp[1]} · Envío a todo el Perú. {resumen}")[:300]
        m_html, m_ld = migas([('Inicio', ''), (s, sec_r), (cat, cat_r), (nombre, None)], 2)
        txt_wa = (f"Hola {MARCA_SITIO}, quiero cotizar: {nombre} (código {p.get('codigo') or p['id']}).")
        filas = [('Código', p.get('codigo') or p['id']), ('Marca', marca), ('Sección', s), ('Categoría', cat),
                 ('Precio (PVP con IGV)', money(p['pvp'])),
                 ('Disponibilidad', disp[1]),
                 ('Ideal para', p.get('ideal') or ''), ('Precios de', HOY_TXT)]
        comp = [c for c in (p.get('complementos') or []) if c]
        cuerpo = f'''{m_html}
<article itemscope>
<h1>{e(nombre)}</h1>
{f'<img src="{e(p["_img"])}" alt="{e(nombre)}" width="600" height="600" loading="eager">' if p['_img'] else ''}
<p class="resumen"><strong>En resumen:</strong> {e(resumen)}{' Ideal para: ' + e(p.get('ideal')) if p.get('ideal') else ''}</p>
<table class="ficha">{''.join(f'<tr><th>{e(k)}</th><td>{e(v)}</td></tr>' for k, v in filas if v)}</table>
<p class="cta"><a class="btn" href="https://wa.me/{wa}?text={urllib.request.quote(txt_wa)}">Cotizar por WhatsApp</a>
<a class="btn ghost" href="../../?p={urllib.request.quote(p['id'])}">Ver fotos y agregar al pedido</a></p>
{f'<p>Se complementa con: ' + ' · '.join(e(c) for c in comp) + '</p>' if comp else ''}
<p>Más en <a href="../../{cat_r}">{e(cat)}</a> y <a href="../../{sec_r}">{e(s)}</a>.</p>
</article>'''
        offer = {'@type': 'Offer', 'price': f"{float(p.get('pvp') or 0):.2f}", 'priceCurrency': 'PEN',
                 'availability': 'https://schema.org/' + disp[0], 'itemCondition': 'https://schema.org/NewCondition',
                 'url': BASE + p['_url'], 'seller': {'@type': 'Organization', 'name': MARCA_SITIO},
                 'areaServed': 'PE'}
        prod = {'@context': 'https://schema.org', '@type': 'Product', 'name': nombre, 'sku': p['id'],
                'mpn': p.get('codigo') or p['id'], 'description': resumen, 'category': f'{s} > {cat}',
                'url': BASE + p['_url']}
        prod['offers'] = offer
        if marca:
            prod['brand'] = {'@type': 'Brand', 'name': marca}
        if p['_img']:
            prod['image'] = [p['_img']]
        c_ = escribir(p['_url'] + 'index.html', pagina(f"{nombre} | {money(p['pvp'])} | {MARCA_SITIO} Perú", desc,
                                                   p['_url'], cuerpo, [prod, m_ld], p['_img'], 2))
        urls.append((p['_url'], fecha(p['_url'], c_, hoy)))

    # ---------- Secciones y subcategorías ----------
    def tabla(lista, nivel):
        rel = '../' * nivel
        return ('<table class="lista"><tr><th>Producto</th><th>Marca</th>' + '<th>Precio con IGV</th>' + '<th>Estado</th></tr>' +
                ''.join(f'<tr><td><a href="{rel}{x["_url"]}">{e(x.get("nombre"))}</a></td><td>{e(x.get("marca"))}</td>'
                        + f'<td>{money(x["pvp"])}</td>' + f'<td>{DISP.get(x.get("estado"), DISP["Activo"])[1]}</td></tr>' for x in lista) +
                '</table>')

    def hechos(lista):
        marcas = sorted({x.get('marca') for x in lista if x.get('marca')})
        disp = sum(1 for x in lista if x.get('estado') == 'Activo')
        precios = sorted(float(x['pvp']) for x in lista)
        return (f"{len(lista)} modelo{'s' if len(lista) != 1 else ''}"
                f"{' de ' + ', '.join(marcas[:6]) if marcas else ''}, desde {money(precios[0])} hasta {money(precios[-1])} "
                f"(PVP con IGV); {disp} disponible{'s' if disp != 1 else ''}. Precios de {HOY_TXT}.")

    hub = []
    for s, txt in SECCIONES:
        ls = [p for p in ps if p['_s'] == s]
        sr = f's/{slug(s)}/'
        cats = {}
        for p in ls:
            cats.setdefault(p['_cat'], []).append(p)
        hub.append((s, txt, sr, len(ls), cats))
        if not ls:
            continue
        m_html, m_ld = migas([('Inicio', ''), ('Secciones', 's/'), (s, None)], 2)
        cuerpo = (f'{m_html}<h1>{e(s)} · {MARCA_SITIO} Perú</h1><p class="resumen"><strong>En resumen:</strong> {e(txt)}. '
                  f'{e(hechos(ls))}</p><h2>Subcategorías</h2><ul class="cats">' +
                  ''.join(f'<li><a href="{slug(c)}/">{e(c)}</a> <small>{len(v)}</small></li>' for c, v in sorted(cats.items())) +
                  '</ul>')
        il = {'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': s, 'url': BASE + sr,
              'about': txt, 'isPartOf': {'@type': 'WebSite', 'name': MARCA_SITIO, 'url': BASE}}
        c_ = escribir(sr + 'index.html', pagina(f'{s}: {len(ls)} productos con precio en soles | {MARCA_SITIO}',
                                           f'{txt}. {hechos(ls)}'[:300], sr, cuerpo, [il, m_ld], '', 2))
        urls.append((sr, fecha(sr, c_, hoy)))
        for c, v in cats.items():
            v.sort(key=lambda x: (x.get('estado') != 'Activo', float(x['pvp']), x.get('nombre') or ''))
            cr = sr + slug(c) + '/'
            m_html, m_ld = migas([('Inicio', ''), ('Secciones', 's/'), (s, sr), (c, None)], 3)
            cuerpo = (f'{m_html}<h1>{e(c)}: precios en Perú ({hoy.strftime("%m/%Y")})</h1>'
                      f'<p class="resumen"><strong>En resumen:</strong> {e(hechos(v))}</p>{tabla(v, 3)}')
            il = {'@context': 'https://schema.org', '@type': 'ItemList', 'name': c, 'numberOfItems': len(v),
                  'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'url': BASE + x['_url'], 'name': x.get('nombre')}
                                      for i, x in enumerate(v)]}
            c_ = escribir(cr + 'index.html', pagina(f'{c} – precios {hoy.strftime("%m/%Y")} | {MARCA_SITIO} Perú',
                                               f'{c} en Perú: {hechos(v)}'[:300], cr, cuerpo, [il, m_ld],
                                               v[0]['_img'], 3))
            urls.append((cr, fecha(cr, c_, hoy)))

    m_html, m_ld = migas([('Inicio', ''), ('Secciones', None)], 1)
    intro = (f'{len(ps)} productos con precio al público en soles (IGV incluido), organizados en 4 secciones. Precios de {HOY_TXT}.')
    cuerpo = (f'{m_html}<h1>Secciones del catálogo {MARCA_SITIO}</h1><p class="resumen">{intro}</p>' +
              ''.join(f'<h2>{"<a href=" + chr(34) + slug(s) + "/" + chr(34) + ">" + e(s) + "</a>" if n else e(s) + " (próximamente)"}</h2>'
                      f'<p>{e(t)}</p>' + ('<ul class="cats">' + ''.join(
                          f'<li><a href="{slug(s)}/{slug(c)}/">{e(c)}</a> <small>{len(v)}</small></li>' for c, v in sorted(cs.items())) + '</ul>' if n else '')
                      for s, t, _, n, cs in hub))
    web = {'@context': 'https://schema.org', '@type': 'WebSite', 'name': MARCA_SITIO, 'url': BASE, 'inLanguage': 'es-PE',
           'publisher': org}
    c_ = escribir('s/index.html', pagina(f'Secciones: Hogar, Tecnología, Industria y Emprendedores | {MARCA_SITIO}',
                                    (f'Catálogo {MARCA_SITIO}: {len(ps)} productos con precio en soles. Hogar, Industria, Emprendedores y Tecnología.'),
                                    's/', cuerpo, [web, {'@context': 'https://schema.org', **org}, m_ld], '', 1))
    urls.append(('s/', fecha('s/', c_, hoy)))

    # ---------- Colecciones de la semana (las crea scripts/colecciones.py; aquí solo se suman al sitemap) ----------
    colecs = []
    try:
        cj = json.load(open(os.path.join(RAIZ, 'feeds/colecciones.json'), encoding='utf-8'))
        f_col = dt.date.fromisoformat(cj['desde'])
        colecs = [c for c in cj.get('colecciones', []) if os.path.exists(os.path.join(RAIZ, 'c', c['slug'], 'index.html'))]
        if colecs:
            urls.append(('c/', f_col))
            urls.extend((f"c/{c['slug']}/", f_col) for c in colecs)
    except Exception:
        pass

    # ---------- Sitemap ----------
    urls[0] = ('', max(f for _, f in urls[1:]))   # portada: fecha del último cambio real
    escribir('sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
             ''.join(f'<url><loc>{BASE}{u}</loc><lastmod>{f.isoformat()}</lastmod></url>\n' for u, f in urls) + '</urlset>\n')

    # ---------- Feeds ----------
    cols = ['id', 'title', 'description', 'link', 'image_link', 'availability', 'price', 'brand', 'condition',
            'product_type', 'identifier_exists', 'mpn']
    lim = lambda s: re.sub(r'[\t\r\n]+', ' ', str(s or '')).strip()
    filas = ['\t'.join(cols)]
    abiertos = []
    for p in ps:
        disp = DISP.get(p.get('estado'), DISP['Activo'])
        nombre = p.get('nombre') or p['id']
        descr = (p.get('descripcion') or '').strip() or f"{nombre.rstrip('. ')}. {('Ideal para: ' + p['ideal']) if p.get('ideal') else ''}"
        filas.append('\t'.join(lim(x) for x in [
            p['id'], nombre[:150], descr[:5000], BASE + p['_url'], p['_img'], disp[2], f"{float(p.get('pvp') or 0):.2f} PEN",
            p.get('marca') or MARCA_SITIO, 'new', f"{p['_s']} > {p['_cat']}", 'no', p.get('codigo') or p['id']]))
        abiertos.append({'id': p['id'], 'titulo': nombre, 'marca': p.get('marca') or '', 'seccion': p['_s'],
                         'categoria': p['_cat'], 'precio_pen_con_igv': round(float(p.get('pvp') or 0), 2),
                         'disponibilidad': disp[1], 'ideal_para': p.get('ideal') or '', 'url': BASE + p['_url'],
                         'imagen': p['_img']})
    # Google y Meta exigen foto: sin foto no se envía
    con_foto = [filas[0]] + [r for r in filas[1:] if r.split('\t')[4]]
    # Google exige availability_date para «backorder»: sin fecha real de llegada, esos productos no van al feed de Google
    escribir('feeds/google.tsv', '\n'.join([con_foto[0]] + [r for r in con_foto[1:] if r.split('\t')[5] != 'backorder']) + '\n')
    meta_disp = {'in_stock': 'in stock', 'out_of_stock': 'out of stock', 'backorder': 'available for order'}
    meta = [filas[0]] + ['\t'.join(c if i != 5 else meta_disp.get(c, c) for i, c in enumerate(r.split('\t')))
                         for r in con_foto[1:]]
    escribir('feeds/meta.tsv', '\n'.join(meta) + '\n')
    escribir('feeds/productos.json', json.dumps({'vendedor': MARCA_SITIO, 'pais': 'PE', 'moneda': 'PEN',
                                                 'actualizado': hoy.isoformat(), 'productos': abiertos},
                                                ensure_ascii=False, separators=(',', ':')))

    # ---------- llms.txt ----------
    llm = [f'# {MARCA_SITIO}', '',
           (f'> Catálogo peruano de equipamiento para hogar, industria y emprendedores. {len(ps)} productos con precio al '
            f'público en soles (IGV incluido). {'Cotización por WhatsApp +' + wa + '. ' if wa else ''}Actualizado {hoy.isoformat()}.'), '',
           '## Secciones']
    for s, t, sr, n, cs in hub:
        if n:
            llm.append(f'- [{s}]({BASE}{sr}): {t}. {n} productos.')
    if colecs:
        llm += ['', '## Colecciones de la semana'] + [f"- [{c['titulo']}]({BASE}c/{c['slug']}/): {c['texto']}" for c in colecs]
    llm += ['', '## Datos', f'- [Feed de productos (JSON)]({BASE}feeds/productos.json): ' + 'precio, disponibilidad y URL de cada producto.',
            f'- [Sitemap]({BASE}sitemap.xml)', '']
    escribir('llms.txt', '\n'.join(llm))

    # ---------- Limpieza: páginas que ya no corresponden a este canal ----------
    vivas = {u for u, _ in urls}
    borradas = 0
    for raiz in ('p', 's'):
        base = os.path.join(RAIZ, raiz)
        for dp, dn, fn in os.walk(base, topdown=False):
            rel = os.path.relpath(dp, RAIZ).replace(os.sep, '/') + '/'
            if 'index.html' in fn and rel not in vivas:
                os.remove(os.path.join(dp, 'index.html')); borradas += 1
            if os.path.isdir(dp) and not os.listdir(dp):
                os.rmdir(dp)
    if borradas:
        print(f'Limpieza: {borradas} páginas retiradas')
    print(f'SEO OK · {len(ps)} productos · {len(urls)} URLs')


HOY_TXT = ''
PREV = {}
if __name__ == '__main__':
    main()
