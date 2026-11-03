from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
root=Path(r"D:\codex\zd-final-uat-evidence-20261103")
files=sorted(p for p in root.glob("*.png") if not p.name.startswith("contact-"))
font=ImageFont.truetype("arial.ttf",18)
for batch_no,start in enumerate(range(0,len(files),8),1):
 batch=files[start:start+8]; cell_w,cell_h=520,330
 sheet=Image.new("RGB",(cell_w*2,cell_h*4),(238,240,244));d=ImageDraw.Draw(sheet)
 for i,p in enumerate(batch):
  im=Image.open(p).convert("RGB"); im.thumbnail((cell_w-16,cell_h-40))
  x=(i%2)*cell_w+8;y=(i//2)*cell_h+28
  d.text((x,5+(i//2)*cell_h),p.name,fill=(20,30,50),font=font)
  sheet.paste(im,(x,y))
 sheet.save(root/f"contact-{batch_no}.jpg",quality=84,optimize=True)
print(f"pngs={len(files)} sheets={(len(files)+7)//8}")
