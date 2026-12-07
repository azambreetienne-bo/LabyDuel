#!/usr/bin/env python3
"""LABY'DUEL – standard-library multiplayer server."""
import json, os, re, secrets, socket, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from collections import deque

ROOT = Path(__file__).parent / 'public'
ROOMS = {}
POWER_NAMES = {'light':'Lumière','shield':'Bouclier','amnesia':'Amnésie'}
CLOCK_SECONDS = 120.0
LOCK = threading.RLock()
DIRS = {'up':(0,-1),'down':(0,1),'left':(-1,0),'right':(1,0)}

def edge(a,b):
    return ':'.join(str(i) for i in sorted((a,b)))

def neighbor(n,p,d):
    x,y=p%n,p//n; dx,dy=DIRS[d]; x+=dx; y+=dy
    return y*n+x if 0<=x<n and 0<=y<n else None

def valid_edges(n):
    return {edge(p,q) for p in range(n*n) for d in ('right','down') if (q:=neighbor(n,p,d)) is not None}

def reachable(n,start,end,walls):
    seen={start}; queue=deque([start]); walls=set(walls)
    while queue:
        p=queue.popleft()
        if p==end: return True
        for d in DIRS:
            q=neighbor(n,p,d)
            if q is not None and q not in seen and edge(p,q) not in walls:
                seen.add(q); queue.append(q)
    return False

def player(name):
    return {'name':name,'token':secrets.token_urlsafe(24),'maze':None,'pos':None,'seen':set(),'open':set(),'hits':0,'steps':0,'rematch':False,'power':None,'powerUsed':False,'shield':False,'remaining':CLOCK_SECONDS}

def tick(room):
    if room['phase'] != 'play': return
    now = time.monotonic()
    p = room['players'][room['turn']]
    p['remaining'] = max(0.0, p['remaining'] - max(0.0, now-room['clockAt']))
    room['clockAt'] = now
    if p['remaining'] <= 0:
        loser = room['turn']
        room.update(phase='finished',turn=None,winner=1-loser,reason='timeout',
                    message=f"{p['name']} n’a plus de temps !")

def state(room,i):
    p=room['players'][i]; other=room['players'][1-i] if len(room['players'])==2 else None
    enemy=None
    if room['phase'] in ('play','finished') and other and p['maze'] and other['maze'] and p['pos'] is not None:
        enemy={'start':other['maze']['start'],'end':other['maze']['end'],'pos':p['pos'],'walls':sorted(p['seen']),'open':sorted(p['open'])}
        if room['phase']=='finished': enemy['solutionWalls']=other['maze']['walls']
    return {'code':room['code'],'n':room['n'],'limit':room['limit'],'phase':room['phase'],'round':room['round'],'me':i,'turn':room['turn'],'winner':room['winner'],'message':room['message'],'players':[{'name':x['name'],'ready':x['maze'] is not None,'hits':x['hits'],'steps':x['steps'],'rematch':x['rematch']} for x in room['players']], 'own':p['maze'],'opponentPos':other['pos'] if enemy else None,'enemy':enemy,'public':room['public'],'powers':room['powers'],'power':p['power'],'powerUsed':p['powerUsed'],'shield':p['shield'],'clocks':[round(x['remaining']*1000) for x in room['players']],'reason':room.get('reason')}

class Problem(Exception): pass

def name_of(data):
    name=str(data.get('name','')).strip()
    if not name or len(name)>24: raise Problem('Choisis un pseudo de 1 à 24 caractères.')
    return name

def get_room(data):
    room=ROOMS.get(str(data.get('code','')).strip().upper())
    if not room: raise Problem('Salon introuvable ou expiré.')
    token=data.get('token')
    i=next((i for i,p in enumerate(room['players']) if token==p['token']),None)
    if i is None: raise Problem('Session invalide. Rejoins un nouveau salon.')
    room['updated']=time.time()
    return room,i

def api(action,data):
    with LOCK:
        now=time.time()
        for c in list(ROOMS):
            if now-ROOMS[c]['updated']>12*3600: del ROOMS[c]
        if action in ('create','match'):
            name=name_of(data); n=data.get('n',6)
            if type(n)!=int or n not in (6,8): raise Problem('Mode invalide.')
            powers=data.get('powers',False)
            public=action=='match' or data.get('public',False)
            if type(powers)!=bool or type(public)!=bool: raise Problem('Options invalides.')
            if action=='match':
                for room in ROOMS.values():
                    if room['public'] and room['n']==n and room['powers']==powers and room['phase']=='build' and len(room['players'])==1 and now-room['updated']<35:
                        room['players'].append(player(name)); room['updated']=now
                        return {'token':room['players'][1]['token'],'state':state(room,1)}
            if len(ROOMS)>=1000: raise Problem('Serveur complet.')
            code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            while code in ROOMS: code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            room={'code':code,'n':n,'limit':20 if n==6 else 40,'players':[player(name)],'phase':'build','round':1,'turn':None,'winner':None,'message':'','updated':now,'public':public,'powers':powers,'clockAt':None,'reason':None}
            ROOMS[code]=room
            return {'token':room['players'][0]['token'],'state':state(room,0)}
        if action=='join':
            name=name_of(data); code=str(data.get('code','')).strip().upper(); room=ROOMS.get(code)
            if not room: raise Problem('Code de salon inconnu.')
            if len(room['players'])>=2: raise Problem('Ce salon est déjà complet.')
            room['players'].append(player(name)); room['updated']=now
            return {'token':room['players'][1]['token'],'state':state(room,1)}
        room,i=get_room(data); p=room['players'][i]; n=room['n']
        tick(room)
        if action=='state': return {'state':state(room,i)}
        if action=='leave':
            if room['phase']=='build': del ROOMS[room['code']]
            elif room['phase']=='play':
                room.update(phase='finished',turn=None,winner=1-i,reason='leave',message=f"{p['name']} a quitté le salon.")
            return {'ok':True}
        if action=='ready':
            if room['phase']!='build' or p['maze'] is not None: raise Problem('Ton labyrinthe est déjà verrouillé.')
            start,end,walls=data.get('start'),data.get('end'),data.get('walls')
            if type(start)!=int or type(end)!=int or not(0<=start<n*n and 0<=end<n*n) or start==end: raise Problem('Départ et sortie invalides.')
            if not isinstance(walls,list) or any(not isinstance(w,str) for w in walls): raise Problem('Murs invalides.')
            if len(walls)!=room['limit'] or len(set(walls))!=room['limit'] or not set(walls)<=valid_edges(n): raise Problem(f'Place exactement {room["limit"]} murs différents.')
            if not reachable(n,start,end,walls): raise Problem('Il faut un chemin entre le départ et la sortie.')
            power=data.get('power')
            if room['powers'] and (not isinstance(power,str) or power not in POWER_NAMES): raise Problem('Choisis un pouvoir.')
            p['power']=power if room['powers'] else None
            p['maze']={'start':start,'end':end,'walls':sorted(walls)}
            if len(room['players'])==2 and all(x['maze'] for x in room['players']):
                room['phase']='play'; room['turn']=secrets.randbelow(2) if room['round']==1 else room['starter']^1; room['starter']=room['turn']; room['clockAt']=time.monotonic(); room['reason']=None
                for j,x in enumerate(room['players']): x['pos']=room['players'][1-j]['maze']['start']
                room['message']=f"{room['players'][room['turn']]['name']} commence !"
        elif action=='power':
            if room['phase']!='play' or not room['powers'] or not p['power'] or p['powerUsed']: raise Problem('Pouvoir indisponible.')
            other=room['players'][1-i]
            power=p['power']
            if power=='light':
                for d in DIRS:
                    q=neighbor(n,p['pos'],d)
                    if q is None: continue
                    e=edge(p['pos'],q)
                    if e in other['maze']['walls']: p['seen'].add(e)
                    else: p['open'].add(e)
            elif power=='shield':
                p['shield']=True
            elif power=='amnesia':
                cell=data.get('cell')
                if type(cell)!=int or not 0<=cell<n*n: raise Problem('Case invalide.')
                x,y=cell%n,cell//n
                zone={a for a in range(n*n) if abs(a%n-x)<=1 and abs(a//n-y)<=1}
                other['seen']={e for e in other['seen'] if not all(int(a) in zone for a in e.split(':'))}
            p['powerUsed']=True
            room['message']=f"{p['name']} utilise {POWER_NAMES[power]} !"
        elif action=='move':
            if room['phase']!='play' or room['turn']!=i: raise Problem('Ce n’est pas ton tour.')
            d=data.get('direction')
            if d not in DIRS: raise Problem('Direction invalide.')
            q=neighbor(n,p['pos'],d)
            if q is None: raise Problem('Tu ne peux pas sortir de la grille.')
            e=edge(p['pos'],q); other=room['players'][1-i]
            if e in other['maze']['walls']:
                if e in p['seen']: raise Problem('Ce mur est déjà découvert. Choisis un autre passage.')
                p['seen'].add(e); p['hits']+=1
                if p['shield']:
                    p['shield']=False; room['message']=f"{p['name']} rencontre un mur : bouclier consommé !"
                else:
                    room['turn']=1-i; room['clockAt']=time.monotonic(); room['message']=f"{p['name']} rencontre un mur ! Au tour de {other['name']}."
            else:
                p['open'].add(e); p['pos']=q; p['steps']+=1; room['message']=f"{p['name']} avance."
                if q==other['maze']['end']:
                    room['phase']='finished'; room['winner']=i; room['turn']=None; room['reason']='exit'; room['message']=f"{p['name']} a trouvé la sortie !"
        elif action=='rematch':
            if room['phase']!='finished': raise Problem('La partie n’est pas terminée.')
            p['rematch']=True
            if all(x['rematch'] for x in room['players']):
                for x in room['players']:
                    x.update(maze=None,pos=None,seen=set(),open=set(),hits=0,steps=0,rematch=False,power=None,powerUsed=False,shield=False,remaining=CLOCK_SECONDS)
                room.update(phase='build',round=room['round']+1,turn=None,winner=None,message='',reason=None,clockAt=None)
        else: raise Problem('Action inconnue.')
        return {'state':state(room,i)}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt,*args):
        # Do not log request payloads or credentials.
        pass
    def reply(self,status,data,ctype='application/json; charset=utf-8'):
        if isinstance(data,dict): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        try:
            path=urlparse(self.path).path
            if not path.startswith('/api/'): return self.reply(404,{'error':'Introuvable.'})
            size=int(self.headers.get('Content-Length','0'))
            if size>16384 or size<1: raise Problem('Requête invalide.')
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict): raise Problem('Requête invalide.')
            self.reply(200,api(path[5:],data))
        except (Problem,ValueError,TypeError) as e: self.reply(400,{'error':str(e) if isinstance(e,Problem) else 'Requête invalide.'})
        except Exception as e:
            print('Erreur serveur:',repr(e),flush=True); self.reply(500,{'error':'Erreur du serveur.'})
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/health': return self.reply(200,{'status':'ok','version':'0.3'})
        files={'/':('index.html','text/html; charset=utf-8'),'/index.html':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/manifest.webmanifest':('manifest.webmanifest','application/manifest+json'),'/icon.png':('icon.png','image/png'),'/icon-512.png':('icon-512.png','image/png'),'/sw.js':('sw.js','application/javascript; charset=utf-8')}
        if path not in files: return self.reply(404,{'error':'Introuvable.'})
        file,ctype=files[path]; self.reply(200,(ROOT/file).read_bytes(),ctype)

def main():
    port=int(os.environ.get('PORT','8765')); server=ThreadingHTTPServer(('0.0.0.0',port),Handler)
    ips=set()
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1',80)); ips.add(s.getsockname()[0])
    except OSError: pass
    try: ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError: pass
    print(f'LABY\'DUEL en marche : http://localhost:{port}',flush=True)
    for ip in sorted(ips):
        if not ip.startswith('127.'): print(f'Sur les téléphones : http://{ip}:{port}',flush=True)
    print('Laisse cette fenêtre ouverte pendant les parties.',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
