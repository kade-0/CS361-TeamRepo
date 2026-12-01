# Banking Service

A banking microservice that serves a JSON API over HTTPS on port `8320` and supports:

* **User accounts:** register, log in, and log out. These calls go to the separate NodeJS [accounts service](https://github.com/kade-0/CS361-TeamRepo/tree/accounts), which must also be running
* **Bank accounts:** create and delete bank accounts belonging to the logged-in user
* **Transfers:** move funds from one bank account to another (including another user's account)
* **Withdrawals and deposits:** these just change the account's balance value
* **Transaction history:** list every deposit, withdrawal, and transfer for an account
* **Recurring payments:** schedule a transfer that repeats periodically, either forever or for a set number of runs, and cancel it later

# Running the service

The accounts service can be downloaded from the `accounts` branch, https://github.com/kade-0/CS361-TeamRepo/tree/accounts, accounts with the following command:

```
git clone --branch accounts --single-branch https://github.com/kade-0/CS361-TeamRepo.git
```

Both services use HTTPS only. Start the accounts service, then the banking service, giving both the same certificate:

```
npm install
TLS_KEY_PATH=key.pem
TLS_CERT_PATH=cert.pem
npm start
```

```
cargo run -- cert.pem key.pem
```

If the accounts service is not at `https://localhost:4000`, set `ACCOUNTS_SERVICE_URL` (it must be an `https://` URL) before starting the banking service.

To make a self-signed certificate:
```
openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 365 -subj "/CN=localhost"
```

# Using test-client/client.py (test program)

`test-client/client.py` has one Python function per endpoint. Install it, then import it from the `test-client` directory:

```
pip install -r test-client/requirements.txt
cd test-client
python
```

## Requesting data from the service

Each function sends one HTTPS request to the banking service at `https://localhost:8320`. Every call except `register` and `login` needs the access token that `login` returns.

| Function | Request sent |
|---|---|
| `register(email, password, display_name)` | `POST /register` (password must be 12+ characters) |
| `login(email, password)` | `POST /login` |
| `logout(token)` | `POST /logout` |
| `create_bank_account(token, name=None, initial_deposit_cents=0)` | `POST /bank-accounts` |
| `list_bank_accounts(token)` | `GET /bank-accounts` |
| `delete_bank_account(token, account_id)` | `DELETE /bank-accounts/{id}` (balance must be 0) |
| `deposit(token, account_id, amount_cents)` | `POST /bank-accounts/{id}/deposit` |
| `withdraw(token, account_id, amount_cents)` | `POST /bank-accounts/{id}/withdraw` |
| `transfer(token, from_account_id, to_account_id, amount_cents)` | `POST /transfers` |
| `transaction_history(token, account_id)` | `GET /bank-accounts/{id}/transactions` |
| `create_recurring_payment(token, from_id, to_id, amount_cents, interval_secs, runs=None)` | `POST /recurring-payments` |
| `list_recurring_payments(token)` | `GET /recurring-payments` |
| `cancel_recurring_payment(token, payment_id)` | `DELETE /recurring-payments/{id}` |

Example: register, log in, create two accounts, and send a transfer:

```python
import client

client.register("alice@example.com", "a-long-password-123", "Alice")
token = client.login("alice@example.com", "a-long-password-123").json()["accessToken"]

checking = client.create_bank_account(token, name="Checking", initial_deposit_cents=10000).json()
savings = client.create_bank_account(token, name="Savings").json()

client.transfer(token, checking["id"], savings["id"], 2500)
client.create_recurring_payment(token, checking["id"], savings["id"], 500, interval_secs=60, runs=3)
```

## Receiving data from the service

Every function returns the `requests.Response`. Read `.status_code` to see whether it worked and `.json()` to get the data back. Errors come back as `{"error": "..."}` with a 4xx status.

Example: read balances and transaction history:

```python
resp = client.list_bank_accounts(token)
print(resp.status_code)          # 200
for acct in resp.json():
    print(acct["name"], acct["balanceCents"])
# Checking 7500
# Savings 2500

history = client.transaction_history(token, savings["id"]).json()
print(history[0])
# {'id': 3, 'accountId': '…', 'kind': 'transfer_in', 'amountCents': 2500,
#  'counterpartyAccountId': '…', 'recurringPaymentId': None,
#  'balanceAfterCents': 2500, 'createdAt': '2026-11-25 05:10:00'}

resp = client.withdraw(token, savings["id"], 999999)
print(resp.status_code, resp.json())   # 409 {'error': 'Insufficient funds.'}
```

| Call | Status | Body |
|---|---|---|
| `register` | `202` | `{message}` |
| `login` | `200` | `{accessToken, tokenType, expiresAt, account}` |
| `logout`, `delete_bank_account`, `cancel_recurring_payment` | `204` | empty |
| `create_bank_account`, `deposit`, `withdraw` | `201` / `200` | account: `{id, name, balanceCents, createdAt}` |
| `list_bank_accounts` | `200` | list of accounts |
| `transfer` | `200` | `{fromAccount, toAccountId, amountCents}` |
| `transaction_history` | `200` | list of `{id, accountId, kind, amountCents, counterpartyAccountId, recurringPaymentId, balanceAfterCents, createdAt}`; `kind` is `deposit`, `withdrawal`, `transfer_in`, or `transfer_out` |
| `create_recurring_payment` | `201` | `{id, fromAccountId, toAccountId, amountCents, intervalSecs, nextRunAt, remainingRuns, active, createdAt}` |
| `list_recurring_payments` | `200` | list of recurring payments |

# UML sequence diagram
<img width="656" height="391" alt="sequence_diagram" src="https://github.com/user-attachments/assets/0d60edb2-2e26-4670-8214-14d829ca834b" />

# Testing

With both services running, run the integration tests with the following command:
```
python -m unittest discover test-client -v
```
