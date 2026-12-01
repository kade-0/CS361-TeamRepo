use axum::{
    Extension, Json,
    extract::{Path, State},
    http::StatusCode,
    response::IntoResponse,
};
use serde::Deserialize;

use crate::{AppState, auth::AuthUser, db, error::ApiError};

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CreateAccountRequest {
    name: Option<String>,
    #[serde(default)]
    initial_deposit_cents: i64,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AmountRequest {
    amount_cents: i64,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct TransferRequest {
    from_account_id: String,
    to_account_id: String,
    amount_cents: i64,
}

// POST /bank-accounts
pub async fn create_account(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Json(body): Json<CreateAccountRequest>,
) -> Result<impl IntoResponse, ApiError> {
    let acct = state.with_db(|c| {
        db::create_account(
            c,
            &user.id,
            body.name.as_deref(),
            body.initial_deposit_cents,
        )
    })?;
    Ok((StatusCode::CREATED, Json(acct)))
}

// GET /bank-accounts
pub async fn list_accounts(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
) -> Result<impl IntoResponse, ApiError> {
    Ok(Json(state.with_db(|c| db::list_accounts(c, &user.id))?))
}

// DELETE /bank-accounts/{id}
pub async fn delete_account(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Path(id): Path<String>,
) -> Result<StatusCode, ApiError> {
    state.with_db(|c| db::delete_account(c, &user.id, &id))?;
    Ok(StatusCode::NO_CONTENT)
}

// POST /bank-accounts/{id}/deposit
pub async fn deposit(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Path(id): Path<String>,
    Json(body): Json<AmountRequest>,
) -> Result<impl IntoResponse, ApiError> {
    Ok(Json(state.with_db(|c| {
        db::deposit(c, &user.id, &id, body.amount_cents)
    })?))
}

// POST /bank-accounts/{id}/withdraw
pub async fn withdraw(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Path(id): Path<String>,
    Json(body): Json<AmountRequest>,
) -> Result<impl IntoResponse, ApiError> {
    Ok(Json(state.with_db(|c| {
        db::withdraw(c, &user.id, &id, body.amount_cents)
    })?))
}

// POST /transfers
pub async fn transfer(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Json(body): Json<TransferRequest>,
) -> Result<impl IntoResponse, ApiError> {
    let from = state.with_db(|c| {
        db::get_owned_account(c, &user.id, &body.from_account_id)?;
        db::transfer(
            c,
            &body.from_account_id,
            &body.to_account_id,
            body.amount_cents,
            None,
        )?;
        db::get_owned_account(c, &user.id, &body.from_account_id)
    })?;
    Ok(Json(serde_json::json!({
        "fromAccount": from,
        "toAccountId": body.to_account_id,
        "amountCents": body.amount_cents,
    })))
}

// GET /bank-accounts/{id}/transactions
pub async fn transactions(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Path(id): Path<String>,
) -> Result<impl IntoResponse, ApiError> {
    Ok(Json(
        state.with_db(|c| db::list_transactions(c, &user.id, &id))?,
    ))
}
