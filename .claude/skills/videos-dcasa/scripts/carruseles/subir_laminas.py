import re,sys,json,base64,glob,time,subprocess,os
# Sube las láminas con los enlaces «carr · cNN_MM» (y «carr · web») pedidos con subir_a_galeria.
AQ=os.environ.get('DCASA_VIDEO_TRABAJO','./trabajo_video')+'/carruseles'
pat=re.compile(r'https://calendario\.juancitoads\.com/api/subir/([A-Za-z0-9_\-]+)\.([A-Za-z0-9_\-]+)')
links={}
for f in glob.glob('/root/.claude/projects/-home-user-D-Casa-new-word/*.jsonl'):
    for m in pat.finditer(open(f,errors='ignore').read()):
        p=m.group(1); p+='='*(-len(p)%4)
        try: d=json.loads(base64.urlsafe_b64decode(p))
        except Exception: continue
        if d.get('e',0)/1000 < time.time(): continue
        if not d['t'].startswith('carr · '): continue
        links[d['t'].split('·')[1].strip()]=(m.group(0),d['id'])
idsf=AQ+'/ids.json'
ids=json.load(open(idsf)) if os.path.exists(idsf) else {}
for k,(url,gid) in sorted(links.items()):
    if k in ids: continue
    f=AQ+'/out/c01/05.jpg' if k=='web' else AQ+f'/out/{k[:3]}/{k[4:]}.jpg'
    r=subprocess.run(['curl','-sS','-o','/dev/null','-w','%{http_code}','-T',f,url],capture_output=True,text=True)
    print(k,r.stdout,r.stderr.strip())
    if r.stdout in('200','201'): ids[k]=gid
json.dump(ids,open(idsf,'w'),indent=1)
print('total',len(ids))
