import time
import unittest
import uuid
import requests
import client

def _service_up():
    try:
        requests.post(f"{client.BASE_URL}/login", json={}, verify=False, timeout=3)
        return True
    except requests.RequestException:
        return False

SERVICE_UP = _service_up()
EMAIL = f"{uuid.uuid4().hex[:12]}@example.com"

def setUpModule():
    if SERVICE_UP:
        r = client.register(EMAIL, client.TEST_PASSWORD, "Integration")
        assert r.status_code == 202, (r.status_code, r.text)

@unittest.skipUnless(SERVICE_UP, f"banking service not reachable at {client.BASE_URL}")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        r = client.login(EMAIL, client.TEST_PASSWORD)
        self.assertEqual(r.status_code, 200, r.text)
        self.token = r.json()["accessToken"]

    def make_account(self, cents=0):
        r = client.create_bank_account(self.token, initial_deposit_cents=cents)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def balance(self, account_id):
        accts = client.list_bank_accounts(self.token).json()
        return next(a["balanceCents"] for a in accts if a["id"] == account_id)

    def test_login_and_logout(self):
        self.assertEqual(client.login(EMAIL, "wrong-password").status_code, 401)
        self.assertEqual(client.logout(self.token).status_code, 204)
        self.assertEqual(client.list_bank_accounts(self.token).status_code, 401)

    def test_create_and_delete_account(self):
        acct = self.make_account(100)
        self.assertEqual(self.balance(acct), 100)
        self.assertEqual(client.delete_bank_account(self.token, acct).status_code, 409)
        client.withdraw(self.token, acct, 100)
        self.assertEqual(client.delete_bank_account(self.token, acct).status_code, 204)

    def test_deposit_withdraw_and_history(self):
        acct = self.make_account()
        self.assertEqual(client.deposit(self.token, acct, 100).status_code, 200)
        self.assertEqual(client.withdraw(self.token, acct, 30).status_code, 200)
        self.assertEqual(client.withdraw(self.token, acct, 1000).status_code, 409)
        h = client.transaction_history(self.token, acct).json()
        self.assertEqual([t["kind"] for t in h], ["withdrawal", "deposit"])
        self.assertEqual(self.balance(acct), 70)

    def test_transfer(self):
        a, b = self.make_account(100), self.make_account()
        self.assertEqual(client.transfer(self.token, a, b, 40).status_code, 200)
        self.assertEqual((self.balance(a), self.balance(b)), (60, 40))
        self.assertEqual(client.transfer(self.token, a, b, 1000).status_code, 409)

    def test_recurring_payment(self):
        a, b = self.make_account(1000), self.make_account()
        r = client.create_recurring_payment(self.token, a, b, 100, interval_secs=1, runs=2)
        self.assertEqual(r.status_code, 201, r.text)
        rp_id = r.json()["id"]
        deadline = time.time() + 8
        while time.time() < deadline and self.balance(b) < 200:
            time.sleep(0.5)
        self.assertEqual(self.balance(b), 200)
        listed = client.list_recurring_payments(self.token).json()
        self.assertFalse(next(p for p in listed if p["id"] == rp_id)["active"])
        self.assertEqual(client.cancel_recurring_payment(self.token, rp_id).status_code, 204)

if __name__ == "__main__":
    unittest.main()
