"""Тести API (лише unittest). Сервер піднімається в цьому ж процесі в окремому потоці
на випадковому порту й зупиняється після тестів; до справжнього НБУ мережа не потрібна."""
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import app
import auth
from config import Config

NBU_SAMPLE = [
    {"r030": 840, "txt": "Долар США", "rate": 40.0, "units": 1, "rate_per_unit": 40.0, "cc": "USD", "exchangedate": "01.01.2026"},
    {"r030": 978, "txt": "Євро", "rate": 50.0, "units": 1, "rate_per_unit": 50.0, "cc": "EUR", "exchangedate": "01.01.2026"},
]


class ApiTestCase(unittest.TestCase):
    RATE_LIMIT = 1000   # у більшості тестів ліміт не заважає
    NBU_TTL = 3600

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        cfg = Config(port=0, db_path=os.path.join(self.tmp, "test.db"),
                     rate_limit=self.RATE_LIMIT, nbu_ttl=self.NBU_TTL)
        self.srv = app.make_server(cfg)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        self.key = auth.create_key(cfg.db_path, "test")

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(5)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, path, body=None, key="default", headers=None):
        """Повертає (status, json, response_headers)."""
        h = dict(headers or {})
        k = self.key if key == "default" else key
        if k:
            h["X-API-Key"] = k
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None), r.headers
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, (json.loads(raw) if raw else None), e.headers


class TestAuth(ApiTestCase):
    def test_no_key_401(self):
        self.assertEqual(self.call("GET", "/categories", key=None)[0], 401)

    def test_wrong_key_401(self):
        self.assertEqual(self.call("GET", "/expenses", key="wk_wrong")[0], 401)

    def test_valid_key_ok(self):
        self.assertEqual(self.call("GET", "/categories")[0], 200)

    def test_every_protected_endpoint_requires_key(self):
        _, data, _ = self.call("GET", "/endpoints", key=None)
        protected = [e for e in data["endpoints"] if e["auth_required"]]
        self.assertGreaterEqual(len(protected), 10)
        for e in protected:
            path = e["path"].replace("<int:id>", "1").replace("<str:code>", "USD")
            self.assertEqual(self.call(e["method"], path, key=None)[0], 401, e)

    def test_key_stored_as_hash(self):
        import sqlite3
        with sqlite3.connect(self.srv.cfg.db_path) as c:
            rows = c.execute("SELECT key_hash FROM api_keys").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertNotIn(self.key, rows[0][0])
        self.assertEqual(rows[0][0], auth.hash_key(self.key))

    def test_cors_preflight(self):
        status, _, h = self.call("OPTIONS", "/expenses", key=None)
        self.assertEqual(status, 204)
        self.assertEqual(h["Access-Control-Allow-Origin"], "*")
        self.assertIn("X-API-Key", h["Access-Control-Allow-Headers"])

    def test_data_isolated_between_keys(self):
        self.call("POST", "/categories", {"name": "Моя"})
        other = auth.create_key(self.srv.cfg.db_path, "other")
        self.assertEqual(self.call("GET", "/categories", key=other)[1]["items"], [])


class TestCrud(ApiTestCase):
    def test_categories_crud(self):
        s, c, _ = self.call("POST", "/categories", {"name": "Їжа"})
        self.assertEqual(s, 201)
        cid = c["id"]
        self.assertEqual(self.call("POST", "/categories", {"name": "Їжа"})[0], 409)
        self.assertEqual(self.call("GET", "/categories/%d" % cid)[1]["name"], "Їжа")
        self.assertEqual(self.call("PUT", "/categories/%d" % cid, {"name": "Харчі"})[1]["name"], "Харчі")
        self.assertEqual(len(self.call("GET", "/categories")[1]["items"]), 1)
        self.assertEqual(self.call("DELETE", "/categories/%d" % cid)[0], 200)
        self.assertEqual(self.call("GET", "/categories/%d" % cid)[0], 404)

    def test_expenses_crud_and_filters(self):
        cid = self.call("POST", "/categories", {"name": "Транспорт"})[1]["id"]
        s, e, _ = self.call("POST", "/expenses", {"amount": 120.5, "category_id": cid, "date": "2026-03-10", "note": "метро"})
        self.assertEqual(s, 201)
        self.assertEqual(e["currency"], "UAH")
        eid = e["id"]
        self.call("POST", "/expenses", {"amount": 5, "currency": "usd", "date": "2026-04-01"})
        self.assertEqual(self.call("GET", "/expenses")[1]["total"], 2)
        self.assertEqual(self.call("GET", "/expenses?from=2026-04-01")[1]["total"], 1)
        self.assertEqual(self.call("GET", "/expenses?category_id=%d" % cid)[1]["items"][0]["id"], eid)
        self.assertEqual(self.call("GET", "/expenses?currency=USD")[1]["total"], 1)
        s, upd, _ = self.call("PUT", "/expenses/%d" % eid, {"amount": 99})
        self.assertEqual((s, upd["amount"], upd["note"]), (200, 99.0, "метро"))
        self.assertEqual(self.call("DELETE", "/expenses/%d" % eid)[0], 200)
        self.assertEqual(self.call("GET", "/expenses/%d" % eid)[0], 404)

    def test_validation(self):
        self.assertEqual(self.call("POST", "/expenses", {"amount": -5})[0], 400)
        self.assertEqual(self.call("POST", "/expenses", {"amount": "10"})[0], 400)
        self.assertEqual(self.call("POST", "/expenses", {"amount": 1, "date": "2026-13-45"})[0], 400)
        self.assertEqual(self.call("POST", "/expenses", {"amount": 1, "category_id": 999})[0], 400)
        self.assertEqual(self.call("GET", "/expenses?limit=abc")[0], 400)
        self.assertEqual(self.call("GET", "/nothing")[0], 404)
        self.assertEqual(self.call("PUT", "/health", {})[0], 405)


class TestRateLimit(ApiTestCase):
    RATE_LIMIT = 3

    def test_429_with_retry_after(self):
        codes = [self.call("GET", "/categories")[0] for _ in range(3)]
        self.assertEqual(codes, [200, 200, 200])
        status, _, h = self.call("GET", "/categories")
        self.assertEqual(status, 429)
        self.assertGreaterEqual(int(h["Retry-After"]), 1)
        # службові ендпоінти ліміту не мають
        self.assertEqual(self.call("GET", "/health", key=None)[0], 200)

    def test_limit_is_per_key(self):
        for _ in range(4):
            self.call("GET", "/categories")
        other = auth.create_key(self.srv.cfg.db_path, "other")
        self.assertEqual(self.call("GET", "/categories", key=other)[0], 200)


class TestService(ApiTestCase):
    def test_version(self):
        s, d, _ = self.call("GET", "/version", key=None)
        self.assertEqual(s, 200)
        self.assertEqual(d["version"], "1.0.0")
        self.assertTrue(d["git_commit"])

    def test_git_commit_fallback(self):
        from handlers_service import detect_git_commit
        with mock.patch("subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(detect_git_commit(), "unknown")

    def test_endpoints_and_health(self):
        self.assertEqual(self.call("GET", "/health", key=None)[1], {"status": "ok"})
        d = self.call("GET", "/endpoints", key=None)[1]
        self.assertTrue(all(e["description"] for e in d["endpoints"]))

    def test_logs(self):
        self.call("GET", "/categories")
        self.call("POST", "/categories", {"name": "x"})
        items = self.call("GET", "/logs")[1]["items"]
        self.assertEqual((items[0]["method"], items[0]["path"], items[0]["status"]), ("POST", "/categories", 201))
        self.assertEqual(items[1]["path"], "/categories")

    def test_index_html(self):
        with urllib.request.urlopen(self.url + "/") as r:
            self.assertIn("text/html", r.headers["Content-Type"])


class TestExternalSource(ApiTestCase):
    NBU_TTL = 0   # кеш одразу «протухає», щоб кожен запит ходив до (підміненого) НБУ

    def test_rates_and_convert(self):
        with mock.patch("nbu.fetch_remote", return_value=NBU_SAMPLE):
            d = self.call("GET", "/rates")[1]
            self.assertFalse(d["stale"])
            self.assertEqual(self.call("GET", "/rates/usd")[1]["rate"], 40.0)
            r = self.call("GET", "/convert?amount=10&from=USD&to=EUR")[1]
            self.assertEqual(r["result"], 8.0)
            self.assertEqual(self.call("GET", "/convert?amount=10&from=XXX&to=EUR")[0], 404)
            self.assertEqual(self.call("GET", "/convert?amount=abc&from=USD&to=EUR")[0], 400)

    def test_nbu_down_without_cache_503(self):
        with mock.patch("nbu.fetch_remote", side_effect=urllib.error.URLError("недоступно")):
            self.assertEqual(self.call("GET", "/rates")[0], 503)
            self.assertEqual(self.call("GET", "/convert?amount=1&from=USD&to=UAH")[0], 503)

    def test_nbu_down_with_cache_is_stale(self):
        with mock.patch("nbu.fetch_remote", return_value=NBU_SAMPLE):
            self.call("GET", "/rates")
        with mock.patch("nbu.fetch_remote", side_effect=TimeoutError("тайм-аут")):
            s, d, _ = self.call("GET", "/rates")
            self.assertEqual(s, 200)
            self.assertTrue(d["stale"])
            self.assertEqual(self.call("GET", "/rates/EUR")[1]["rate"], 50.0)

    def test_nbu_garbage_response_handled(self):
        with mock.patch("nbu.fetch_remote", return_value={"oops": 1}):
            self.assertEqual(self.call("GET", "/rates")[0], 503)

    def test_stats_converted_to_uah(self):
        cid = self.call("POST", "/categories", {"name": "Їжа"})[1]["id"]
        self.call("POST", "/expenses", {"amount": 10, "currency": "USD", "category_id": cid, "date": "2026-01-05"})
        self.call("POST", "/expenses", {"amount": 100, "date": "2026-02-05"})
        with mock.patch("nbu.fetch_remote", return_value=NBU_SAMPLE):
            d = self.call("GET", "/stats")[1]
        self.assertEqual(d["total"], 500.0)
        self.assertEqual(d["by_category"][0], {"category": "Їжа", "total": 400.0})
        self.assertEqual([m["month"] for m in d["by_month"]], ["2026-01", "2026-02"])

    def test_stats_only_uah_needs_no_nbu(self):
        self.call("POST", "/expenses", {"amount": 100, "date": "2026-02-05"})
        with mock.patch("nbu.fetch_remote", side_effect=OSError) as m:
            self.assertEqual(self.call("GET", "/stats")[1]["total"], 100.0)
            m.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
