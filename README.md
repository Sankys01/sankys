# Sankys · Tienda online en Perú

Menaje, electrodomésticos y equipos para tu hogar y negocio. Precios con IGV y envío a todo el país.

- `index.html`, `styles.css`, `app.js`: la tienda (sin instalación; celular, tablet y PC).
- `config.js`: URL de la API (Google Apps Script). Vacía = la tienda no carga productos.
- Cliente con DNI (8 dígitos) o RUC (11 dígitos). Cotización en PDF y orden de compra por correo.
- `scripts/seo_build.py` + `.github/workflows/seo.yml`: páginas para buscadores e IAs, sitemap y feeds (Google/Meta).
- `scripts/espejo_fotos.py` y `scripts/miyagui_fotos.py`: copia de fotos al sitio.

Enlaces con origen: `?d=fb`, `?d=ig`, `?d=tt`, `?d=wa`. Producto directo: `?p=<ID>`.
