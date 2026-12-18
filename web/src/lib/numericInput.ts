/**
 * Normaliza importes y cantidades escritos con separadores de miles y decimales.
 *
 * - Si aparecen punto y coma, el último separador es el decimal y los anteriores
 *   se consideran separadores de miles.
 * - Si se repite un mismo separador en grupos de tres dígitos, se considera miles.
 * - Si aparece una sola vez, se conserva como separador decimal.
 *
 * La salida es una cadena canónica compatible con Number(): sin miles y con
 * punto decimal. Se conservan estados parciales mientras el usuario escribe.
 */
export function normalizeNumericInput(value: string): string {
  const input = value.trim().replace(/\s+/g, "");
  if (!input) return "";

  const negative = input.startsWith("-");
  const unsigned = input.replace(/-/g, "");
  const lastDot = unsigned.lastIndexOf(".");
  const lastComma = unsigned.lastIndexOf(",");
  const hasDot = lastDot >= 0;
  const hasComma = lastComma >= 0;

  let integerRaw = unsigned;
  let fractionRaw = "";
  let hasDecimal = false;

  if (hasDot && hasComma) {
    const decimalIndex = Math.max(lastDot, lastComma);
    integerRaw = unsigned.slice(0, decimalIndex);
    fractionRaw = unsigned.slice(decimalIndex + 1);
    integerRaw = integerRaw.replace(/[.,]/g, "");
    hasDecimal = true;
  } else {
    const separator = hasDot ? "." : hasComma ? "," : "";
    if (separator) {
      const parts = unsigned.split(separator);
      const looksLikeGroupedInteger = parts.length > 2
        && parts.slice(1).every(part => part.length === 3);

      if (looksLikeGroupedInteger) {
        integerRaw = parts.join("");
      } else {
        integerRaw = parts.shift() ?? "";
        fractionRaw = parts.join("").replace(/[^0-9]/g, "");
        hasDecimal = true;
      }
    }
  }

  const integer = integerRaw.replace(/[^0-9]/g, "");
  const fraction = fractionRaw.replace(/[^0-9]/g, "");
  return (negative ? "-" : "") + integer + (hasDecimal ? "." + fraction : "");
}


/**
 * Presenta el valor canónico con comas de miles y punto decimal, sin alterar
 * el valor que se utiliza para los cálculos.
 */
export function formatNumericInput(value: string): string {
  if (!value) return "";
  const negative = value.startsWith("-");
  const unsigned = negative ? value.slice(1) : value;
  const [integerRaw = "", ...fractionParts] = unsigned.split(".");
  const integer = integerRaw.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const fraction = fractionParts.join(".");
  return (negative ? "-" : "") + integer + (unsigned.includes(".") ? "." + fraction : "");
}
