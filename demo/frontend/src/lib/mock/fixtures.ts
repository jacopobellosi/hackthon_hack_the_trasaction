// Demo fixtures. All companies, VAT numbers and IBANs are fictional / test data.
import type { CheckResult, Evidence } from "../types"

export interface FixtureInput {
  url: string
  domain: string
  iban?: string
}

export interface Fixture {
  /** Results in any order; duration_ms drives the replay timeline. */
  results: CheckResult[]
  /** Scan-level notes (ScanSummary.warnings). */
  warnings?: string[]
}

type Extra = Partial<Omit<CheckResult, "id" | "status" | "score" | "summary">>

function r(
  id: string,
  status: CheckResult["status"],
  score: number | null,
  summary: string,
  duration_ms: number,
  extra: Extra = {},
): CheckResult {
  return { id, status, score, summary, details: [], evidence: [], data: {}, cap: null, duration_ms, ...extra }
}

const ev = (label: string, value: string, url: string | null = null): Evidence => ({ label, value, url })

/** Skipped because the check does not apply (excluded from coverage). */
const NA: Extra = { data: { not_applicable: true } }

const FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

function maskIban(iban: string): string {
  const s = iban.replace(/\s+/g, "").toUpperCase()
  return s.length > 8 ? `${s.slice(0, 4)} •••• •••• ${s.slice(-4)}` : s
}

/** A legitimate small Italian shop. Mostly green, a couple of warnings. */
export function trustedFixture({ url, domain, iban }: FixtureInput): Fixture {
  const company = "BOTTEGA VERDI S.R.L."
  const piva = "08345120962"
  return {
    results: [
      r("piva_presence", "pass", 100, `P.IVA ${piva} found in the site footer`, 420, {
        details: ["Found in the footer of the homepage", "Also shown on the legal notes page (/note-legali)"],
        evidence: [ev("Page", url, url), ev("Match", `P.IVA ${piva}`)],
        data: { piva },
      }),
      r("vies_lookup", "pass", 100, `VAT number is valid in VIES and registered to ${company}`, 610, {
        details: ["VIES status: valid", "Registered address is in Milan, consistent with the contact page"],
        evidence: [
          ev("Registered name", company),
          ev("Address", "VIA DEI MILLE 12, 20121 MILANO (MI)"),
          ev("Source", "VIES — EU VAT Information Exchange System", "https://ec.europa.eu/taxation_customs/vies/"),
        ],
        data: { valid: true, name: company },
      }),
      r("domain_age", "pass", 95, "Domain registered 11 years ago", 780, {
        details: ["Created 2015-03-18 via RDAP", "First TLS certificate logged on 2016-01-04"],
        evidence: [
          ev("Created", "2015-03-18"),
          ev("Registrar", "Register.it S.p.A."),
          ev("Certificate log", "crt.sh", `https://crt.sh/?q=${encodeURIComponent(domain)}`),
        ],
      }),
      r("typosquatting", "pass", 100, "Not a lookalike of any known brand", 160, {
        details: [
          "Compared against 250 brands popular with Italian shoppers",
          "Closest: bottegaveneta.com (similarity 0.62, threshold 0.85)",
        ],
        evidence: [ev("Closest brand", "bottegaveneta.com"), ev("Similarity", "0.62")],
      }),
      r("tls_security", "pass", 90, "Valid certificate, TLS 1.3, HSTS enabled", 350, {
        evidence: [ev("Issuer", "Let's Encrypt R11"), ev("Expires", "2027-02-01"), ev("Protocol", "TLS 1.3")],
      }),
      r("safe_browsing", "pass", 100, "Not listed by Google Safe Browsing", 290, {
        evidence: [ev("Source", "Google Safe Browsing v4", "https://safebrowsing.google.com/")],
      }),
      r("urlhaus", "error", null, "URLhaus did not answer within 5 seconds", 5000, {
        details: ["The check is left out of the score; it can be re-run later"],
        evidence: [ev("Source", "abuse.ch URLhaus", "https://urlhaus.abuse.ch/")],
      }),
      r("payment_methods", "pass", 85, "Cards and PayPal accepted at checkout", 520, {
        details: ["Card payments through Stripe Checkout", "PayPal available", "Bank transfer offered as an option"],
        evidence: [ev("Detected", "Stripe, PayPal, bank transfer"), ev("Page", `${url.replace(/\/$/, "")}/checkout`)],
      }),
      iban
        ? r("payee_verification", "pass", 100, `Account holder matches the company: ${company}`, 940, {
            details: ["Verification of Payee: full match", "Simulated in the sandbox; in production your bank performs it"],
            evidence: [ev("IBAN", maskIban(iban)), ev("Account holder", company), ev("Result", "MATCH")],
          })
        : r("payee_verification", "skipped", null, "No IBAN provided, nothing to verify", 5, NA),
      r("online_reputation", "pass", 86, "Mostly positive reviews; a few complaints about shipping delays", 4300, {
        details: [
          "Searched 7 sources (review sites, forums, news)",
          "Trustpilot 4.4/5 over 1,230 reviews",
          "2 complaints about late deliveries in 2025, both resolved by the merchant",
          "No mentions of scams or non-delivery",
        ],
        evidence: [
          ev("Trustpilot", "4.4 / 5 (1,230 reviews)", `https://www.trustpilot.com/review/${domain}`),
          ev("Forum thread", "Reddit r/italy — positive experience", "https://www.reddit.com/r/italy/"),
          ev("Model", FREE_MODEL),
        ],
      }),
      r("marketplace_seller", "skipped", null, "Not a marketplace: seller check not applicable", 10, NA),
      r("site_content_audit", "warn", 70, "Clear return policy, but no phone number or physical shop address", 5200, {
        details: [
          "Legal notes, privacy policy and return policy present",
          "Company name on the site matches the VIES record",
          "Contact page offers only a form and an e-mail address",
        ],
        evidence: [ev("Pages read", "home, /note-legali, /resi, /contatti"), ev("Model", FREE_MODEL)],
      }),
      r("return_policy", "pass", 93, "30-day free returns, refund to the original payment method", 4600, {
        details: [
          "Withdrawal period: 30 days (legal minimum: 14)",
          "Return shipping is free",
          "Refund to the original payment method within 14 days",
        ],
        evidence: [
          ev("Withdrawal period", '30 days — "Hai 30 giorni di tempo dalla consegna per restituire gratuitamente i prodotti"', `${url.replace(/\/$/, "")}/resi`),
          ev("Refund method", 'original payment method — "Il rimborso avviene con lo stesso metodo di pagamento entro 14 giorni"', `${url.replace(/\/$/, "")}/resi`),
          ev("Returns page", `${url.replace(/\/$/, "")}/resi`, `${url.replace(/\/$/, "")}/resi`),
          ev("Model", FREE_MODEL),
        ],
      }),
      r("price_anomaly", "warn", 65, "2 of 24 sampled products are priced well below the market", 3800, {
        details: [
          "Median price in line with comparable shops (-4%)",
          "Two items 40–45% cheaper than average: likely end-of-season sales",
        ],
        evidence: [ev("Products sampled", "24"), ev("Model", FREE_MODEL)],
      }),
    ],
  }
}

/** A fake shop: brand lookalike, 5-day-old domain, IBAN holder mismatch. */
export function fakeShopFixture({ url, domain, iban }: FixtureInput): Fixture {
  const company = "ELETTRO SUD S.R.L."
  const piva = "05123480871"
  return {
    warnings: [
      "Some pages of the site blocked automated requests: the content audit could read only 3 of 6 pages.",
    ],
    results: [
      r("piva_presence", "pass", 80, `P.IVA ${piva} found in the site footer`, 380, {
        evidence: [ev("Page", url, url), ev("Match", `P.IVA ${piva}`)],
        data: { piva },
      }),
      r("vies_lookup", "warn", 35, `VAT number is valid, but registered to an unrelated company: ${company}`, 700, {
        details: [
          "VIES status: valid",
          "The registered name has nothing in common with the shop's brand",
          "VAT numbers of real companies are often copied onto fake shops",
        ],
        evidence: [
          ev("Registered name", company),
          ev("Address", "VIA ETNEA 210, 95131 CATANIA (CT)"),
          ev("Source", "VIES — EU VAT Information Exchange System", "https://ec.europa.eu/taxation_customs/vies/"),
        ],
        data: { valid: true, name: company },
      }),
      r("domain_age", "fail", 5, "Domain registered 5 days ago", 820, {
        details: ["Created 2026-11-30 via RDAP", "First TLS certificate logged the same day"],
        evidence: [
          ev("Created", "2026-11-30"),
          ev("Registrar", "NameCheap, Inc."),
          ev("Certificate log", "crt.sh", `https://crt.sh/?q=${encodeURIComponent(domain)}`),
        ],
      }),
      r("typosquatting", "fail", 0, "Lookalike of amazon.it: digit '0' used in place of the letter 'o'", 150, {
        cap: 20,
        details: ["Brand name found inside the domain with a character substitution", "Added generic keyword: 'offerte'"],
        evidence: [ev("Imitated brand", "amazon.it"), ev("Similarity", "0.93"), ev("Technique", "homoglyph + keyword")],
      }),
      r("tls_security", "pass", 80, "Valid certificate, but issued only 5 days ago", 330, {
        details: ["HTTPS proves the connection is encrypted, not that the merchant is honest"],
        evidence: [ev("Issuer", "Let's Encrypt R10"), ev("Issued", "2026-11-30")],
      }),
      r("safe_browsing", "pass", 100, "Not listed by Google Safe Browsing (yet)", 270, {
        details: ["New fraudulent sites are often not listed during their first days online"],
        evidence: [ev("Source", "Google Safe Browsing v4", "https://safebrowsing.google.com/")],
      }),
      r("urlhaus", "pass", 100, "Not listed on URLhaus", 450, {
        evidence: [ev("Source", "abuse.ch URLhaus", "https://urlhaus.abuse.ch/")],
      }),
      r("payment_methods", "fail", 15, "Only bank transfer and crypto: no buyer protection", 560, {
        details: ["No card payments or PayPal", "10% discount offered for paying by bank transfer"],
        evidence: [ev("Detected", "bank transfer, USDT"), ev("Page", `${url.replace(/\/$/, "")}/pagamento`)],
      }),
      iban
        ? r("payee_verification", "fail", 0, `IBAN holder does not match the company: expected ${company}`, 1100, {
            cap: 25,
            details: [
              "Verification of Payee: NO MATCH",
              "The account belongs to a private individual, not to the company on the site",
              "Simulated in the sandbox; in production your bank performs it",
            ],
            evidence: [ev("IBAN", maskIban(iban)), ev("Account holder", "MAREK KOWALSKI"), ev("Expected", company), ev("Result", "NO MATCH")],
          })
        : r("payee_verification", "skipped", null, "No IBAN provided, nothing to verify", 5, NA),
      r("online_reputation", "fail", 10, "No real footprint online; two recent reports of non-delivery", 4700, {
        details: [
          "Searched 7 sources (review sites, forums, news)",
          "No reviews on Trustpilot",
          "2 posts from the last 3 days: paid by bank transfer, nothing delivered",
          `${company} has no online presence connected to e-commerce`,
        ],
        evidence: [
          ev("Forum report", "Reddit — \"ordered an iPhone, never arrived\"", "https://www.reddit.com/r/italy/"),
          ev("Model", FREE_MODEL),
        ],
      }),
      r("marketplace_seller", "skipped", null, "Not a marketplace: seller check not applicable", 10, NA),
      r("site_content_audit", "fail", 20, "Generic legal pages, contact only via WhatsApp, copied product texts", 5600, {
        details: [
          "Legal pages are generic templates; returns are buried in the terms page",
          "Product descriptions copied from the official brand site",
          "Countdown timers and 'only 2 left' banners on every product",
        ],
        evidence: [ev("Pages read", "home, /prodotti, /contatti"), ev("Model", FREE_MODEL)],
      }),
      r("return_policy", "fail", 35, "Returns only within 7 days and refunds only as a store voucher", 4400, {
        details: [
          "Withdrawal period of 7 days: below the 14-day legal minimum",
          "Refund only as a voucher, not to the original payment method",
          "This clause is not legal in the EU (Codice del Consumo artt. 52-57)",
        ],
        evidence: [
          ev("Illegal clause", 'withdrawal below 14 days — "Il reso è accettato entro 7 giorni dalla consegna"', `${url.replace(/\/$/, "")}/termini`),
          ev("Illegal clause", 'refund only as a voucher — "Non effettuiamo rimborsi in denaro: verrà emesso un buono spesa"', `${url.replace(/\/$/, "")}/termini`),
          ev("Terms page", `${url.replace(/\/$/, "")}/termini`, `${url.replace(/\/$/, "")}/termini`),
          ev("Model", FREE_MODEL),
        ],
      }),
      r("price_anomaly", "fail", 5, "iPhone 17 Pro at €389: 68% below the market price", 3900, {
        details: ["18 of 20 sampled products are 50–70% cheaper than the market", "Too good to be true"],
        evidence: [ev("Example", "iPhone 17 Pro 256 GB — €389 (market ~€1,229)"), ev("Model", FREE_MODEL)],
      }),
    ],
  }
}
