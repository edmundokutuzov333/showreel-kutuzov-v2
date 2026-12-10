#!/usr/bin/env python3
"""20-second 4:5 Webmasters motion film renderer.

Reads the original video plates and JPEG artwork from frontend/public/webmasters.
Requires Python 3.10+, numpy, opencv-python, scipy and FFmpeg (libx264/AAC).
"""
from __future__ import annotations
import argparse, hashlib, json, math, subprocess, tempfile, wave
from pathlib import Path
from typing import Sequence
import cv2
import numpy as np
from scipy.signal import butter, sosfiltfilt

FPS, DURATION, WIDTH, HEIGHT, SR = 30, 20.0, 1080, 1350, 48000
ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "frontend" / "public" / "webmasters"
VIDEO_NAMES = ("0_Abstract_Background_1280x720 (1).mp4", "0_Graph_Line_1280x720.mp4")
IMAGE_PREFIX = "WhatsApp Image 2026-12-10 at 10.13.15"

def smoothstep(a: float, b: float, x: float) -> float:
    p = float(np.clip((x-a)/(b-a),0,1)) if b>a else float(x>=b)
    return p*p*(3-2*p)

def ease_in_out(x: float) -> float:
    x=float(np.clip(x,0,1))
    return 4*x**3 if x<.5 else 1-((-2*x+2)**3)/2

def discover_assets(folder: Path):
    videos=[folder/n for n in VIDEO_NAMES]
    missing=[str(p) for p in videos if not p.is_file()]
    if missing: raise FileNotFoundError("Vídeos obrigatórios em falta: "+", ".join(missing))
    flyers=sorted(folder.glob(f"{IMAGE_PREFIX}*.jpeg"),key=lambda p:(p.name != f"{IMAGE_PREFIX}.jpeg",p.name))
    flyers=[p for p in flyers if p.is_file()]
    if not flyers: raise FileNotFoundError(f"Nenhum flyer JPEG encontrado em {folder}")
    return flyers,videos

def load_flyers(paths: Sequence[Path]):
    result=[]
    for p in paths:
        im=cv2.imread(str(p),cv2.IMREAD_COLOR)
        if im is None or im.size==0: raise ValueError(f"Flyer inválido: {p.name}")
        result.append((p,im))
    return result

def frame_at(cap, seconds):
    count,fps=cap.get(cv2.CAP_PROP_FRAME_COUNT),cap.get(cv2.CAP_PROP_FPS)
    duration=count/fps if count>0 and fps>0 else 0
    if duration: seconds=min(max(seconds,0),max(0,duration-2/max(fps,1)))
    cap.set(cv2.CAP_PROP_POS_MSEC,seconds*1000)
    ok,im=cap.read()
    if not ok or im is None:
        cap.set(cv2.CAP_PROP_POS_FRAMES,0); ok,im=cap.read()
    if not ok or im is None: raise RuntimeError("Falha a descodificar vídeo de fundo.")
    return im

def cover(im,w,h,cx=.5,cy=.5):
    ih,iw=im.shape[:2]; scale=max(w/iw,h/ih)
    nw,nh=max(w,round(iw*scale)),max(h,round(ih*scale))
    im=cv2.resize(im,(nw,nh),interpolation=cv2.INTER_CUBIC if scale>1 else cv2.INTER_AREA)
    x=int(np.clip(cx,0,1)*max(0,nw-w)); y=int(np.clip(cy,0,1)*max(0,nh-h))
    return im[y:y+h,x:x+w].copy()

def grade(im,t,plate):
    a=im.astype(np.float32); h,w=a.shape[:2]
    yy,xx=np.mgrid[:h,:w].astype(np.float32)
    vignette=np.clip(1-.19*(((xx-w/2)/(w*.75))**2+((yy-h/2)/(h*.8))**2),.68,1)
    a*= (vignette*(.98+.02*math.sin(t*math.tau*1.4+plate)))[:,:,None]
    a[:,:,0]*=1.06; a[:,:,1]*=1.015; a[:,:,2]*=.97
    return np.clip(a,0,255).astype(np.uint8)

def composite(dst,src,alpha,x,y,opacity=1):
    sh,sw=src.shape[:2]; dh,dw=dst.shape[:2]
    x0,y0,x1,y1=max(0,x),max(0,y),min(dw,x+sw),min(dh,y+sh)
    if x0>=x1 or y0>=y1:return
    sx,sy=x0-x,y0-y
    c=src[sy:sy+y1-y0,sx:sx+x1-x0].astype(np.float32)
    a=alpha[sy:sy+y1-y0,sx:sx+x1-x0,None]*float(np.clip(opacity,0,1))
    base=dst[y0:y1,x0:x1].astype(np.float32)
    dst[y0:y1,x0:x1]=np.clip(base*(1-a)+c*a,0,255).astype(np.uint8)

def flyer_rgba(im,scale,angle,t):
    h,w=im.shape[:2]; tw=int(WIDTH*.55); th=int(tw*1.25)
    factor=min(tw/w,th/h); rw,rh=max(1,round(w*factor)),max(1,round(h*factor))
    fitted=cv2.resize(im,(rw,rh),interpolation=cv2.INTER_AREA if factor<1 else cv2.INTER_CUBIC)
    layer=np.zeros((th+6,tw+6,4),np.uint8)
    ox=(tw-rw)//2+3; oy=(th-rh)//2+3
    layer[oy:oy+rh,ox:ox+rw,:3]=fitted; layer[oy:oy+rh,ox:ox+rw,3]=255
    layer[:3,:,3]=190; layer[-3:,:,3]=190; layer[:,:3,3]=190; layer[:,-3:,3]=190
    lh,lw=layer.shape[:2]
    m=cv2.getRotationMatrix2D((lw/2,lh/2),angle,scale)
    m[0,2]+=2*math.sin(t*2.3); m[1,2]+=2*math.cos(t*1.7)
    out=cv2.warpAffine(layer,m,(lw,lh),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT,borderValue=(0,0,0,0))
    return out[:,:,:3],out[:,:,3].astype(np.float32)/255

def draw_flyer(dst,im,t,local,index,hero=False):
    scale=(.96+.035*math.sin(local*2.1+index)) if hero else (.63+.14*(.5+.5*math.sin(local*math.tau+index)))
    ang=(5*math.sin(local*2.5+index*.4)) if hero else (13*math.sin(local*math.tau+index))
    if hero:
        cx=WIDTH*(.5+.065*math.sin(local*math.tau*.8+index)); cy=HEIGHT*(.5+.018*math.sin(local*1.6))
        opacity=smoothstep(0,.22,local)*(1-smoothstep(.75,1,local))
    else:
        a=local*math.tau*.52+index*math.tau/5
        cx=WIDTH*.5+math.cos(a)*WIDTH*.30; cy=HEIGHT*.5+math.sin(a)*HEIGHT*.19
        opacity=smoothstep(0,.2,local)*(1-smoothstep(.8,1,local))
    if opacity<.003:return
    layer,alpha=flyer_rgba(im,scale,ang,t)
    h,w=alpha.shape; x,y=int(cx-w/2),int(cy-h/2)
    shadow=cv2.GaussianBlur(alpha,(0,0),18)*(.5*opacity)
    composite(dst,np.zeros_like(layer),shadow,x+12,y+18)
    composite(dst,layer,alpha,x,y,opacity)

def lens_warp(frame,t,amount=.8):
    h,w=frame.shape[:2]
    yy,xx=np.indices((h,w),dtype=np.float32)
    nx=(xx-(w-1)*.5)/(w*.5); ny=(yy-(h-1)*.5)/(h*.5)
    r=np.sqrt(nx*nx+ny*ny); edge=np.clip((r-.58)/.42,0,1)**2
    warp=1+.04*amount*edge
    mx=(nx/warp*(w*.5)+(w-1)*.5).astype(np.float32)
    my=(ny/warp*(h*.5)+(h-1)*.5).astype(np.float32)
    shift=(1+1.8*amount)*edge*math.sin(t*2.1)
    b=cv2.remap(frame[:,:,0],mx+shift,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    g=cv2.remap(frame[:,:,1],mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    r=cv2.remap(frame[:,:,2],mx-shift,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    return cv2.merge((b,g,r))

def make_frame(t,caps,flyers):
    block=min(3,int(t/5)); local=t-block*5; plate=block%2
    base=cover(frame_at(caps[plate],local*.88),WIDTH,HEIGHT,.5+.07*math.sin(t*.38),.5+.06*math.cos(t*.29))
    frame=grade(base,t,plate)
    # Alternation with pre/post-lap cross dissolve on each 5-second beat.
    for cut in (5.,10.,15.):
        if cut-.32<=t<=cut+.32:
            other=cover(frame_at(caps[1-plate],max(0,t-cut)*.88),WIDTH,HEIGHT,.5,.5)
            other=grade(other,t,1-plate)
            mix=ease_in_out((t-(cut-.32))/.64)
            frame=cv2.addWeighted(frame,1-mix,other,mix,0)
    # Fine animated technical scan lines, kept low contrast over the video plates.
    overlay=frame.copy(); y0=int(t*110)%34
    for y in range(y0,HEIGHT,34): cv2.line(overlay,(0,y),(WIDTH,y),(220,232,248),1,cv2.LINE_AA)
    cv2.addWeighted(overlay,.12,frame,.88,0,frame)
    # Kinetic typography-free flyer choreography.
    if t<4.4:
        slot=min(2,int(t/1.47)); lt=(t-slot*1.47)/1.47
        draw_flyer(frame,flyers[(slot*2)%len(flyers)],t,lt,slot,True)
        draw_flyer(frame,flyers[(slot*2+1)%len(flyers)],t,lt,slot+1,False)
    elif t<9.6:
        cycle=(t-4.4)/5.2
        for i,(_,im) in enumerate(flyers[:5]): draw_flyer(frame,im,t,(cycle+i/5)%1,i,False)
        hero=int((t-4.4)/1.3)%len(flyers)
        draw_flyer(frame,flyers[hero][1],t,((t-4.4)%1.3)/1.3,hero,True)
    elif t<15.2:
        cycle=(t-9.6)/5.6
        for i,(_,im) in enumerate(flyers): draw_flyer(frame,im,t,(cycle*.82+i*.137)%1,i,False)
        if 11<t<14.5:
            hero=int((t-11)/.7)%len(flyers)
            draw_flyer(frame,flyers[hero][1],t,((t-11)%.7)/.7,hero,True)
    else:
        local=(t-15.2)/4.8
        order=list(range(len(flyers))); order=order[::2]+order[1::2]
        for j,i in enumerate(order):
            p=smoothstep(j*.055,j*.055+.55,local)*(1-smoothstep(.78,1,local))
            if p>.01: draw_flyer(frame,flyers[i][1],t+j*.02,p,i,False)
        if local<.83:
            hero=int(local*10)%len(flyers)
            draw_flyer(frame,flyers[hero][1],t,(local*10)%1,hero,True)
    # Thin, bright kinetic slit at scene changes. Not a graphic or title.
    for cut in (5.,10.,15.):
        pulse=math.exp(-((t-cut)/.22)**2)
        if pulse>.005:
            y=int(HEIGHT*.5+math.sin(t*9)*HEIGHT*.11); band=int(HEIGHT*(.006+.08*pulse))
            cv2.rectangle(frame,(0,max(0,y-band)),(WIDTH,min(HEIGHT-1,y+band)),(235,246,255),-1)
            # Blend a short glint back to protect flyer details.
            frame=cv2.addWeighted(frame,.34*pulse,base,1-.34*pulse,0) if pulse>.7 else frame
    frame=lens_warp(frame,t,.72+.2*math.sin(t*.85))
    fade=1-smoothstep(19.25,20,t)
    if fade<1: frame=np.clip(frame.astype(np.float32)*fade,0,255).astype(np.uint8)
    return frame

def limiter(x,peak=.92):
    m=float(np.max(np.abs(x))) if x.size else 0
    return x if m<=peak else np.tanh(x/m*1.7)/math.tanh(1.7)*peak

def synth_score(path: Path):
    n=int(SR*DURATION); t=np.arange(n,dtype=np.float64)/SR
    rng=np.random.default_rng(20261210); audio=np.zeros(n,dtype=np.float64)
    beat=60/94
    for k in range(int(DURATION/beat)+1):
        a=int(k*beat*SR); b=min(n,a+int(.46*SR))
        if b<=a: continue
        u=np.arange(b-a)/SR; f=51+30*np.exp(-u*9)
        phase=2*np.pi*np.cumsum(f)/SR
        env=np.exp(-u*7.4)*(1-np.exp(-u*90))
        audio[a:b]+=.28*(1 if k%4 in (0,2) else .66)*np.sin(phase)*env
    notes=np.array([0,3,7,10,12,15,19,22]); sixteenth=beat/4
    for k in range(int(DURATION/sixteenth)):
        a=int(k*sixteenth*SR); b=min(n,a+int(.19*SR))
        if b<=a:continue
        u=np.arange(b-a)/SR; f=110*2**(int(notes[(k*3+k//7)%8])/12)
        env=np.exp(-u*(13 if k%4 else 8))
        audio[a:b]+=.048*(np.sin(2*np.pi*f*u)+.22*np.sin(2*np.pi*f*2.006*u))*env
    for k in range(int(DURATION/(beat*2))+1):
        a=int((k*beat*2+.035)*SR); b=min(n,a+int(.7*SR))
        if b<=a:continue
        u=np.arange(b-a)/SR; f=880*(1 if k%2==0 else 1.25)
        audio[a:b]+=.07*(np.sin(2*np.pi*f*u)+.38*np.sin(2*np.pi*f*2.71*u))*np.exp(-u*5.6)
    noise=rng.normal(0,1,n)
    low=sosfiltfilt(butter(4,520,fs=SR,btype="lowpass",output="sos"),noise)
    high=sosfiltfilt(butter(4,2600,fs=SR,btype="highpass",output="sos"),noise)
    mask=np.zeros(n)
    for start,end in ((.3,2.2),(4.35,5.35),(9.35,10.45),(14.35,15.5),(17.5,19.5)):
        a,b=int(start*SR),int(end*SR); u=np.linspace(0,1,b-a,endpoint=False); mask[a:b]+=np.sin(np.pi*u)**2
    audio+=.035*high*mask+.014*low*np.clip(mask*.75,0,1)
    for start in np.arange(.2,DURATION,.125):
        a=int(start*SR); b=min(n,a+int(.028*SR)); u=np.arange(b-a)/SR
        audio[a:b]+=.015*rng.normal(0,1,b-a)*np.exp(-u*100)
    for start in (5.,10.,15.):
        a=int(start*SR); b=min(n,a+int(.75*SR)); u=np.arange(b-a)/SR
        phase=2*np.pi*np.cumsum(62-24*u/.75)/SR; env=np.exp(-u*4.8)
        audio[a:b]+=.22*(np.sin(phase)+.4*np.sin(phase*.5))*env
    a=int(17.2*SR); u=t[a:]; riser=sosfiltfilt(butter(3,[500,9000],fs=SR,btype="bandpass",output="sos"),rng.normal(0,1,len(u)))
    audio[a:]+=.04*riser*np.linspace(0,1,len(u))**1.8
    master=np.ones(n); fadein=int(.08*SR); master[:fadein]=np.linspace(0,1,fadein)
    fadeout=int(19.45*SR); master[fadeout:]*=np.linspace(1,0,n-fadeout)
    pcm=(np.clip(limiter(audio*master),-1,1)*32767).astype("<i2")
    with wave.open(str(path),"wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(SR); wav.writeframes(pcm.tobytes())

def render(folder:Path,out:Path):
    flyers_paths,videos=discover_assets(folder); flyers=load_flyers(flyers_paths)
    out.parent.mkdir(parents=True,exist_ok=True)
    caps=(cv2.VideoCapture(str(videos[0])),cv2.VideoCapture(str(videos[1])))
    try:
        if not all(c.isOpened() for c in caps): raise RuntimeError("Não foi possível abrir ambos os vídeos.")
        with tempfile.TemporaryDirectory(prefix="wm-film-") as tmp:
            wav=Path(tmp)/"score.wav"; synth_score(wav)
            cmd=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","bgr24","-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","-","-i",str(wav),"-map","0:v:0","-map","1:a:0","-t",str(DURATION),"-c:v","libx264","-preset","slow","-crf","16","-profile:v","high","-pix_fmt","yuv420p","-r",str(FPS),"-vsync","cfr","-c:a","aac","-b:a","256k","-ar",str(SR),"-movflags","+faststart",str(out)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                for i in range(int(DURATION*FPS)):
                    proc.stdin.write(make_frame(i/FPS,caps,flyers).tobytes())
                proc.stdin.close(); err=proc.stderr.read().decode("utf8","replace"); rc=proc.wait()
                if rc: raise RuntimeError(f"FFmpeg falhou ({rc}): {err[-2500:]}")
            except Exception:
                if proc.poll() is None: proc.kill(); proc.wait()
                raise
    finally:
        for c in caps:c.release()
    probe=json.loads(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,sample_rate","-of","json",str(out)],check=True,capture_output=True,text=True).stdout)
    v=next((s for s in probe["streams"] if s["codec_type"]=="video"),None)
    a=next((s for s in probe["streams"] if s["codec_type"]=="audio"),None)
    if not v or not a or v.get("width")!=WIDTH or v.get("height")!=HEIGHT or abs(float(probe["format"]["duration"])-DURATION)>.08:
        raise RuntimeError("ffprobe reprovou a duração, dimensão ou stream.")
    digest=hashlib.sha256(out.read_bytes()).hexdigest()
    result={"file":str(out),"duration":float(probe["format"]["duration"]),"resolution":f"{WIDTH}x{HEIGHT}","ratio":"4:5","fps":FPS,"video_codec":v["codec_name"],"audio_codec":a["codec_name"],"file_size":int(probe["format"]["size"]),"sha256":digest,"flyer_count":len(flyers),"flyers":[p.name for p in flyers_paths],"background_videos":[p.name for p in videos]}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--assets",type=Path,default=ASSET_DIR)
    p.add_argument("--out",type=Path,default=ROOT/"output"/"webmasters-motion-20s-4x5.mp4")
    p.add_argument("--manifest",type=Path,default=None)
    args=p.parse_args(); report=render(args.assets,args.out)
    if args.manifest:
        args.manifest.parent.mkdir(parents=True,exist_ok=True)
        args.manifest.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
if __name__=="__main__":main()
