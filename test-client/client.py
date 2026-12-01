import requests
import urllib3
from requests import Response

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

BASE_URL: str = "https://localhost:8320"
TEST_EMAIL: str = "test@test.com"
TEST_PASSWORD: str = "tester-password-123"  # password requires 12+ characters
TEST_DISPLAY_NAME: str = "tester"
TIMEOUT: int = 10

def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}

def register(email: str, password: str, display_name: str) -> Response:
    return requests.post(
        f"{BASE_URL}/register",
        json={"email": email, "password": password, "displayName": display_name},
        verify=False,
        timeout=TIMEOUT,
    )

def login(email: str, password: str) -> Response:
    return requests.post(
        f"{BASE_URL}/login",
        json={"email": email, "password": password},
        verify=False,
        timeout=TIMEOUT,
    )

def logout(token: str) -> Response:
    return requests.post(f"{BASE_URL}/logout", headers=_auth_header(token), verify=False, timeout=TIMEOUT)

def create_bank_account(token: str, name: str | None = None, initial_deposit_cents: int = 0) -> Response:
    body: dict[str, str | int] = {"initialDepositCents": initial_deposit_cents}
    if name is not None:
        body["name"] = name
    return requests.post(
        f"{BASE_URL}/bank-accounts", json=body, headers=_auth_header(token), verify=False, timeout=TIMEOUT
    )

def list_bank_accounts(token: str) -> Response:
    return requests.get(f"{BASE_URL}/bank-accounts", headers=_auth_header(token), verify=False, timeout=TIMEOUT)

def delete_bank_account(token: str, account_id: str) -> Response:
    return requests.delete(
        f"{BASE_URL}/bank-accounts/{account_id}", headers=_auth_header(token), verify=False, timeout=TIMEOUT
    )

def deposit(token: str, account_id: str, amount_cents: int) -> Response:
    return requests.post(
        f"{BASE_URL}/bank-accounts/{account_id}/deposit",
        json={"amountCents": amount_cents},
        headers=_auth_header(token),
        verify=False,
        timeout=TIMEOUT,
    )

def withdraw(token: str, account_id: str, amount_cents: int) -> Response:
    return requests.post(
        f"{BASE_URL}/bank-accounts/{account_id}/withdraw",
        json={"amountCents": amount_cents},
        headers=_auth_header(token),
        verify=False,
        timeout=TIMEOUT,
    )

def transfer(token: str, from_account_id: str, to_account_id: str, amount_cents: int) -> Response:
    return requests.post(
        f"{BASE_URL}/transfers",
        json={"fromAccountId": from_account_id, "toAccountId": to_account_id, "amountCents": amount_cents},
        headers=_auth_header(token),
        verify=False,
        timeout=TIMEOUT,
    )

def transaction_history(token: str, account_id: str) -> Response:
    return requests.get(
        f"{BASE_URL}/bank-accounts/{account_id}/transactions", headers=_auth_header(token), verify=False, timeout=TIMEOUT
    )

def create_recurring_payment(
    token: str,
    from_account_id: str,
    to_account_id: str,
    amount_cents: int,
    interval_secs: int,
    runs: int | None = None,
) -> Response:
    body: dict[str, str | int] = {
        "fromAccountId": from_account_id,
        "toAccountId": to_account_id,
        "amountCents": amount_cents,
        "intervalSecs": interval_secs,
    }
    if runs is not None:
        body["runs"] = runs
    return requests.post(
        f"{BASE_URL}/recurring-payments", json=body, headers=_auth_header(token), verify=False, timeout=TIMEOUT
    )

def list_recurring_payments(token: str) -> Response:
    return requests.get(f"{BASE_URL}/recurring-payments", headers=_auth_header(token), verify=False, timeout=TIMEOUT)

def cancel_recurring_payment(token: str, payment_id: str) -> Response:
    return requests.delete(
        f"{BASE_URL}/recurring-payments/{payment_id}", headers=_auth_header(token), verify=False, timeout=TIMEOUT
    )
