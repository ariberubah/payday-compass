// Public Pages runtime. BigInt rational arithmetic preserves 9/6 token decimals.
const SOURCE = "https://api.coingecko.com/api/v3/simple/price?ids=solana,usd-coin&vs_currencies=usd,idr,eur&include_last_updated_at=true&precision=full";
const BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
export const USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
const TOKENS = {SOL: {id: "solana", decimals: 9}, USDC: {id: "usd-coin", decimals: 6}};
const publicMode = () => document.querySelector('meta[name="data-mode"]')?.content === "public";

function validAddress(value) {
  if (typeof value !== "string" || !/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(value)) return false;
  let integer = 0n;
  for (const char of value) integer = integer * 58n + BigInt(BASE58.indexOf(char));
  const bytes = (integer === 0n ? 0 : Math.ceil(integer.toString(2).length / 8)) + value.length - value.replace(/^1+/, "").length;
  return bytes === 32 && !["1".repeat(32), USDC_MINT, "So11111111111111111111111111111111111111112"].includes(value);
}

function rational(value) {
  const match = String(value).match(/^(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$/i);
  if (!match) throw new Error("Price is not a positive decimal.");
  const decimals = (match[2] || "").length - Number(match[3] || 0);
  if (Math.abs(decimals) > 60) throw new Error("Price precision is unsupported.");
  const integer = BigInt(match[1] + (match[2] || ""));
  return decimals >= 0 ? [integer, 10n ** BigInt(decimals)] : [integer * 10n ** BigInt(-decimals), 1n];
}

export function tokenAmount(amount, price, decimals) {
  const [a, ad] = rational(amount); const [p, pd] = rational(price);
  if (p <= 0n) throw new Error("Price must be positive.");
  const numerator = a * pd * 10n ** BigInt(decimals); const denominator = ad * p;
  const units = (numerator + denominator - 1n) / denominator;
  const digits = units.toString().padStart(decimals + 1, "0");
  return digits.slice(0, -decimals) + "." + digits.slice(-decimals);
}

export function makeInvoice(payload, prices, now, source = SOURCE) {
  const {amount, currency, token, recipient, invoice_id: invoiceId} = payload;
  if (!["USD", "IDR", "EUR"].includes(currency)) throw new Error("Choose USD, IDR or EUR.");
  if (!Object.hasOwn(TOKENS, token)) throw new Error("Choose SOL or USDC on Solana.");
  if (typeof amount !== "string" || !/^\d{1,13}(?:\.\d{1,2})?$/.test(amount) || Number(amount) <= 0 || Number(amount) > 1e12) throw new Error("Enter a positive amount up to 1 trillion, with at most two decimals.");
  if (!validAddress(recipient)) throw new Error("Use your receiving Solana wallet address, not a program or token mint.");
  if (typeof invoiceId !== "string" || !/^[A-Za-z0-9][A-Za-z0-9 _-]{0,47}$/.test(invoiceId)) throw new Error("Invoice ID must be 1–48 letters, digits, spaces, hyphens or underscores.");
  const comparisons = {}; const expiries = [Math.floor(now) + 120];
  for (const [symbol, config] of Object.entries(TOKENS)) {
    const record = prices[config.id]; const updated = record?.last_updated_at;
    if (typeof updated !== "number" || !Number.isFinite(updated) || updated < now - 300 || updated > now + 30) throw new Error(`The ${symbol} source price is stale or missing. Refresh later.`);
    const price = record[currency.toLowerCase()];
    if (price === null || typeof price === "boolean" || !Number.isFinite(Number(price)) || Number(price) < 1e-18 || Number(price) > 1e18) throw new Error(`No valid ${currency} price for ${symbol}.`);
    comparisons[symbol] = {amount: tokenAmount(amount, price, config.decimals), price: String(price), source_updated_at: Math.floor(updated)};
    expiries.push(Math.floor(updated) + 300);
  }
  const expiresAt = Math.min(...expiries);
  if (expiresAt <= now) throw new Error("The source prices have expired. Refresh later.");
  const params = new URLSearchParams({amount: comparisons[token].amount, label: "Payday Compass", message: "Invoice " + invoiceId});
  if (token === "USDC") params.set("spl-token", USDC_MINT);
  return {invoice_id: invoiceId, fiat_amount: amount, currency, network: "Solana mainnet", token, recipient, comparisons, amount: comparisons[token].amount, created_at: Math.floor(now), expires_at: expiresAt, source, solana_pay_url: "solana:" + recipient + "?" + params.toString(), status: "unpaid — payment not checked", notes: ["Indicative market conversion, not a guaranteed exchange or settlement rate.", "Payer network fees and possible token-account creation costs are additional.", "Copied Solana Pay links cannot enforce expiry. Requote before payment.", "Address format is checked; ownership and account type are not verified onchain."]};
}

let cached = null;
export async function requestInvoice(payload) {
  if (!publicMode()) {
    const response = await fetch("api/invoice", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    const body = await response.json(); if (!response.ok) throw new Error(body.error || "Could not create an invoice."); return body;
  }
  if (!cached || Date.now() - cached.at >= 30000) {
    const response = await fetch(SOURCE, {signal: AbortSignal.timeout(25000)});
    if (!response.ok) throw new Error(`CoinGecko returned HTTP ${response.status}. Please retry later.`);
    const data = await response.json(); if (!data || typeof data !== "object") throw new Error("Invalid price response."); cached = {at: Date.now(), data};
  }
  return makeInvoice(payload, cached.data, Date.now() / 1000);
}
