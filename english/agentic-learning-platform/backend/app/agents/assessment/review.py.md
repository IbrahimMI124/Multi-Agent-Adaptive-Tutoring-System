# Review record validation

Read the exact document bytes and a JSON review record. Require the requested purpose, an approved decision, a matching SHA-256 digest, a nonblank reviewer and notes, and a valid ISO review date that is not in the future. Reject invalid or mismatched records. Return the record on success. This validates an operator-supplied attestation; it cannot verify the reviewer’s identity, the review itself, copyright permission, or correctness.

The validator can accept already-read bytes so callers can verify and consume the same content.
