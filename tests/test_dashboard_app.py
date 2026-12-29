"""Full app checks use one temporary SQLite database and no presentation records."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
_temp=tempfile.TemporaryDirectory(prefix='wastewise-ui-')
os.environ['CAMPUS_WASTEWISE_DB']=str(Path(_temp.name)/'dashboard.db')
from streamlit.testing.v1 import AppTest
from services.database import init_db,connect
from services import authentication as auth
ROOT=Path(__file__).resolve().parents[1]

class DashboardAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Bind the service default explicitly even if another test imported the
        # database module before this file set its environment variable.
        isolated_db=(Path(_temp.name)/'dashboard.db').resolve()
        if isolated_db.is_relative_to(ROOT.resolve()):
            raise RuntimeError('UI tests require a database outside the project.')
        cls.database_patch=patch('services.database.DB_PATH',isolated_db)
        cls.database_patch.start()
        cls.addClassCleanup(cls.database_patch.stop)
        init_db()
        code=auth.issue_bootstrap_authority_code()
        cls.authority_id=auth.create_authority('College Administrator','authority@ui.test','Authority-pass-123',code,authority_staff_id='AUTH-BASE')
        cls.authority=auth.authenticate('authority@ui.test','Authority-pass-123')
        auth.register_account('Navigation Student','nav.student@ui.test','Student-pass-123','STUDENT','NAV-1','Computer Science and Engineering','2nd Year')
        cls.cleaner_id=auth.create_cleaner('Navigation Cleaner','NAV-EMP','nav.cleaner','Cleaner-pass-123',actor=cls.authority)
        # Initial password change is tested separately. Other checks navigate the normal staff dashboard.
        auth.set_password(cls.cleaner_id,'Cleaner-pass-123')
        cls.nav_users={'AUTHORITY':cls.authority,'STUDENT':auth.authenticate('nav.student@ui.test','Student-pass-123'),'CLEANER':auth.authenticate('nav.cleaner','Cleaner-pass-123')}

    def app(self,role=None,page='Overview'):
        app=AppTest.from_file(str(ROOT/'dashboard'/'streamlit_dashboard.py'))
        if role:
            app.session_state['user']=self.nav_users[role]
            app.session_state[{'AUTHORITY':'authority_page','STUDENT':'student_page','CLEANER':'cleaner_page'}[role]]=page
        return app.run(timeout=45)

    def test_public_registration_options_and_inline_errors(self):
        app=self.app()
        self.assertEqual(app.selectbox(key='signup_role').options,['Student','College Administrator'])
        for role in ['Student','College Administrator']:
            app.selectbox(key='signup_role').select(role).run(timeout=45)
            app.text_input(key='signup_email').set_value('a-username')
            next(x for x in app.text_input if x.label=='Create password *').set_value('password-123')
            next(x for x in app.text_input if x.label=='Confirm password *').set_value('mismatch')
            next(b for b in app.button if b.label==f'Create {role} account').click().run(timeout=45)
            output=' '.join(m.value for m in app.markdown)
            self.assertIn('Enter your full name.',output)
            self.assertIn('Enter a valid email address',output)
            self.assertIn('Passwords do not match',output)
            if role!='Student': self.assertIn('Enter your Staff ID.',output)
            self.assertEqual(app.text_input(key='signup_email').value,'a-username')
            self.assertFalse(list(app.exception))

    def test_every_retained_page_and_compact_headers(self):
        import re
        sets={'STUDENT':['Overview','Report Waste Issue','My Complaints','Campus Bin Map','Waste Segregation Guide','Announcements','Profile'],
              'CLEANER':['Overview','Assigned Tasks','Tasks In Progress','Completed Tasks','Campus Map','Announcements','Profile'],
              'AUTHORITY':['Overview','All Complaints','Campus Bin Monitoring','Campus Map','Collection Planning','Analytics','Cleaner Management','Bin Management','Reports','Announcements','Profile']}
        removed={'Notifications','Prototype Feedback','Task Assignment','Student Feedback','User Validation','Settings'}
        for role,pages in sets.items():
            app=self.app(role)
            self.assertFalse(removed.intersection(b.label for b in app.button))
            key={'STUDENT':'student_page','CLEANER':'cleaner_page','AUTHORITY':'authority_page'}[role]
            for page in pages:
                slug=re.sub(r'[^a-z0-9]+','_',page.lower()).strip('_')
                next(b for b in app.button if b.key==f'{key}_nav_{slug}').click().run(timeout=45)
                self.assertEqual(app.session_state[key],page)
                self.assertFalse(list(app.exception),f'{role}: {page}: {list(app.exception)}')
                hero=next(m.value for m in app.markdown if 'workspace &middot;' in m.value)
                self.assertEqual('Hello,' in hero,page=='Overview')

    def test_admin_creates_cleaner_and_stays_signed_in(self):
        app=self.app('AUTHORITY','Cleaner Management')
        fields={x.label:x for x in app.text_input}
        fields['Full name *'].set_value('Created Cleaner');fields['Employee / Staff ID *'].set_value('CREATED-1')
        fields['Username *'].set_value('created.cleaner');fields['Initial password *'].set_value('cleaner-password-123')
        next(b for b in app.button if b.label=='Create cleaner').click().run(timeout=45)
        self.assertEqual(app.session_state['user']['id'],self.authority_id)
        self.assertEqual(auth.authenticate('created.cleaner','cleaner-password-123')['role'],'CLEANER')
        self.assertFalse(list(app.exception))

    def test_announcement_draft_preview_and_publish(self):
        app=self.app('AUTHORITY','Announcements')
        next(x for x in app.text_input if x.label=='Announcement title *').set_value('Campus notice')
        next(x for x in app.text_area if x.label=='Announcement message *').set_value('<script>unsafe()</script> Keep the campus clean.')
        next(b for b in app.button if b.label=='Preview announcement').click().run(timeout=45)
        self.assertTrue(any('&lt;script&gt;' in m.value for m in app.markdown))
        next(x for x in app.selectbox if x.label=='Publication').select('Publish immediately')
        next(b for b in app.button if b.label=='Save announcement').click().run(timeout=45)
        self.assertFalse(list(app.exception))
        for role in ('STUDENT','CLEANER'):
            reader=self.app(role,'Announcements')
            self.assertTrue(any('Campus notice' in m.value for m in reader.markdown))
            self.assertFalse(any(b.label=='Save announcement' for b in reader.button))

    def test_reports_filters_match_actual_excel_rows(self):
        from io import BytesIO
        from openpyxl import load_workbook
        from dashboard import components
        captured={}
        original=components.excel_report
        def export(frame,kind,filters):
            content=original(frame,kind,filters)
            captured[kind]=(frame.copy(),content,filters)
            return content
        with patch('dashboard.components.excel_report',side_effect=export):
            app=self.app('AUTHORITY','Reports')
            next(x for x in app.multiselect if x.label=='Bin status').set_value(['Critical']).run(timeout=45)
            frame,content,filters=captured['bins']
            self.assertTrue(frame.fill_percentage.ge(80).all())
            sheet=load_workbook(BytesIO(content)).active
            self.assertEqual(sheet.max_row,5+len(frame))
            self.assertIn('Critical',sheet['B3'].value)
            next(x for x in app.multiselect if x.label=='Complaint status').set_value(['Reported']).run(timeout=45)
            frame,content,filters=captured['complaints']
            self.assertTrue(frame.status.eq('Reported').all())
            self.assertEqual(load_workbook(BytesIO(content)).active.max_row,5+len(frame))
            next(x for x in app.multiselect if x.label=='Complaint status').set_value([]).run(timeout=45)
            self.assertTrue(any('No complaints match' in item.value for item in app.info))
            self.assertFalse(list(app.exception))

    def test_clean_startup_never_seeds_accounts(self):
        fresh=Path(_temp.name)/'clean-start.db'
        with patch('services.database.DB_PATH',fresh):
            app=self.app()
            self.assertFalse(list(app.exception))
            self.assertTrue(any('Ready for first administrator setup' in item.value for item in app.info))
            with connect(fresh) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM users').fetchone()[0],0)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM complaints').fetchone()[0],0)

    def test_complaint_confirmation_survives_reruns_and_profile_can_be_edited(self):
        student=auth.authenticate('nav.student@ui.test','Student-pass-123')
        app=AppTest.from_file(str(ROOT/'dashboard'/'streamlit_dashboard.py'))
        app.session_state['user']=student
        app.session_state['student_page']='Overview'
        app.run(timeout=45)
        next(b for b in app.button if b.label=='Report a waste issue').click().run(timeout=45)
        next(x for x in app.selectbox if x.label=='Campus location').select('Central Library')
        next(x for x in app.text_area if x.label=='Describe the issue').set_value('The central library waste bin is overflowing.')
        next(b for b in app.form_submit_button if b.label=='Submit report').click().run(timeout=45)
        confirmation=''.join(m.value for m in app.markdown)
        self.assertIn('Complaint submitted successfully',confirmation)
        self.assertIn('Current status',confirmation)
        self.assertIn('Central Library',confirmation)
        self.assertIn('Overflowing dustbin',confirmation)
        self.assertIn('Reported',confirmation)
        self.assertNotIn('complaint_toast_pending',app.session_state)
        with connect() as con:
            before=con.execute('SELECT COUNT(*) FROM complaints WHERE student_id=?',(student['id'],)).fetchone()[0]
            saved=con.execute('SELECT complaint_code,submission_key FROM complaints WHERE student_id=? ORDER BY id DESC LIMIT 1',(student['id'],)).fetchone()
        self.assertTrue(saved['submission_key'])
        app.run(timeout=45)
        self.assertTrue(any(saved['complaint_code'] in m.value for m in app.markdown))
        self.assertTrue(any(b.label=='View My Complaints' for b in app.button))
        next(b for b in app.button if b.label=='View My Complaints').click().run(timeout=45)
        self.assertEqual(app.session_state['student_page'],'My Complaints')
        self.assertTrue(any(saved['complaint_code'] in m.value for m in app.markdown))
        next(b for b in app.button if b.label=='Submit Another Complaint').click().run(timeout=45)
        self.assertEqual(app.session_state['student_page'],'Report Waste Issue')
        self.assertNotIn('complaint_confirmation',app.session_state)
        self.assertEqual(before,1)

        # Profile summary and an edit are rendered through the same app session.
        next(b for b in app.button if b.key=='student_page_nav_profile').click().run(timeout=45)
        self.assertTrue(any('Navigation Student' in m.value for m in app.markdown))
        next(x for x in app.text_input if x.label=='Full name').set_value('Navigation Student Updated')
        next(b for b in app.form_submit_button if b.label=='Save profile changes').click().run(timeout=45)
        self.assertEqual(auth.get_profile_details(auth.authenticate('nav.student@ui.test','Student-pass-123'))['full_name'],'Navigation Student Updated')


if __name__=='__main__': unittest.main()
