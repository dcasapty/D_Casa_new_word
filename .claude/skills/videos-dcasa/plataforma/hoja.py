import sys
from PIL import Image
out=sys.argv[1]; files=sys.argv[2:]
ims=[Image.open(f).convert('RGB') for f in files]
h=1000
ims=[im.resize((int(im.width*h/im.height),h)) for im in ims]
W=sum(i.width for i in ims)+10*(len(ims)-1)
s=Image.new('RGB',(W,h),'white'); x=0
for im in ims: s.paste(im,(x,0)); x+=im.width+10
s.save(out,quality=82); print(s.size)
