import base64,io,os
from PIL import Image
for f in ("notepad","closed","open","micoff"):
    if os.path.exists(f"shots/{f}.png"):
        i=Image.open(f"shots/{f}.png").convert("RGB");b=io.BytesIO();i.save(b,"JPEG",quality=60);s=base64.b64encode(b.getvalue()).decode()
        for k in range(0,len(s),3000): print("IMG",f,s[k:k+3000])
