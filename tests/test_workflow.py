import tempfile
import unittest
import os
from unittest.mock import patch
from pathlib import Path

from services import authentication as auth
from services import complaint_service as cs
from services.database import connect, init_db


class WasteWiseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.prototype_mode=patch.dict(os.environ,{'CAMPUS_WASTEWISE_PROTOTYPE_MODE':'false'})
        self.prototype_mode.start()
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/'test.db'
        init_db(self.db)
        bootstrap=auth.issue_bootstrap_authority_code(self.db)
        self.authority_id=auth.create_authority('Campus Authority','authority@example.test','secure-password-123',bootstrap,self.db,authority_staff_id='AUTH-BASE')
        self.authority=auth.authenticate('authority@example.test','secure-password-123',self.db)
        self.student_id=auth.register_student('Test Student','STU-1','student@example.test','CSE','2','student-password',self.db)
        self.student={'id':self.student_id,'role':'STUDENT','full_name':'Test Student'}
        self.cleaner_id=auth.create_cleaner('Test Cleaner','EMP-1','cleaner','cleaner-password','North',actor=self.authority,path=self.db)
        self.cleaner={'id':self.cleaner_id,'role':'CLEANER','full_name':'Test Cleaner'}

    def tearDown(self):
        self.temp.cleanup()
        self.prototype_mode.stop()

    def test_password_hashing_and_authentication(self):
        self.assertIsNotNone(auth.authenticate('student@example.test','student-password',self.db))
        self.assertIsNone(auth.authenticate('student@example.test','wrong',self.db))
        with connect(self.db) as con:
            stored=con.execute('SELECT password_hash FROM users WHERE id=?',(self.student_id,)).fetchone()[0]
        self.assertNotIn('student-password',stored)
        self.assertTrue(auth.verify_password('student-password',stored))

    def test_complete_report_assignment_resolution_and_verification(self):
        code=cs.create_complaint(self.student,'College Canteen','Overflowing dustbin','Food waste is overflowing.',path=self.db)
        self.assertTrue(code.startswith('CW-'))
        with connect(self.db) as con: cid=con.execute('SELECT id FROM complaints WHERE complaint_code=?',(code,)).fetchone()[0]
        cs.assign_complaint(self.authority,cid,self.cleaner_id,path=self.db)
        cs.transition_complaint(self.cleaner,cid,'Accepted',path=self.db)
        cs.transition_complaint(self.cleaner,cid,'In Progress',path=self.db)
        cs.transition_complaint(self.cleaner,cid,'Resolved','Collected the waste and cleaned area.',path=self.db)
        cs.submit_feedback(self.student,cid,5,'Looks clean now.',True,self.db)
        own=cs.get_complaints(self.student,self.db)
        self.assertEqual(len(own),1)
        self.assertEqual(own[0]['status'],'Verified')
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM complaint_history WHERE complaint_id=?',(cid,)).fetchone()[0],6)
            self.assertGreater(con.execute('SELECT COUNT(*) FROM notifications WHERE recipient_id=?',(self.cleaner_id,)).fetchone()[0],0)

    def test_student_cannot_access_or_change_other_students_complaint(self):
        code=cs.create_complaint(self.student,'Central Library','Other','A test report.',path=self.db)
        with connect(self.db) as con: cid=con.execute('SELECT id FROM complaints WHERE complaint_code=?',(code,)).fetchone()[0]
        other={'id':self.student_id+500,'role':'STUDENT','full_name':'Other'}
        with self.assertRaises(PermissionError): cs.submit_feedback(other,cid,5,'',True,self.db)
        with self.assertRaises(PermissionError): cs.assign_complaint(other,cid,self.cleaner_id,path=self.db)

    def test_invalid_transition_rejected_and_reopen_preserves_history(self):
        code=cs.create_complaint(self.student,'Hostel A','Damaged dustbin','The lid is broken.',path=self.db)
        with connect(self.db) as con: cid=con.execute('SELECT id FROM complaints WHERE complaint_code=?',(code,)).fetchone()[0]
        with self.assertRaises(PermissionError): cs.transition_complaint(self.cleaner,cid,'Resolved','done',path=self.db)
        cs.assign_complaint(self.authority,cid,self.cleaner_id,path=self.db)
        with self.assertRaises(ValueError): cs.transition_complaint(self.cleaner,cid,'Resolved','done',path=self.db)
        cs.transition_complaint(self.cleaner,cid,'Accepted',path=self.db)
        cs.transition_complaint(self.cleaner,cid,'In Progress',path=self.db)
        cs.transition_complaint(self.cleaner,cid,'Resolved','First attempt.',path=self.db)
        with self.assertRaises(ValueError): cs.transition_complaint(self.authority,cid,'Verified',path=self.db)
        cs.submit_feedback(self.student,cid,2,'Still broken.',False,self.db)
        cs.assign_complaint(self.authority,cid,self.cleaner_id,reason='Student reopened the issue.',path=self.db)
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM resolution_attempts WHERE complaint_id=?',(cid,)).fetchone()[0],1)
            self.assertEqual(con.execute('SELECT status FROM complaints WHERE id=?',(cid,)).fetchone()[0],'Assigned')

    def test_priority_thresholds_and_collection_score(self):
        self.assertEqual(cs.status_for_fill(49.9),'Normal')
        self.assertEqual(cs.status_for_fill(50),'Moderate')
        self.assertEqual(cs.status_for_fill(80),'Critical')
        high,_=cs.collection_score(90,2,'High',12,True)
        low,_=cs.collection_score(10,0,'Medium',0,False)
        self.assertGreater(high,low)

    def test_registration_and_role_restrictions(self):
        with self.assertRaises(Exception): auth.register_student('Duplicate','STU-1','duplicate@example.test','CSE','2','password-123',self.db)
        with self.assertRaises(PermissionError): cs.create_complaint(self.cleaner,'Hostel A','Other','Not allowed',path=self.db)
        with self.assertRaises(PermissionError): cs.assign_complaint(self.cleaner,1,self.cleaner_id,path=self.db)

    def test_role_picker_registration_routes_each_role_to_matching_account(self):
        auth.register_account('Picker Student','picker.student@example.test','picker-password','STUDENT','STU-P','CSE','2',path=self.db)
        code=auth.issue_authorization_code(self.authority,'AUTHORITY',path=self.db)
        auth.register_account('Picker Authority','picker.authority@example.test','picker-password','AUTHORITY',authority_staff_id='AUTH-P',authorization_code=code,path=self.db)
        auth.create_cleaner('Picker Cleaner','EMP-P','picker.cleaner','picker-password',actor=self.authority,path=self.db)
        for username,role in [('picker.student@example.test','STUDENT'),('picker.authority@example.test','AUTHORITY'),('picker.cleaner','CLEANER')]:
            self.assertEqual(auth.authenticate(username,'picker-password',self.db)['role'],role)

    def test_privileged_registration_requires_role_specific_single_use_codes(self):
        for mode in ('true','false'):
            with patch.dict(os.environ,{'CAMPUS_WASTEWISE_PROTOTYPE_MODE':mode}):
                with self.assertRaises(PermissionError):
                    auth.register_account('Cleaner','cleaner@example.test','password-123','CLEANER',employee_id='ID',path=self.db)
        with self.assertRaises(ValueError): auth.issue_authorization_code(self.authority,'CLEANER',path=self.db)
        code=auth.issue_authorization_code(self.authority,'AUTHORITY',path=self.db)
        auth.register_account('Admin','invited@example.test','password-123','AUTHORITY',authority_staff_id='A-NEW',authorization_code=code,path=self.db)
        with self.assertRaises(PermissionError):
            auth.register_account('Replay','replay@example.test','password-123','AUTHORITY',authority_staff_id='A-REPLAY',authorization_code=code,path=self.db)

    def test_prototype_mode_allows_direct_registration_and_login_for_each_role(self):
        with patch.dict(os.environ,{'CAMPUS_WASTEWISE_PROTOTYPE_MODE':'true'}):
            fixtures=[
                ('STUDENT','Demo Student','demo.student@test.example',{'student_id':'DEMO-1','department':'Computer Science and Engineering','year':'2nd Year'}),
                ('AUTHORITY','Demo Authority','demo.authority@test.example',{'authority_staff_id':'DEMO-A1','authority_department':'Facilities'}),
            ]
            for role,name,email,details in fixtures:
                user_id=auth.register_account(name,email,'demo-password-123',role,path=self.db,**details)
                logged_in=auth.authenticate(email,'demo-password-123',self.db)
                self.assertEqual(logged_in['id'],user_id)
                self.assertEqual(logged_in['role'],role)
                with self.subTest(role=role): self.assertEqual(auth.get_profile_details(logged_in,path=self.db)['full_name'],name)

    def test_role_forgery_is_rejected_by_backend(self):
        forged={'id':self.student_id,'role':'AUTHORITY','full_name':'Forged'}
        with self.assertRaises(PermissionError): cs.assign_complaint(forged,1,self.cleaner_id,path=self.db)
        with self.assertRaises(PermissionError): auth.issue_authorization_code(forged,'CLEANER',path=self.db)
        with self.assertRaises(PermissionError): auth.create_cleaner('Injected','EMP-FAKE','fake','password-123',actor_id=self.student_id,path=self.db)

    def test_expired_authorization_code_is_rejected(self):
        code=auth.issue_authorization_code(self.authority,'AUTHORITY',path=self.db)
        with connect(self.db) as con:
            con.execute("UPDATE registration_codes SET expires_at='2000-01-01T00:00:00+00:00' WHERE role='AUTHORITY'")
        with self.assertRaises(PermissionError):
            auth.register_account('Expired','expired@example.test','password-123','AUTHORITY',authority_staff_id='AUTH-EXP',authorization_code=code,path=self.db)

    def test_first_authority_bootstrap_is_single_and_closes_after_registration(self):
        temp_path=Path(self.temp.name)/'fresh-install.db'
        init_db(temp_path)
        bootstrap=auth.issue_bootstrap_authority_code(temp_path)
        with self.assertRaises(PermissionError): auth.issue_bootstrap_authority_code(temp_path)
        auth.create_authority('First Authority','first@authority.test','password-123',bootstrap,temp_path,authority_staff_id='AUTH-FIRST')
        with self.assertRaises(PermissionError): auth.issue_bootstrap_authority_code(temp_path)
        with self.assertRaises(PermissionError): auth.register_account('Extra Bootstrap','extra@authority.test','password-123','AUTHORITY',authority_staff_id='AUTH-INVITE',authorization_code=bootstrap,path=temp_path)

    def test_complaint_submission_key_is_idempotent(self):
        first=cs.create_complaint(self.student,'Central Library','Overflowing dustbin','Bag is full.',path=self.db,submission_key='stable-submit-key')
        repeated=cs.create_complaint(self.student,'Central Library','Overflowing dustbin','Bag is full.',path=self.db,submission_key='stable-submit-key')
        self.assertEqual(first,repeated)
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM complaints WHERE submission_key=?',('stable-submit-key',)).fetchone()[0],1)

    def test_authority_controls_final_cleaner_zone_and_can_revoke_invites(self):
        auth.assign_cleaner_zone(self.authority,self.cleaner_id,'North',path=self.db)
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT assigned_zone FROM cleaner_profiles WHERE user_id=?',(self.cleaner_id,)).fetchone()[0],'North')
        with self.assertRaises(PermissionError): auth.assign_cleaner_zone(self.cleaner,self.cleaner_id,'South',path=self.db)
        code=auth.issue_authorization_code(self.authority,'AUTHORITY',path=self.db)
        with connect(self.db) as con: code_id=con.execute('SELECT id FROM registration_codes WHERE role=? ORDER BY id DESC LIMIT 1',('AUTHORITY',)).fetchone()[0]
        auth.revoke_authorization_code(self.authority,code_id,path=self.db)
        with self.assertRaises(PermissionError): auth.register_account('Revoked','revoked@example.test','password-123','AUTHORITY',authority_staff_id='AUTH-REVOKED',authorization_code=code,path=self.db)

    def test_profile_updates_and_password_changes_preserve_role_and_hashes(self):
        details=auth.get_profile_details(self.student,path=self.db)
        self.assertEqual(details['profile']['student_id'],'STU-1')
        self.assertNotIn('password_hash',details)
        auth.update_profile(self.student,'Updated Student','updated.student@example.test',student_id='STU-1',department='Computer Science and Engineering',year='3rd Year',path=self.db)
        updated=auth.authenticate('updated.student@example.test','student-password',self.db)
        self.assertEqual(auth.get_profile_details(updated,path=self.db)['profile']['year_of_study'],'3rd Year')
        with self.assertRaises(PermissionError): auth.change_password(updated,'wrong-current','new-password-123',self.db)
        auth.change_password(updated,'student-password','new-password-123',self.db)
        self.assertIsNotNone(auth.authenticate('updated.student@example.test','new-password-123',self.db))
        with self.assertRaises(PermissionError): auth.change_password(self.student,'student-password','other-password-123',self.db)

    def test_local_authority_recovery_updates_existing_account(self):
        user_id=self.authority_id
        recovered=auth.recover_authority_password('authority@example.test','recovered-password-123','recovered-password-123',path=self.db)
        self.assertEqual(recovered,user_id)
        self.assertEqual(auth.authenticate('authority@example.test','recovered-password-123',self.db)['id'],user_id)
        with connect(self.db) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM users WHERE role='AUTHORITY'").fetchone()[0],1)


if __name__=='__main__': unittest.main()
