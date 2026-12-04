import copy
import importlib.util
import unittest
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

spec = importlib.util.spec_from_file_location("payday_server", Path(__file__).resolve().parents[1] / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)

# Public example recipient from the Solana Pay specification; no payment is made.
ADDRESS = "mvines9iiHiQTysrwkJjGf2gb9Ex9jXJX8ns3qwf2kN"
NOW = 1800000000


def payload(**changes):
    return {"invoice_id": "PROJECT 001", "currency": "USD", "amount": "100.00", "token": "USDC",
            "recipient": ADDRESS, **changes}


def prices():
    return {"solana": {"usd": 70, "idr": 1000000, "eur": 65, "last_updated_at": NOW - 30},
            "usd-coin": {"usd": 0.98, "idr": 15000, "eur": 0.90, "last_updated_at": NOW - 50}}


class InvoiceTests(unittest.TestCase):
    def invoice(self, request=None, data=None, now=NOW):
        return server.make_invoice(request or payload(), data or prices(), now, "https://api.coingecko.com/api/v3/simple/price")

    def test_actual_usdc_price_and_upward_rounding(self):
        result = self.invoice()
        self.assertEqual(result["amount"], "102.040817")
        self.assertGreaterEqual(Decimal(result["amount"]) * Decimal("0.98"), Decimal("100"))
        self.assertLess((Decimal(result["amount"]) - Decimal("0.000001")) * Decimal("0.98"), Decimal("100"))
        self.assertEqual(result["status"], "unpaid — payment not checked")

    def test_sol_and_spl_requests_use_different_token_semantics(self):
        usdc = self.invoice()
        sol = self.invoice(payload(token="SOL"))
        usdc_url = urlsplit(usdc["solana_pay_url"])
        sol_url = urlsplit(sol["solana_pay_url"])
        self.assertEqual(usdc_url.scheme, "solana")
        self.assertEqual(usdc_url.path, ADDRESS)
        self.assertEqual(parse_qs(usdc_url.query)["spl-token"], [server.USDC_MINT])
        self.assertNotIn("spl-token", parse_qs(sol_url.query))
        self.assertEqual(sol["amount"], "1.428571429")
        self.assertEqual(parse_qs(usdc_url.query)["message"], ["Invoice PROJECT 001"])
        self.assertNotIn("memo", parse_qs(usdc_url.query))

    def test_stale_missing_nonfinite_and_future_prices_are_rejected(self):
        for change in ({"last_updated_at": NOW - 301}, {"last_updated_at": NOW + 31},
                       {"last_updated_at": None}, {"last_updated_at": True}, {"usd": None},
                       {"usd": "NaN"}, {"usd": "Infinity"}, {"usd": "0"}, {"usd": "-1"}):
            data = prices()
            data["usd-coin"].update(change)
            with self.subTest(change=change), self.assertRaises(server.PriceError):
                self.invoice(data=data)

    def test_validity_uses_earliest_source_expiry(self):
        self.assertEqual(self.invoice()["expires_at"], NOW + 120)
        data = prices()
        data["solana"]["last_updated_at"] = NOW - 290
        self.assertEqual(self.invoice(data=data)["expires_at"], NOW + 10)

    def test_invalid_input_does_not_create_request(self):
        for change in ({"amount": "-1"}, {"amount": "0"}, {"amount": "1e6"}, {"amount": "0.001"},
                       {"amount": True}, {"amount": "1000000000001"}, {"currency": "BTC"},
                       {"currency": []}, {"token": "USDT"}, {"token": {}}, {"invoice_id": "<script>"},
                       {"recipient": "1" * 32}, {"recipient": server.USDC_MINT}, {"recipient": "O" * 44},
                       {"recipient": "2" * 32}, {"recipient": None}):
            with self.subTest(change=change), self.assertRaises(server.InputError):
                self.invoice(payload(**change))

    def test_all_currencies_and_precisions(self):
        for currency in ("USD", "IDR", "EUR"):
            for token, decimals in (("SOL", 9), ("USDC", 6)):
                with self.subTest(currency=currency, token=token):
                    result = self.invoice(payload(currency=currency, token=token, amount="0.01"))
                    self.assertEqual(len(result["amount"].split(".")[1]), decimals)
                    self.assertNotIn("E", result["amount"])

    def test_input_is_not_mutated(self):
        request, data = payload(), prices()
        expected = copy.deepcopy((request, data))
        self.invoice(request, data)
        self.assertEqual((request, data), expected)


if __name__ == "__main__":
    unittest.main()
