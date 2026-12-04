# Payday Compass

An invoice companion for freelancers who price work in IDR, USD or EUR and receive
SOL/USDC on Solana. Compare real market rates, inspect the complete address, and
download an invoice or copy its standards-based Solana Pay transfer request.

Built from scratch on **4 December 2026** for Long Tail's Consumer Apps track.
Independent from Liquidity Lens. Public demo is published at
https://ariberubah.github.io/payday-compass/. Not yet entered in the competition.

[Live demo](https://ariberubah.github.io/payday-compass/) ·
[Source](https://github.com/ariberubah/payday-compass)

## Public browser demo

GitHub Pages serves `docs/`, fetching public CoinGecko prices directly. Invoice
calculations use exact integer/rational arithmetic with BigInt, preserving token
precision and upward rounding. No key, backend account or database is needed.
The recipient never leaves the browser. Optionally connect a Phantom-compatible
wallet to copy its public receiving address, only after clicking the wallet
button. That connection does not request signatures, transactions or payment.
Without a compatible wallet, paste an address. Public API outages/rate limits
are displayed. The Python local-server workflow remains available below.

## Run

Python 3.10+, standard library only:

```bash
python3 server.py --port 8762
```

Open http://127.0.0.1:8762. Enter your own receiving Solana wallet address.
Tests: `python3 -m unittest discover -s tests -v`.

## How CoinGecko API is used

`/simple/price?ids=solana,usd-coin&vs_currencies=usd,idr,eur&include_last_updated_at=true&precision=full`
provides both conversions and source timestamps. USDC uses the actual reported
rate, not an assumed dollar peg. Quotes reject missing, nonfinite or stale prices.
The server caches responses for 30 seconds and never sends recipients to CoinGecko.

Public mode needs no key. For optional authenticated access, export
`COINGECKO_API_PLAN=demo` or `pro` and `COINGECKO_API_KEY` only on the server.
See `.env.example`; it is documentation, not an automatically loaded file.

## How Solana is used

Invoices encode [Solana Pay transfer requests](https://github.com/solana-foundation/pay/blob/main/typescript/packages/solana-pay/docs/src/SPEC.md).
SOL requests omit `spl-token`; USDC requests specify the mainnet mint
`EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`. Amounts use user units,
fixed-point decimals and upward rounding at 9/6 decimal places respectively.
The payer opens the request in a compatible wallet and approves there. This
prototype does not open a wallet automatically, sign, broadcast, swap or verify
payments. Invoices remain explicitly unpaid/unverified.

## Precision, validity and limitations

- Fiat amounts: positive, up to 1 trillion, at most 2 decimal places.
- Decimal arithmetic avoids binary floating-point rounding of token amounts.
- Source prices must be no more than 300 seconds old and no more than 30 seconds
  ahead of the server clock. Validity ends at the earlier of 120 seconds from
  creation or the first source price becoming 300 seconds old.
- Changing any form field invalidates the old invoice. Expiry disables link
  copying and export in the UI, but a copied Solana Pay URL has no enforceable
  expiry. Requote before payment; a market quote is not a promised exchange rate.
- Mainnet payer fees and possible token-account creation costs are additional.
  Merely making an invoice costs no transaction fee and never moves money.
- Address validation checks base58/32-byte shape and rejects obvious known mint
  addresses. It cannot prove wallet ownership or distinguish every token account;
  users must supply and verify a receiving wallet address.
- No server-side persistence. Downloaded invoices contain a public recipient and
  reference, so avoid personal details. No API key is returned to the browser.
- Localhost development server only; use TLS, production hosting and rate limits
  before deploying publicly. No end-to-end mainnet payment has been performed.

Market data provided by [CoinGecko](https://www.coingecko.com/en/api).

## Submission checklist

- [x] Live IDR conversions, both token formats, clipboard and export verified locally.
- [x] Invoice invalidation, expiry and mobile layout verified in Chromium.
- [x] Two genuine screenshots and an English-captioned local demo recording.
- [x] Separate public GitHub repo and live deployment; browser verified.
- [x] Public embedded demo asset (31 seconds, English captions).
- [x] Public X demo: https://x.com/certfiedmoron/status/2128718115077062746
- [ ] Complete participant profile, then submit on Superteam Earn.

## Working demo and screenshots

[Local demo video](proof/demo.mp4) · [Example invoice](proof/example-invoice.json).
The recipient in these recordings is a public example from the Solana Pay
specification, not the operator's wallet. No payment was sent. Recorded amounts
are dated quotes and must not be reused as current rates. The video shows the
actual application using live API data, with English subtitles and no narration.

![Live IDR invoice with USDC and SOL comparisons](proof/01-usdc-invoice.png)

![Fresh native SOL invoice after editing the form](proof/02-sol-invoice.png)
