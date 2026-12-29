import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from openpyxl import load_workbook
from services import authentication as auth, announcements as news, presentation_data as maintenance
from services.database import init_db, connect
from services.reporting import excel_report
from services.analytics import load_telemetry, daily_complaints, count_tick_step


class ProductServicesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.db=self.root/'data'/'test.db'
        self.uploads=self.root/'data'/'uploads';self.csv=self.root/'data'/'bin_telemetry_log.csv'
        init_db(self.db)
        bootstrap=auth.issue_bootstrap_authority_code(self.db)
        auth.create_authority('Admin','admin@example.test','admin-password-123',bootstrap,self.db,authority_staff_id='A1')
        self.admin=auth.authenticate('admin@example.test','admin-password-123',self.db)
        auth.register_student('Student','S1','student@example.test','CSE','2','student-password',self.db)
        self.student=auth.authenticate('student@example.test','student-password',self.db)
        auth.create_cleaner('Cleaner','C1','cleaner','cleaner-password',actor=self.admin,path=self.db)
        self.cleaner=auth.authenticate('cleaner','cleaner-password',self.db)
        self.now=datetime(2030,1,1,12,tzinfo=timezone.utc)

    def publish(self,**kwargs):
        values=dict(user=self.admin,title='Campus notice',message='Keep the campus clean.',publish=True,now=self.now,path=self.db)
        values.update(kwargs);return news.save_announcement(**values)

    def test_public_cleaner_registration_cannot_use_invitation_or_prototype_mode(self):
        for mode in ('true','false'):
            with patch.dict('os.environ',{'CAMPUS_WASTEWISE_PROTOTYPE_MODE':mode}):
                with self.assertRaises(PermissionError):
                    auth.register_account('Bypass','bypass@example.test','password-123','CLEANER',employee_id='BYPASS',authorization_code='any-code',path=self.db)

    def test_cleaner_creation_requires_authenticated_current_administrator(self):
        for actor in (None,self.student,self.cleaner,{'id':self.admin['id'],'role':'AUTHORITY'}):
            with self.subTest(actor=actor),self.assertRaises(PermissionError):
                auth.create_cleaner('Person','C2','another','password-123',actor=actor,path=self.db)
        with self.assertRaises(PermissionError):
            auth.create_cleaner('Person','C2','another','password-123',actor_id=self.admin['id'],path=self.db)
        for details in [('', 'C2','another','password-123'),('Person','  ','another','password-123'),('Person','C2',' ','password-123'),('Person','C2','another','short')]:
            with self.assertRaises(auth.RegistrationError): auth.create_cleaner(*details,actor=self.admin,path=self.db)
        with self.assertRaises(auth.RegistrationError): auth.create_cleaner('Person','C2','CLEANER','password-123',actor=self.admin,path=self.db)

    def test_announcement_writes_and_unpublished_reads_are_administrator_only(self):
        aid=self.publish(publish=False)
        for reader in (self.student,self.cleaner):
            self.assertEqual(news.list_announcements(reader,path=self.db,now=self.now),[])
            with self.assertRaises(PermissionError): news.list_announcements(reader,manage=True,path=self.db)
            with self.assertRaises(PermissionError): self.publish(user=reader)
            with self.assertRaises(PermissionError): self.publish(user=reader,announcement_id=aid)
            with self.assertRaises(PermissionError): news.archive_announcement(reader,aid,path=self.db)

    def test_schedule_expiry_and_priority_ordering_without_admin_visit(self):
        later=self.now+timedelta(hours=2);expiry=later+timedelta(hours=1)
        aid=self.publish(priority='Urgent',publish_at=later,expires_at=expiry)
        normal=self.publish(priority='Normal')
        self.assertEqual([r['id'] for r in news.list_announcements(self.student,path=self.db,now=self.now)],[normal])
        self.assertEqual([r['id'] for r in news.list_announcements(self.cleaner,path=self.db,now=later)],[aid,normal])
        self.assertEqual([r['id'] for r in news.list_announcements(self.student,path=self.db,now=expiry)],[normal])
        records=news.list_announcements(self.admin,manage=True,path=self.db,now=expiry)
        self.assertEqual(next(r['state'] for r in records if r['id']==aid),'Expired')

    def test_cancel_archive_edit_and_draft_states(self):
        draft=self.publish(publish=False)
        scheduled=self.publish(publish_at=self.now+timedelta(days=1))
        published=self.publish()
        news.archive_announcement(self.admin,scheduled,cancel=True,now=self.now,path=self.db)
        news.archive_announcement(self.admin,published,now=self.now,path=self.db)
        self.assertEqual(news.list_announcements(self.student,path=self.db,now=self.now+timedelta(days=2)),[])
        with self.assertRaises(ValueError): self.publish(announcement_id=published)
        self.publish(announcement_id=draft,title='Edited draft',publish=False)
        states={r['id']:r['state'] for r in news.list_announcements(self.admin,manage=True,path=self.db,now=self.now)}
        self.assertEqual(states,{draft:'Draft',scheduled:'Archived',published:'Archived'})

    def test_invalid_scheduling_is_rejected_before_records(self):
        for changes in [{'publish_at':self.now-timedelta(hours=1)}, {'expires_at':self.now},
                        {'publish_at':self.now+timedelta(days=1),'expires_at':self.now+timedelta(hours=1)},
                        {'publish_at':datetime(2030,1,2)}, {'priority':'Critical'}, {'title':' '}]:
            with self.assertRaises(ValueError): self.publish(**changes)
        self.assertEqual(news.list_announcements(self.admin,manage=True,path=self.db),[])
        self.assertEqual(news.local_display(self.now.isoformat()),'01 Jan 2030, 05:30 PM IST')

    def test_workbook_format_filters_dates_and_formula_protection(self):
        selected=pd.DataFrame([{'complaint_code':'CW-1','description':'=HYPERLINK("bad")','location':' +SUM(1,1)',
            'status':'Reported','priority':'High','created_at':'2030-01-01 12:00:00','cleaner_name':None,
            'password_hash':'MUST-NOT-EXPORT','email':'private@example.test'}])
        content=excel_report(selected,'complaints','status=Reported',self.now)
        self.assertTrue(content.startswith(b'PK'))
        book=load_workbook(BytesIO(content));sheet=book.active
        self.assertEqual(sheet.freeze_panes,'A6');self.assertEqual(sheet.auto_filter.ref,'A5:J6')
        self.assertIn('status=Reported',sheet['B3'].value)
        self.assertNotIn('MUST-NOT-EXPORT',str(list(sheet.values)))
        headers=[c.value for c in sheet[5]]
        description=sheet.cell(6,headers.index('Description')+1)
        self.assertEqual(description.data_type,'s');self.assertTrue(description.value.startswith('='))
        self.assertEqual(sheet.cell(6,headers.index('Assigned cleaner')+1).value,'Unassigned')
        self.assertIsInstance(sheet.cell(6,headers.index('Reported at')+1).value,datetime)
        with self.assertRaises(ValueError): excel_report(pd.DataFrame(),'bins','none')

    def test_telemetry_cleanup_and_daily_counts(self):
        self.csv.parent.mkdir(exist_ok=True)
        self.csv.write_text('Timestamp,Distance,FillPercent,Status,Alert\n2030-01-02 12:00,10,90,FULL,YES\nbad,20,80,FULL,YES\n2030-01-01 12:00,50,50,HALF FULL,NO\n2030-01-03 12:00,20,200,FULL,YES\n')
        telemetry=load_telemetry(self.csv)
        self.assertEqual(telemetry.FillPercent.tolist(),[50,90])
        counts=daily_complaints([{'created_at':'2030-01-01 12:00','status':'Reported'}]*3+[{'created_at':'invalid'}])
        self.assertEqual(counts.Reports.tolist(),[3]);self.assertEqual(len(counts),1)
        self.assertEqual(count_tick_step(1),1)
        self.assertEqual(count_tick_step(432),72)

    def test_first_administrator_requires_local_bootstrap_in_both_modes(self):
        for mode in ('true','false'):
            fresh=self.root/f'first-{mode}.db';init_db(fresh)
            with patch.dict('os.environ',{'CAMPUS_WASTEWISE_PROTOTYPE_MODE':mode}):
                with self.assertRaises(PermissionError):
                    auth.register_account('First Admin','first@example.test','password-123','AUTHORITY',authority_staff_id='FIRST',path=fresh)
            with connect(fresh) as con: self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)

    def test_preview_backup_reset_restore_and_stale_sessions(self):
        self.uploads.mkdir(parents=True);(self.uploads/'test.jpg').write_bytes(b'photo')
        self.csv.write_text('Timestamp,Distance,FillPercent,Status,Alert\n2030-01-01,10,90,FULL,YES\n')
        self.publish()
        kwargs=dict(db=self.db,uploads=self.uploads,telemetry=self.csv,root=self.root)
        before=maintenance.preview(**kwargs);self.assertEqual(before['records']['users'],3)
        self.assertFalse((self.root/'backups').exists())
        backup=maintenance.reset_data(**kwargs)
        self.assertTrue((backup/'manifest.json').is_file())
        with connect(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM announcements').fetchone()[0],0)
            self.assertEqual(con.execute('SELECT COUNT(*) FROM bins').fetchone()[0],8)
            self.assertEqual(con.execute('PRAGMA foreign_key_check').fetchall(),[])
        with self.csv.open() as file: self.assertEqual(list(csv.reader(file)),[maintenance.CSV_COLUMNS])
        self.assertFalse((self.uploads/'test.jpg').exists())
        self.assertFalse(auth.session_is_valid(self.admin,self.db))
        init_db(self.db)
        self.assertTrue(auth.first_authority_needed(self.db))
        maintenance.restore_data(backup,**kwargs)
        self.assertEqual(auth.authenticate('admin@example.test','admin-password-123',self.db)['role'],'AUTHORITY')
        self.assertFalse(auth.session_is_valid(self.admin,self.db))
        self.assertEqual((self.uploads/'test.jpg').read_bytes(),b'photo')
        self.assertEqual(json.loads((backup/'manifest.json').read_text())['records']['users'],3)

    def test_reset_rejects_paths_outside_project(self):
        with self.assertRaises(ValueError): maintenance.local_paths(db=self.root.parent/'other.db',root=self.root)


if __name__=='__main__': unittest.main()
