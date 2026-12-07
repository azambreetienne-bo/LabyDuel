import json, random, threading, unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import server

class Multiplayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.base = f'http://127.0.0.1:{cls.http.server_port}'
        cls.worker = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.worker.start()
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown(); cls.http.server_close(); cls.worker.join()
    def post(self, action, data):
        with urlopen(Request(self.base+'/api/'+action,json.dumps(data).encode(),{'Content-Type':'application/json'}),timeout=5) as r:
            return json.load(r)
    def test_assets(self):
        for path in ('/', '/app.js', '/style.css', '/manifest.webmanifest','/sw.js','/icon.png'):
            with urlopen(self.base+path) as r: self.assertEqual(r.status,200)
        with urlopen(self.base+'/health') as r: self.assertEqual(json.load(r)['version'],'0.3')
    def test_both_modes(self):
        for n in (6,8):
            with self.subTest(n=n):
                a=self.post('create',{'name':'A','n':n}); code=a['state']['code']
                b=self.post('join',{'name':'B','code':code})
                auth=[{'code':code,'token':x['token']} for x in (a,b)]
                # Leave the top row and last column open, and force a wall below the start.
                path=[*range(n), *range(2*n-1,n*n,n)]
                free={server.edge(p,q) for p,q in zip(path,path[1:])}
                blocked=server.edge(0,n)
                candidates=sorted(server.valid_edges(n)-free-{blocked})
                limit=20 if n==6 else 40
                walls=[blocked]+candidates[:limit-1]
                for i in range(2):
                    result=self.post('ready',{**auth[i],'start':0,'end':n*n-1,'walls':walls})['state']
                    if i==0:self.assertIsNone(result['enemy'])
                first=result['turn']; other=1-first
                result=self.post('state',auth[first])['state']; self.assertEqual(result['enemy']['walls'],[])
                self.assertNotIn('solutionWalls',result['enemy'])
                with self.assertRaises(HTTPError): self.post('state',{'code':code,'token':'invalid'})
                result=self.post('move',{**auth[first],'direction':'down'})['state']; self.assertEqual(result['turn'],other); self.assertEqual(result['enemy']['pos'],0)
                for d in ['right']*(n-1)+['down']*(n-1): result=self.post('move',{**auth[other],'direction':d})['state']
                self.assertEqual(result['phase'],'finished'); self.assertEqual(result['winner'],other); self.assertEqual(set(result['enemy']['solutionWalls']),set(walls))
                self.post('rematch',auth[first]); result=self.post('rematch',auth[other])['state']; self.assertEqual(result['round'],2); self.assertEqual(result['phase'],'build')
class PowersAndClock(unittest.TestCase):
    def setUp(self):
        server.ROOMS.clear()
    def setup_game(self, choices=('shield','light'), powers=True):
        a=server.api('create',{'name':'A','n':6,'powers':powers})
        b=server.api('join',{'name':'B','code':a['state']['code']})
        auth=[{'code':a['state']['code'],'token':x['token']} for x in (a,b)]
        path=[0,1,2,3,4,5,11,17,23,29,35]
        free={server.edge(p,q) for p,q in zip(path,path[1:])}
        required={'0:6','6:7','8:9'}
        walls=sorted(required)+sorted(server.valid_edges(6)-free-required)[:17]
        for i in range(2):
            server.api('ready',{**auth[i],'start':0,'end':35,'walls':walls,'power':choices[i]})
        room=server.ROOMS[auth[0]['code']]
        room['turn']=0;room['clockAt']=server.time.monotonic()
        return room,auth
    def test_shield_light_and_secret_choice(self):
        room,a=self.setup_game()
        before=server.api('state',a[0])['state']
        self.assertEqual(before['power'],'shield')
        self.assertNotIn('power',before['players'][1])
        light=server.api('power',a[1])['state']
        self.assertIn('0:6',light['enemy']['walls'])
        self.assertIn('0:1',light['enemy']['open'])
        self.assertTrue(light['powerUsed'])
        with self.assertRaises(server.Problem): server.api('power',a[1])
        self.assertTrue(server.api('power',a[0])['state']['shield'])
        result=server.api('move',{**a[0],'direction':'down'})['state']
        self.assertEqual(result['turn'],0)
        self.assertFalse(result['shield'])
        self.assertIn('0:6',result['enemy']['walls'])
        self.assertEqual(result['enemy']['pos'],0)
    def test_amnesia_only_internal_walls(self):
        room,a=self.setup_game(('amnesia','shield'))
        other=room['players'][1]
        other['seen']={'0:6','6:7','8:9'}
        other['open']={'0:1'}
        with self.assertRaises(server.Problem): server.api('power',{**a[0],'cell':-1})
        server.api('power',{**a[0],'cell':7})
        self.assertEqual(other['seen'],{'8:9'})
        self.assertEqual(other['open'],{'0:1'})
        self.assertIn('0:6',room['players'][0]['maze']['walls'])
        self.assertIn('6:7',room['players'][0]['maze']['walls'])
        with self.assertRaises(server.Problem): server.api('power',{**a[0],'cell':7})
    def test_timeout_and_rematch(self):
        room,a=self.setup_game()
        room['clockAt']=server.time.monotonic()-10
        result=server.api('state',a[0])['state']
        self.assertLessEqual(result['clocks'][0],110000)
        self.assertEqual(result['clocks'][1],120000)
        room['clockAt']=server.time.monotonic()-121
        result=server.api('state',a[1])['state']
        self.assertEqual(result['winner'],1)
        self.assertEqual(result['reason'],'timeout')
        self.assertEqual(result['clocks'][0],0)
        server.api('rematch',a[0])
        result=server.api('rematch',a[1])['state']
        self.assertEqual(result['phase'],'build')
        self.assertEqual(result['clocks'],[120000,120000])
        self.assertIsNone(result['power'])
    def test_public_matching_and_no_powers(self):
        private=server.api('create',{'name':'Private','n':6,'powers':True})
        a=server.api('match',{'name':'A','n':6,'powers':True})
        b=server.api('match',{'name':'B','n':6,'powers':False})
        c=server.api('match',{'name':'C','n':6,'powers':True})
        self.assertEqual(a['state']['code'],c['state']['code'])
        self.assertNotEqual(a['state']['code'],private['state']['code'])
        self.assertNotEqual(a['state']['code'],b['state']['code'])
        room,auth=self.setup_game(powers=False)
        self.assertIsNone(server.api('state',auth[0])['state']['power'])
        with self.assertRaises(server.Problem): server.api('power',auth[0])
if __name__=='__main__': unittest.main()
