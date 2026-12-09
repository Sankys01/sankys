/**
 * Buscador IA (por gustos) + «Similares» + «Comprados juntos» · Sankys
 *
 * Proyecto Apps Script NUEVO e INDEPENDIENTE (no toca la API Sankys), en la cuenta Sankys01.
 * Índice propio en el Drive de esa cuenta.
 *
 * Instalar (una vez):
 *  1) script.google.com → Nuevo proyecto → pegar este archivo.
 *  2) ⚙️ Configuración del proyecto → Propiedades del script → GEMINI_API_KEY = clave de Google AI Studio (gratis).
 *  3) Ejecutar «instalarBuscador» (indexa por tandas y programa reindexado diario a las 3 a. m.).
 *  4) Implementar → Nueva implementación → Aplicación web · Ejecutar como «Yo» · Acceso «Cualquier usuario».
 *     Copiar la URL /exec y dársela a Claude (va en config.js → buscador).
 *
 * Costo: S/ 0. Gemini embeddings (gemini-embedding-001, plan gratuito). Solo reindexa productos nuevos o cambiados.
 * Las búsquedas se guardan en caché 6 h; el catálogo solo llama aquí cuando la búsqueda normal trae pocos resultados.
 */
const CANAL = 'sankys';
const BASE_MAESTRA_IA = '1_XtTBAGbIJFcbP6tLNTU4cADwF1eKN59WaX1olJkvOE';
const VENTAS = {                            // de dónde salen los «comprados juntos»
  sankys: { id: '1TthgipHYBi4DuJpg3t-EoW3P7BfzAgqLiUODt6j2Inw', hoja: 'Órdenes' },   // A = N° orden, I = «cód × n | …»
};
const DIM = 256, LOTE = 50, ARCHIVO = 'buscador-ia-' + CANAL + '.json';
const MODELO = 'models/gemini-embedding-001';

// ---------------- Web app ----------------
function doGet(e) {
  const p = (e && e.parameter) || {};
  let out;
  try {
    if (p.accion === 'buscar') out = { ok: true, ids: buscar_(String(p.q || '').slice(0, 120), Math.min(Number(p.n) || 12, 24)) };
    else if (p.accion === 'relacionados') out = { ok: true, rel: leer_().rel || {} };
    else out = { ok: true, canal: CANAL, productos: Object.keys(leer_().vec || {}).length };
  } catch (err) { out = { ok: false, error: String(err.message || err) }; }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

// ---------------- Productos del canal ----------------
function productosCanal_() {
  const sh = SpreadsheetApp.openById(BASE_MAESTRA_IA).getSheetByName('Productos');
  const nc = Math.min(Math.max(sh.getLastColumn(), 22), 24);
  const v = sh.getRange(2, 1, sh.getLastRow() - 1, nc).getValues();
  return v.filter(r => r[0] && r[9] !== 'Oculto' && (CANAL === 'tli' ? Number(r[22]) > 0 : Number(r[7]) > 0))
    .map(r => ({ id: String(r[0]), codigo: String(r[1] || ''),
      texto: [r[6], 'Marca: ' + (r[2] || ''), 'Categoría: ' + (r[5] || ''), 'Familia: ' + (r[4] || ''), r[19] || '', r[20] ? 'Ideal para: ' + r[20] : '']
        .map(s => String(s).trim()).filter(Boolean).join('. ').slice(0, 1500) }));
}

// ---------------- Índice en Drive ----------------
function archivo_() {
  const it = DriveApp.getFilesByName(ARCHIVO);
  return it.hasNext() ? it.next() : DriveApp.createFile(ARCHIVO, '{}', 'application/json');
}
function leer_() {
  const c = CacheService.getScriptCache(), k = 'idx_' + CANAL;
  const n = Number(c.get(k + '_n') || 0);
  if (n) { const partes = c.getAll(Array.from({ length: n }, (_, i) => k + '_' + i)); const s = Array.from({ length: n }, (_, i) => partes[k + '_' + i]).join(''); if (s.length) try { return JSON.parse(s); } catch (e) { /* recarga */ } }
  const s = archivo_().getBlob().getDataAsString() || '{}';
  const trozos = s.match(/[\s\S]{1,90000}/g) || [];
  if (trozos.length && trozos.length < 90) { const o = {}; trozos.forEach((t, i) => o[k + '_' + i] = t); o[k + '_n'] = String(trozos.length); try { c.putAll(o, 21600); } catch (e) { /* sin caché */ } }
  return JSON.parse(s);
}
function guardar_(idx) {
  archivo_().setContent(JSON.stringify(idx));
  CacheService.getScriptCache().remove('idx_' + CANAL + '_n');
}

// ---------------- Gemini ----------------
function clave_() {
  const k = PropertiesService.getScriptProperties().getProperty('GEMINI_API_KEY');
  if (!k) throw new Error('Falta GEMINI_API_KEY en Propiedades del script');
  return k;
}
function embeber_(textos, tarea) {
  const r = UrlFetchApp.fetch('https://generativelanguage.googleapis.com/v1beta/' + MODELO + ':batchEmbedContents', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true, headers: { 'x-goog-api-key': clave_() },
    payload: JSON.stringify({ requests: textos.map(t => ({ model: MODELO, content: { parts: [{ text: t }] }, taskType: tarea, outputDimensionality: DIM })) }),
  });
  if (r.getResponseCode() === 429) throw new Error('CUOTA');
  if (r.getResponseCode() >= 300) throw new Error('Gemini ' + r.getResponseCode() + ': ' + r.getContentText().slice(0, 200));
  return JSON.parse(r.getContentText()).embeddings.map(e => cuantizar_(e.values));
}
// normaliza (necesario al recortar a 256 dimensiones) y guarda en enteros −127…127
function cuantizar_(v) {
  const n = Math.sqrt(v.reduce((s, x) => s + x * x, 0)) || 1;
  return v.map(x => Math.round(x / n * 127));
}
function coseno_(a, b) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s / 16129; }
function huella_(s) { return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, s, Utilities.Charset.UTF_8)).slice(0, 12); }

// ---------------- Indexar (incremental, por tandas) ----------------
function indexar() {
  const t0 = Date.now(), idx = leer_(), prods = productosCanal_();
  idx.vec = idx.vec || {}; idx.h = idx.h || {};
  const vivos = new Set(prods.map(p => p.id));
  Object.keys(idx.vec).forEach(id => { if (!vivos.has(id)) { delete idx.vec[id]; delete idx.h[id]; } });
  const falta = prods.filter(p => idx.h[p.id] !== huella_(p.texto));
  let hechos = 0, pendiente = false;
  for (let i = 0; i < falta.length; i += LOTE) {
    if (Date.now() - t0 > 4.5 * 60000) { pendiente = true; break; }
    const lote = falta.slice(i, i + LOTE);
    let v;
    try { v = embeber_(lote.map(p => p.texto), 'RETRIEVAL_DOCUMENT'); }
    catch (e) { if (String(e.message) === 'CUOTA') { pendiente = true; break; } throw e; }
    lote.forEach((p, j) => { idx.vec[p.id] = v[j]; idx.h[p.id] = huella_(p.texto); });
    hechos += lote.length;
    if (i + LOTE < falta.length) Utilities.sleep(35000);   // respeta el límite gratuito por minuto
  }
  idx.rel = relacionados_(idx.vec, prods);
  idx.fecha = new Date().toISOString();
  guardar_(idx);
  // si quedó pendiente (tiempo o cuota), sigue sola en 10 minutos
  if (pendiente && !PropertiesService.getScriptProperties().getProperty('T_SEGUIR')) {
    const t = ScriptApp.newTrigger('seguirIndexando').timeBased().after(10 * 60000).create();
    PropertiesService.getScriptProperties().setProperty('T_SEGUIR', t.getUniqueId());
  }
  Logger.log('Indexados ' + hechos + ' · faltan ' + (falta.length - hechos) + ' · total ' + Object.keys(idx.vec).length);
}
function seguirIndexando() {
  const id = PropertiesService.getScriptProperties().getProperty('T_SEGUIR');
  ScriptApp.getProjectTriggers().forEach(t => { if (t.getUniqueId() === id) ScriptApp.deleteTrigger(t); });
  PropertiesService.getScriptProperties().deleteProperty('T_SEGUIR');
  indexar();
}

// «Similares» (por significado) y «Comprados juntos» (por pedidos reales)
function relacionados_(vec, prods) {
  const ids = Object.keys(vec), rel = {};
  ids.forEach(a => {
    const va = vec[a], top = [];
    ids.forEach(b => { if (b !== a) { const s = coseno_(va, vec[b]); if (top.length < 8 || s > top[top.length - 1][1]) { top.push([b, s]); top.sort((x, y) => y[1] - x[1]); if (top.length > 8) top.pop(); } } });
    rel[a] = { s: top.filter(x => x[1] > 0.55).map(x => x[0]) };
  });
  const porCod = {}; prods.forEach(p => { porCod[p.codigo.toUpperCase()] = p.id; porCod[p.id.toUpperCase()] = p.id; });
  const juntos = {};
  try {
    const cfg = VENTAS[CANAL], sh = SpreadsheetApp.openById(cfg.id).getSheetByName(cfg.hoja);
    const v = sh.getRange(2, 1, Math.max(sh.getLastRow() - 1, 1), 14).getValues(), ped = {};
    v.forEach(r => {
      if (!r[0] || /anul|cancel|rechaz|devuel/i.test(String(r[CANAL === 'tli' ? 10 : 12]))) return;
      if (CANAL === 'tli') { const n = String(r[1]), id = porCod[String(r[5]).trim().toUpperCase()]; if (n && id) (ped[n] = ped[n] || new Set()).add(id); }
      else { const n = String(r[0]); String(r[8]).split('|').forEach(x => { const id = porCod[x.split('×')[0].trim().toUpperCase()]; if (id) (ped[n] = ped[n] || new Set()).add(id); }); }
    });
    Object.values(ped).forEach(s => { const l = Array.from(s); l.forEach(a => l.forEach(b => { if (a !== b) { juntos[a] = juntos[a] || {}; juntos[a][b] = (juntos[a][b] || 0) + 1; } })); });
  } catch (e) { Logger.log('Sin pedidos para «comprados juntos»: ' + e.message); }
  Object.keys(juntos).forEach(a => { if (rel[a]) rel[a].j = Object.entries(juntos[a]).sort((x, y) => y[1] - x[1]).slice(0, 6).map(x => x[0]); });
  return rel;
}

// ---------------- Búsqueda por gustos ----------------
function buscar_(q, n) {
  q = q.trim(); if (q.length < 3) return [];
  const c = CacheService.getScriptCache(), k = 'q_' + huella_(q.toLowerCase());
  const hit = c.get(k); if (hit) return JSON.parse(hit);
  const vq = embeber_([q], 'RETRIEVAL_QUERY')[0], vec = leer_().vec || {};
  const r = Object.keys(vec).map(id => [id, coseno_(vq, vec[id])]).filter(x => x[1] > 0.45).sort((a, b) => b[1] - a[1]).slice(0, n).map(x => x[0]);
  c.put(k, JSON.stringify(r), 21600);
  return r;
}

// ---------------- Instalación ----------------
function instalarBuscador() {
  clave_();
  ScriptApp.getProjectTriggers().forEach(t => { if (['indexar', 'seguirIndexando'].indexOf(t.getHandlerFunction()) >= 0) ScriptApp.deleteTrigger(t); });
  PropertiesService.getScriptProperties().deleteProperty('T_SEGUIR');
  ScriptApp.newTrigger('indexar').timeBased().everyDays(1).atHour(3).create();
  indexar();
}
function probarBusqueda() { Logger.log(JSON.stringify(buscar_('algo para hacer helados en mi negocio', 8))); }
