use axum::{
    Extension, Json,
    extract::{Path, State},
    http::StatusCode,
    response::IntoResponse,
};
use serde::Deserialize;
use std::time::Duration;

use crate::{AppState, auth::AuthUser, db, error::ApiError};

// How often the scheduler looks for due payments
pub const TICK: Duration = Duration::from_secs(1);

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CreateRecurringRequest {
    from_account_id: String,
    to_account_id: String,
    amount_cents: i64,
    interval_secs: i64,
    runs: Option<i64>,
}

// POST /recurring-payments
pub async fn create(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Json(body): Json<CreateRecurringRequest>,
) -> Result<impl IntoResponse, ApiError> {
    let rp = state.with_db(|c| {
        db::create_recurring(
            c,
            &user.id,
            db::NewRecurring {
                from_account_id: &body.from_account_id,
                to_account_id: &body.to_account_id,
                amount_cents: body.amount_cents,
                interval_secs: body.interval_secs,
                runs: body.runs,
            },
            db::now_secs(),
        )
    })?;
    Ok((StatusCode::CREATED, Json(rp)))
}

// GET /recurring-payments
pub async fn list(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
) -> Result<impl IntoResponse, ApiError> {
    Ok(Json(state.with_db(|c| db::list_recurring(c, &user.id))?))
}

// DELETE /recurring-payments/{id}
pub async fn cancel(
    State(state): State<AppState>,
    Extension(user): Extension<AuthUser>,
    Path(id): Path<String>,
) -> Result<StatusCode, ApiError> {
    state.with_db(|c| db::cancel_recurring(c, &user.id, &id))?;
    Ok(StatusCode::NO_CONTENT)
}

pub fn spawn_scheduler(state: AppState) {
    tokio::spawn(async move {
        let mut ticker = tokio::time::interval(TICK);
        loop {
            ticker.tick().await;
            if let Err(e) = state.with_db(|c| db::run_due_payments(c, db::now_secs())) {
                eprintln!("recurring payment scheduler error: {e:?}");
            }
        }
    });
}
