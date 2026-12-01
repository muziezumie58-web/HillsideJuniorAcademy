"""Tests for append-only AuditLog immutability and payload redaction."""

from django.test import TestCase

from apps.audit.models import AuditLog
from apps.audit.services import log_audit_event


class AuditLogTests(TestCase):
    def test_audit_log_is_append_only_and_redacts_secrets(self):
        entry = log_audit_event(
            action=AuditLog.Action.RECORD_CREATED,
            summary="Created test record",
            target_model="accounts.User",
            target_id="uuid-1",
            after_data={"email": "test@example.com", "password": "plain-secret-value"},
        )
        self.assertEqual(entry.after_data["password"], "[REDACTED]")

        entry.summary = "Tampered"
        with self.assertRaises(PermissionError):
            entry.save()

        with self.assertRaises(PermissionError):
            entry.delete()
