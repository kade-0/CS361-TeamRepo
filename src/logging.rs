use axum::{extract::Request, middleware::Next, response::Response};

pub async fn log_requests(req: Request, next: Next) -> Response {
    let method = req.method().clone();
    let uri = req.uri().clone();
    let res = next.run(req).await;
    println!("{method} {uri} -> {}", res.status());
    res
}
