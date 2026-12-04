"""Local fiat-to-Solana invoice builder. Generates requests; never sends funds."""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
from decimal import Decimal, InvalidOperation, ROUND_CEILING, localcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/public-api.mjs": ("public-api.mjs", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TOKENS = {"SOL": {"id": "solana", "decimals": 9}, "USDC": {"id": "usd-coin", "decimals": 6}}
CACHE: dict = {}
LOCK = threading.Lock()


class InputError(Exception):
    """Invalid invoice or recipient."""


class PriceError(Exception):
    """A fresh trustworthy conversion cannot be made."""


def validate_address(value):
    if not isinstance(value, str) or not 32 <= len(value) <= 44 or any(c not in BASE58 for c in value):
        raise InputError("Enter a Solana wallet address in base58 format.")
    integer = 0
    for char in value:
        integer = integer * 58 + BASE58.index(char)
    size = (integer.bit_length() + 7) // 8 + len(value) - len(value.lstrip("1"))
    if size != 32 or value in {"1" * 32, USDC_MINT, "So11111111111111111111111111111111111111112"}:
        raise InputError("Use your receiving wallet's address, not a program or token mint.")
    return value


def validate(payload):
    if not isinstance(payload, dict):
        raise InputError("Expected an invoice object.")
    currency = payload.get("currency")
    token = payload.get("token")
    if not isinstance(currency, str) or currency not in {"USD", "IDR", "EUR"}:
        raise InputError("Choose USD, IDR or EUR.")
    if not isinstance(token, str) or token not in TOKENS:
        raise InputError("Choose SOL or USDC on Solana.")
    raw_amount = payload.get("amount")
    if not isinstance(raw_amount, str) or not re.fullmatch(r"\d{1,13}(?:\.\d{1,2})?", raw_amount):
        raise InputError("Enter a positive invoice amount with at most two decimal places.")
    amount = Decimal(raw_amount)
    if not 0 < amount <= Decimal("1000000000000"):
        raise InputError("Invoice amount must be between 0 and 1 trillion, exclusive of zero.")
    recipient = validate_address(payload.get("recipient"))
    invoice_id = payload.get("invoice_id", "")
    if not isinstance(invoice_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}", invoice_id):
        raise InputError("Invoice ID must be 1–48 letters, digits, spaces, hyphens or underscores.")
    return amount, currency, token, recipient, invoice_id


def prices():
    with LOCK:
        if CACHE and time.time() - CACHE["at"] < 30:
            return CACHE["data"], CACHE["source"]
        plan = os.environ.get("COINGECKO_API_PLAN", "public")
        key = os.environ.get("COINGECKO_API_KEY", "")
        if plan not in {"public", "demo", "pro"} or (plan != "public" and not key):
            raise PriceError("Configure a valid CoinGecko plan and its server-side key.")
        base = "https://pro-api.coingecko.com/api/v3" if plan == "pro" else "https://api.coingecko.com/api/v3"
        query = {"ids": "solana,usd-coin", "vs_currencies": "usd,idr,eur",
                 "include_last_updated_at": "true", "precision": "full"}
        source = base + "/simple/price?" + urlencode(query)
        headers = {"Accept": "application/json", "User-Agent": "PaydayCompass/0.1"}
        if plan != "public":
            headers["x-cg-pro-api-key" if plan == "pro" else "x-cg-demo-api-key"] = key
        try:
            with urlopen(Request(source, headers=headers), timeout=20) as response:
                body = response.read(100_001)
                if len(body) > 100_000:
                    raise PriceError("Price response exceeded the size limit.")
                data = json.loads(body)
        except HTTPError as exc:
            raise PriceError(f"CoinGecko returned HTTP {exc.code}. Check access or retry later.") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise PriceError("CoinGecko is unavailable or returned invalid JSON.") from None
        if not isinstance(data, dict):
            raise PriceError("CoinGecko returned an invalid price response.")
        CACHE.update(at=time.time(), data=data, source=source)
        return data, source


def make_invoice(payload, market_prices, now, source):
    amount, currency, token, recipient, invoice_id = validate(payload)
    comparisons = {}
    expiries = [int(now) + 120]
    for symbol, config in TOKENS.items():
        record = market_prices.get(config["id"])
        if not isinstance(record, dict):
            raise PriceError(f"Missing {symbol} price. No invoice was generated.")
        updated = record.get("last_updated_at")
        if isinstance(updated, bool) or not isinstance(updated, (float, int)) or not now - 300 <= updated <= now + 30:
            raise PriceError(f"The {symbol} source price is stale or has no valid timestamp. Refresh later.")
        try:
            price = Decimal(str(record.get(currency.lower())))
            if not price.is_finite() or not Decimal("0.000000000000000001") <= price <= Decimal("1000000000000000000"):
                raise InvalidOperation
            with localcontext() as context:
                context.prec = 60
                units = (amount / price).quantize(Decimal(1).scaleb(-config["decimals"]), rounding=ROUND_CEILING)
        except (InvalidOperation, ValueError, TypeError):
            raise PriceError(f"No valid {currency} price for {symbol}. No invoice was generated.") from None
        comparisons[symbol] = {"amount": format(units, "f"), "price": format(price, "f"), "source_updated_at": int(updated)}
        expiries.append(int(updated) + 300)
    expires_at = min(expiries)
    if expires_at <= now:
        raise PriceError("The source prices have expired. Refresh later.")
    params = {"amount": comparisons[token]["amount"], "label": "Payday Compass", "message": "Invoice " + invoice_id}
    if token == "USDC":
        params["spl-token"] = USDC_MINT
    pay_url = "solana:" + recipient + "?" + urlencode(params, quote_via=quote)
    return {"invoice_id": invoice_id, "fiat_amount": format(amount, "f"), "currency": currency,
            "network": "Solana mainnet", "token": token, "recipient": recipient,
            "comparisons": comparisons, "amount": comparisons[token]["amount"],
            "created_at": int(now), "expires_at": expires_at, "source": source, "solana_pay_url": pay_url,
            "status": "unpaid — payment not checked",
            "notes": ["Indicative market conversion, not a guaranteed exchange or settlement rate.",
                      "Payer network fees and possible token-account creation costs are additional.",
                      "Copied Solana Pay links do not enforce expiry. Requote before paying.",
                      "Address format is checked; ownership and account type are not verified onchain."]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # Never record invoice bodies, addresses or request query strings.

    def reply(self, status, body, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def local_request(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            self.reply(403, b'{"error":"Localhost requests only."}')
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + host:
            self.reply(403, b'{"error":"Same-origin requests only."}')
            return False
        return True

    def do_GET(self):
        if not self.local_request():
            return
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, content_type = ASSETS[path]
            self.reply(200, (ROOT / name).read_bytes(), content_type)
        else:
            self.reply(404, b'{"error":"Not found."}')

    def do_POST(self):
        if not self.local_request():
            return
        try:
            if self.path != "/api/invoice":
                self.reply(404, b'{"error":"Not found."}')
                return
            if self.headers.get_content_type() != "application/json":
                raise InputError("Send a JSON invoice.")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise InputError("Invoice body must be 1–4096 bytes.")
            payload = json.loads(self.rfile.read(length))
            validate(payload)  # Reject invalid input before spending API quota.
            market_prices, source = prices()
            result = make_invoice(payload, market_prices, time.time(), source)
            self.reply(200, json.dumps(result, allow_nan=False).encode())
        except (InputError, ValueError, UnicodeError) as exc:
            message = str(exc) if isinstance(exc, InputError) else "Invalid JSON invoice or content length."
            self.reply(400, json.dumps({"error": message}).encode())
        except PriceError as exc:
            self.reply(502, json.dumps({"error": str(exc)}).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8762)
    args = parser.parse_args()
    print(f"Payday Compass: http://127.0.0.1:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
