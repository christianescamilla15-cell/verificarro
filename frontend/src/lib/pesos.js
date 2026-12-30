const FORMATO = { minimumFractionDigits: 2, maximumFractionDigits: 2 }

/** 250000.5 → «$250,000.50 MXN». Con centavos, porque el SAT compara el total exacto. */
export const pesos = (n) => `$${Number(n).toLocaleString('es-MX', FORMATO)} MXN`
