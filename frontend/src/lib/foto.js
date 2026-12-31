const LADO_MAXIMO = 2000

const comoTexto = (archivo) => new Promise((listo, falla) => {
  const lector = new FileReader()
  lector.onload = () => listo(String(lector.result).split(',')[1])
  lector.onerror = () => falla(lector.error)
  lector.readAsDataURL(archivo)
})

/** Foto lista para mandar: las del celular pesan 5 MB o más y a la IA le bastan 2000 px. */
export async function prepararFoto(archivo) {
  try {
    const imagen = await createImageBitmap(archivo)
    const escala = LADO_MAXIMO / Math.max(imagen.width, imagen.height)
    if (escala < 1) {
      const lienzo = document.createElement('canvas')
      lienzo.width = Math.round(imagen.width * escala)
      lienzo.height = Math.round(imagen.height * escala)
      lienzo.getContext('2d').drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
      return { image_base64: lienzo.toDataURL('image/jpeg', 0.9).split(',')[1], media_type: 'image/jpeg' }
    }
  } catch { /* el navegador no la sabe abrir: se manda tal cual y decide el servidor */ }
  return {
    image_base64: await comoTexto(archivo),
    media_type: ['image/png', 'image/webp'].includes(archivo.type) ? archivo.type : 'image/jpeg',
  }
}
