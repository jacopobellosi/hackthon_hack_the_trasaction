/** Removes spaces and upper-cases an IBAN as typed by a user. */
export function normalizeIban(raw: string): string {
  return raw.replace(/\s+/g, "").toUpperCase()
}

/** ISO 13616 structure + mod-97 checksum. Client-side sanity check only. */
export function isValidIban(raw: string): boolean {
  const iban = normalizeIban(raw)
  if (!/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(iban)) return false
  const rearranged = iban.slice(4) + iban.slice(0, 4)
  let rem = 0
  for (const ch of rearranged) {
    const digits = /\d/.test(ch) ? ch : String(ch.charCodeAt(0) - 55)
    for (const d of digits) rem = (rem * 10 + Number(d)) % 97
  }
  return rem === 1
}

/** Groups an IBAN in blocks of 4 for display. */
export function formatIban(raw: string): string {
  return normalizeIban(raw).replace(/(.{4})/g, "$1 ").trim()
}

/** Shows only country, check digits and the last 4 characters. */
export function maskIban(raw: string): string {
  const s = normalizeIban(raw)
  return s.length > 8 ? `${s.slice(0, 4)} •••• ${s.slice(-4)}` : s
}
