/**
 * Dibuja el carro en 3D. La forma viene de `carro.bin` (la genera `modelo/carro.py`); aquí se pinta por pieza.
 *
 * Sólo dibuja cuando algo cambia: con el carro quieto no gasta batería.
 */
export const PIEZAS = [
  'cofre', 'cajuela', 'techo', 'puertaDelIzq', 'puertaDelDer', 'puertaTraIzq', 'puertaTraDer', 'salpicaderaIzq', 'salpicaderaDer',
  'costadoIzq', 'costadoDer', 'frente', 'parabrisas', 'medallon', 'cristales', 'faros', 'calaveras', 'defensas', 'negro', 'llanta', 'rin',
  'placa', 'parrilla', 'cuartos',
]
const TOTAL = PIEZAS.length
const N = Object.fromEntries(PIEZAS.map((p, i) => [p, i]))

const TINTA = '#17060f', CREMA = '#fff3df'
/** Los colores que no dependen de lo revisado. */
const DE_FABRICA = {
  parabrisas: '#2a1a2e', medallon: '#2a1a2e', cristales: '#2a1a2e', faros: '#fff8e6', calaveras: '#e0301e', defensas: '#3a2b36', negro: '#2b1c28',
  llanta: '#241722', rin: '#e9e1d6', placa: '#fffdf7', parrilla: '#2b1c28', cuartos: '#ffa51f',
}
const DE_LAMINA = PIEZAS.filter((p) => !DE_FABRICA[p])

/** Desde dónde se mira: giro y altura en grados, qué tan cerca, y a qué punto. 0° es de frente; 90°, el lado del conductor. */
export const VISTAS = {
  inicio: { giro: 38, alto: 15, cerca: 1, mira: [0, 0, 0.62] },
  lado: { giro: 74, alto: 9, cerca: 1, mira: [0, 0, 0.62] },
  frente: { giro: 14, alto: 13, cerca: 1.22, mira: [0.5, 0, 0.62] },
  atras: { giro: 205, alto: 16, cerca: 1.12, mira: [-0.3, 0, 0.62] },
  placaTrasera: { giro: 190, alto: 10, cerca: 1.7, mira: [-1.6, 0, 0.62] },
  parabrisas: { giro: 40, alto: 27, cerca: 1.9, mira: [0.7, 0.3, 0.95] },
  puerta: { giro: 66, alto: 14, cerca: 1.55, mira: [0.3, 0.5, 0.65] },
  puertaTrasera: { giro: 118, alto: 14, cerca: 1.45, mira: [-0.45, 0.5, 0.65] },
  arriba: { giro: 52, alto: 42, cerca: 1.1, mira: [0, 0, 0.7] },
  cofre: { giro: 30, alto: 34, cerca: 1.6, mira: [1.2, 0, 0.75] },
  rueda: { giro: 62, alto: 6, cerca: 1.9, mira: [1.1, 0.5, 0.45] },
  costado: { giro: 140, alto: 15, cerca: 1.4, mira: [-1.1, 0.4, 0.65] },
}

const VERTICE = `#version 300 es
precision highp float;
layout(location=0) in vec3 lugar;
layout(location=1) in vec2 tipo;
layout(location=2) in vec3 normal;
layout(location=3) in float claro;
uniform mat4 camara; uniform vec3 antes[${TOTAL}], ahora[${TOTAL}]; uniform vec3 barrido[${TOTAL}];
out vec3 donde, haciaFuera; out float orilla, luz; flat out vec3 color, colorPrevio; flat out int pieza; out float frenteDePintura;
void main() {
  vec3 p = lugar * 32767.0 / 8000.0;
  int i = int(tipo.x * 255.0 + 0.5);
  donde = p; haciaFuera = normal; orilla = tipo.y; luz = claro; pieza = i;
  color = ahora[i]; colorPrevio = antes[i];
  float en = (p.x * 0.8 + p.z * 1.6 - barrido[i].x) / max(0.001, barrido[i].y - barrido[i].x);
  frenteDePintura = barrido[i].z * 1.12 - 0.06 - en;
  gl_Position = camara * vec4(p, 1.0);
}`

const FRAGMENTO = `#version 300 es
precision highp float;
in vec3 donde, haciaFuera; in float orilla, luz; flat in vec3 color, colorPrevio; flat in int pieza; in float frenteDePintura;
uniform vec3 ojo, sol, tinta; uniform sampler2D letras; uniform float conLetras; uniform bool cuales;
out vec4 sale;
vec3 deLetras(vec2 uv, vec3 abajo) {
  if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) return abajo;
  vec4 t = texture(letras, uv);
  return mix(abajo, t.rgb / max(t.a, 0.001), t.a * conLetras);
}
void main() {
  if (cuales) { sale = vec4(float(pieza + 1) * 8.0 / 255.0, 0.0, 0.0, 1.0); return; }
  vec3 n = normalize(haciaFuera), v = normalize(ojo - donde), r = reflect(-v, n);
  vec3 base = mix(colorPrevio, color, smoothstep(-0.02, 0.02, frenteDePintura));
  bool vidrio = pieza >= ${N.parabrisas} && pieza <= ${N.cristales};
  float d = dot(n, sol);
  // Dos tonos planos, como impreso: luz y sombra, con un borde suave entre los dos.
  float claridad = smoothstep(-0.10, 0.34, d);
  vec3 sombra = mix(base, tinta, 0.30);
  vec3 c = mix(sombra, base, claridad);
  c = mix(c, mix(base, vec3(1.0), 0.55), smoothstep(0.72, 0.86, d) * 0.45);
  if (vidrio) {
    // El reflejo del vidrio: dos franjas inclinadas, como en los dibujos de carros.
    float k = pieza == ${N.cristales} ? donde.x + donde.z * 0.9 : donde.y * 0.9 + donde.z * 1.1;
    float a = pieza == ${N.cristales} ? (donde.x > -0.09 ? 1.36 : 0.42) : 0.86;
    float franja = step(a, k) * step(k, a + 0.13) + step(a + 0.18, k) * step(k, a + 0.22);
    c = mix(base, mix(base, vec3(1.0), 0.42), franja);
    if (pieza == ${N.parabrisas}) c = deLetras(vec2((donde.y + 0.60) / 1.2, 0.5 + (1.335 - donde.z) / 0.42 * 0.5), c);
  } else if (pieza == ${N.placa} && abs(n.x) > 0.7) {
    float lado = n.x > 0.0 ? 1.0 : -1.0, medio = n.x > 0.0 ? 0.405 : 0.665;
    c = deLetras(vec2(0.5 + lado * donde.y / 0.45, (0.5 - (donde.z - medio) / 0.22) * 0.5), c);
  } else if (pieza == ${N.parrilla}) {
    c = mix(c, tinta, step(0.5, fract(donde.z * 42.0)) * 0.7);
  } else if (pieza == ${N.faros}) {
    c = mix(c, mix(base, tinta, 0.16), step(0.72, fract(donde.y * 21.0)));
  } else if (pieza < ${N.parabrisas}) {
    // La laca refleja el cielo: una franja clara donde la lámina voltea hacia arriba.
    float cielo = smoothstep(0.30, 0.36, r.z) * (1.0 - smoothstep(0.52, 0.60, r.z));
    c = mix(c, mix(c, vec3(1.0), 0.42), cielo * step(abs(n.z), 0.86) * 0.7);
  }
  c = mix(mix(c, tinta, 0.72), c, smoothstep(0.02, 0.62, luz));
  float ancho = fwidth(orilla);
  c = mix(c, tinta, smoothstep(0.42 - ancho, 0.42 + ancho, orilla) * 0.92);
  sale = vec4(c, 1.0);
}`

const PISO_V = `#version 300 es
precision highp float;
layout(location=0) in vec2 esquina; uniform mat4 camara; out vec2 p;
void main() { p = esquina * vec2(3.0, 1.9); gl_Position = camara * vec4(p, 0.0, 1.0); }`
const PISO_F = `#version 300 es
precision highp float;
in vec2 p; uniform vec3 tinta; out vec4 sale;
void main() {
  vec2 q = abs(p) - vec2(1.95, 0.80) + 0.32;
  float d = length(max(q, 0.0)) - 0.32;
  float a = (1.0 - smoothstep(-0.10, 0.10, d)) * 0.42;
  sale = vec4(tinta * a, a);
}`

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
const mezcla = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t)
const resta = (a, b) => a.map((v, i) => v - b[i])
const punto = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
const unidad = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l) }
const aRad = (g) => (g * Math.PI) / 180

let forma
/** La forma del carro, una sola vez para todas las pantallas. */
const traerForma = () => (forma ??= fetch(new URL('./carro.bin', import.meta.url)).then(async (r) => {
  if (!r.ok) throw new Error('sin carro')
  let datos = await r.arrayBuffer()
  const [a, b] = new Uint8Array(datos, 0, 2)
  if (a === 0x1f && b === 0x8b) datos = await new Response(new Blob([datos]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
  const [total, puntas] = new Uint32Array(datos, 0, 2), b8 = new Uint8Array(datos, 8)
  // Viene por columnas y cada valor es la diferencia con el anterior (ver `guardar` en modelo/carro.py).
  const vertices = new Uint8Array(total * 12), indices = new Uint16Array(puntas), desde = total * 12
  for (let c = 0; c < 12; c++) for (let i = 0, v = 0; i < total; i++) vertices[i * 12 + c] = v = (v + b8[c * total + i]) & 255
  for (let i = 0, v = 0; i < puntas; i++) indices[i] = v = (v + b8[desde + i] + b8[desde + puntas + i] * 256) & 65535
  return { vertices, indices }
}).catch((e) => { forma = undefined; throw e }))

export class Carro {
  static async crear(lienzo) {
    const gl = lienzo.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: 'low-power' })
    if (!gl) throw new Error('sin webgl')
    return new Carro(lienzo, gl, await traerForma())
  }

  constructor(lienzo, gl, forma) {
    Object.assign(this, { lienzo, gl, forma })
    this.pose = { ...VISTAS.inicio }
    this.meta = this.pose
    this.mano = { giro: 0, alto: 0 }
    this.colores = PIEZAS.map((p) => rgb(DE_FABRICA[p] ?? CREMA))
    this.previos = this.colores.map((c) => [...c])
    this.avance = PIEZAS.map(() => 1)
    this.pedido = {}
    this.barridos = this.medirPiezas()
    this.montar()
    lienzo.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.perdido = true })
    lienzo.addEventListener('webglcontextrestored', () => { this.perdido = false; this.montar(); if (this.textos) this.texto(this.textos); this.pedir() })
  }

  medirPiezas() {
    const v = new DataView(this.forma.vertices.buffer, this.forma.vertices.byteOffset, this.forma.vertices.byteLength)
    const rango = PIEZAS.map(() => [Infinity, -Infinity])
    for (let i = 0; i < v.byteLength; i += 12) {
      const k = (v.getInt16(i, true) * 0.8 + v.getInt16(i + 4, true) * 1.6) / 8000, r = rango[v.getUint8(i + 6)]
      if (k < r[0]) r[0] = k
      if (k > r[1]) r[1] = k
    }
    return rango
  }

  montar() {
    const { gl } = this
    const programa = (v, f, nombres) => {
      const p = gl.createProgram()
      for (const [tipo, texto] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) {
        const s = gl.createShader(tipo)
        gl.shaderSource(s, texto)
        gl.compileShader(s)
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s))
        gl.attachShader(p, s)
      }
      gl.linkProgram(p)
      return { p, u: Object.fromEntries(nombres.map((n) => [n, gl.getUniformLocation(p, n)])) }
    }
    this.auto = programa(VERTICE, FRAGMENTO, ['camara', 'antes', 'ahora', 'barrido', 'ojo', 'sol', 'tinta', 'letras', 'conLetras', 'cuales'])
    this.piso = programa(PISO_V, PISO_F, ['camara', 'tinta'])

    this.vaoAuto = gl.createVertexArray()
    gl.bindVertexArray(this.vaoAuto)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, this.forma.vertices, gl.STATIC_DRAW)
    for (const [i, n, tipo, desde] of [[0, 3, gl.SHORT, 0], [1, 2, gl.UNSIGNED_BYTE, 6], [2, 3, gl.BYTE, 8], [3, 1, gl.UNSIGNED_BYTE, 11]]) {
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i, n, tipo, true, 12, desde)
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, this.forma.indices, gl.STATIC_DRAW)
    this.vaoPiso = gl.createVertexArray()
    gl.bindVertexArray(this.vaoPiso)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)
    gl.enableVertexAttribArray(0)
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0)
    gl.bindVertexArray(null)

    this.hoja = gl.createTexture()
    gl.bindTexture(gl.TEXTURE_2D, this.hoja)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4))
    gl.enable(gl.DEPTH_TEST)
    gl.enable(gl.CULL_FACE)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)
  }

  /** El color de la pantalla: de él salen la lámina sin pintar y las sombras. */
  fondo(hex, tinta = TINTA) {
    this.color = rgb(hex)
    this.tinta = rgb(tinta)
    this.pintar()
  }

  /** `{ cofre: 'bien' | 'falta' | '#color' }`. Lo que no se nombra va en crema. */
  piezas(pedido) {
    this.pedido = pedido
    this.pintar()
  }

  pintar() {
    if (!this.color) return
    const sinPintar = mezcla(this.color, this.tinta, 0.10)
    for (const p of PIEZAS) {
      const i = N[p], pedido = this.pedido[p]
      let quiere = rgb(DE_FABRICA[p] ?? CREMA)
      if (pedido === 'falta') quiere = DE_LAMINA.includes(p) ? sinPintar : mezcla(this.color, this.tinta, 0.34)
      else if (pedido?.startsWith('#')) quiere = rgb(pedido)
      if (quiere.some((v, k) => Math.abs(v - this.colores[i][k]) > 0.002)) {
        this.previos[i] = this.avance[i] < 0.5 ? this.previos[i] : this.colores[i]
        this.colores[i] = quiere
        this.avance[i] = 0
      }
    }
    this.pedir()
  }

  /** Lo escrito: la placa y el plumón del parabrisas. */
  texto({ placa, vidrio }) {
    this.textos = { placa, vidrio }
    const hoja = document.createElement('canvas'), h = hoja.getContext('2d')
    if (!h) return
    hoja.width = hoja.height = 1024
    h.fillStyle = '#fffdf7'
    h.fillRect(0, 0, 1024, 512)
    h.strokeStyle = TINTA
    h.lineWidth = 14
    h.beginPath()
    h.roundRect?.(26, 26, 972, 460, 46)
    h.stroke()
    h.fillStyle = TINTA
    h.textAlign = 'center'
    h.textBaseline = 'middle'
    h.font = '800 62px Saira, sans-serif'
    h.letterSpacing = '14px'
    h.fillText('MÉXICO', 512, 92)
    h.letterSpacing = '0px'
    const dePlaca = placa || 'TU PLACA'
    let t = 300
    do { h.font = `800 ${(t -= 8)}px Saira, sans-serif`; h.fontStretch = 'condensed' } while (h.measureText(dePlaca).width > 880)
    h.fillText(dePlaca, 512, 290)
    if (vidrio) {
      h.fillStyle = '#fff'
      t = 260
      do h.font = `${(t -= 8)}px Plumon, cursive`; while (h.measureText(vidrio).width > 760)
      h.save()
      h.translate(512, 768)
      h.rotate(-0.04)
      h.fillText(vidrio, 0, 0)
      h.restore()
    }
    const { gl } = this
    gl.bindTexture(gl.TEXTURE_2D, this.hoja)
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, hoja)
    gl.generateMipmap(gl.TEXTURE_2D)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    this.pedir()
  }

  /** Mueve la cámara. `vista` es un nombre de VISTAS o una pose. */
  ver(vista, deGolpe = false) {
    const meta = typeof vista === 'string' ? VISTAS[vista] : vista
    // Por el camino corto: de 350° a 10° son 20, no 340.
    const vueltas = Math.round((this.pose.giro - meta.giro) / 360) * 360
    this.meta = { ...meta, giro: meta.giro + vueltas }
    if (deGolpe) { this.pose = { ...this.meta }; this.mano = { giro: 0, alto: 0 } }
    this.suelto = true
    this.pedir()
  }

  /** El dedo lo gira; al soltarlo se queda donde lo dejaste. */
  girar(dx, dy) {
    this.mano.giro -= dx * 0.45
    this.mano.alto = Math.max(-this.pose.alto + 2, Math.min(60, this.mano.alto + dy * 0.25))
    this.pedir()
  }

  camara(ancho, alto) {
    const { giro, alto: sube, cerca, mira } = this.pose
    const g = aRad(giro + this.mano.giro), e = aRad(sube + this.mano.alto), foco = aRad(26)
    // Cabe a lo ancho visto de lado: 4.5 m; en un hueco bajito manda la altura, con aire para la sombra.
    const lejos = Math.max(4.5 / (2 * Math.tan(foco / 2) * (ancho / alto)), 2.55 / (2 * Math.tan(foco / 2))) / cerca
    const ojo = [mira[0] + lejos * Math.cos(g) * Math.cos(e), mira[1] + lejos * Math.sin(g) * Math.cos(e), mira[2] + lejos * Math.sin(e)]
    const z = unidad(resta(ojo, mira)), x = unidad(cruz([0, 0, 1], z)), y = cruz(z, x)
    const f = 1 / Math.tan(foco / 2), cercano = 0.5, lejano = 60, a = f / (ancho / alto)
    const p = (lejano + cercano) / (cercano - lejano), q = (2 * lejano * cercano) / (cercano - lejano)
    const t = [-punto(x, ojo), -punto(y, ojo), -punto(z, ojo)]
    const matriz = new Float32Array([
      a * x[0], f * y[0], p * z[0], -z[0], a * x[1], f * y[1], p * z[1], -z[1], a * x[2], f * y[2], p * z[2], -z[2], a * t[0], f * t[1], p * t[2] + q, -t[2],
    ])
    const sol = unidad([0, 1, 2].map((i) => x[i] * -0.45 + y[i] * 0.78 + z[i] * 0.5))
    return { matriz, ojo, sol }
  }

  medidas() {
    const k = Math.min(window.devicePixelRatio || 1, 2), { clientWidth: w, clientHeight: h } = this.lienzo
    const ancho = Math.round(w * k), alto = Math.round(h * k)
    if (this.lienzo.width !== ancho || this.lienzo.height !== alto) { this.lienzo.width = ancho; this.lienzo.height = alto }
    return [ancho, alto]
  }

  /** Avanza las animaciones; dice si falta. */
  mover(dt) {
    const s = 1 - Math.exp(-dt * 5.5)
    let falta = false
    for (const k of ['giro', 'alto', 'cerca']) {
      const d = this.meta[k] - this.pose[k]
      this.pose[k] += d * s
      if (Math.abs(d) > (k === 'cerca' ? 0.002 : 0.05)) falta = true
    }
    this.pose.mira = mezcla(this.pose.mira, this.meta.mira, s)
    if (this.suelto) {
      this.mano.giro *= 1 - s
      this.mano.alto *= 1 - s
      if (Math.abs(this.mano.giro) + Math.abs(this.mano.alto) > 0.05) falta = true
      else this.suelto = false
    }
    this.avance = this.avance.map((a) => { if (a < 1) falta = true; return Math.min(1, a + dt / 0.7) })
    return falta
  }

  pedir() {
    if (this.turno || !this.vivo) return
    this.turno = requestAnimationFrame((t) => {
      this.turno = null
      const dt = Math.min(0.05, (t - (this.ultimo ?? t - 16)) / 1000)
      this.ultimo = t
      const falta = this.quieto ? (this.mover(9), false) : this.mover(dt)
      this.dibujar()
      if (falta) this.pedir()
      else this.ultimo = undefined
    })
  }

  dibujar(cuales = false) {
    const { gl, auto, piso } = this
    const [ancho, alto] = this.medidas()
    if (this.perdido || !ancho || !alto || !this.color) return
    const { matriz, ojo, sol } = this.camara(ancho, alto)
    gl.viewport(0, 0, ancho, alto)
    gl.clearColor(0, 0, 0, 0)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
    gl.enable(gl.BLEND)
    gl.depthMask(false)
    gl.useProgram(piso.p)
    gl.uniformMatrix4fv(piso.u.camara, false, matriz)
    gl.uniform3fv(piso.u.tinta, this.tinta)
    gl.bindVertexArray(this.vaoPiso)
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    gl.depthMask(true)
    gl.disable(gl.BLEND)
    gl.useProgram(auto.p)
    gl.uniformMatrix4fv(auto.u.camara, false, matriz)
    gl.uniform3fv(auto.u.antes, this.previos.flat())
    gl.uniform3fv(auto.u.ahora, this.colores.flat())
    gl.uniform3fv(auto.u.barrido, this.barridos.flatMap(([a, b], i) => [a, b, this.avance[i]]))
    gl.uniform3fv(auto.u.ojo, ojo)
    gl.uniform3fv(auto.u.sol, sol)
    gl.uniform3fv(auto.u.tinta, this.tinta)
    gl.uniform1f(auto.u.conLetras, this.textos ? 1 : 0)
    gl.uniform1i(auto.u.cuales, cuales ? 1 : 0)
    gl.bindTexture(gl.TEXTURE_2D, this.hoja)
    gl.bindVertexArray(this.vaoAuto)
    gl.drawElements(gl.TRIANGLES, this.forma.indices.length, gl.UNSIGNED_SHORT, 0)
  }
  /** La pieza que está en ese punto del lienzo, o undefined: se dibuja cada una de un tono y se lee el punto. */
  tocada(x, y) {
    const { gl, lienzo } = this, k = lienzo.width / lienzo.clientWidth, punto = new Uint8Array(4)
    this.dibujar(true)
    gl.readPixels(Math.round(x * k), Math.round(lienzo.height - y * k), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, punto)
    this.dibujar()
    return punto[1] === 0 && punto[0] % 8 === 0 ? PIEZAS[punto[0] / 8 - 1] : undefined
  }
}
