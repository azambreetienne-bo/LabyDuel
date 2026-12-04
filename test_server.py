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
        with urlopen(self.base+'/health') as r: self.assertEqual(json.load(r)['version'],'0.2')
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
if __name__=='__main__': unittest.main()
