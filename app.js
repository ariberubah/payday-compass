"use strict";
import {requestInvoice} from "./public-api.mjs";
const el = id => document.getElementById(id);
let invoice = null;

function invalidate() {
  invoice = null; el("result").hidden = true; el("empty").hidden = false; el("copy-status").textContent = "";
}

function updateExpiry() {
  if (!invoice) return;
  const seconds = invoice.expires_at - Math.floor(Date.now() / 1000);
  el("expiry").textContent = seconds > 0 ? `Quote valid for ${seconds}s. Refresh before payment.` : "Quote expired. Calculate again before sharing or paying.";
  el("copy").disabled = seconds <= 0; el("export").disabled = seconds <= 0;
}

function render() {
  el("empty").hidden = true; el("result").hidden = false;
  el("reference").textContent = invoice.invoice_id;
  el("pay-amount").textContent = `${invoice.amount} ${invoice.token}`;
  el("fiat-amount").textContent = new Intl.NumberFormat("en-US", {style: "currency", currency: invoice.currency}).format(Number(invoice.fiat_amount));
  el("pay-recipient").textContent = invoice.recipient;
  el("price-source").href = invoice.source;
  el("price-time").textContent = new Date(invoice.comparisons[invoice.token].source_updated_at * 1000).toLocaleString();
  el("comparison").replaceChildren();
  for (const [symbol, quote] of Object.entries(invoice.comparisons)) {
    const line = document.createElement("p");
    line.textContent = `${quote.amount} ${symbol} · 1 ${symbol} = ${Number(quote.price).toLocaleString("en-US", {maximumFractionDigits: 6})} ${invoice.currency}`;
    el("comparison").append(line);
  }
  updateExpiry();
}

el("invoice-form").addEventListener("input", invalidate);
el("invoice-form").addEventListener("change", invalidate);
el("invoice-form").addEventListener("submit", async event => {
  event.preventDefault(); invalidate(); el("error").hidden = true;
  const form = new FormData(event.currentTarget);
  const payload = Object.fromEntries(form.entries());
  if (!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(payload.recipient)) {
    el("error").textContent = "Enter a Solana wallet address in base58 format."; el("error").hidden = false; return;
  }
  if (!/^\d{1,13}(\.\d{1,2})?$/.test(payload.amount) || Number(payload.amount) <= 0) {
    el("error").textContent = "Enter a positive price with at most two decimal places."; el("error").hidden = false; return;
  }
  el("generate").disabled = true; el("generate").textContent = "Fetching current rates…";
  // Disable the form while its request is in flight so a response cannot overwrite newer edits.
  const controls = [...event.currentTarget.querySelectorAll("input, select, textarea")];
  controls.forEach(control => { control.disabled = true; });
  try {
    const body = await requestInvoice(payload);
    invoice = body; render();
  } catch (error) { el("error").hidden = false; el("error").textContent = error.message; }
  finally {
    controls.forEach(control => { control.disabled = false; });
    el("generate").disabled = false; el("generate").textContent = "Calculate & create invoice ↗";
  }
});

el("connect-wallet").addEventListener("click", async () => {
  const provider = window.phantom?.solana || window.solana;
  el("error").hidden = true;
  if (!provider?.connect) { el("error").textContent = "Open this page in a Phantom-compatible wallet browser, or paste your receiving wallet address."; el("error").hidden = false; return; }
  try {
    const account = await provider.connect();
    el("recipient").value = account.publicKey.toString(); invalidate();
  } catch { el("error").textContent = "Wallet connection was not completed. You can paste the receiving address instead."; el("error").hidden = false; }
});

el("copy").addEventListener("click", async () => {
  if (!invoice || invoice.expires_at <= Date.now() / 1000) { updateExpiry(); return; }
  try { await navigator.clipboard.writeText(invoice.solana_pay_url); el("copy-status").textContent = "Payment request copied. Review the address and refresh the rate before payment."; }
  catch { el("copy-status").textContent = "Clipboard unavailable. Download the invoice to copy its payment request."; }
});
el("export").addEventListener("click", () => {
  if (!invoice || invoice.expires_at <= Date.now() / 1000) { updateExpiry(); return; }
  const url = URL.createObjectURL(new Blob([JSON.stringify(invoice, null, 2)], {type: "application/json"}));
  const link = document.createElement("a"); link.href = url; link.download = `${invoice.invoice_id.replace(/[^a-z0-9_-]/gi, "_")}.json`; link.click(); URL.revokeObjectURL(url);
});
setInterval(updateExpiry, 1000);
