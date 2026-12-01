use rusqlite::{Connection, OptionalExtension, Row, params};
use serde::Serialize;
use std::time::{SystemTime, UNIX_EPOCH};

use crate::error::ApiError;

pub fn open(path: &str) -> rusqlite::Result<Connection> {
    let conn = Connection::open(path)?;
    conn.pragma_update(None, "journal_mode", "WAL")?;
    init_schema(&conn)?;
    Ok(conn)
}

pub fn init_schema(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        "
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS bank_accounts (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            name TEXT NOT NULL,
            balance_cents INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS bank_accounts_owner ON bank_accounts (owner_id);
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            counterparty_account_id TEXT,
            recurring_payment_id TEXT,
            balance_after_cents INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS transactions_account ON transactions (account_id);
        CREATE TABLE IF NOT EXISTS recurring_payments (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            from_account_id TEXT NOT NULL,
            to_account_id TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            interval_secs INTEGER NOT NULL,
            next_run_at INTEGER NOT NULL,
            remaining_runs INTEGER,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS recurring_payments_due ON recurring_payments (active, next_run_at);
        ",
    )
}

pub fn now_secs() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

fn new_id() -> String {
    uuid::Uuid::new_v4().to_string()
}

fn require_positive(amount_cents: i64) -> Result<(), ApiError> {
    if amount_cents <= 0 {
        return Err(ApiError::bad_request("amountCents must be greater than 0."));
    }
    Ok(())
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct BankAccount {
    pub id: String,
    #[serde(skip)]
    pub owner_id: String,
    pub name: String,
    pub balance_cents: i64,
    pub created_at: String,
}

const ACCOUNT_COLUMNS: &str = "id, owner_id, name, balance_cents, created_at";

fn account_from_row(row: &Row) -> rusqlite::Result<BankAccount> {
    Ok(BankAccount {
        id: row.get(0)?,
        owner_id: row.get(1)?,
        name: row.get(2)?,
        balance_cents: row.get(3)?,
        created_at: row.get(4)?,
    })
}

fn find_account(conn: &Connection, id: &str) -> rusqlite::Result<Option<BankAccount>> {
    conn.query_row(
        &format!("SELECT {ACCOUNT_COLUMNS} FROM bank_accounts WHERE id = ?1"),
        params![id],
        account_from_row,
    )
    .optional()
}

pub fn get_owned_account(
    conn: &Connection,
    owner_id: &str,
    id: &str,
) -> Result<BankAccount, ApiError> {
    match find_account(conn, id)? {
        Some(acct) if acct.owner_id == owner_id => Ok(acct),
        _ => Err(ApiError::not_found("Bank account not found.")),
    }
}

fn insert_transaction(
    conn: &Connection,
    account_id: &str,
    kind: &str,
    amount_cents: i64,
    counterparty: Option<&str>,
    recurring_id: Option<&str>,
    balance_after: i64,
) -> rusqlite::Result<()> {
    conn.execute(
        "INSERT INTO transactions (account_id, kind, amount_cents, counterparty_account_id, recurring_payment_id, balance_after_cents)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
        params![account_id, kind, amount_cents, counterparty, recurring_id, balance_after],
    )?;
    Ok(())
}

pub fn create_account(
    conn: &Connection,
    owner_id: &str,
    name: Option<&str>,
    initial_deposit_cents: i64,
) -> Result<BankAccount, ApiError> {
    if initial_deposit_cents < 0 {
        return Err(ApiError::bad_request(
            "initialDepositCents cannot be negative.",
        ));
    }
    let name = name
        .map(str::trim)
        .filter(|n| !n.is_empty())
        .unwrap_or("Checking");
    if name.chars().count() > 64 {
        return Err(ApiError::bad_request("name must be 64 characters or less."));
    }
    let id = new_id();
    let tx = conn.unchecked_transaction()?;
    tx.execute(
        "INSERT INTO bank_accounts (id, owner_id, name, balance_cents) VALUES (?1, ?2, ?3, ?4)",
        params![id, owner_id, name, initial_deposit_cents],
    )?;
    if initial_deposit_cents > 0 {
        insert_transaction(
            &tx,
            &id,
            "deposit",
            initial_deposit_cents,
            None,
            None,
            initial_deposit_cents,
        )?;
    }
    tx.commit()?;
    get_owned_account(conn, owner_id, &id)
}

pub fn list_accounts(conn: &Connection, owner_id: &str) -> Result<Vec<BankAccount>, ApiError> {
    let mut stmt = conn.prepare(&format!(
        "SELECT {ACCOUNT_COLUMNS} FROM bank_accounts WHERE owner_id = ?1 ORDER BY created_at, rowid"
    ))?;
    let rows = stmt.query_map(params![owner_id], account_from_row)?;
    Ok(rows.collect::<rusqlite::Result<_>>()?)
}

pub fn delete_account(conn: &Connection, owner_id: &str, id: &str) -> Result<(), ApiError> {
    let acct = get_owned_account(conn, owner_id, id)?;
    if acct.balance_cents != 0 {
        return Err(ApiError::conflict(
            "Bank account still has funds. Withdraw or transfer the balance before deleting it.",
        ));
    }
    let tx = conn.unchecked_transaction()?;
    tx.execute(
        "UPDATE recurring_payments SET active = 0 WHERE from_account_id = ?1 OR to_account_id = ?1",
        params![id],
    )?;
    tx.execute(
        "DELETE FROM transactions WHERE account_id = ?1",
        params![id],
    )?;
    tx.execute("DELETE FROM bank_accounts WHERE id = ?1", params![id])?;
    tx.commit()?;
    Ok(())
}

pub fn deposit(
    conn: &Connection,
    owner_id: &str,
    id: &str,
    amount_cents: i64,
) -> Result<BankAccount, ApiError> {
    require_positive(amount_cents)?;
    let acct = get_owned_account(conn, owner_id, id)?;
    let new_balance = acct
        .balance_cents
        .checked_add(amount_cents)
        .ok_or_else(|| ApiError::bad_request("Amount is too large."))?;
    let tx = conn.unchecked_transaction()?;
    tx.execute(
        "UPDATE bank_accounts SET balance_cents = ?1 WHERE id = ?2",
        params![new_balance, id],
    )?;
    insert_transaction(&tx, id, "deposit", amount_cents, None, None, new_balance)?;
    tx.commit()?;
    get_owned_account(conn, owner_id, id)
}

pub fn withdraw(
    conn: &Connection,
    owner_id: &str,
    id: &str,
    amount_cents: i64,
) -> Result<BankAccount, ApiError> {
    require_positive(amount_cents)?;
    let acct = get_owned_account(conn, owner_id, id)?;
    if acct.balance_cents < amount_cents {
        return Err(ApiError::conflict("Insufficient funds."));
    }
    let new_balance = acct.balance_cents - amount_cents;
    let tx = conn.unchecked_transaction()?;
    tx.execute(
        "UPDATE bank_accounts SET balance_cents = ?1 WHERE id = ?2",
        params![new_balance, id],
    )?;
    insert_transaction(&tx, id, "withdrawal", amount_cents, None, None, new_balance)?;
    tx.commit()?;
    get_owned_account(conn, owner_id, id)
}

pub fn transfer(
    conn: &Connection,
    from_id: &str,
    to_id: &str,
    amount_cents: i64,
    recurring_id: Option<&str>,
) -> Result<(), ApiError> {
    require_positive(amount_cents)?;
    if from_id == to_id {
        return Err(ApiError::bad_request(
            "Cannot transfer to the same account.",
        ));
    }
    let tx = conn.unchecked_transaction()?;
    let from = find_account(&tx, from_id)?
        .ok_or_else(|| ApiError::not_found("Source account not found."))?;
    let to = find_account(&tx, to_id)?
        .ok_or_else(|| ApiError::not_found("Destination account not found."))?;
    if from.balance_cents < amount_cents {
        return Err(ApiError::conflict("Insufficient funds."));
    }
    let from_balance = from.balance_cents - amount_cents;
    let to_balance = to
        .balance_cents
        .checked_add(amount_cents)
        .ok_or_else(|| ApiError::bad_request("Amount is too large."))?;
    tx.execute(
        "UPDATE bank_accounts SET balance_cents = ?1 WHERE id = ?2",
        params![from_balance, from_id],
    )?;
    tx.execute(
        "UPDATE bank_accounts SET balance_cents = ?1 WHERE id = ?2",
        params![to_balance, to_id],
    )?;
    insert_transaction(
        &tx,
        from_id,
        "transfer_out",
        amount_cents,
        Some(to_id),
        recurring_id,
        from_balance,
    )?;
    insert_transaction(
        &tx,
        to_id,
        "transfer_in",
        amount_cents,
        Some(from_id),
        recurring_id,
        to_balance,
    )?;
    tx.commit()?;
    Ok(())
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Transaction {
    pub id: i64,
    pub account_id: String,
    pub kind: String,
    pub amount_cents: i64,
    pub counterparty_account_id: Option<String>,
    pub recurring_payment_id: Option<String>,
    pub balance_after_cents: i64,
    pub created_at: String,
}

pub fn list_transactions(
    conn: &Connection,
    owner_id: &str,
    account_id: &str,
) -> Result<Vec<Transaction>, ApiError> {
    get_owned_account(conn, owner_id, account_id)?;
    let mut stmt = conn.prepare(
        "SELECT id, account_id, kind, amount_cents, counterparty_account_id, recurring_payment_id, balance_after_cents, created_at
         FROM transactions WHERE account_id = ?1 ORDER BY id DESC",
    )?;
    let rows = stmt.query_map(params![account_id], |r| {
        Ok(Transaction {
            id: r.get(0)?,
            account_id: r.get(1)?,
            kind: r.get(2)?,
            amount_cents: r.get(3)?,
            counterparty_account_id: r.get(4)?,
            recurring_payment_id: r.get(5)?,
            balance_after_cents: r.get(6)?,
            created_at: r.get(7)?,
        })
    })?;
    Ok(rows.collect::<rusqlite::Result<_>>()?)
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
#[serde(rename_all = "camelCase")]
pub struct RecurringPayment {
    pub id: String,
    #[serde(skip)]
    pub owner_id: String,
    pub from_account_id: String,
    pub to_account_id: String,
    pub amount_cents: i64,
    pub interval_secs: i64,
    pub next_run_at: i64,
    pub remaining_runs: Option<i64>,
    pub active: bool,
    pub created_at: String,
}

const RECURRING_COLUMNS: &str = "id, owner_id, from_account_id, to_account_id, amount_cents, interval_secs, next_run_at, remaining_runs, active, created_at";

fn recurring_from_row(r: &Row) -> rusqlite::Result<RecurringPayment> {
    Ok(RecurringPayment {
        id: r.get(0)?,
        owner_id: r.get(1)?,
        from_account_id: r.get(2)?,
        to_account_id: r.get(3)?,
        amount_cents: r.get(4)?,
        interval_secs: r.get(5)?,
        next_run_at: r.get(6)?,
        remaining_runs: r.get(7)?,
        active: r.get::<_, i64>(8)? != 0,
        created_at: r.get(9)?,
    })
}

fn get_owned_recurring(
    conn: &Connection,
    owner_id: &str,
    id: &str,
) -> Result<RecurringPayment, ApiError> {
    let found = conn
        .query_row(
            &format!("SELECT {RECURRING_COLUMNS} FROM recurring_payments WHERE id = ?1"),
            params![id],
            recurring_from_row,
        )
        .optional()?;
    match found {
        Some(rp) if rp.owner_id == owner_id => Ok(rp),
        _ => Err(ApiError::not_found("Recurring payment not found.")),
    }
}

pub struct NewRecurring<'a> {
    pub from_account_id: &'a str,
    pub to_account_id: &'a str,
    pub amount_cents: i64,
    pub interval_secs: i64,
    pub runs: Option<i64>,
}

pub fn create_recurring(
    conn: &Connection,
    owner_id: &str,
    req: NewRecurring,
    now: i64,
) -> Result<RecurringPayment, ApiError> {
    require_positive(req.amount_cents)?;
    if req.interval_secs < 1 {
        return Err(ApiError::bad_request("intervalSecs must be at least 1."));
    }
    if matches!(req.runs, Some(n) if n < 1) {
        return Err(ApiError::bad_request(
            "runs must be at least 1 when provided.",
        ));
    }
    if req.from_account_id == req.to_account_id {
        return Err(ApiError::bad_request(
            "Cannot transfer to the same account.",
        ));
    }
    get_owned_account(conn, owner_id, req.from_account_id)?;
    if find_account(conn, req.to_account_id)?.is_none() {
        return Err(ApiError::not_found("Destination account not found."));
    }
    let id = new_id();
    conn.execute(
        "INSERT INTO recurring_payments (id, owner_id, from_account_id, to_account_id, amount_cents, interval_secs, next_run_at, remaining_runs)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
        params![
            id,
            owner_id,
            req.from_account_id,
            req.to_account_id,
            req.amount_cents,
            req.interval_secs,
            now + req.interval_secs,
            req.runs
        ],
    )?;
    get_owned_recurring(conn, owner_id, &id)
}

pub fn list_recurring(
    conn: &Connection,
    owner_id: &str,
) -> Result<Vec<RecurringPayment>, ApiError> {
    let mut stmt = conn.prepare(&format!(
        "SELECT {RECURRING_COLUMNS} FROM recurring_payments WHERE owner_id = ?1 ORDER BY created_at, rowid"
    ))?;
    let rows = stmt.query_map(params![owner_id], recurring_from_row)?;
    Ok(rows.collect::<rusqlite::Result<_>>()?)
}

pub fn cancel_recurring(conn: &Connection, owner_id: &str, id: &str) -> Result<(), ApiError> {
    get_owned_recurring(conn, owner_id, id)?;
    conn.execute(
        "UPDATE recurring_payments SET active = 0 WHERE id = ?1",
        params![id],
    )?;
    Ok(())
}

pub fn run_due_payments(conn: &Connection, now: i64) -> Result<usize, ApiError> {
    let due: Vec<RecurringPayment> = {
        let mut stmt = conn.prepare(&format!(
            "SELECT {RECURRING_COLUMNS} FROM recurring_payments WHERE active = 1 AND next_run_at <= ?1"
        ))?;
        let rows = stmt.query_map(params![now], recurring_from_row)?;
        rows.collect::<rusqlite::Result<_>>()?
    };

    let mut succeeded = 0;
    for rp in due {
        let mut remaining = rp.remaining_runs;
        match transfer(
            conn,
            &rp.from_account_id,
            &rp.to_account_id,
            rp.amount_cents,
            Some(&rp.id),
        ) {
            Ok(()) => {
                succeeded += 1;
                remaining = remaining.map(|n| n - 1);
            }
            Err(e) => eprintln!("recurring payment {} skipped: {e:?}", rp.id),
        }
        let mut next = rp.next_run_at + rp.interval_secs;
        if next <= now {
            next = now + rp.interval_secs;
        }
        let active = !matches!(remaining, Some(n) if n <= 0);
        conn.execute(
            "UPDATE recurring_payments SET next_run_at = ?1, remaining_runs = ?2, active = ?3 WHERE id = ?4",
            params![next, remaining, active as i64, rp.id],
        )?;
    }
    Ok(succeeded)
}
