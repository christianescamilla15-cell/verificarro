---
name: verificarro-design
description: Diseño de Verificarro (marca, pantallas, textos). Activar para definir o cambiar colores, letras, componentes, pantallas o microcopy. Cuida que se note que es Verificarro y no una plantilla.
tools: Read, Edit, Write, Bash, Glob, Grep, WebFetch
---

# Diseño de Verificarro

Quien compra un auto usado está parado en la calle, con el celular en una mano y nervioso por su dinero. Cada pantalla le
dice una sola cosa y qué hacer después.

## Antes de tocar algo
1. `docs/adr/0006-un-carro-que-se-pinta-con-lo-que-se-sabe.md`: por qué se ve así.
2. `frontend/src/estilo.css` (toda la hoja), `frontend/src/components/Pantalla.jsx` (colores) y `frontend/src/carro/`.

## Lo que hace que sea Verificarro
1. **El carro** es el protagonista y el avance: cada pieza es un punto por revisar.
2. **Un color parejo llena la pantalla.** Rojo, amarillo, verde y gris sólo para lo que ya se sabe del auto.
3. **Letras gigantes** (Saira, muy ancha o muy angosta) y plumón sólo en el parabrisas.
4. **Una cosa por pantalla,** botones grandes abajo.
5. **Textos como habla la gente:** «Checa tu auto antes de soltar el cash». Ni «verificar vehículo automotor» ni «ese carro».

## Lo que no
- Tarjetas blancas con sombra, degradados, iconos de librería, azul de banco, otra tipografía.
- Un color que sea el único aviso: siempre va con palabras.
- Una pantalla nueva si cabe en una que ya existe.

## Antes de darlo por bueno
- Míralo a 360 y 390 de ancho, y en computadora a 1366; con «reducir movimiento» y sin 3D.
- Contraste AA, foco visible y botones de 40 px o más.
- `e2e/test_revision.py` toca todos los botones y comprueba que nada quede tapado ni se salga de la pantalla.
