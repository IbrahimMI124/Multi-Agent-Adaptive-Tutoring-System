"""Validate a human review record bound to the exact reviewed file.

A record is an operator attestation, not identity verification or proof of correctness.
"""
import hashlib
import json
from datetime import date
from pathlib import Path


def validate_review(document, manifest, purpose):
    raw = document if isinstance(document, bytes) else Path(document).read_bytes()
    record = json.loads(Path(manifest).read_text(encoding='utf-8'))
    if not isinstance(record, dict):
        raise ValueError('Review record must be an object')
    if record.get('purpose') != purpose or record.get('decision') != 'approved':
        raise ValueError('Review must approve the requested purpose')
    if record.get('sha256') != hashlib.sha256(raw).hexdigest():
        raise ValueError('Review does not match the current file')
    if not isinstance(record.get('reviewer'), str) or not record['reviewer'].strip():
        raise ValueError('Review requires a named reviewer')
    if not isinstance(record.get('notes'), str) or not record['notes'].strip():
        raise ValueError('Review requires notes describing the checks performed')
    try:
        reviewed = date.fromisoformat(record['reviewed_on'])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Review requires an ISO date') from exc
    if reviewed > date.today():
        raise ValueError('Review date cannot be in the future')
    return record
