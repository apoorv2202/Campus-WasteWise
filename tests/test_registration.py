"""Registration regressions: disposable databases only, no production writes."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import authentication as auth
from services.database import connect, init_db


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'registration.db'
        init_db(self.db)
        self.mode = patch.dict(os.environ, {'CAMPUS_WASTEWISE_PROTOTYPE_MODE': 'true'})
        self.mode.start()
        self.addCleanup(self.mode.stop)

    def register(self, role='AUTHORITY', **overrides):
        values = dict(name='Test User', email='person@example.test', password='test-password-123',
                      role=role, employee_id='STAFF-1', authority_staff_id='STAFF-1',
                      student_id='STUDENT-1', department='CSE', year='2', path=self.db)
        values.update(overrides)
        if role=='AUTHORITY' and auth.first_authority_needed(self.db):
            if not hasattr(self,'bootstrap'): self.bootstrap=auth.issue_bootstrap_authority_code(self.db)
            values.setdefault('authorization_code',self.bootstrap)
        return auth.register_account(**values)

    def test_all_roles_register_and_log_in_with_normalized_values(self):
        admin=self.register('AUTHORITY',email=' AUTHORITY@Example.Test ',name=' Test User ')
        student=self.register('STUDENT',email=' STUDENT@Example.Test ',name=' Test User ')
        cleaner=auth.create_cleaner(' Test User ','STAFF-C',' CLEANER ','test-password-123',actor=auth.authenticate('authority@example.test','test-password-123',self.db),path=self.db)
        for username,role,uid in [('authority@example.test','AUTHORITY',admin),('student@example.test','STUDENT',student),('cleaner','CLEANER',cleaner)]:
            user=auth.authenticate(username,'test-password-123',self.db)
            self.assertEqual((user['id'],user['role'],user['full_name']),(uid,role,'Test User'))
            self.assertIsNone(auth.authenticate(username,'incorrect',self.db))

    def test_empty_staff_ids_fail_before_any_account_or_invitation_write(self):
        self.mode.stop()
        with patch.dict(os.environ, {'CAMPUS_WASTEWISE_PROTOTYPE_MODE': 'false'}):
            code = auth.issue_bootstrap_authority_code(self.db)
            self.bootstrap=code
            for role in ('AUTHORITY',):
                for blank in ('', '   ', '\t\n'):
                    with self.subTest(role=role, blank=blank):
                        with self.assertRaises(auth.RegistrationError) as caught:
                            self.register(role, employee_id=blank, authority_staff_id=blank,
                                          authorization_code=code)
                        self.assertIn('staff_id', caught.exception.errors)
            with connect(self.db) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0], 0)
                self.assertEqual(con.execute('SELECT SUM(use_count) FROM registration_codes').fetchone()[0], 0)

    def test_invalid_email_and_full_name_have_separate_errors_and_no_records(self):
        for email in ('username', 'username@', 'name@@example.com', 'name@example', 'name @example.com', '.name@example.com'):
            with self.subTest(email=email):
                with self.assertRaises(auth.RegistrationError) as caught:
                    self.register(name='  ', email=email)
                self.assertEqual(set(caught.exception.errors), {'name', 'email'})
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0], 0)

    def test_password_mismatch_is_reported_separately(self):
        errors = auth.registration_errors('Person', 'person@example.com', 'password-123',
                                          'AUTHORITY', authority_staff_id='STAFF-1', confirmation='different')
        self.assertEqual(set(errors), {'confirmation'})

    def test_duplicate_email_and_id_are_field_specific_and_atomic(self):
        self.register()
        with self.assertRaises(auth.RegistrationError) as caught:
            self.register(email='PERSON@EXAMPLE.TEST')
        self.assertEqual(set(caught.exception.errors), {'email', 'staff_id'})
        with self.assertRaises(auth.RegistrationError) as caught:
            self.register(email='other@example.test')
        self.assertEqual(set(caught.exception.errors), {'staff_id'})
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0], 1)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM authority_profiles').fetchone()[0], 1)

    def test_legacy_accounts_without_staff_ids_keep_logging_in(self):
        for role in ('CLEANER', 'AUTHORITY'):
            username = f'legacy-{role.lower()}'
            with connect(self.db) as con:
                con.execute('INSERT INTO users(full_name,username,password_hash,role) VALUES(?,?,?,?)',
                            ('Legacy User', username, auth.hash_password('legacy-password'), role))
            self.assertEqual(auth.authenticate(username, 'legacy-password', self.db)['role'], role)


if __name__ == '__main__':
    unittest.main()
