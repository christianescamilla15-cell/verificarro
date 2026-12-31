const FORMATO = { minimumFractionDigits: 2, maximumFractionDigits: 2 }

/** 230000 → «$230,000»: para precios de anuncio, que no llevan centavos. */
export const precio = (n) => `$${Number(n).toLocaleString('es-MX', { maximumFractionDigits: 0 })}`

/** 250000.5 → «$250,000.50 MXN». Con centavos, porque el SAT compara el total exacto. */
export const pesos = (n) => `$${Number(n).toLocaleString('es-MX', FORMATO)} MXN`
