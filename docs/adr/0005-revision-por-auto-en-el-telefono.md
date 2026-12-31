# ADR 0005 · La revisión es por auto, vive en el teléfono y REPUVE lo consulta el comprador

- Estado: aceptada · Fecha: 2026-12-30 · Cambia partes de: ADR 0002 y ADR 0003
- Código: `frontend/src/lib/` (`expediente.js`, `guia.js`, `semaforo.js`, `reporte.js`), `frontend/src/pages/` (`Auto.jsx`,
  `Revisar.jsx`, `Anuncio.jsx`), `backend/app/services/repuve_sello.py`, `backend/app/api/listing_text.py`

## Contexto
La página sólo entendía «placa → vista previa → pago». Quien tenía el anuncio o la factura no sabía por dónde empezar; al
recargar se perdía todo; y lo que el comprador subía de REPUVE no llegaba al reporte que pagaba. Además la vista previa
resolvía el captcha de REPUVE con ayuda del comprador, cuando esa página pide que la consulte una persona.

## Decisión
- **Un auto junta sus datos** en el orden que sea (anuncio, placa, factura, NIV) y se guarda en el teléfono
  (`verificarro_autos_v1`), sin registro. Al servidor viaja sólo al pedir el reporte, todo junto, porque el registro previo
  caduca en 24 horas.
- **Un semáforo** calculado en el teléfono: rojo > amarillo > gris > verde. Gris es «no se sabe» y nunca se disfraza de
  verde. Hay cuatro puntos esenciales; sin ellos no hay verde.
- **REPUVE lo consulta el comprador** y sube el PDF. El servidor lo lee, confirma que sea del mismo auto y devuelve un sello
  firmado (7 días); sólo con ese sello entra al reporte, que dice «según la captura que subiste». `REPUVE_AUTO=false` apaga
  la consulta automática y la ruta que resolvía el captcha.
- **Lo ya detectado es gratis.** Se cobra por lo que cuesta conseguir: respuesta del SAT, comparación de precio, fotos y PDF.
  Antes de pagar se dice qué traerá el reporte de ESE auto y qué le falta.
- **Un reporte sin REPUVE no se entrega en verde** (`scoring.populate_for_delivery`).
- **No se cobra dos veces por lo mismo.** Si el SAT no contestó cuando se pagó, se le vuelve a preguntar desde el reporte o la
  guía sin otro cobro (`POST /api/payments/{referencia}/sat`). Con otra factura sí es otro reporte.
- **«No se revisó» se dice** (`sin_revisar` en el reporte): nunca aparece como «sin señales de alerta».

## Alternativas
- Guardarlo en el servidor con cuenta: pide registro antes de dar valor y nos hace custodios de datos de terceros.
- Confiar en lo que mande el teléfono sobre REPUVE: cualquiera sacaría un reporte limpio, con nuestra marca, de un auto
  robado.

## Consecuencias
- Si el comprador borra los datos del navegador pierde sus autos; el reporte pagado sigue en su correo.
- El formato guardado lleva versión: si cambia, debe seguir abriendo `frontend/src/lib/__tests__/copia_v1.json`.
- El sello prueba que nosotros leímos esa captura, no que la captura sea auténtica.
