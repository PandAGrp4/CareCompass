"""Passwordless pilot results recovery.

First-page contact information identifies a candidate only. A private recovery
code is mandatory for granting a new browser access to sensitive results.
Existing signed same-browser sessions can resume without a code.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
import os
import re
import secrets

import database

LIFETIME_DAYS = 30


def _digest(token):
    key = os.environ.get("CARECOMPASS_SESSION_SECRET")
    if not key:
        raise RuntimeError("Session signing key required")
    return hmac.new(key.encode("utf-8"), token.encode("utf-8"), sha256).hexdigest()


def issue_code(patient_id):
    """Create a new, 256-bit random code; retain only a keyed hash."""
    code = secrets.token_urlsafe(32)
    hashed = _digest(code)
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO patient_results_access(patient_id, code_digest, expires_at)
                VALUES (%s, %s, now() + interval '30 days')
                ON CONFLICT (patient_id) DO UPDATE
                    SET code_digest = EXCLUDED.code_digest,
                        expires_at = EXCLUDED.expires_at,
                        attempts = 0,
                        updated_at = now()
            """, (patient_id, hashed))
    return code


def recover_patient(payload):
    """Validate contact fields AND the recovery code. Never expose existence."""
    if not isinstance(payload, dict):
        return None
    first = str(payload.get("first_name") or "").strip()
    last = str(payload.get("last_name") or "").strip()
    email = str(payload.get("email_address") or "").strip()
    phone = re.sub(r"\D", "", str(payload.get("phone_number") or ""))
    code = str(payload.get("recovery_code") or "").strip()
    if not all((first, last, email, phone, code)):
        return None
    if any(len(x) > 255 for x in (first, last, email, code)) or len(phone) > 30:
        return None
    digest = _digest(code)
    with database.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT u.patient_id, a.code_digest, a.expires_at, a.attempts
                  FROM user_database_information u
                  JOIN patient_results_access a USING (patient_id)
                 WHERE lower(btrim(u.first_name)) = lower(%s)
                   AND lower(btrim(u.last_name)) = lower(%s)
                   AND lower(btrim(u.email_address)) = lower(%s)
                   AND regexp_replace(u.phone_number, '[^0-9]', '', 'g') = %s
                 ORDER BY u.patient_id DESC
                 LIMIT 1
                 FOR UPDATE OF a
            """, (first, last, email, phone))
            match = cursor.fetchone()
            if match is None:
                return None
            patient_id, stored, expires, attempts = match
            if attempts >= 5 or expires <= datetime.now(timezone.utc):
                return None
            if not hmac.compare_digest(stored, digest):
                cursor.execute("""
                    UPDATE patient_results_access
                       SET attempts = attempts + 1, updated_at=now()
                     WHERE patient_id=%s
                """, (patient_id,))
                return None
            cursor.execute("""
                UPDATE patient_results_access
                   SET attempts=0, updated_at=now() WHERE patient_id=%s
            """, (patient_id,))
            return patient_id
