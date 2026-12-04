import subprocess, re, json, os, sys
from lxml import html
S=os.path.dirname(os.path.abspath(__file__)); IMG=S+'/prodimg'; os.makedirs(IMG,exist_ok=True)
def get(url, out=None):
    cmd=['curl','-s','-L',url]+(['-o',out] if out else [])
    r=subprocess.run(cmd,capture_output=True)
    return r.stdout.decode('utf8','ignore') if not out else None
def listado(url):
    t=html.fromstring(get(url))
    res=[]
    for card in t.xpath('//*[contains(@class,"oe_product_cart")]'):
        a=[x for x in card.xpath('.//a[contains(@href,"/shop/")]/@href') if re.match(r'/shop/[^/?#]+',x) and not re.search(r'cart|category|wishlist',x)]
        if a:
            s=a[0].split('?')[0]
            if s not in res: res.append(s)
    return res
orden=[]
SOLO=os.environ.get('SOLO')
for q in (() if SOLO else ('/shop?search=cama','/shop/page/2?search=cama')):
    orden+= [s for s in listado('https://dcasapty.com'+q) if s not in orden]
extra=sys.argv[1:]  # slugs extra
print(len(orden),'camas en la busqueda', file=sys.stderr)
out=[]
for i,s in enumerate(orden+extra):
    h=get('https://dcasapty.com'+s)
    t=html.fromstring(h)
    name=' '.join(t.xpath('//h1//text()')).strip()
    price=(t.xpath('//*[contains(@class,"oe_price")]//*[contains(@class,"oe_currency_value")]/text()') or t.xpath('//*[contains(@class,"oe_currency_value")]/text()') or [None])[0]
    cats=sorted(set(re.findall(r'/shop/category/([a-z0-9\-]+)',h)))
    tid=int(re.search(r'-(\d+)$',s).group(1))
    imgs=re.findall(r'/web/image/product\.(?:product|image|template)/\d+/image_1920(?:/[^"\' ]*)?',h)
    imgs=list(dict.fromkeys(imgs))
    desc=' '.join(t.xpath('//*[@id="product_details"]//*[contains(@class,"o_not_editable") or @itemprop="description"]//text()')).strip()
    f=f'{IMG}/{tid}.jpg'
    if not os.path.exists(f) and imgs:
        get('https://dcasapty.com'+imgs[0],f)
    out.append({'slug':s,'tid':tid,'name':re.sub(r'\s+',' ',name),'price':price,'cats':cats,'img':f if os.path.exists(f) else None,'imgs':imgs[:4],'extra':s in extra})
    print(i,s,name,price,cats[:3],len(imgs),file=sys.stderr)
json.dump(out,open(S+'/prod_set.json','w'),ensure_ascii=False,indent=1)
