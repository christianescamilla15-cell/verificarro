#!/usr/bin/env bash
# Prueba de humo posterior a un despliegue (o a una reversa). Sale con 0 sólo si todo responde como debe.
#
#   herramientas/humo.sh <url-api> [url-front]
#   herramientas/humo.sh https://verificarro-api.onrender.com https://verificarro.mx
#
# Con HUMO_COMMIT (7 letras) espera primero, hasta 20 minutos, a que la API publicada sea ésa.
# Render Starter puede tardar en despertar: cada llamada espera hasta HUMO_TIMEOUT segundos (90 por omisión).
set -uo pipefail

API="${1:?uso: herramientas/humo.sh <url-api> [url-front]}"
FRONT="${2:-}"
TIMEOUT="${HUMO_TIMEOUT:-90}"
API="${API%/}"
FRONT="${FRONT%/}"
fallas=0

ok()    { echo "  ok    $1"; }
falla() { echo "  FALLA $1"; fallas=$((fallas + 1)); }

echo "humo: API ${API}"

# Si no hay servidor detrás, Render lo dice en un encabezado: suspend (suspendido), no-server (caído o sin arrancar)…
primera="$(curl -sS -D - --max-time "$TIMEOUT" "${API}/health" 2>&1 | tr -d '\r')"
motivo="$(printf '%s' "$primera" | sed -n 's/^x-render-routing: *//Ip')"
echo "  info  $(printf '%s' "$primera" | head -1) ${motivo:+· render dice: ${motivo}}"
case "$motivo" in
  *suspend*)
    printf '%s\n' "$primera" | sed 's/<[^>]*>//g' | grep -iE "suspend" | head -3
    falla "el servicio está SUSPENDIDO en Render: hay que reactivarlo en su panel"
    exit 1 ;;
esac

if [ -n "${HUMO_COMMIT:-}" ]; then
  for _ in $(seq 1 60); do
    curl -fsS --max-time "$TIMEOUT" "${API}/health" 2>/dev/null | grep -q "\"commit\":\"${HUMO_COMMIT}\"" && break
    sleep 20
  done
  if curl -fsS --max-time "$TIMEOUT" "${API}/health" 2>/dev/null | grep -q "\"commit\":\"${HUMO_COMMIT}\""; then
    ok "publicada la versión ${HUMO_COMMIT}"
  else
    falla "la API publicada no es ${HUMO_COMMIT}: revisa el despliegue en Render"
  fi
fi

salud="$(curl -fsS --max-time "$TIMEOUT" "${API}/health" 2>&1)"
if printf '%s' "$salud" | grep -q '"status":"ok"'; then
  version="$(printf '%s' "$salud" | sed -n 's/.*"version":"\([^"]*\)".*/\1/p')"
  ok "/health status=ok version=${version:-?}"
else
  falla "/health: ${salud:0:200}"
fi

config="$(curl -fsS --max-time "$TIMEOUT" "${API}/api/config" 2>&1)"
if printf '%s' "$config" | grep -q '"basic_mxn"'; then
  ok "/api/config publica precios"
else
  falla "/api/config: ${config:0:200}"
fi

sat="$(curl -sS --max-time "$TIMEOUT" "${API}/health/sat" 2>&1)"
if printf '%s' "$sat" | grep -q '"sat":"ok"'; then
  ok "/health/sat: el servidor llega al SAT"
else
  falla "/health/sat: ${sat:0:200}"
fi

# Un endpoint protegido debe rechazar sin credenciales (prueba que la app real, no un proxy, contesta).
codigo="$(curl -s -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" "${API}/api/auth/me")"
if [ "$codigo" = "401" ]; then
  ok "/api/auth/me sin token → 401"
else
  falla "/api/auth/me sin token devolvió ${codigo} (se esperaba 401)"
fi

if [ -n "$FRONT" ]; then
  echo "humo: front ${FRONT}"
  html="$(curl -fsS --max-time "$TIMEOUT" "${FRONT}/" 2>&1)"
  if printf '%s' "$html" | grep -q 'id="root"'; then
    ok "/ sirve la SPA"
  else
    falla "/ no sirve la SPA: ${html:0:200}"
  fi
  # Las rutas del cliente deben reescribirse a index.html (vercel.json).
  codigo="$(curl -s -o /dev/null -w '%{http_code}' --max-time "$TIMEOUT" "${FRONT}/precios")"
  if [ "$codigo" = "200" ]; then
    ok "/precios (ruta de la SPA) → 200"
  else
    falla "/precios devolvió ${codigo}"
  fi
fi

if [ "$fallas" -gt 0 ]; then
  echo "humo: ${fallas} falla(s)"
  exit 1
fi
echo "humo: todo en orden"
