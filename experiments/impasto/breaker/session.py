from easel import *
session=sys.argv[1]
if session=="-":e=Bay()
else:
    e=Bay()
    e.p.close()
    e.p=Impasto.load(output/(session+"-journal.json"))
    e.n=sum(step["op"]=="stroke" for step in e.p._actions)
v=None
def take():
    global e,v
    if not v: raise ValueError("no proof")
    e.p.close();e,v=v,None
    mark_time("adopt",e.n)
def printout(name):
    e.show(name,save=True)
def draw(name,parts,keep=False,view=None,**kw):
    global e,v
    if v:v.p.close()
    v=e.fork()
    v.apply(parts,**kw)
    v.show(name,box=view,save=True)
    if keep:take()
def image(name,**kw):v.show(name,**kw)
def close():
    if v:v.p.close()
    e.p.close();raise SystemExit
mark_time("READY",e.n)
for action in sys.stdin:
    try:exec(action,globals())
    except Exception:
        import traceback
        traceback.print_exc()
    print('Done.',flush=True)
