mod auth;
mod banking;
mod db;
mod error;
mod logging;
mod recurring;

use axum::{
    Router, middleware,
    routing::{delete, get, post},
};
use axum_server::tls_rustls::RustlsConfig;
use std::{
    env,
    net::SocketAddr,
    process,
    sync::{Arc, Mutex},
};

use error::ApiError;

const PORT: u16 = 8320;
const DB_PATH: &str = "banking.db";
const DEFAULT_ACCOUNTS_SERVICE_URL: &str = "https://localhost:4000";

#[derive(Clone)]
pub struct AppState {
    pub http: reqwest::Client,
    pub accounts_url: String,
    pub db: Arc<Mutex<rusqlite::Connection>>,
}

impl AppState {
    pub fn with_db<T>(
        &self,
        f: impl FnOnce(&rusqlite::Connection) -> Result<T, ApiError>,
    ) -> Result<T, ApiError> {
        let conn = self
            .db
            .lock()
            .map_err(|_| ApiError::Internal("db lock error".into()))?;
        f(&conn)
    }
}

fn fail(msg: impl std::fmt::Display) -> ! {
    eprintln!("{msg}");
    process::exit(1);
}

#[tokio::main]
async fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 3 {
        eprintln!("Usage: {} <cert.pem> <key.pem>", args[0]);
        eprintln!(
            "You may need to use the following command to generate a cert/key pair: openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 365 -subj \"/CN=localhost\""
        );
        process::exit(1);
    }
    let (cert_path, key_path) = (&args[1], &args[2]);

    let accounts_url = env::var("ACCOUNTS_SERVICE_URL")
        .unwrap_or_else(|_| DEFAULT_ACCOUNTS_SERVICE_URL.to_string())
        .trim_end_matches('/')
        .to_string();
    if !accounts_url.starts_with("https://") {
        fail(format!(
            "ACCOUNTS_SERVICE_URL must use https:// (got {accounts_url})"
        ));
    }

    // Trust our own certificate so a self-signed accounts service sharing it is accepted, without disabling verification
    let cert_pem = std::fs::read(cert_path)
        .unwrap_or_else(|e| fail(format!("Failed to read {cert_path}: {e}")));
    let root = reqwest::Certificate::from_pem(&cert_pem)
        .unwrap_or_else(|e| fail(format!("Invalid certificate {cert_path}: {e}")));
    let http = reqwest::Client::builder()
        .https_only(true)
        .add_root_certificate(root)
        .build()
        .unwrap_or_else(|e| fail(format!("Failed to build HTTP client: {e}")));

    let conn = db::open(DB_PATH).unwrap_or_else(|e| fail(format!("Failed to open {DB_PATH}: {e}")));

    let state = AppState {
        http,
        accounts_url,
        db: Arc::new(Mutex::new(conn)),
    };
    recurring::spawn_scheduler(state.clone());

    let protected = Router::new()
        .route("/logout", post(auth::logout))
        .route(
            "/bank-accounts",
            post(banking::create_account).get(banking::list_accounts),
        )
        .route("/bank-accounts/{id}", delete(banking::delete_account))
        .route("/bank-accounts/{id}/deposit", post(banking::deposit))
        .route("/bank-accounts/{id}/withdraw", post(banking::withdraw))
        .route(
            "/bank-accounts/{id}/transactions",
            get(banking::transactions),
        )
        .route("/transfers", post(banking::transfer))
        .route(
            "/recurring-payments",
            post(recurring::create).get(recurring::list),
        )
        .route("/recurring-payments/{id}", delete(recurring::cancel))
        .route_layer(middleware::from_fn_with_state(
            state.clone(),
            auth::require_auth,
        ));

    let app = Router::new()
        .route("/register", post(auth::register))
        .route("/login", post(auth::login))
        .merge(protected)
        .layer(middleware::from_fn(logging::log_requests))
        .with_state(state.clone());

    let config = RustlsConfig::from_pem_file(cert_path, key_path)
        .await
        .unwrap_or_else(|e| fail(format!("Failed to load cert/key: {e}")));

    let addr = SocketAddr::from(([0, 0, 0, 0], PORT));
    println!(
        "Banking service listening on https://{addr} (accounts service: {})",
        state.accounts_url
    );

    axum_server::bind_rustls(addr, config)
        .serve(app.into_make_service())
        .await
        .unwrap_or_else(|e| fail(format!("Server error: {e}")));
}
