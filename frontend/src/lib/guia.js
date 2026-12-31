/**
 * Lo que hay que revisar antes de pagar un auto usado. «Sí» siempre es la respuesta buena.
 *
 * Los cuatro primeros son los esenciales: sin ellos el semáforo nunca se pone en verde. `no` dice de qué color queda,
 * por qué importa y qué hacer; nunca acusa a nadie.
 */
export const PASOS = [
  {
    id: 'robo', esencial: true, corto: 'Reporte de robo',
    pregunta: '¿REPUVE dice que no tiene reporte de robo?',
    como: 'Consulta la placa en la página oficial. También compara la marca, el modelo y el año que muestra REPUVE con el auto que tienes enfrente.',
    bien: 'Sin reporte de robo en REPUVE',
    no: { color: 'rojo', texto: 'REPUVE lo tiene con reporte de robo', accion: 'No lo compres ni te lo lleves. Puedes avisar de forma anónima al 089.' },
  },
  {
    id: 'niv', esencial: true, corto: 'NIV del auto',
    pregunta: '¿El NIV del auto es igual al de los papeles?',
    como: 'Son 17 letras y números. Búscalo abajo del parabrisas, del lado del conductor, y en el marco de su puerta. Los dos deben ser iguales al de la factura y la tarjeta de circulación.',
    bien: 'El NIV del auto es el de los papeles',
    no: { color: 'rojo', texto: 'El NIV del auto no es el de los papeles', accion: 'No pagues: esos papeles son de otro auto. Pide que te lo aclaren en la agencia o en la oficina de control vehicular.' },
  },
  {
    id: 'factura', esencial: true, corto: 'Factura real',
    pregunta: '¿Comprobaste que la factura es real?',
    como: 'Escanea su código QR: el SAT dice si la reconoce. Si es de antes de 2014 y no trae QR, llama a la agencia que la emitió y pregunta por el número de factura.',
    bien: 'La factura es real',
    no: { color: 'rojo', texto: 'Nadie reconoce la factura', accion: 'No pagues con esa factura. Pide el archivo original (XML) y vuelve a consultarla.' },
  },
  {
    id: 'dueno', esencial: true, corto: 'Quién vende',
    pregunta: '¿El nombre de su INE es el que aparece en la factura?',
    como: 'Si el auto ya se revendió, voltea la factura: el último endoso debe estar a nombre de quien te vende, firmado por el dueño anterior.',
    bien: 'Quien vende es quien aparece en la factura',
    no: { color: 'amarillo', texto: 'Quien vende no es quien aparece en la factura', accion: 'Pide hablar con el dueño, o un poder firmado ante notario y su identificación.' },
  },
  {
    id: 'placas', corto: 'Placas y tarjeta',
    pregunta: '¿Las placas son las de la tarjeta de circulación?',
    como: 'Compara letra por letra las dos placas, la tarjeta y la calcomanía del cristal, si la trae.',
    bien: 'Las placas son las de la tarjeta',
    no: { color: 'rojo', texto: 'Las placas no son las de la tarjeta de circulación', accion: 'No pagues hasta que la oficina de control vehicular lo aclare.' },
  },
  {
    id: 'nivIntacto', corto: 'NIV sin alterar',
    pregunta: '¿Los números del NIV se ven parejos y sin tocar?',
    como: 'Busca letras chuecas o de otro tamaño, marcas de lija, pintura nueva alrededor o remaches distintos.',
    bien: 'El NIV se ve intacto',
    no: { color: 'rojo', texto: 'El NIV se ve alterado', accion: 'No lo compres hasta que un perito lo revise.' },
  },
  {
    id: 'original', corto: 'Factura original',
    pregunta: '¿Te enseñaron la factura original, no una copia?',
    como: 'Si es electrónica, pide el PDF y el archivo XML. Si es un auto legalizado, lo que vale es el pedimento de importación original. Si todavía se debe, el original lo tiene el banco.',
    bien: 'Viste la factura original',
    no: { color: 'rojo', texto: 'No hay papeles originales', accion: 'No pagues: sin el original no lo puedes poner a tu nombre. Si se debe, hagan el trato en el banco.' },
  },
  {
    id: 'adeudos', corto: 'Adeudos',
    pregunta: '¿Comprobaste que no debe tenencias, multas ni verificación?',
    como: 'Revisa con la placa en la página del estado que la dio, aunque no sea el tuyo. Lo que deba te toca pagarlo a ti al cambiarlo de dueño.',
    bien: 'Sin adeudos',
    no: { color: 'amarillo', texto: 'Tiene adeudos', accion: 'Pide que los pague antes, o descuéntalos del precio.' },
  },
  {
    id: 'motor', corto: 'Motor',
    pregunta: '¿Arranca en frío, sin ruidos y sin luces de alerta?',
    como: 'Toca el cofre: si está caliente, lo prendieron antes de que llegaras. Al dar marcha, todas las luces del tablero deben encender y apagarse.',
    bien: 'El motor arranca bien en frío',
    no: { color: 'amarillo', texto: 'El motor necesita revisión', accion: 'Llévalo con tu mecánico y pide el costo de la reparación antes de cerrar el precio.' },
  },
  {
    id: 'mecanico', corto: 'Tu mecánico',
    pregunta: '¿Aceptó que lo revise tu mecánico?',
    como: 'Que sea uno que elijas tú, no el que te recomiende quien vende.',
    bien: 'Aceptó la revisión de tu mecánico',
    no: { color: 'amarillo', texto: 'No aceptó que lo revise tu mecánico', accion: 'Insiste. Si no quiere, busca otro auto.' },
  },
  {
    id: 'sinPrisa', corto: 'Sin pagar antes',
    pregunta: '¿Te dejó ver todo sin pedirte dinero antes?',
    como: 'Un apartado o un depósito para «separarlo» antes de ver el auto es la forma más común de perder el dinero.',
    bien: 'No te pidió dinero por adelantado',
    no: { color: 'rojo', texto: 'Te pide dinero antes de que revises', accion: 'No deposites nada hasta ver el auto y sus papeles originales.' },
  },
  {
    id: 'cuenta', corto: 'Cuenta de pago',
    pregunta: '¿La cuenta para pagarle está a su nombre?',
    como: 'Paga por transferencia, dentro del banco si puedes, y firmen el contrato y el endoso en ese momento.',
    bien: 'La cuenta está a nombre de quien vende',
    no: { color: 'amarillo', texto: 'La cuenta está a nombre de otra persona', accion: 'Pide una cuenta a su nombre: así te queda prueba de a quién le pagaste.' },
  },
]

export const ESENCIALES = PASOS.filter((p) => p.esencial)
export const pasoPorId = (id) => PASOS.find((p) => p.id === id)
