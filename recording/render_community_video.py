from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import csv, subprocess, tempfile
root=Path('recording/output'); rows=[]
with Path('recording/voice.tsv').open(encoding='utf-8-sig') as f:
    for row in csv.reader(f,delimiter='\t'):
        if len(row)==3: rows.append((row[0],int(row[1]),row[2]))
font_path=Path('C:/Windows/Fonts/arial.ttf')
font=ImageFont.truetype(str(font_path),31)
for i,(name,seconds,words) in enumerate(rows):
    src=root/f'{name}.jpg'
    if not src.exists(): raise SystemExit(f'Missing screenshot: {src}')
    im=Image.open(src).convert('RGB').resize((1920,1080))
    draw=ImageDraw.Draw(im,'RGBA')
    draw.rounded_rectangle((68,820,1852,1015),radius=22,fill=(12,39,32,225))
    # break caption into readable lines
    parts=[]; line=''
    for word in words.split():
        trial=(line+' '+word).strip()
        if draw.textbbox((0,0),trial,font=font)[2] > 1680 and line:
            parts.append(line); line=word
        else: line=trial
    if line: parts.append(line)
    y=850
    for part in parts[:3]:
        draw.text((105,y),part,font=font,fill=(255,255,255,255)); y+=48
    im.save(root/f'community-frame-{i:02d}.jpg',quality=92)
concat=root/'community-frames.txt'
with concat.open('w',encoding='utf-8') as f:
    for i,(_,seconds,_) in enumerate(rows):
        f.write(f"file 'community-frame-{i:02d}.jpg'\nduration {seconds}\n")
    f.write(f"file 'community-frame-{len(rows)-1:02d}.jpg'\n")
result=subprocess.run(['ffmpeg','-nostdin','-y','-loglevel','error','-f','concat','-safe','0','-i',str(concat),'-fps_mode','vfr','-c:v','libx264','-threads','4','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(root/'VAAYA-community.mp4')],check=False)
if result.returncode: raise SystemExit(result.returncode)
probe=subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration,size','-of','default=noprint_wrappers=1',str(root/'VAAYA-community.mp4')],text=True)
print(probe)

