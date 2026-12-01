use axum::{
    body::Bytes,
    extract::{Request, State},
    http::{HeaderMap, HeaderValue, StatusCode, header},
    middleware::Next,
    response::{IntoResponse, Response},
};
use serde::Deserialize;

use crate::{AppState, error::ApiError};

#[derive(Clone, Debug)]
pub struct AuthUser {
    pub id: String,
}

#[derive(Deserialize)]
struct MeResponse {
    id: String,
}

fn unavailable(e: reqwest::Error) -> ApiError {
    eprintln!("accounts service request failed: {e}");
    ApiError::BadGateway("Accounts service unavailable.".into())
}

async fn relay(res: reqwest::Response) -> Response {
    let status = StatusCode::from_u16(res.status().as_u16()).unwrap_or(StatusCode::BAD_GATEWAY);
    let content_type = res.headers().get(reqwest::header::CONTENT_TYPE).cloned();
    let body = res.bytes().await.unwrap_or_default();
    let mut out = (status, body).into_response();
    if let Some(ct) = content_type.and_then(|v| HeaderValue::from_bytes(v.as_bytes()).ok()) {
        out.headers_mut().insert(header::CONTENT_TYPE, ct);
    }
    out
}

async fn forward_json(state: &AppState, path: &str, body: Bytes) -> Result<Response, ApiError> {
    let res = state
        .http
        .post(format!("{}{path}", state.accounts_url))
        .header(reqwest::header::CONTENT_TYPE, "application/json")
        .body(body)
        .send()
        .await
        .map_err(unavailable)?;
    Ok(relay(res).await)
}

pub async fn register(State(state): State<AppState>, body: Bytes) -> Result<Response, ApiError> {
    forward_json(&state, "/v1/accounts", body).await
}

pub async fn login(State(state): State<AppState>, body: Bytes) -> Result<Response, ApiError> {
    forward_json(&state, "/v1/auth/login", body).await
}

pub async fn logout(
    State(state): State<AppState>,
    headers: HeaderMap,
) -> Result<Response, ApiError> {
    let auth = headers
        .get(header::AUTHORIZATION)
        .ok_or_else(|| ApiError::Unauthorized("Missing Authorization header.".into()))?;
    let res = state
        .http
        .post(format!("{}/v1/auth/logout", state.accounts_url))
        .header(reqwest::header::AUTHORIZATION, auth.as_bytes())
        .send()
        .await
        .map_err(unavailable)?;
    Ok(relay(res).await)
}

pub async fn require_auth(State(state): State<AppState>, mut req: Request, next: Next) -> Response {
    match authenticate(&state, req.headers()).await {
        Ok(user) => {
            req.extensions_mut().insert(user);
            next.run(req).await
        }
        Err(e) => e.into_response(),
    }
}

async fn authenticate(state: &AppState, headers: &HeaderMap) -> Result<AuthUser, ApiError> {
    let auth = headers
        .get(header::AUTHORIZATION)
        .ok_or_else(|| ApiError::Unauthorized("Missing Authorization header.".into()))?;
    let res = state
        .http
        .get(format!("{}/v1/accounts/me", state.accounts_url))
        .header(reqwest::header::AUTHORIZATION, auth.as_bytes())
        .send()
        .await
        .map_err(unavailable)?;
    match res.status().as_u16() {
        200 => {
            let me: MeResponse = res.json().await.map_err(|e| {
                ApiError::BadGateway(format!("Unexpected accounts service response: {e}"))
            })?;
            Ok(AuthUser { id: me.id })
        }
        401 | 403 => Err(ApiError::Unauthorized(
            "Missing or invalid access token.".into(),
        )),
        other => Err(ApiError::BadGateway(format!(
            "Accounts service returned {other}."
        ))),
    }
}
