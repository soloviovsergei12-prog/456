import os,json,secrets,threading,itertools,collections
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
rooms={}; lock=threading.RLock(); rng=secrets.SystemRandom()
def rank5(cards):
 r=sorted([c%13+2 for c in cards],reverse=True); g=sorted(((n,v) for v,n in collections.Counter(r).items()),reverse=True); u=sorted(set(r)); straight=(u[-1] if len(u)==5 and u[-1]-u[0]==4 else 5 if u==[2,3,4,5,14] else 0); f=len({c//13 for c in cards})==1
 if f and straight:return (8,straight)
 if g[0][0]==4:return (7,g[0][1],g[1][1])
 if g[0][0]==3 and g[1][0]==2:return (6,g[0][1],g[1][1])
 if f:return (5,*r)
 if straight:return (4,straight)
 if g[0][0]==3:return (3,g[0][1],*sorted([v for n,v in g[1:]],reverse=True))
 if g[0][0]==2 and g[1][0]==2:return (2,g[0][1],g[1][1],g[2][1])
 if g[0][0]==2:return (1,g[0][1],*sorted([v for n,v in g[1:]],reverse=True))
 return (0,*r)
def rank(c):return max(map(rank5,itertools.combinations(c,5)))
def nexti(r,i,allowed):return next(((i+j)%len(r['p']) for j in range(1,len(r['p'])+1) if (i+j)%len(r['p']) in allowed),None)
def pay(p,n):
 n=min(n,p['stack']);p['stack']-=n;p['bet']+=n;p['total']+=n

def active(r):return [i for i,p in enumerate(r['p']) if not p['fold'] and p['stack']>0]
def live(r):return [i for i,p in enumerate(r['p']) if not p['fold']]
def finish(r):
 p=r['p']; alive=live(r); wins=collections.Counter(); levels=sorted({x['total'] for x in p if x['total']}); prev=0
 for l in levels:
  contributors=[i for i,x in enumerate(p) if x['total']>=l]; amount=(l-prev)*len(contributors);prev=l; eligible=[i for i in contributors if i in alive]
  if len(contributors)==1: winners=contributors
  elif len(alive)==1:winners=alive
  else:
   scores={i:rank(p[i]['cards']+r['board']) for i in eligible};best=max(scores.values());winners=[i for i in eligible if scores[i]==best]
  winners.sort(key=lambda i:(i-r['dealer']-1)%len(p))
  for j,i in enumerate(winners): n=amount//len(winners)+(j<amount%len(winners));p[i]['stack']+=n;wins[i]+=n
 r.update(stage='done',turn=None,pending=[],message='Банк: '+', '.join(p[i]['name']+' +'+str(n) for i,n in wins.items()),show=len(alive)>1)
def advance(r,after):
 if len(live(r))==1:finish(r);return
 r['pending']=[i for i in r['pending'] if i in active(r)]
 if r['pending'] and (len(active(r))>1 or any(r['p'][i]['bet']<r['high'] for i in r['pending'])):r['turn']=nexti(r,after,r['pending']);return
 while True:
  if r['stage']=='river':finish(r);return
  stage,n={'preflop':('flop',3),'flop':('turn',1),'turn':('river',1)}[r['stage']];r['deck'].pop();r['board'] += [r['deck'].pop() for _ in range(n)];r.update(stage=stage,high=0,minraise=20,acted={},pending=active(r))
  for p in r['p']:p['bet']=0
  if len(active(r))>1:r['turn']=nexti(r,r['dealer'],r['pending']);return

def start(r):
 p=r['p']; eligible=[i for i,x in enumerate(p) if x['stack']>0];assert len(eligible)>=2,'Нужно минимум два игрока с фишками';d=nexti(r,r['dealer'],eligible);deck=list(range(52));rng.shuffle(deck)
 for i,x in enumerate(p):x.update(cards=[deck.pop(),deck.pop()] if i in eligible else [],fold=i not in eligible,bet=0,total=0)
 sb=d if len(eligible)==2 else nexti(r,d,eligible);bb=nexti(r,sb,eligible);pay(p[sb],10);pay(p[bb],20);r.update(dealer=d,deck=deck,board=[],stage='preflop',high=20,minraise=20,acted={},pending=active(r),message='Новая раздача',show=False);advance(r,bb)
def action(r,i,a):
 t=a['action'];p=r['p'][i]
 if t=='start':assert i==0 and r['stage'] in ('lobby','done'),'Только хозяин между раздачами';start(r);return
 if t=='rebuy':assert r['stage'] in ('lobby','done') and p['stack']==0,'Пополнение только после вылета';p['stack']=2000;return
 assert r['turn']==i,'Не твой ход';due=max(0,r['high']-p['bet']);old=r['high']
 if t=='fold':p['fold']=True;msg='Ну да, ну да, пошёл я…'
 elif t=='check':assert due==0,'Нужно уравнять ставку';msg='Капибара сохраняет спокойствие'
 elif t=='call':assert due>0,'Ставки нет';pay(p,due);msg='Ну давай, удиви меня'
 elif t in ('raise','allin'):
  target=p['bet']+p['stack'] if t=='allin' else a.get('amount');assert type(target)==int and p['bet']<target<=p['bet']+p['stack'],'Неверная сумма'
  if target<=old:assert t=='allin','Слишком мало';pay(p,target-p['bet'])
  else:
   assert any(j!=i for j in active(r)),'Некому отвечать на повышение';assert i not in r['acted'] or old-r['acted'][i]>=r['minraise'],'Повышение не открыто';delta=target-old;assert delta>=r['minraise'] or target==p['bet']+p['stack'],'Минимальное повышение: '+str(old+r['minraise']);pay(p,target-p['bet']);r['high']=target
   if delta>=r['minraise']:r['minraise']=delta;r['acted']={}
   r['pending']= [j for j in active(r) if j!=i and r['p'][j]['bet']<target]
  msg='ЕБАТЬ ТЫ ЛУДИК' if t=='allin' else 'Олигарх за столом обнаружен'
 else:raise ValueError('Неизвестное действие')
 r['acted'][i]=r['high'];r['pending']=[j for j in r['pending'] if j!=i];r['message']=p['name']+': '+msg;advance(r,i)
def view(r,token):
 i=next((i for i,p in enumerate(r['p']) if p['token']==token),-1);assert i>=0,'Войди за стол';return {**{k:r[k] for k in ('stage','board','turn','dealer','high','minraise','message')},'you':i,'pot':sum(p['total'] for p in r['p']),'p':[{**{k:p[k] for k in ('name','stack','bet','fold')},'cards':p['cards'] if j==i or (r.get('show') and not p['fold']) else []} for j,p in enumerate(r['p'])]}
class Handler(BaseHTTPRequestHandler):
 def sendj(self,obj,status=200):
  b=json.dumps(obj,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.path.split('?')[0]=='/':
   b=(Path(__file__).parent/'public/index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
  else:self.send_error(404)
 def do_POST(self):
  try:
   assert self.path=='/api','Неверный адрес';n=int(self.headers.get('Content-Length',0));assert 0<n<8192,'Неверный запрос';a=json.loads(self.rfile.read(n));op=a['op'];code=str(a.get('code','')).upper();token=a.get('token')
   with lock:
    if op=='create':
     code=secrets.token_hex(4).upper();rooms[code]={'p':[],'stage':'lobby','board':[],'turn':None,'dealer':-1,'high':0,'minraise':20,'message':'Ждём игроков'}
    assert code in rooms,'Стол не найден';r=rooms[code]
    if op in ('create','join'):
     assert r['stage'] in ('lobby','done') and len(r['p'])<8,'Стол занят или идёт раздача';name=str(a.get('name','')).strip()[:24];assert name,'Введи ник';token=secrets.token_urlsafe(24);r['p'].append(dict(token=token,name=name,stack=2000,bet=0,total=0,fold=True,cards=[]))
    elif op=='act':
     i=next((i for i,p in enumerate(r['p']) if p['token']==token),-1);assert i>=0,'Нет доступа';action(r,i,a)
    else:assert op=='state','Неверный запрос'
    self.sendj(dict(code=code,token=token,**view(r,token)))
  except (AssertionError,ValueError,KeyError,TypeError) as e:self.sendj({'error':str(e) or 'Недопустимое действие'},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
