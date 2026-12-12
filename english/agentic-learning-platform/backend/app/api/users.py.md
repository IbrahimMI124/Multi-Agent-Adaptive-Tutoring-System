# How learner sign-in works

The server starts with seeded usernames and passwords. It generates a separate random salt per account, derives a password verifier with PBKDF2 and SHA-256, and keeps the verifiers in memory. Unknown usernames follow the same kind of password computation against a dummy verifier. Sign-in failures reveal neither whether the username exists nor the credential.

A successful sign-in generates a random opaque token. SQLite stores its digest, the learner, and an eight-hour expiry. Old expired rows are removed during sign-in. The successful response is empty and sets an HTTP-only, SameSite Strict cookie. HTTPS adds the Secure flag.

Each learner request resolves the current learner from exactly one token. A supplied Authorization header takes precedence and must contain a bearer token. Otherwise read the cookie. Browser mutations using the cookie, and browser sign-ins, reject a foreign Origin. Look up the token by its digest and require an unexpired session for a seeded account. A missing, invalid, expired, or revoked token receives HTTP 401.

Sign-out deletes the digest and clears the cookie. That token then fails even if a server client sends it as a bearer. Session rows store neither the token itself nor passwords.
