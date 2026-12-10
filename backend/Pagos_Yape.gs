/**
 * Pagos Yape automáticos · Sankys (orden del Fundador, 9-dic-2026)
 *
 * Proyecto Apps Script NUEVO e INDEPENDIENTE (no toca la API Sankys), en la cuenta Sankys01.
 * Cómo funciona:
 *  1) El cliente hace su orden en la tienda y ve el QR de Yape con el MONTO EXACTO y su código (SK-AAAA-NNNN).
 *  2) Cuando el yapeo llega, MacroDroid (Android del Fundador) lee la notificación de Yape y la envía aquí.
 *  3) Este script busca la orden pendiente con ese monto (últimas 72 h), anota el pago en «Órdenes» (columna «Pago»),
 *     guarda el movimiento en la pestaña «Pagos» y envía al cliente su CONSTANCIA DE PAGO en PDF.
 *     Si hay dos órdenes con el mismo monto, usa la que avisó «Ya pagué»; si aún hay duda, queda «Revisar» y te avisa.
 *  La constancia NO es comprobante de pago SUNAT: la boleta o factura se emite aparte.
 *
 * Instalar (una vez):
 *  1) script.google.com (cuenta Sankys01) → Nuevo proyecto «Pagos Sankys» → pegar este archivo → Guardar.
 *  2) Ejecutar «instalarPagos»: crea las columnas y la pestaña, y escribe en el registro la CLAVE para MacroDroid.
 *  3) Implementar → Nueva implementación → Aplicación web · Ejecutar como «Yo» · Acceso «Cualquier usuario».
 *     La URL /exec va en config.js → pagos (la pone Claude) y en MacroDroid.
 */
const VENTAS_ID = '1TthgipHYBi4DuJpg3t-EoW3P7BfzAgqLiUODt6j2Inw';
const MARCA = 'Sankys';
const VENTANA_H = 72;
const TIENDA = 'https://sankys01.github.io/sankys/';

function instalarPagos() {
  const ss = SpreadsheetApp.openById(VENTAS_ID), o = ss.getSheetByName('Órdenes');
  const h = o.getRange(1, 1, 1, o.getLastColumn()).getValues()[0];
  ['Pago', 'Constancia'].forEach(t => { if (h.indexOf(t) < 0) { o.getRange(1, o.getLastColumn() + 1).setValue(t).setFontWeight('bold'); } });
  let p = ss.getSheetByName('Pagos');
  if (!p) {
    p = ss.insertSheet('Pagos');
    p.getRange(1, 1, 1, 8).setValues([['Fecha y hora', 'Medio', 'Pagador', 'Monto (S/)', 'N° orden', 'Estado', 'Texto recibido', 'Origen']]).setFontWeight('bold');
    p.setFrozenRows(1);
  }
  const pr = PropertiesService.getScriptProperties();
  if (!pr.getProperty('PAGOS_CLAVE')) pr.setProperty('PAGOS_CLAVE', Utilities.getUuid().replace(/-/g, '').slice(0, 20));
  Logger.log('CLAVE para MacroDroid: ' + pr.getProperty('PAGOS_CLAVE'));
}

// ---------------- Web app ----------------
function doGet(e) {
  const p = (e && e.parameter) || {};
  let out = { ok: false };
  try {
    if (p.accion === 'estado' && /^SK-\d{4}-\d{3,6}$/.test(String(p.numero || ''))) out = { ok: true, pagado: !!filaOrden_(String(p.numero)).pago };
    else out = { ok: true, servicio: 'pagos ' + MARCA };
  } catch (x) { out = { ok: false, error: String(x.message || x) }; }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

function doPost(e) {
  let out;
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (d.accion === 'aviso') out = aviso_(d);
    else if (d.k) {
      if (String(d.k) !== PropertiesService.getScriptProperties().getProperty('PAGOS_CLAVE')) throw new Error('clave');
      out = yape_(String(d.titulo || ''), String(d.texto || ''));
    } else throw new Error('pedido no válido');
  } catch (x) { out = { ok: false, error: String(x.message || x) }; }
  finally { lock.releaseLock(); }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

// ---------------- Lógica ----------------
// «dd/MM/yyyy HH:mm» (formato de la hoja) → ms; evita que Date.parse lo lea como mes/día.
function fechaTxt_(f) {
  const m = String(f || '').match(/(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?/);
  if (!m) return 0;
  return new Date(+m[3], +m[2] - 1, +m[1], +(m[4] || 0), +(m[5] || 0)).getTime();
}
const num_ = v => Number(String(v).replace(/[^\d.,-]/g, '').replace(/,(?=\d{3}\b)/g, '').replace(',', '.')) || 0;

function hojas_() {
  const ss = SpreadsheetApp.openById(VENTAS_ID), o = ss.getSheetByName('Órdenes');
  const v = o.getRange(1, 1, Math.max(2, o.getLastRow()), o.getLastColumn()).getValues();
  const h = {}; v[0].forEach((t, i) => { h[String(t).trim()] = i; });
  return { ss, o, v, h, p: ss.getSheetByName('Pagos') };
}
function filaOrden_(numero) {
  const t = hojas_(); for (let i = 1; i < t.v.length; i++) if (String(t.v[i][t.h['N° orden']]) === numero) return { t, i, pago: String(t.v[i][t.h['Pago']] || '') };
  return { t, i: -1, pago: '' };
}

/** El cliente tocó «Ya pagué»: solo se anota (ayuda a desempatar). No cambia nada más. */
function aviso_(d) {
  const numero = String(d.numero || '');
  if (!/^SK-\d{4}-\d{3,6}$/.test(numero)) throw new Error('número');
  const f = filaOrden_(numero); if (f.i < 0) throw new Error('orden no encontrada');
  f.t.p.appendRow([new Date(), 'Yape', '', num_(f.t.v[f.i][f.t.h['Total (S/)']]), numero, 'Aviso del cliente', '', 'tienda']);
  return { ok: true };
}

/** Notificación de Yape (vía MacroDroid). */
function yape_(titulo, texto) {
  const todo = (titulo + ' ' + texto).replace(/\[[a-z_]+\]/gi, ' ')   // variables de MacroDroid no reemplazadas
    .replace(/\.?\s*El c[oó]d\.? de seguridad es:?\s*\d+/i, '')        // no guardar el código de seguridad
    .replace(/\s+/g, ' ').trim();
  const m = todo.match(/S\/\s*([\d.,]+)/i);
  const t = hojas_();
  if (!m) { t.p.appendRow([new Date(), 'Yape', '', '', '', 'Ignorado (sin monto)', todo.slice(0, 300), 'macrodroid']); return { ok: true, ignorado: true }; }
  if (/te\s+(cobr|solicit)|(enviaste|yapeaste|pagaste)\b/i.test(todo)) { t.p.appendRow([new Date(), 'Yape', '', num_(m[1]), '', 'Ignorado (salida)', todo.slice(0, 300), 'macrodroid']); return { ok: true, ignorado: true }; }
  const monto = num_(m[1]);
  const soloTexto = String(texto).replace(/\[[a-z_]+\]/gi, ' ').replace(/\s+/g, ' ').trim();
  const nm = (soloTexto.match(/te\s+(?:envi|yape|pag)/i) ? soloTexto : todo).match(/^(?:.*?:\s*)?(.+?)\s+te\s+(?:envi[oó]|yape[oó]|pag[oó])/i);
  const pagador = nm ? nm[1].replace(/^(Yape|Confirmación de pago)\s*/i, '').trim().slice(0, 60) : '';
  const lim = Date.now() - VENTANA_H * 3600e3, H = t.h;
  const cand = [];
  for (let i = 1; i < t.v.length; i++) {
    const r = t.v[i], f = r[H['Fecha y hora']];
    const fecha = f instanceof Date ? f.getTime() : fechaTxt_(f);
    if (!r[H['N° orden']] || r[H['Pago']] || /anulad/i.test(r[H['Estado']]) || (fecha && fecha < lim)) continue;
    if (Math.abs(num_(r[H['Total (S/)']]) - monto) < 0.01) cand.push(i);
  }
  let i = cand.length === 1 ? cand[0] : -1;
  if (cand.length > 1) {   // desempate: la que avisó «Ya pagué»
    const avisos = t.p.getLastRow() > 1 ? t.p.getRange(2, 1, t.p.getLastRow() - 1, 6).getValues().filter(r => r[5] === 'Aviso del cliente').map(r => String(r[4])) : [];
    const con = cand.filter(k => avisos.indexOf(String(t.v[k][H['N° orden']])) >= 0);
    if (con.length === 1) i = con[0];
  }
  if (i < 0) {
    const est = cand.length ? 'Revisar: ' + cand.length + ' órdenes con S/ ' + monto.toFixed(2) : 'Sin orden con ese monto';
    t.p.appendRow([new Date(), 'Yape', pagador, monto, '', est, todo.slice(0, 300), 'macrodroid']);
    MailApp.sendEmail(Session.getEffectiveUser().getEmail(), MARCA + ' · Yape por revisar: S/ ' + monto.toFixed(2),
      est + '\nPagador: ' + pagador + '\nTexto: ' + todo + '\nRevisa la pestaña «Pagos» de «Sankys · Ventas».');
    return { ok: true, asignado: false, estado: est };
  }
  const r = t.v[i], numero = String(r[H['N° orden']]);
  const marca = 'Pagado · Yape · ' + Utilities.formatDate(new Date(), 'America/Lima', 'dd/MM/yyyy HH:mm') + (pagador ? ' · ' + pagador : '');
  t.o.getRange(i + 1, H['Pago'] + 1).setValue(marca);
  t.p.appendRow([new Date(), 'Yape', pagador, monto, numero, 'Asignado', todo.slice(0, 300), 'macrodroid']);
  try {
    const pdf = constancia_(r, H, monto, pagador);
    t.o.getRange(i + 1, H['Constancia'] + 1).setValue(pdf.url);
    const correo = String(r[H['Correo']] || '').trim();
    if (/@/.test(correo)) MailApp.sendEmail({ to: correo, name: MARCA, subject: 'Recibimos tu pago · orden ' + numero,
      htmlBody: '<p>Hola, ' + esc_(String(r[H['Cliente / razón social']] || '')) + ':</p><p>Recibimos tu pago por Yape de <b>S/ ' + monto.toFixed(2) +
        '</b> de la orden <b>' + numero + '</b>. Adjuntamos tu constancia. En breve coordinamos la entrega.</p><p>Gracias por comprar en ' + MARCA + '.<br>' + TIENDA + '</p>',
      attachments: [pdf.blob] });
  } catch (x) { t.p.appendRow([new Date(), 'Yape', pagador, monto, numero, 'Pago anotado; constancia con error: ' + x.message, '', 'sistema']); }
  return { ok: true, asignado: true, numero };
}

const esc_ = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/** Constancia de pago en PDF (guardada en Drive «Sankys · Constancias»). */
function constancia_(r, H, monto, pagador) {
  const numero = String(r[H['N° orden']]), ahora = Utilities.formatDate(new Date(), 'America/Lima', 'dd/MM/yyyy HH:mm');
  const items = String(r[H['Productos (código × cant.)']] || '').split('|').map(s => s.trim()).filter(String);
  const img = (ruta, w) => { try { const bl = UrlFetchApp.fetch(TIENDA + ruta).getBlob();
    return '<img src="data:' + bl.getContentType() + ';base64,' + Utilities.base64Encode(bl.getBytes()) + '" width="' + w + '" height="' + w + '">'; } catch (x) { return ''; } };
  const T = '#0F766E', N = '#F97316', G = '#5d6378', F = 'font-family:Arial,Helvetica,sans-serif;';
  const fila = (k, v, z) => `<tr><td bgcolor="${z ? '#F3FBF9' : '#FFFFFF'}" style="${F}padding:9px 14px;font-size:13px;color:${G}">${k}</td>
    <td bgcolor="${z ? '#F3FBF9' : '#FFFFFF'}" align="right" style="${F}padding:9px 14px;font-size:13px;color:#151823">${v}</td></tr>`;
  const prods = items.map((x, i) => { const m = x.match(/^(.*?)\s*[×x]\s*(\d+)$/); return `<tr>
    <td bgcolor="${i % 2 ? '#FFFFFF' : '#FAFAFA'}" style="${F}padding:8px 14px;font-size:12px;color:#151823">${esc_(m ? m[1] : x)}</td>
    <td bgcolor="${i % 2 ? '#FFFFFF' : '#FAFAFA'}" align="right" style="${F}padding:8px 14px;font-size:12px;color:${G}">× ${m ? m[2] : 1}</td></tr>`; }).join('');
  const html = `<html><body style="margin:0;padding:24px;${F}color:#151823">
  <table width="100%" cellpadding="0" cellspacing="0" bgcolor="${T}"><tr>
    <td width="84" style="padding:18px 0 18px 20px">${img('assets/icon-192.png', 64)}</td>
    <td style="${F}padding:18px 10px;color:#FFFFFF"><div style="font-size:30px;font-weight:bold;color:#FFFFFF">${MARCA}</div>
      <div style="font-size:13px;color:#CCFBF1">Tu tienda online en Perú</div></td>
    <td align="right" style="${F}padding:18px 20px;color:#FFFFFF"><div style="font-size:11px;color:#CCFBF1">CONSTANCIA DE PAGO</div>
      <div style="font-size:18px;font-weight:bold;color:#FFFFFF">${esc_(numero)}</div></td></tr></table>
  <table width="100%" cellpadding="0" cellspacing="0" bgcolor="${N}"><tr><td height="6" style="font-size:1px;line-height:6px">&nbsp;</td></tr></table>

  <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:20px"><tr><td align="center">
    <table cellpadding="0" cellspacing="0" bgcolor="#DCFCE7"><tr><td style="${F}padding:10px 26px;font-size:16px;font-weight:bold;color:#166534">✔ PAGO RECIBIDO</td></tr></table>
    <div style="${F}font-size:13px;color:${G};margin-top:8px">¡Gracias por tu compra, ${esc_(String(r[H['Cliente / razón social']] || '').split(' ')[0])}!</div>
  </td></tr></table>

  <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:18px;border:1px solid #E5E7EB">
    ${fila('Código de compra', '<b>' + esc_(numero) + '</b>', 1)}
    ${fila('Cliente', esc_(r[H['Cliente / razón social']] || ''), 0)}
    ${fila('DNI / RUC', esc_(r[H['RUC / DNI']] || '—'), 1)}
    ${fila('Medio de pago', '<b style="color:#742284">Yape</b>' + (pagador ? ' · ' + esc_(pagador) : ''), 0)}
    ${fila('Fecha y hora del pago', ahora, 1)}
  </table>

  <div style="${F}font-size:14px;font-weight:bold;color:${T};margin:20px 0 6px">PRODUCTOS</div>
  <table width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #E5E7EB">${prods}</table>

  <table width="100%" cellpadding="0" cellspacing="0" bgcolor="${T}" style="margin-top:18px"><tr>
    <td style="${F}padding:16px 20px;font-size:14px;color:#CCFBF1">MONTO PAGADO<div style="font-size:11px;color:#CCFBF1">IGV incluido</div></td>
    <td align="right" style="${F}padding:16px 20px;font-size:28px;font-weight:bold;color:#FFFFFF">S/ ${monto.toFixed(2)}</td></tr></table>

  <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:22px"><tr>
    <td style="${F}font-size:12px;color:${G};vertical-align:middle">
      <div style="font-size:14px;font-weight:bold;color:#151823">¿Qué sigue?</div>
      En breve te contactamos para coordinar la entrega.<br>Sigue tu pedido y compra más rápido desde nuestra app.<br>
      <span style="color:${T};font-weight:bold">${TIENDA}</span></td>
    <td width="110" align="center" style="${F}font-size:10px;color:${G}">${img('assets/brand/qr-app.png', 96)}<br>Descarga la app</td></tr></table>

  <p style="${F}font-size:10px;color:#9CA3AF;margin-top:22px;border-top:1px solid #E5E7EB;padding-top:10px">
    Esta constancia acredita la recepción de tu pago. No es un comprobante de pago SUNAT: tu boleta o factura se emite por separado.</p>
  </body></html>`;
  const blob = Utilities.newBlob(html, 'text/html', 'c.html').getAs('application/pdf').setName('Constancia ' + numero + '.pdf');
  const it = DriveApp.getFoldersByName('Sankys · Constancias');
  const carpeta = it.hasNext() ? it.next() : DriveApp.createFolder('Sankys · Constancias');
  const f = carpeta.createFile(blob);
  return { blob, url: f.getUrl() };
}

/** Prueba sin celular: simula una notificación (cambia el monto por el de una orden real pendiente). */
function probarNotificacion() {
  Logger.log(JSON.stringify(yape_('Confirmación de Pago', 'Juan Pérez te envió un pago por S/ 1.00')));
}
