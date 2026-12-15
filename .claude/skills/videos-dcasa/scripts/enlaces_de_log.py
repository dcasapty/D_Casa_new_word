import re,sys,json,base64,glob,time
# saca de los registros de la sesión los enlaces de subida aún vigentes, por nombre de pieza
pat=re.compile(r'https://calendario\.juancitoads\.com/api/subir/([A-Za-z0-9_\-]+)\.([A-Za-z0-9_\-]+)')
out={}
for f in glob.glob('/root/.claude/projects/-home-user-D-Casa-new-word/*.jsonl'):
    for m in pat.finditer(open(f,errors='ignore').read()):
        p=m.group(1); p+='='*(-len(p)%4)
        try: d=json.loads(base64.urlsafe_b64decode(p))
        except Exception: continue
        if d.get('e',0)/1000 < time.time(): continue
        nombre=d['t'].split('·')[1].strip().split(' ')[0]
        out[nombre]=m.group(0)
for k in sys.argv[1:]:
    if k in out: print(k, out[k])
    else: print('FALTA',k,file=sys.stderr)
