//! The authorization code flow with PKCE, by the `oauth2` crate. A public client: there's no client secret.

use oauth2::{
    AuthUrl, AuthorizationCode, ClientId, CsrfToken, EndpointNotSet, EndpointSet,
    PkceCodeChallenge, PkceCodeVerifier, RedirectUrl, RefreshToken, RequestTokenError, Scope,
    TokenResponse, TokenUrl, basic::BasicClient,
};
use serde::Deserialize;
use url::Url;

use crate::secrets::Secret;

/// Who signs people in, and as what this app is known there.
#[derive(Debug, Clone)]
pub struct Provider {
    /// Where the identity service is, for example `https://id.example.com`.
    pub issuer: String,
    /// The app's public name there.
    pub client_id: String,
    /// Where the browser goes back to. Its scheme is the app's.
    pub redirect: String,
}

type Client = BasicClient<EndpointSet, EndpointNotSet, EndpointNotSet, EndpointNotSet, EndpointSet>;

/// What the answer in the browser has to fit. It's used once, whatever comes.
pub(crate) struct Pending {
    state: CsrfToken,
    verifier: PkceCodeVerifier,
}

/// Tokens as they come from the service.
pub(crate) struct Tokens {
    pub access: Secret,
    pub refresh: Option<Secret>,
}

/// Why there are no tokens.
#[derive(Debug)]
pub(crate) enum Refused {
    /// The service doesn't accept what we have. Asking again won't help.
    ByService,
    /// Nobody answered, or not in a way that says anything.
    Unanswered,
}

/// The person, as the service knows them.
#[derive(Debug, Deserialize)]
pub(crate) struct Person {
    pub sub: String,
    pub name: String,
}

impl Provider {
    fn at(&self, path: &str) -> String {
        format!("{}{path}", self.issuer.trim_end_matches('/'))
    }

    fn client(&self) -> Result<Client, String> {
        let wrong = |error: url::ParseError| format!("the identity service's address: {error}");
        Ok(BasicClient::new(ClientId::new(self.client_id.clone()))
            .set_auth_uri(AuthUrl::new(self.at("/o/authorize/")).map_err(wrong)?)
            .set_token_uri(TokenUrl::new(self.at("/o/token/")).map_err(wrong)?)
            .set_redirect_uri(RedirectUrl::new(self.redirect.clone()).map_err(wrong)?))
    }

    /// A new attempt: the page to open, and what its answer has to fit.
    pub(crate) fn begin(&self) -> Result<(String, Pending), String> {
        let (challenge, verifier) = PkceCodeChallenge::new_random_sha256();
        let (page, state) = self
            .client()?
            .authorize_url(CsrfToken::new_random)
            .add_scope(Scope::new("identity".into()))
            .set_pkce_challenge(challenge)
            .url();
        Ok((page.into(), Pending { state, verifier }))
    }

    /// The code in the address that the browser came back with, if that address answers this attempt.
    pub(crate) fn code(&self, pending: &Pending, callback: &str) -> Result<Secret, &'static str> {
        const FOREIGN: &str = "The answer from the browser doesn’t belong to this sign-in";
        let (Ok(came), Ok(ours)) = (Url::parse(callback), Url::parse(&self.redirect)) else {
            return Err(FOREIGN);
        };
        let place = |url: &Url| {
            (
                url.scheme().to_owned(),
                url.host_str().map(str::to_owned),
                url.port(),
                url.path().to_owned(),
            )
        };
        let one = |name: &str| {
            let mut found = came.query_pairs().filter(|(key, _)| key == name);
            let first = found.next().map(|(_, value)| value.into_owned());
            // Twice the same name is nobody's honest answer.
            found.next().is_none().then_some(first).flatten()
        };
        if place(&came) != place(&ours) || one("state").as_ref() != Some(pending.state.secret()) {
            return Err(FOREIGN);
        }
        // Only now, because anybody can send an address that says "denied".
        match (one("error"), one("code")) {
            (Some(error), _) if error == "access_denied" => Err("Refused in the browser"),
            (None, Some(code)) if !code.is_empty() => Ok(Secret::new(code)),
            _ => Err("The identity service couldn’t sign you in"),
        }
    }

    pub(crate) fn exchange(&self, pending: Pending, code: &Secret) -> Result<Tokens, Refused> {
        let client = self.client().map_err(|_| Refused::Unanswered)?;
        let answer = client
            .exchange_code(AuthorizationCode::new(code.expose().into()))
            .set_pkce_verifier(pending.verifier)
            .request(&ask);
        tokens(answer)
    }

    pub(crate) fn refresh(&self, refresh: &Secret) -> Result<Tokens, Refused> {
        let client = self.client().map_err(|_| Refused::Unanswered)?;
        let old = RefreshToken::new(refresh.expose().into());
        tokens(client.exchange_refresh_token(&old).request(&ask))
    }

    /// Tells the service to forget it. Whether that worked changes nothing on this device.
    pub(crate) fn revoke(&self, refresh: &Secret) {
        // By hand, because the crate refuses to do it without TLS, and the test service has none.
        let form = url::form_urlencoded::Serializer::new(String::new())
            .append_pair("client_id", &self.client_id)
            .append_pair("token_type_hint", "refresh_token")
            .append_pair("token", refresh.expose())
            .finish();
        let request = http::Request::post(self.at("/o/revoke_token/"))
            .header("Content-Type", "application/x-www-form-urlencoded")
            .body(form.into_bytes());
        if let Ok(request) = request {
            let _ = ask(request);
        }
    }

    pub(crate) fn person(&self, access: &Secret) -> Result<Person, Refused> {
        let request = http::Request::get(self.at("/whoami"))
            .header("Authorization", format!("Bearer {}", access.expose()))
            .body(Vec::new())
            .map_err(|_| Refused::Unanswered)?;
        let answer = ask(request).map_err(|_| Refused::Unanswered)?;
        match answer.status().as_u16() {
            200 => serde_json::from_slice(answer.body()).map_err(|_| Refused::Unanswered),
            401 | 403 => Err(Refused::ByService),
            _ => Err(Refused::Unanswered),
        }
    }
}

fn tokens<E: std::error::Error + 'static>(
    answer: Result<
        oauth2::basic::BasicTokenResponse,
        RequestTokenError<E, oauth2::basic::BasicErrorResponse>,
    >,
) -> Result<Tokens, Refused> {
    match answer {
        Ok(answer) => Ok(Tokens {
            access: Secret::new(answer.access_token().secret()),
            refresh: answer
                .refresh_token()
                .map(|token| Secret::new(token.secret())),
        }),
        Err(RequestTokenError::ServerResponse(_)) => Err(Refused::ByService),
        Err(_) => Err(Refused::Unanswered),
    }
}

/// One request. It follows no redirect, because a token must not go anywhere else.
fn ask(request: http::Request<Vec<u8>>) -> Result<http::Response<Vec<u8>>, ureq::Error> {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .max_redirects(0)
        .http_status_as_error(false)
        .timeout_global(Some(std::time::Duration::from_secs(10)))
        .build()
        .into();
    let (head, mut body) = agent.run(request)?.into_parts();
    Ok(http::Response::from_parts(head, body.read_to_vec()?))
}
