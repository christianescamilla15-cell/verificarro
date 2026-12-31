/** Reglas del NIV y la placa que se pueden revisar en el teléfono, sin preguntarle a nadie. */

const VALOR = Object.fromEntries([...'0123456789'].map((c, n) => [c, n]))
'ABCDEFGH'.split('').forEach((c, n) => { VALOR[c] = n + 1 })
'JKLMN'.split('').forEach((c, n) => { VALOR[c] = n + 1 })
Object.assign(VALOR, { P: 7, R: 9 })
'STUVWXYZ'.split('').forEach((c, n) => { VALOR[c] = n + 2 })
const PESO = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]

/** «abc-123-d» → «ABC123D». Sirve para placa y para NIV. */
export const limpiar = (texto) => String(texto ?? '').toUpperCase().replace(/[^A-Z0-9]/g, '')

export const placaValida = (placa) => /^(?=.*\d)[A-Z0-9]{5,7}$/.test(placa)

/** 17 caracteres; I, O y Q no existen en un NIV porque se confunden con 1 y 0. */
export const nivValido = (niv) => /^[A-HJ-NPR-Z0-9]{17}$/.test(niv)

/** El noveno carácter se calcula con los otros 16. Los autos europeos no siempre lo usan: es aviso, no error. */
export function digitoCuadra(niv) {
  const resto = [...niv].reduce((suma, c, n) => suma + VALOR[c] * PESO[n], 0) % 11
  return niv[8] === (resto === 10 ? 'X' : String(resto))
}

/** Cuántos caracteres cambian entre dos NIV del mismo largo. */
export const diferencias = (a, b) => [...a].filter((c, n) => c !== b[n]).length

/** Qué está mal en un NIV escrito, o null. */
export function faltaDelNiv(niv) {
  if (niv.length !== 17) return `El NIV lleva 17 letras y números; aquí hay ${niv.length}.`
  if (!nivValido(niv)) return 'Un NIV nunca lleva I, O ni Q: revisa si son 1 o 0.'
  return null
}
