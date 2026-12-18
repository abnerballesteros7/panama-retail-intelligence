/**
 * Normaliza la entrada numérica mientras el usuario escribe.
 * Acepta coma o punto decimal y conserva estados parciales como "", "-" y "1.".
 * La conversión a Number debe hacerse al validar/enviar el formulario.
 */
export function normalizeNumericInput(value: string): string {
  const normalized = value.replace(/,/g, ".");
  const negative = normalized.startsWith("-");
  const unsigned = normalized.replace(/-/g, "");
  const hasDecimal = unsigned.includes(".");
  const [integerPart = "", ...fractionParts] = unsigned.split(".");
  const integer = integerPart.replace(/[^0-9]/g, "");
  const fraction = fractionParts.join("").replace(/[^0-9]/g, "");
  return (negative ? "-" : "") + integer + (hasDecimal ? "." + fraction : "");
}
