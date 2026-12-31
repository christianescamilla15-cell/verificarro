# ADR 0006 · El diseño es un carro que se pinta con lo que ya se sabe del auto

- Estado: aceptada · Fecha: 2026-12-30 · Retira: el sistema visual anterior (azul y gris, Inter, tarjetas, tema oscuro)
- Código: `frontend/src/estilo.css`, `frontend/src/components/Pantalla.jsx`, `frontend/src/carro/`, `frontend/modelo/`

## Contexto
La página parecía hecha con plantilla: tarjetas, iconos de librería y los colores de un banco. Nada decía «auto usado» ni
hacía recordar la marca, y en el celular había que leer mucho para saber qué seguía.

## Decisión
- **Un objeto propio en medio:** un sedán cuadrado de los noventa, en 3D, con una puerta de otro color. Trae la placa del
  auto que se revisa y su precio escrito con plumón en el parabrisas.
- **El carro es el avance.** Cada pieza es un punto por revisar (`carro/piezas.js`): se pinta de verde, amarillo o rojo, y al
  tocarla se abre ese punto. En la guía gira solo hacia lo que toca ver.
- **El color de la pantalla completa es la respuesta.** Rojo, amarillo, verde y gris se guardan para lo que ya se sabe del
  auto; las demás pantallas usan rosa, celeste, lila, crema y noche (`FONDOS`).
- **Una pregunta por pantalla,** con letras gigantes y los botones abajo, al alcance del pulgar.
- **Sin librería de 3D ni de iconos.** WebGL2 directo y un solo lienzo que se muda de pantalla. El modelo sale de un guion de
  Blender (`modelo/carro.py`) y pesa 150 KB; de él salen también los iconos y la imagen para compartir.

## Alternativas
- Cambiar sólo colores y letras: seguiría siendo la misma plantilla.
- three.js: pesa varias veces más que el carro mismo.
- Video o fotos del giro: más peso, y no se puede pintar por pieza ni poner la placa.

## Consecuencias
- Sin WebGL2 se ve la imagen `carro.webp` y todo lo demás funciona igual: el color nunca es el único aviso, siempre hay texto.
- El lienzo sólo dibuja cuando algo cambia, para no gastar batería; con «reducir movimiento» no hay giros ni transiciones.
- Las letras gigantes miden más de lo que se ve y podían tapar botones: no reciben toques, y los recorridos comprueban en cada
  pantalla que todo lo que se toca responda (`_nada_tapado` en `e2e/test_revision.py`).
- No hay tema oscuro.
