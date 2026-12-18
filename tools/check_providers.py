"""Offline contract tests using a disposable CurrentUser DPAPI vault; no model calls."""
import json
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from paperstudio import providers as p


class Providers(unittest.TestCase):
    def setUp(self):
        self.old=os.environ.get('LOCALAPPDATA')
        self.tmp=tempfile.TemporaryDirectory()
        os.environ['LOCALAPPDATA']=self.tmp.name
        self.token=secrets.token_urlsafe(48)
        self.form=dict(action='save',name='本机隔离测试',url='https://1.1.1.1/v1',key=self.token,
                       model='local-test',effort='medium',activate=True)

    def tearDown(self):
        if self.old is None:os.environ.pop('LOCALAPPDATA',None)
        else:os.environ['LOCALAPPDATA']=self.old
        self.tmp.cleanup()

    def test_user_vault(self):
        self.assertIsNone(p.current())
        created=p.handle(self.form)
        ident=created['active']
        self.assertTrue(ident)
        self.assertNotIn(self.token,json.dumps(created))
        self.assertNotIn(self.token.encode(),p.location().read_bytes())
        self.assertNotIn(self.form['name'].encode(),p.location().read_bytes())
        oldrev=created['items'][0]['revision']
        self.assertTrue('key' not in p.current())
        edit=self.form|dict(id=ident,model='second-model',key='',url='https://1.1.1.1/')
        p.handle(edit)
        self.assertEqual(p.current()['model'],'second-model')
        with self.assertRaises(ValueError):p.active_profile(ident,oldrev)
        with self.assertRaises(ValueError):p.handle(edit|dict(url='https://example.com'))
        with self.assertRaises(ValueError):p.handle(edit|dict(url='https://1.1.1.1/other/v1'))
        with self.assertRaises(ValueError):p.handle(edit|dict(model=self.token))
        saved=p.active_profile(ident,p.current()['revision'])
        self.assertTrue(secrets.compare_digest(saved['key'],self.token))
        self.assertNotIn(self.token,json.dumps(p.handle({'action':'list'})))
        other=p.handle(self.form|dict(name='another',key=secrets.token_urlsafe(32)))['active']
        with self.assertRaises(ValueError):p.active_profile(ident,saved['revision'])
        p.handle(dict(action='select',id=ident))
        self.assertEqual(p.current()['id'],ident)
        p.handle(dict(action='delete',id=ident))
        self.assertIsNone(p.current())
        self.assertEqual(len(p.handle({})['items']),1)
        p.handle(dict(action='select',id=other))
        p.handle(dict(action='select',id=''))
        self.assertIsNone(p.current())

    def test_unsafe_endpoints(self):
        for url in ['http://example.com','https://localhost','https://127.0.0.1','https://10.0.0.1:443',
                    'https://foo:bar@example.com','https://[::1]','https://[::ffff:127.0.0.1]',
                    'https://example.com/v1?key=x','https://127.0.1','https://example.com/v1#',
                    'https://example.com/%2F','https://example.com/..','https://example.com/v1/responses',
                    'https://[fc00::1]','https://example.local']:
            with self.assertRaises(ValueError,msg=url):p.normalize(url)
        self.assertEqual(p.normalize('https://EXAMPLE.org:443/api/v1/'),'https://example.org/api/v1')
        self.assertEqual(p.normalize('https://EXAMPLE.org/api'),'https://example.org/api/v1')
        self.assertEqual(p.normalize('https://example.org:8443'),'https://example.org:8443/v1')

    def test_prepare(self):
        profile=self.form
        args=p.prepare(profile,'responses',{'input':'1','model':'wrong','reasoning':{'effort':'none'}})
        self.assertEqual(args['url'],'https://1.1.1.1/v1/responses')
        self.assertEqual(args['headers']['Host'],'1.1.1.1')
        self.assertEqual(args['extensions']['sni_hostname'],'1.1.1.1')
        self.assertEqual(args['json']['model'],profile['model'])
        self.assertEqual(args['json']['reasoning']['effort'],profile['effort'])
        self.assertNotIn('reasoning',p.prepare(profile|{'effort':'auto'},'responses',{})['json'])
        self.assertFalse(args['json']['store'])
        self.assertTrue(args['json']['stream'])
        self.assertNotIn(self.token,json.dumps(args['json']))
        self.assertFalse(p._completed_stream(b'data: [DONE]\n\n')[0])
        self.assertFalse(p._success({'status':'completed','output':[]}))
        self.assertEqual(p.models({'data':[{'id':self.token}]},self.token),{'models':[]})

    def test_responses_framing(self):
        text={'type':'message','content':[{'type':'output_text','text':'收到'}]}
        end={'type':'response.completed','response':{'status':'completed','output':[text]}}
        events=[{'type':'response.output_text.delta','delta':'收到'}, {'type':'response.metadata'},end]
        for prefix in (True,False):
            for sep in ('\n','\n\n','\r\n','\r\n\r\n'):
                lines=[('event: '+x['type']+'\n' if prefix else '')+'data: '+json.dumps(x,ensure_ascii=False) for x in events]
                raw=('\ufeff: heartbeat\n'+sep.join(lines)+sep+'data: [DONE]').encode()
                self.assertEqual(p._completed_stream(raw),(True,True))
        split='event: response.completed\ndata: {"response":\ndata: '+json.dumps(end['response'])+'}'
        self.assertEqual(p._completed_stream(split.encode()),(True,False))
        for x in ('response.incomplete','error','response.failed','response.output_text.delta'):
            self.assertFalse(p._completed_stream(('data: '+json.dumps({'type':x,'delta':'OK'})).encode())[0])
        with self.assertRaises(ValueError):p._completed_stream(b'data: {"type":')
        self.assertFalse(p._success({'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':None}]}]}))

    def test_global_and_window(self):
        from paperstudio.jobs import _summary_field
        p.handle(self.form)
        initial=p.current();active=p.route_profile('study')
        for task in ('ask','catalog','research','study'):
            self.assertEqual(p.route_profile(task)['id'],initial['id'])
        local=p.chat_profile(active,'session-model','low')
        self.assertEqual(local['effort'],'low');self.assertEqual(p.current(),initial)
        self.assertEqual(p.route_profile('catalog')['effort'],'medium')
        self.assertRaises(ValueError,p.chat_profile,active,'m','bogus')
        self.assertEqual(_summary_field('{"meta":{"summary":"ignored"},"summary":"visible","note":'), 'visible')
        self.assertEqual(_summary_field('{"summary":"unfinished'), '')
        self.assertEqual(_summary_field('{"meta":{"summary":"ignored"}}'), '')

    def test_preserve_corrupt_vault(self):
        p.handle(self.form)
        p.location().write_bytes(b'broken test data')
        with self.assertRaises(ValueError):p.handle(self.form)
        self.assertEqual(p.location().read_bytes(),b'broken test data')


if __name__=='__main__':unittest.main()
