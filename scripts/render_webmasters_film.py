#!/usr/bin/env python3
"""Render a deterministic 20-second 4:5 Webmasters motion film.

Inputs: the two original MP4 plates and all matching JPEG flyers under
frontend/public/webmasters. Output: H.264/AAC MP4, 1080x1350, 30 fps.
"""
from __future__ import annotations
import argparse, hashlib, json, math, subprocess, tempfile, wave
from pathlib import Path
import cv2
import numpy as np
from scipy.signal import butter, sosfiltfilt

FPS, DURATION, WIDTH, HEIGHT, SAMPLE_RATE = 30, 20.0, 1080, 1350, 48000
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ASSETS = ROOT / "frontend" / "public" / "webmasters"
VIDEO_NAMES = ("0_Abstract_Background_1280x720 (1).mp4", "0_Graph_Line_1280x720.mp4")
IMAGE_PREFIX = "WhatsApp Image 2026-12-10 at 10.13.15"

def smoothstep(start, end, value):
    if end <= start:
        return float(value >= end)
    p = float(np.clip((value-start)/(end-start), 0.0, 1.0))
    return p*p*(3.0-2.0*p)

def ease_in_out(value):
    value=float(np.clip(value,0.0,1.0))
    return 4.0*value**3 if value < .5 else 1.0-((-2.0*value+2.0)**3)/2.0

def discover_assets(directory: Path):
    if not directory.is_dir():
        raise FileNotFoundError(f"Asset directory does not exist: {directory}")
    videos=[directory/name for name in VIDEO_NAMES]
    missing=[str(path) for path in videos if not path.is_file()]
    if missing:
        raise FileNotFoundError("Required background video(s) missing: "+", ".join(missing))
    flyers=sorted(
        (path for path in directory.glob(f"{IMAGE_PREFIX}*.jpeg") if path.is_file()),
        key=lambda path:(path.name != f"{IMAGE_PREFIX}.jpeg",path.name)
    )
    if not flyers:
        raise FileNotFoundError(f"No JPEG flyers found in {directory}")
    return flyers,videos

def load_flyers(paths):
    images=[]
    for path in paths:
        image=cv2.imread(str(path),cv2.IMREAD_COLOR)
        if image is None or image.size==0:
            raise ValueError(f"Cannot decode flyer image: {path.name}")
        images.append(image)
    return images

def open_videos(paths):
    captures=tuple(cv2.VideoCapture(str(path)) for path in paths)
    if not all(capture.isOpened() for capture in captures):
        for capture in captures: capture.release()
        raise RuntimeError("Could not open both source MP4 files.")
    return captures

def read_video_frame(capture,seconds):
    count,fps=capture.get(cv2.CAP_PROP_FRAME_COUNT),capture.get(cv2.CAP_PROP_FPS)
    duration=count/fps if count>0 and fps>0 else 0.0
    if duration:
        seconds=min(max(seconds,0.0),max(0.0,duration-2.0/max(fps,1.0)))
    capture.set(cv2.CAP_PROP_POS_MSEC,seconds*1000.0)
    ok,frame=capture.read()
    if not ok or frame is None:
        capture.set(cv2.CAP_PROP_POS_FRAMES,0)
        ok,frame=capture.read()
    if not ok or frame is None:
        raise RuntimeError("Failed to decode a background video frame.")
    return frame

def cover(image,width,height,crop_x=.5,crop_y=.5):
    source_h,source_w=image.shape[:2]
    scale=max(width/source_w,height/source_h)
    resized_w,resized_h=max(width,round(source_w*scale)),max(height,round(source_h*scale))
    resized=cv2.resize(image,(resized_w,resized_h),interpolation=cv2.INTER_CUBIC if scale>1 else cv2.INTER_AREA)
    left=int(np.clip(crop_x,0,1)*(resized_w-width))
    top=int(np.clip(crop_y,0,1)*(resized_h-height))
    return resized[top:top+height,left:left+width].copy()

def grade_background(image,time_s,plate):
    graded=image.astype(np.float32)
    height,width=graded.shape[:2]
    yy,xx=np.mgrid[:height,:width].astype(np.float32)
    nx=(xx-width*.5)/(width*.75); ny=(yy-height*.5)/(height*.8)
    vignette=np.clip(1-.19*(nx*nx+ny*ny),.68,1)
    pulse=.98+.02*math.sin(time_s*math.tau*1.4+plate)
    graded*= (vignette*pulse)[:,:,None]
    graded[:,:,0]*=1.06; graded[:,:,1]*=1.015; graded[:,:,2]*=.97
    return np.clip(graded,0,255).astype(np.uint8)

def alpha_composite(destination,source,alpha,x,y,opacity=1.0):
    source_h,source_w=source.shape[:2]; dest_h,dest_w=destination.shape[:2]
    x0,y0=max(0,x),max(0,y); x1,y1=min(dest_w,x+source_w),min(dest_h,y+source_h)
    if x0>=x1 or y0>=y1: return
    sx,sy=x0-x,y0-y; width,height=x1-x0,y1-y0
    color=source[sy:sy+height,sx:sx+width].astype(np.float32)
    matte=alpha[sy:sy+height,sx:sx+width,None]*float(np.clip(opacity,0,1))
    base=destination[y0:y1,x0:x1].astype(np.float32)
    destination[y0:y1,x0:x1]=np.clip(base*(1-matte)+color*matte,0,255).astype(np.uint8)

def flyer_layer(image,scale,angle,time_s):
    source_h,source_w=image.shape[:2]
    target_w=int(WIDTH*.55); target_h=int(target_w*1.25)
    fit=min(target_w/source_w,target_h/source_h)
    resized_w,resized_h=max(1,round(source_w*fit)),max(1,round(source_h*fit))
    fitted=cv2.resize(image,(resized_w,resized_h),interpolation=cv2.INTER_AREA if fit<1 else cv2.INTER_CUBIC)
    layer=np.zeros((target_h+6,target_w+6,4),np.uint8)
    left=(target_w-resized_w)//2+3; top=(target_h-resized_h)//2+3
    layer[top:top+resized_h,left:left+resized_w,:3]=fitted
    layer[top:top+resized_h,left:left+resized_w,3]=255
    layer[:3,:,3]=190; layer[-3:,:,3]=190; layer[:,:3,3]=190; layer[:,-3:,3]=190
    layer_h,layer_w=layer.shape[:2]
    transform=cv2.getRotationMatrix2D((layer_w*.5,layer_h*.5),angle,scale)
    transform[0,2]+=2*math.sin(time_s*2.3); transform[1,2]+=2*math.cos(time_s*1.7)
    transformed=cv2.warpAffine(layer,transform,(layer_w,layer_h),flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,borderValue=(0,0,0,0))
    return transformed[:,:,:3],transformed[:,:,3].astype(np.float32)/255

def draw_flyer(frame,image,time_s,local_t,index,hero=False):
    if hero:
        scale=.96+.035*math.sin(local_t*2.1+index)
        angle=5*math.sin(local_t*2.5+index*.4)
        centre_x=WIDTH*(.5+.065*math.sin(local_t*math.tau*.8+index))
        centre_y=HEIGHT*(.5+.018*math.sin(local_t*1.6))
        opacity=smoothstep(0,.22,local_t)*(1-smoothstep(.75,1,local_t))
    else:
        scale=.63+.14*(.5+.5*math.sin(local_t*math.tau+index))
        angle=13*math.sin(local_t*math.tau+index)
        orbit=local_t*math.tau*.52+index*math.tau/5
        centre_x=WIDTH*.5+math.cos(orbit)*WIDTH*.30
        centre_y=HEIGHT*.5+math.sin(orbit)*HEIGHT*.19
        opacity=smoothstep(0,.2,local_t)*(1-smoothstep(.8,1,local_t))
    if opacity<=.003: return
    card,matte=flyer_layer(image,scale,angle,time_s)
    card_h,card_w=matte.shape; x=int(centre_x-card_w/2); y=int(centre_y-card_h/2)
    shadow=cv2.GaussianBlur(matte,(0,0),18)*(.5*opacity)
    alpha_composite(frame,np.zeros_like(card),shadow,x+12,y+18)
    alpha_composite(frame,card,matte,x,y,opacity)

def lens_warp(frame,time_s,amount=.8):
    height,width=frame.shape[:2]
    yy,xx=np.indices((height,width),dtype=np.float32)
    nx=(xx-(width-1)*.5)/(width*.5); ny=(yy-(height-1)*.5)/(height*.5)
    radius=np.sqrt(nx*nx+ny*ny); edge=np.clip((radius-.58)/.42,0,1)**2
    warp=1+.04*amount*edge
    map_x=(nx/warp*(width*.5)+(width-1)*.5).astype(np.float32)
    map_y=(ny/warp*(height*.5)+(height-1)*.5).astype(np.float32)
    shift=(1+1.8*amount)*edge*math.sin(time_s*2.1)
    blue=cv2.remap(frame[:,:,0],map_x+shift,map_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    green=cv2.remap(frame[:,:,1],map_x,map_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    red=cv2.remap(frame[:,:,2],map_x-shift,map_y,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    return cv2.merge((blue,green,red))

def render_frame(time_s,captures,flyers):
    segment=min(3,int(time_s/5)); local=time_s-segment*5; plate=segment%2
    base=cover(read_video_frame(captures[plate],local*.88),WIDTH,HEIGHT,
        .5+.07*math.sin(time_s*.38),.5+.06*math.cos(time_s*.29))
    frame=grade_background(base,time_s,plate)
    # Crossfade source plates across each 5-second edit point.
    for cut in (5.,10.,15.):
        if cut-.32<=time_s<=cut+.32:
            other=cover(read_video_frame(captures[1-plate],max(0,time_s-cut)*.88),WIDTH,HEIGHT,.5,.5)
            other=grade_background(other,time_s,1-plate)
            mix=ease_in_out((time_s-(cut-.32))/.64)
            frame=cv2.addWeighted(frame,1-mix,other,mix,0)
    scan=frame.copy()
    for y in range(int(time_s*110)%34,HEIGHT,34):
        cv2.line(scan,(0,y),(WIDTH,y),(220,232,248),1,cv2.LINE_AA)
    cv2.addWeighted(scan,.12,frame,.88,0,frame)
    count=len(flyers)
    if time_s<4.4:
        slot=min(2,int(time_s/1.47)); local_t=(time_s-slot*1.47)/1.47
        draw_flyer(frame,flyers[(slot*2)%count],time_s,local_t,slot,True)
        draw_flyer(frame,flyers[(slot*2+1)%count],time_s,local_t,slot+1)
    elif time_s<9.6:
        cycle=(time_s-4.4)/5.2
        for index,image in enumerate(flyers[:5]):
            draw_flyer(frame,image,time_s,(cycle+index/5)%1,index)
        hero=int((time_s-4.4)/1.3)%count
        draw_flyer(frame,flyers[hero],time_s,((time_s-4.4)%1.3)/1.3,hero,True)
    elif time_s<15.2:
        cycle=(time_s-9.6)/5.6
        for index,image in enumerate(flyers):
            draw_flyer(frame,image,time_s,(cycle*.82+index*.137)%1,index)
        if 11<time_s<14.5:
            hero=int((time_s-11)/.7)%count
            draw_flyer(frame,flyers[hero],time_s,((time_s-11)%.7)/.7,hero,True)
    else:
        finale=(time_s-15.2)/4.8
        order=list(range(count)); order=order[::2]+order[1::2]
        for stagger,index in enumerate(order):
            opacity=smoothstep(stagger*.055,stagger*.055+.55,finale)*(1-smoothstep(.78,1,finale))
            if opacity>.01:
                draw_flyer(frame,flyers[index],time_s+stagger*.02,opacity,index)
        if finale<.83:
            hero=int(finale*10)%count
            draw_flyer(frame,flyers[hero],time_s,(finale*10)%1,hero,True)
    for cut in (5.,10.,15.):
        pulse=math.exp(-((time_s-cut)/.22)**2)
        if pulse>.005:
            y=int(HEIGHT*.5+math.sin(time_s*9)*HEIGHT*.11)
            band=int(HEIGHT*(.006+.08*pulse))
            cv2.rectangle(frame,(0,max(0,y-band)),(WIDTH,min(HEIGHT-1,y+band)),(235,246,255),-1)
    frame=lens_warp(frame,time_s,.72+.2*math.sin(time_s*.85))
    fade=1-smoothstep(19.25,20,time_s)
    if fade<1: frame=np.clip(frame.astype(np.float32)*fade,0,255).astype(np.uint8)
    return frame

def limit_audio(audio,peak=.92):
    maximum=float(np.max(np.abs(audio))) if audio.size else 0
    return audio if maximum<=peak else np.tanh(audio/maximum*1.7)/math.tanh(1.7)*peak

def synthesize_score(path:Path):
    samples=int(SAMPLE_RATE*DURATION); timeline=np.arange(samples,dtype=np.float64)/SAMPLE_RATE
    rng=np.random.default_rng(20261210); audio=np.zeros(samples,dtype=np.float64); beat=60/94
    for index in range(int(DURATION/beat)+1):
        start=int(index*beat*SAMPLE_RATE); end=min(samples,start+int(.46*SAMPLE_RATE))
        if end<=start: continue
        local=np.arange(end-start)/SAMPLE_RATE
        frequency=51+30*np.exp(-local*9); phase=2*np.pi*np.cumsum(frequency)/SAMPLE_RATE
        envelope=np.exp(-local*7.4)*(1-np.exp(-local*90))
        audio[start:end]+=.28*(1 if index%4 in (0,2) else .66)*np.sin(phase)*envelope
    notes=np.array([0,3,7,10,12,15,19,22]); sixteenth=beat/4
    for step in range(int(DURATION/sixteenth)):
        start=int(step*sixteenth*SAMPLE_RATE); end=min(samples,start+int(.19*SAMPLE_RATE))
        if end<=start: continue
        local=np.arange(end-start)/SAMPLE_RATE
        frequency=110*2**(int(notes[(step*3+step//7)%8])/12)
        envelope=np.exp(-local*(13 if step%4 else 8))
        audio[start:end]+=.048*(np.sin(2*np.pi*frequency*local)+.22*np.sin(2*np.pi*frequency*2.006*local))*envelope
    for hit in range(int(DURATION/(beat*2))+1):
        start=int((hit*beat*2+.035)*SAMPLE_RATE); end=min(samples,start+int(.7*SAMPLE_RATE))
        if end<=start: continue
        local=np.arange(end-start)/SAMPLE_RATE; frequency=880*(1 if hit%2==0 else 1.25)
        tone=np.sin(2*np.pi*frequency*local)+.38*np.sin(2*np.pi*frequency*2.71*local)
        audio[start:end]+=.07*tone*np.exp(-local*5.6)
    noise=rng.normal(0,1,samples)
    low=sosfiltfilt(butter(4,520,fs=SAMPLE_RATE,btype="lowpass",output="sos"),noise)
    high=sosfiltfilt(butter(4,2600,fs=SAMPLE_RATE,btype="highpass",output="sos"),noise)
    sweep=np.zeros(samples)
    for start_s,end_s in ((.3,2.2),(4.35,5.35),(9.35,10.45),(14.35,15.5),(17.5,19.5)):
        start,end=int(start_s*SAMPLE_RATE),int(end_s*SAMPLE_RATE)
        u=np.linspace(0,1,end-start,endpoint=False); sweep[start:end]+=np.sin(np.pi*u)**2
    audio+=.035*high*sweep+.014*low*np.clip(sweep*.75,0,1)
    for start_s in np.arange(.2,DURATION,.125):
        start=int(start_s*SAMPLE_RATE); end=min(samples,start+int(.028*SAMPLE_RATE))
        local=np.arange(end-start)/SAMPLE_RATE
        audio[start:end]+=.015*rng.normal(0,1,end-start)*np.exp(-local*100)
    for start_s in (5.,10.,15.):
        start=int(start_s*SAMPLE_RATE); end=min(samples,start+int(.75*SAMPLE_RATE))
        local=np.arange(end-start)/SAMPLE_RATE
        frequency=62-24*local/.75; phase=2*np.pi*np.cumsum(frequency)/SAMPLE_RATE
        envelope=np.exp(-local*4.8)
        audio[start:end]+=.22*(np.sin(phase)+.4*np.sin(phase*.5))*envelope
    start=int(17.2*SAMPLE_RATE); riser_noise=rng.normal(0,1,samples-start)
    riser=sosfiltfilt(butter(3,[500,9000],fs=SAMPLE_RATE,btype="bandpass",output="sos"),riser_noise)
    audio[start:]+=.04*riser*np.linspace(0,1,len(riser))**1.8
    master=np.ones(samples); fade_in=int(.08*SAMPLE_RATE); master[:fade_in]=np.linspace(0,1,fade_in)
    fade_out=int(19.45*SAMPLE_RATE); master[fade_out:]*=np.linspace(1,0,samples-fade_out)
    pcm=(np.clip(limit_audio(audio*master),-1,1)*32767).astype("<i2")
    with wave.open(str(path),"wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(SAMPLE_RATE); wav.writeframes(pcm.tobytes())

def sha256(path:Path):
    digest=hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()

def render(assets:Path,output:Path):
    flyer_paths,video_paths=discover_assets(assets); flyers=load_flyers(flyer_paths)
    captures=open_videos(video_paths); output.parent.mkdir(parents=True,exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="webmasters-film-") as directory:
            audio_path=Path(directory)/"original-electronic-score.wav"; synthesize_score(audio_path)
            command=["ffmpeg","-hide_banner","-loglevel","error","-y",
                "-f","rawvideo","-pix_fmt","bgr24","-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS),"-i","-",
                "-i",str(audio_path),"-map","0:v:0","-map","1:a:0","-t",str(DURATION),
                "-c:v","libx264","-preset","slow","-crf","16","-profile:v","high","-pix_fmt","yuv420p",
                "-r",str(FPS),"-vsync","cfr","-c:a","aac","-b:a","256k","-ar",str(SAMPLE_RATE),
                "-movflags","+faststart",str(output)]
            process=subprocess.Popen(command,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                for index in range(int(DURATION*FPS)):
                    frame=render_frame(index/FPS,captures,flyers)
                    if frame.shape!=(HEIGHT,WIDTH,3):
                        raise RuntimeError(f"Unexpected frame size at {index}: {frame.shape}")
                    assert process.stdin is not None
                    process.stdin.write(frame.tobytes())
                assert process.stdin is not None
                process.stdin.close()
                error=process.stderr.read().decode("utf8","replace") if process.stderr else ""
                code=process.wait()
                if code: raise RuntimeError(f"FFmpeg exited with {code}: {error[-2500:]}")
            except Exception:
                if process.poll() is None: process.kill(); process.wait()
                raise
    finally:
        for capture in captures: capture.release()
    probe=json.loads(subprocess.run(["ffprobe","-v","error","-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height,sample_rate,avg_frame_rate",
        "-of","json",str(output)],check=True,capture_output=True,text=True).stdout)
    video=next((stream for stream in probe["streams"] if stream["codec_type"]=="video"),None)
    audio=next((stream for stream in probe["streams"] if stream["codec_type"]=="audio"),None)
    if not video or not audio: raise RuntimeError("Output validation failed: audio/video stream missing.")
    if (video.get("width"),video.get("height"))!=(WIDTH,HEIGHT): raise RuntimeError("Output validation failed: incorrect 4:5 resolution.")
    if abs(float(probe["format"]["duration"])-DURATION)>.08: raise RuntimeError("Output validation failed: duration is not 20 seconds.")
    if video.get("codec_name")!="h264" or audio.get("codec_name")!="aac": raise RuntimeError("Output validation failed: codec mismatch.")
    return {"file":str(output),"sha256":sha256(output),"duration_seconds":float(probe["format"]["duration"]),
        "size_bytes":int(probe["format"]["size"]),"width":WIDTH,"height":HEIGHT,"aspect_ratio":"4:5","fps":FPS,
        "video_codec":video["codec_name"],"audio_codec":audio["codec_name"],"audio_sample_rate":audio.get("sample_rate"),
        "flyer_count":len(flyers),"flyers":[p.name for p in flyer_paths],"background_videos":[p.name for p in video_paths]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets",type=Path,default=DEFAULT_ASSETS)
    parser.add_argument("--out",type=Path,default=ROOT/"output"/"webmasters-motion-20s-4x5.mp4")
    parser.add_argument("--manifest",type=Path,default=None)
    args=parser.parse_args(); report=render(args.assets,args.out)
    content=json.dumps(report,ensure_ascii=False,indent=2); print(content)
    if args.manifest:
        args.manifest.parent.mkdir(parents=True,exist_ok=True)
        args.manifest.write_text(content+"\n",encoding="utf-8")
if __name__=="__main__": main()
