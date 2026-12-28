//! As much HTTP as one local test server needs: no TLS, no redirects, no reuse of connections.
//! Fieldroom's own client is a decision for milestone 1 (see docs/adr/0005).

use std::{
    io::{Error, ErrorKind, Read, Result, Write},
    net::{SocketAddr, TcpStream},
    time::Duration,
};

pub(crate) struct Response {
    pub status: u16,
    pub body: Vec<u8>,
}

/// Reads at most `limit` bytes of the answer's body and one more, so the caller can tell that
/// it was too much. An answer that was cut off is an error.
pub(crate) fn request(
    server: SocketAddr,
    method: &str,
    path: &str,
    body: &[u8],
    limit: usize,
    timeout: Duration,
) -> Result<Response> {
    let mut stream = TcpStream::connect_timeout(&server, timeout)?;
    stream.set_read_timeout(Some(timeout))?;
    stream.set_write_timeout(Some(timeout))?;
    let head = format!(
        "{method} {path} HTTP/1.1\r\nHost: {server}\r\nConnection: close\r\nContent-Length: {}\r\n\r\n",
        body.len()
    );
    stream.write_all(&[head.as_bytes(), body].concat())?;

    let broken = || Error::new(ErrorKind::InvalidData, "the answer isn't HTTP");
    let mut read = Vec::new();
    let mut chunk = [0; 4096];
    let start = loop {
        if let Some(at) = read.windows(4).position(|four| four == b"\r\n\r\n") {
            break at + 4;
        }
        match stream.read(&mut chunk)? {
            0 => return Err(ErrorKind::UnexpectedEof.into()),
            count => read.extend_from_slice(&chunk[..count]),
        }
        if read.len() > 16 * 1024 + chunk.len() {
            return Err(broken());
        }
    };
    let head = str::from_utf8(&read[..start]).map_err(|_| broken())?;
    let status = head
        .split(' ')
        .nth(1)
        .and_then(|status| status.parse().ok())
        .ok_or_else(broken)?;
    let length: usize = head
        .lines()
        .filter_map(|line| line.split_once(':'))
        .find(|(name, _)| name.eq_ignore_ascii_case("content-length"))
        .and_then(|(_, value)| value.trim().parse().ok())
        .ok_or_else(broken)?;

    let mut body = read.split_off(start);
    let wanted = length.min(limit + 1);
    while body.len() < wanted {
        match stream.read(&mut chunk)? {
            0 => return Err(ErrorKind::UnexpectedEof.into()),
            count => body.extend_from_slice(&chunk[..count]),
        }
    }
    body.truncate(wanted);
    Ok(Response { status, body })
}
