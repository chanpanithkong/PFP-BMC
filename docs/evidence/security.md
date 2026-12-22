# Security checks (NFR-03)

22 December 2026. The full system ran over HTTPS in a separate project with a self-signed certificate and new secrets.

| Check | Result |
|---|---|
| HTTP redirects to HTTPS | 301 |
| TLS version | 1.3 |
| Strict-Transport-Security header | Present |
| Refresh cookie | Secure, HttpOnly, SameSite=Strict |
| Write from another origin | 403 |
| Live channel over wss | Connected |
| Published ports | Only the proxy |
| Change `JWT_SECRET` | Old token and cookie refused. Everyone signs in again |
| Change `POSTGRES_PASSWORD` | Site and backup work, people stay signed in |
| Change `MINIO_ROOT_PASSWORD` | Older files still open |

Replay of a used refresh cookie and the request limits are covered by `backend/tests/test_accounts.py`.

Not covered: a certificate from a public authority and its renewal, and an outside penetration test.
