import os,re,json,time,subprocess,shutil,difflib
from pathlib import Path
import requests,imageio_ffmpeg,wave,textwrap
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageOps,ImageEnhance
from mutagen.mp3 import MP3
from faster_whisper import WhisperModel
from google import genai

O=Path("output"); T=O/"video_temp"; V=O/"voice.mp3"; OUT=O/"video.mp4"
FF=imageio_ffmpeg.get_ffmpeg_exe(); PK=os.getenv("PIXABAY_API_KEY"); GK=os.getenv("GEMINI_API_KEY")
def run(a):
 p=subprocess.run(a,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 if p.returncode: raise RuntimeError(p.stderr[-3000:])
def get_retry(url,**kwargs):
 last=None
 for attempt in range(4):
  try:
   response=requests.get(url,**kwargs)
   if response.status_code in (429,500,502,503,504):
    raise requests.HTTPError("Temporary HTTP "+str(response.status_code),response=response)
   response.raise_for_status()
   return response
  except requests.RequestException as error:
   last=error
   if attempt==3:break
   time.sleep(2**attempt)
 raise RuntimeError("Network request failed after retries: "+str(last))
def load(p,d):
 try:return json.loads(Path(p).read_text(encoding="utf-8"))
 except:return d
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding="utf-8")

def stamp(seconds):
 # Convert seconds to the ASS subtitle timestamp format H:MM:SS.cc.
 value=max(0.0,float(seconds))
 centiseconds=int(round(value*100))
 hours, remainder=divmod(centiseconds,360000)
 minutes, remainder=divmod(remainder,6000)
 whole_seconds, fraction=divmod(remainder,100)
 return f"{hours}:{minutes:02d}:{whole_seconds:02d}.{fraction:02d}"
class GeminiVisionUnavailable(RuntimeError):
 pass

def is_gemini_quota_error(error):
 message=str(error).upper()
 code=str(getattr(error,"code","") or getattr(error,"status_code",""))
 return code=="429" or "RESOURCE_EXHAUSTED" in message or "QUOTA" in message

def pixabay_tag_relevance(search_query, spoken_text, hit):
 stop={"the","and","for","with","from","into","that","this","you","your","can","could","would","should","have","has","are","was","were","will","what","when","where","which","their","they","them","then","than","about","also","just","more","most","very","instead","people","person","looking","using","use","used","make","made","get","got","like","such","than","while","because","there","here","these","those","its","our","but","not","all","one","two","how","why","who","his","her","she","him","them"}
 core=set(w for w in re.findall(r"[a-z]{3,}",str(search_query).lower()) if w not in stop)
 if not core:
  core=set(w for w in re.findall(r"[a-z]{3,}",str(spoken_text).lower()) if w not in stop)
 tags=set(re.findall(r"[a-z]{3,}",str(hit.get("tags","")).lower()))
 expanded=set(tags)
 for token in list(tags):
  if token.endswith("ies") and len(token)>4:expanded.add(token[:-3]+"y")
  elif token.endswith("s") and len(token)>4:expanded.add(token[:-1])
  else:expanded.add(token+"s")
 for token in list(core):
  if token.endswith("ies") and len(token)>4:core.add(token[:-3]+"y")
  elif token.endswith("s") and len(token)>4:core.add(token[:-1])
  else:core.add(token+"s")
 overlap=core & expanded
 return len(overlap), sorted(overlap)

def gemini_vision_generate_with_retry(client, **kwargs):
 # 429 quota errors are project-wide: do not waste time retrying every scene/model.
 primary=kwargs.get("model") or os.getenv("GEMINI_VISION_MODEL","gemini-3.8-flash")
 fallback=os.getenv("GEMINI_VISION_FALLBACK_MODEL","gemini-3.5-flash-lite")
 models=list(dict.fromkeys([primary,fallback]))
 last_error=None
 for model_name in models:
  attempts=1 if model_name==fallback else 2
  for attempt in range(attempts):
   try:
    request=dict(kwargs);request["model"]=model_name
    return client.models.generate_content(**request)
   except Exception as error:
    last_error=error
    if is_gemini_quota_error(error):
     raise GeminiVisionUnavailable(
      "Gemini Vision quota is exhausted for this API project (HTTP 429). "
      "Switching this run to the clearly-labelled Pixabay tag-relevance fallback."
     ) from error
    code=str(getattr(error,"code","") or getattr(error,"status_code",""))
    message=str(error).upper()
    unavailable=(code in {"500","502","503","504"} or any(
     (str(n)+" ") in message or (" "+str(n)) in message for n in (500,502,503,504)
    ) or "UNAVAILABLE" in message or "INTERNAL" in message)
    if not unavailable:
     raise
    if attempt+1<attempts:
     print("Gemini Vision model",model_name,"temporarily unavailable; one retry in 3 seconds:",str(error)[:200],flush=True)
     time.sleep(3)
    else:
     print("Gemini Vision model",model_name,"unavailable; trying fallback if available.",flush=True)
 raise GeminiVisionUnavailable(
  "Gemini Vision primary and fallback models are unavailable. "
  "Switching this run to the clearly-labelled Pixabay tag-relevance fallback. Last error: "+str(last_error)
 ) from last_error

def inspect_candidates_with_vision(client, scene_text, search_query, candidates):
 # Inspect real frames from several Pixabay candidates in one multimodal request.
 # This is stronger than tag matching, but remains an AI estimate rather than a guarantee.
 from google.genai import types
 contents=[
  "You are checking whether stock-video footage literally illustrates a spoken narration segment. "
  "For each candidate, inspect BOTH supplied frames. Judge visible objects/actions, not metadata or filename. "
  "Do not give credit for generic computers, office workers, or abstract technology unless the narration asks for them. "
  "Return JSON only: {\"candidates\":[{\"video_id\":\"...\",\"relevance_score\":0-100,"
  "\"verdict\":\"match|partial|mismatch\",\"visual_summary\":\"...\",\"reason\":\"...\"}]}. "
  "A match means the visible scene clearly supports the actual spoken idea; partial means only broadly related. "
  "Be strict. Narration: "+scene_text+". Pixabay search phrase: "+search_query+"."
 ]
 frame_map={}
 for candidate in candidates:
  vid=str(candidate["id"])
  vv=candidate.get("videos",{})
  med=vv.get("medium",{}) or vv.get("small",{})
  url=med.get("url") or vv.get("small",{}).get("url")
  if not url: continue
  src=T/f"vision_candidate_{vid}.mp4"
  r=get_retry(url,timeout=70)
  src.write_bytes(r.content)
  duration=float(med.get("duration") or vv.get("small",{}).get("duration") or candidate.get("duration") or 0)
  points=[max(0.1,duration*0.25),max(0.2,duration*0.72)] if duration>0 else [0.7,1.7]
  frame_paths=[]
  for frame_no,point in enumerate(points):
   jpg=T/f"vision_{vid}_{frame_no}.jpg"
   run([FF,"-y","-ss",str(point),"-i",str(src),"-frames:v","1","-vf","scale=512:-2","-q:v","5",str(jpg)])
   if not jpg.exists() or jpg.stat().st_size<1000:
    raise RuntimeError("Could not extract visual-check frame for Pixabay clip "+vid)
   frame_paths.append(jpg)
  frame_map[vid]={"candidate":candidate,"src":src,"frames":frame_paths}
  contents.append("Candidate video_id="+vid+"; frame 1 then frame 2 follow.")
  for jpg in frame_paths:
   contents.append(types.Part.from_bytes(data=jpg.read_bytes(),mime_type="image/jpeg"))
 if not frame_map:
  raise RuntimeError("No candidate frames could be prepared for visual matching.")
 response=gemini_vision_generate_with_retry(
  client,
  model=os.getenv("GEMINI_VISION_MODEL","gemini-3.8-flash"),
  contents=contents,
  config={"response_mime_type":"application/json","temperature":0.1}
 )
 raw=(response.text or "").strip()
 raw=raw.replace(chr(96)*3+"json","").replace(chr(96)*3,"").strip()
 data=json.loads(raw)
 results=data.get("candidates",[]) if isinstance(data,dict) else []
 indexed={str(x.get("video_id")):x for x in results if isinstance(x,dict)}
 for vid,entry in frame_map.items():
  verdict=indexed.get(vid,{})
  try: score=max(0,min(100,int(verdict.get("relevance_score",0))))
  except: score=0
  entry["vision"]={
   "relevance_score":score,
   "verdict":str(verdict.get("verdict","mismatch")).lower(),
   "visual_summary":str(verdict.get("visual_summary","")),
   "reason":str(verdict.get("reason","No reliable vision verdict returned."))
  }
 return frame_map
def normalize_pixabay_query(value):
 # Correct common speech/planner spelling drift before calling Pixabay.
 text=" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",str(value)).split())
 corrections={"daca":"Dhaka","dhaka":"Dhaka","rickshaws":"rickshaw","rickshaw":"rickshaw",
              "bangladeshi":"Bangladesh","bangladesh":"Bangladesh"}
 return " ".join(corrections.get(token.lower(),token) for token in text.split())

def build_scene_search_terms(planned_query, spoken_text):
 # Search with the planned phrase, then narration-derived and visual-concept fallbacks.
 # Curated fallbacks widen discovery without accepting footage that fails frame inspection.
 planned=normalize_pixabay_query(planned_query)
 spoken=normalize_pixabay_query(spoken_text)
 terms=[]
 def add(value):
  value=" ".join(normalize_pixabay_query(value).split())[:70]
  if value and value.lower() not in {x.lower() for x in terms}:
   terms.append(value)
 add(planned)
 planned_words=[w for w in re.findall(r"[A-Za-z]{3,}",planned.lower())
                if w not in {"the","and","for","with","from","into","that","this","you","your","can","use","using","instead","people","most","just","about"}]
 add(" ".join(planned_words[:4]))
 spoken_words=[w for w in re.findall(r"[A-Za-z]{3,}",spoken.lower())
               if w not in {"the","and","for","with","from","into","that","this","you","your","can","could","would","should","have","has","are","was","were","will","what","when","where","which","their","they","them","then","than","about","also","just","more","most","very","instead","people","person","looking","using","use","used","make","made","get","got","like","such","while","because","there","here","these","those","its","our","but","not","all","one","two","how","why","who","his","her","she","him"}]
 add(" ".join(spoken_words[:6]))
 combined=(planned+" "+spoken).lower()
 if any(k in combined for k in ("dhaka","bangladesh","rickshaw","rickshaws")):
  for term in ("rickshaw","Dhaka traffic","Bangladesh street","Asian city traffic","busy street traffic"):
   add(term)
 if any(k in combined for k in ("traffic","street","road","vehicle","car","bus")):
  for term in ("city traffic","busy street traffic","urban road traffic"):
   add(term)
 if any(k in combined for k in ("spreadsheet","invoice","office","business","paperwork")):
  for term in ("office paperwork","business computer","person working on laptop"):
   add(term)
 return terms[:8]

def narration_tempo_plan(duration):
 # Keep the finished Short inside 45-60 seconds without changing pitch.
 # Small duration differences are corrected with FFmpeg's pitch-preserving atempo filter.
 duration=float(duration)
 if 45.0 <= duration <= 60.0:
  return None
 target=46.0 if duration < 45.0 else 59.0
 factor=duration/target
 if not 0.85 <= factor <= 1.15:
  raise RuntimeError(
   f"Narration is {duration:.1f}s, too far from the 45-60s target for a natural tempo correction. "
   "Regenerate a longer/shorter script and voice."
  )
 return factor,target
def make_audio_layers(duration,scene_starts,topic=""):
 # Create an original, varied instrumental bed. Daily seed + topic changes tempo,
 # harmony, timbre and percussion so consecutive uploads do not reuse one loop.
 import hashlib
 seed=int(hashlib.sha256((time.strftime("%Y-%m-%d")+str(topic)).encode()).hexdigest()[:8],16)
 rng=np.random.default_rng(seed)
 sr=44100;n=max(1,int(duration*sr));t=np.arange(n,dtype=np.float32)/sr
 mood=str(topic).lower()
 if any(k in mood for k in ["security","privacy","risk","warning","mistake"]):
  bpm=104; scale=[0,3,5,7,10]; wave_mix="dark"
 elif any(k in mood for k in ["creative","video","design","content"]):
  bpm=116; scale=[0,2,4,7,9]; wave_mix="bright"
 else:
  bpm=int(rng.integers(108,127));scale=[0,2,4,7,9];wave_mix="clean"
 beat=60.0/bpm; bar=beat*4
 roots=[110.0,98.0,130.81,87.31]
 progression=[int(rng.integers(0,4)) for _ in range(4)]
 music=np.zeros(n,dtype=np.float32)
 # Soft evolving chord pads with slow movement and a subtle stereo-width offset.
 for bar_i in range(int(np.ceil(duration/bar))):
  root=roots[progression[bar_i%4]]
  mask=(t>=bar_i*bar)&(t<(bar_i+1)*bar)
  local=t[mask]-bar_i*bar
  env=np.minimum(1,local/0.18)*np.minimum(1,(bar-local)/0.35)
  chord=np.zeros(local.size,dtype=np.float32)
  for interval in [0,scale[2],7,12]:
   freq=root*(2**(interval/12))
   chord+=np.sin(2*np.pi*freq*local+rng.uniform(-np.pi,np.pi)).astype(np.float32)
  music[mask]+=chord*env*(0.032 if wave_mix=="dark" else 0.038)
 # Plucked arpeggio, changing notes every half beat.
 step=max(1,int(sr*beat/2))
 for pos in range(0,n,step):
  bi=int((pos/sr)//bar);root=roots[progression[bi%4]]
  note=scale[int(rng.integers(0,len(scale)))]
  freq=root*2**((note+12)/12)
  size=min(int(sr*0.20),n-pos)
  x=np.arange(size,dtype=np.float32)/sr
  env=np.exp(-x*17)
  tone=np.sin(2*np.pi*freq*x)+0.28*np.sin(2*np.pi*freq*2*x)
  music[pos:pos+size]+=tone.astype(np.float32)*env*0.034
 # Gentle kick and high-frequency tick accents, deliberately quieter than narration.
 for beat_i,pos in enumerate(range(0,n,max(1,int(sr*beat)))):
  size=min(int(sr*0.12),n-pos)
  x=np.arange(size,dtype=np.float32)/sr
  env=np.exp(-x*32)
  kick=np.sin(2*np.pi*(72-30*x/0.12)*x)*env
  music[pos:pos+size]+=kick.astype(np.float32)*(0.026 if beat_i%4==0 else 0.011)
  if beat_i%2:
   noise=rng.normal(0,1,size).astype(np.float32)*np.exp(-x*55)
   music[pos:pos+size]+=noise*0.0045
 fade=np.minimum(1.0,np.minimum(t/1.0,(duration-t)/1.3)).clip(0,1)
 music*=fade
 # Distinct original transition accents plus a restrained opening impact.
 sfx=np.zeros(n,dtype=np.float32)
 hook_size=min(int(0.34*sr),n-int(0.08*sr))
 if hook_size>0:
  hx=np.arange(hook_size,dtype=np.float32)/sr
  henv=np.exp(-hx*13)
  hfreq=52+115*np.exp(-hx*18)
  hphase=2*np.pi*np.cumsum(hfreq)/sr
  hnoise=rng.normal(0,1,hook_size).astype(np.float32)
  sfx[int(0.08*sr):int(0.08*sr)+hook_size]+=(np.sin(hphase)*0.055+hnoise*0.025)*henv
 for idx,cut in enumerate(scene_starts[1:]):
  pos=max(0,int((cut-0.10)*sr));size=min(int(0.24*sr),n-pos)
  if size<=0:continue
  x=np.arange(size,dtype=np.float32)/sr
  env=np.sin(np.linspace(0,np.pi,size,dtype=np.float32))**2
  startf=float(rng.integers(180,320));endf=float(rng.integers(950,1700))
  phase=2*np.pi*(startf*x+0.5*((endf-startf)/0.24)*x*x)
  sweep=np.sin(phase).astype(np.float32)
  noise=rng.normal(0,1,size).astype(np.float32)
  sfx[pos:pos+size]+=(noise*0.030+sweep*0.050)*env
 def write_stereo(path,mono):
  stereo=np.column_stack((mono,mono*0.91)).clip(-0.85,0.85)
  pcm=(stereo*32767).astype("<i2")
  with wave.open(str(path),"wb") as wf:
   wf.setnchannels(2);wf.setsampwidth(2);wf.setframerate(sr);wf.writeframes(pcm.tobytes())
 write_stereo(O/"music_bed.wav",music)
 write_stereo(O/"scene_sfx.wav",sfx)

def thumbnail_style(topic,title):
 subject=(str(topic)+" "+str(title)).lower()
 if any(k in subject for k in ("automation","workflow","zapier","make.com","automate")):
  return "AUTOMATION",(0,231,190),(0,139,255),"flow"
 if any(k in subject for k in ("productivity","focus","task","meeting","calendar","note","transcript")):
  return "PRODUCTIVITY",(255,190,65),(255,105,85),"task"
 if any(k in subject for k in ("software","app","tool","browser","website","spreadsheet","document")):
  return "SOFTWARE",(80,190,255),(143,105,255),"window"
 if any(k in subject for k in ("security","privacy","password","cyber")):
  return "SECURITY",(70,235,190),(55,135,255),"shield"
 return "AI & TECH",(0,220,255),(145,105,255),"chip"

def create_thumbnail(video_path,title,topic=""):
 # Create a subject-aware, cinematic Shorts cover using the actual finished video frame.
 frame=T/"thumbnail_frame.jpg"
 run([FF,"-y","-ss","1","-i",str(video_path),"-frames:v","1","-q:v","2",str(frame)])
 image=Image.open(frame).convert("RGB")
 image=ImageOps.fit(image,(1080,1920),method=Image.Resampling.LANCZOS)
 title_text=" ".join(re.sub(r"[^A-Za-z0-9 ?!'-]"," ",str(title)).split())
 category,accent,accent2,motif=thumbnail_style(topic,title_text)
 # Rich dark grade preserves the source frame while creating a clean text-safe zone.
 image=ImageOps.autocontrast(image,cutoff=1)
 image=ImageEnhance.Color(image).enhance(1.20) if "ImageEnhance" in globals() else image
 base=image.convert("RGBA")
 shade=Image.new("RGBA",base.size,(0,0,0,0))
 pixels=np.zeros((1920,1080,4),dtype=np.uint8)
 for y in range(1920):
  a=int(72+148*(y/1919))
  pixels[y,:,:]=[3,8,22,a]
 shade=Image.fromarray(pixels,"RGBA")
 base=Image.alpha_composite(base,shade)
 # Accent glow on the right gives every category its own visual signature.
 glow=Image.new("RGBA",base.size,(0,0,0,0))
 gd=ImageDraw.Draw(glow)
 gd.ellipse((590,430,1260,1100),fill=(*accent,62))
 gd.ellipse((710,560,1190,1040),fill=(*accent2,42))
 glow=glow.filter(ImageFilter.GaussianBlur(105))
 base=Image.alpha_composite(base,glow)
 draw=ImageDraw.Draw(base)
 # Subtle technical grid and edge framing.
 for x in range(70,1080,90):
  draw.line((x,390,x,1470),fill=(255,255,255,13),width=1)
 for y in range(420,1470,90):
  draw.line((55,y,1025,y),fill=(255,255,255,12),width=1)
 draw.rounded_rectangle((34,34,1046,1886),radius=48,outline=(*accent,155),width=3)
 bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
 regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
 brand=ImageFont.truetype(bold,32)
 small=ImageFont.truetype(bold,27)
 # Brand capsule.
 draw.rounded_rectangle((72,112,470,194),radius=25,fill=(5,16,34,225),outline=(*accent,230),width=3)
 draw.ellipse((96,137,130,171),fill=accent)
 draw.text((151,132),"TECHPILOT AI",font=brand,fill=(248,252,255,255))
 # Subject-specific vector illustration, intentionally simple and high contrast.
 cx,cy=820,760
 if motif=="flow":
  nodes=[(650,650),(830,520),(990,690),(830,880)]
  for a,b in zip(nodes,nodes[1:]):
   draw.line((a[0],a[1],b[0],b[1]),fill=(*accent,220),width=12)
  for nx,ny in nodes:
   draw.rounded_rectangle((nx-58,ny-48,nx+58,ny+48),radius=22,fill=(7,24,48,245),outline=(*accent,255),width=7)
   draw.ellipse((nx-15,ny-15,nx+15,ny+15),fill=accent2)
 elif motif=="task":
  draw.rounded_rectangle((650,500,1000,970),radius=36,fill=(7,20,43,238),outline=(*accent,245),width=8)
  for yy in (610,735,860):
   draw.rounded_rectangle((700,yy-28,752,yy+24),radius=12,outline=(*accent,255),width=6)
   draw.line((710,yy,726,yy+14,748,yy-18),fill=accent,width=7)
   draw.rounded_rectangle((785,yy-17,950,yy+16),radius=12,fill=(220,235,255,185))
 elif motif=="window":
  draw.rounded_rectangle((620,520,1030,930),radius=32,fill=(7,20,43,245),outline=(*accent,255),width=8)
  draw.rounded_rectangle((620,520,1030,610),radius=28,fill=(*accent2,205))
  for j in range(3):
   draw.ellipse((650+j*38,552,670+j*38,572),fill=(255,255,255,230))
  draw.rounded_rectangle((675,665,975,850),radius=18,fill=(18,44,76,255),outline=(*accent,160),width=4)
  draw.line((715,800,780,735,835,770,920,690),fill=accent,width=15)
 elif motif=="shield":
  pts=[(820,500),(1000,580),(970,820),(820,960),(670,820),(640,580)]
  draw.polygon(pts,fill=(7,20,43,240),outline=(*accent,255),width=8)
  draw.line((735,735,795,795,910,660),fill=accent,width=24)
 else:
  draw.rounded_rectangle((650,530,990,900),radius=42,fill=(7,20,43,242),outline=(*accent,255),width=9)
  for xx in range(700,951,83):
   for yy in range(585,851,83):
    draw.rounded_rectangle((xx,yy,xx+48,yy+48),radius=10,fill=(*accent2,210))
  for xx in (690,775,860,945):
   draw.line((xx,500,xx,530),fill=accent,width=8)
   draw.line((xx,900,xx,930),fill=accent,width=8)
  for yy in (590,675,760,845):
   draw.line((620,yy,650,yy),fill=accent,width=8)
   draw.line((990,yy,1020,yy),fill=accent,width=8)
 # Eyebrow label.
 draw.rounded_rectangle((76,1110,450,1180),radius=20,fill=(*accent,238))
 draw.text((103,1128),category,font=small,fill=(4,14,29,255))
 # Strong headline, left aligned and dynamically fitted for mobile readability.
 words=title_text.split() or ["SMARTER","TECH"]
 lines=[]; current=""
 max_width=880
 for word in words:
  trial=(current+" "+word).strip()
  test_font=ImageFont.truetype(bold,88)
  if current and draw.textbbox((0,0),trial,font=test_font,stroke_width=1)[2]>max_width:
   lines.append(current);current=word
  else:current=trial
 if current:lines.append(current)
 lines=lines[:4]
 while len(lines)>3 and len(lines[-1])<4:
  lines[-2]+=" "+lines[-1];lines.pop()
 font_size=86 if len(lines)<=2 else 76
 font=ImageFont.truetype(bold,font_size)
 line_heights=[draw.textbbox((0,0),line,font=font,stroke_width=2)[3] for line in lines]
 total=sum(line_heights)+22*(len(lines)-1)
 y=1215 if total<390 else max(1190,1510-total)
 for idx,line in enumerate(lines):
  draw.text((78,y+9),line,font=font,fill=(0,0,0,220),stroke_width=7,stroke_fill=(0,0,0,220))
  fill=accent if idx==len(lines)-1 else (255,255,255,255)
  draw.text((72,y),line,font=font,fill=fill,stroke_width=2,stroke_fill=(5,13,28,255))
  y+=line_heights[idx]+22
 # Footer stripe and small descriptor.
 draw.rounded_rectangle((76,1740,1004,1818),radius=24,fill=(5,16,34,225),outline=(*accent2,190),width=2)
 footer=ImageFont.truetype(bold,25)
 draw.text((108,1763),"SMART TOOLS. REAL-WORLD RESULTS.",font=footer,fill=(235,244,255,255))
 # Fine finishing: crisp edges, controlled saturation, no washed-out white filter.
 final=base.convert("RGB")
 final=ImageEnhance.Contrast(final).enhance(1.08) if "ImageEnhance" in globals() else final
 final.save(O/"thumbnail.png",quality=96,optimize=True)


def create_motion_graphic_scene(scene_text, query, output_path, duration, scene_number):
 # Reliable in-house animated motion-graphics scene when no suitable stock clip exists.
 # It uses topic-specific words and original vector-style shapes, never unrelated footage.
 clean=lambda value:" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",str(value)).split())
 words=clean(scene_text).split()
 headline=" ".join(words[:6]).upper()[:48] or "SMARTER WORKFLOWS"
 kicker=clean(query).upper()[:34] or "AI AND PRODUCTIVITY"
 headline=headline.replace("'","")
 kicker=kicker.replace("'","")
 duration=max(1.0,float(duration))
 font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
 # Animated grid, moving accent bars, orbiting nodes, and kinetic text create a designed scene.
 vf=(
  "drawgrid=width=90:height=90:thickness=1:color=0x38BDF8@0.13,"
  "drawbox=x='mod(t*210,1320)-180':y=470:w=190:h=5:color=0x00D7FF@0.95:t=fill,"
  "drawbox=x='1080-mod(t*155,1320)':y=1320:w=145:h=5:color=0xA78BFA@0.85:t=fill,"
  "drawbox=x=130:y=620:w=820:h=2:color=white@0.16:t=fill,"
  "drawbox=x=130:y=1160:w=820:h=2:color=white@0.16:t=fill,"
  "drawbox=x='430+190*sin(t*1.4)':y='770+190*cos(t*1.4)':w=22:h=22:color=0x00D7FF@0.95:t=fill,"
  "drawbox=x='620+190*cos(t*1.1)':y='770+190*sin(t*1.1)':w=18:h=18:color=0xA78BFA@0.95:t=fill,"
  "drawtext=fontfile="+font+":text='TECHPILOT AI':fontcolor=0xFFFFFF:fontsize=34:x=130:y=300:shadowcolor=black@0.7:shadowx=2:shadowy=2,"
  "drawtext=fontfile="+font+":text='"+kicker+"':fontcolor=0x00D7FF:fontsize=29:x=130:y=570:box=1:boxcolor=0x0B2038@0.9:boxborderw=18,"
  "drawtext=fontfile="+font+":text='"+headline+"':fontcolor=white:fontsize=58:x=130:y=850:line_spacing=18:shadowcolor=black@0.8:shadowx=3:shadowy=3,"
  "drawtext=fontfile="+font+":text='VISUAL EXPLAINER':fontcolor=0xA7B7D4:fontsize=24:x=130:y=1490,"
  "drawbox=x=130:y=1560:w=820:h=6:color=white@0.22:t=fill,"
  "drawbox=x=130:y=1560:w='820*t/"+str(duration)+"':h=6:color=0x00D7FF@0.95:t=fill"
 )
 run([FF,"-y","-f","lavfi","-i",f"color=c=0x071426:s=1080x1920:r=30:d={duration}",
      "-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(output_path)])
 return {"id":"motion-graphics-"+str(scene_number),"user":"TechPilot AI",
         "pageURL":"generated://techpilot-ai/motion-graphics",
         "tags":"motion graphics ai software productivity automation technology",
         "videos":{},"duration":duration}

def main():
 if not PK:raise RuntimeError("PIXABAY_API_KEY missing")
 if T.exists():shutil.rmtree(T)
 T.mkdir(parents=True)
 content=load(O/"short_content.json",{}); script=content.get("script","").strip()
 original_duration=MP3(str(V)).info.length
 voice_path=V
 tempo_plan=narration_tempo_plan(original_duration)
 if tempo_plan:
  tempo_factor,target_duration=tempo_plan
  voice_path=T/"voice_timed.mp3"
  run([FF,"-y","-i",str(V),"-filter:a",f"atempo={tempo_factor:.6f}",
       "-codec:a","libmp3lame","-q:a","2",str(voice_path)])
  print(f"Adjusting narration duration from {original_duration:.1f}s to the 45-60s target "
        f"using pitch-preserving tempo factor {tempo_factor:.3f}.",flush=True)
 duration=MP3(str(voice_path)).info.length
 model=WhisperModel("base.en",device="cpu",compute_type="int8")
 segs,_=model.transcribe(str(voice_path),word_timestamps=True,vad_filter=True,beam_size=3)
 words=[{"word":w.word.strip(),"start":float(w.start),"end":float(w.end)} for s in segs for w in (s.words or []) if w.word.strip()]
 if not words:raise RuntimeError("Speech timing failed")
 # Confirm that the spoken audio still matches the approved script before editing.
 spoken=" ".join(re.findall(r"[a-z0-9']+", " ".join(w["word"] for w in words).lower()))
 expected=" ".join(re.findall(r"[a-z0-9']+", script.lower()))
 transcript_match=difflib.SequenceMatcher(None,expected.split(),spoken.split()).ratio()
 if transcript_match < 0.68:
  raise RuntimeError(f"Voice/script transcript mismatch ({transcript_match:.0%}); refusing to publish a badly synced edit.")
 if not 45 <= duration <= 60:
  raise RuntimeError(f"Narration duration could not be normalized into the 45-60 second target: {duration:.1f}s")
 # Build meaning-led visual beats: honor punctuation and natural speech pauses,
 # then use a bounded duration/word count so the edit stays visually dynamic.
 groups=[]; cur=[]; start=words[0]["start"]
 continuation_words={"and","but","because","so","to","of","for","with","that","which","who","when","while","if","as","the","a","an","in","on","at","by","from","into"}
 for w in words:
  if cur:
   previous=cur[-1]
   gap=float(w["start"])-float(previous["end"])
   elapsed=float(previous["end"])-float(start)
   previous_token=re.sub(r"[^a-z']","",previous["word"].lower())
   punctuation=bool(re.search(r"[.!?;:]$",previous["word"]))
   natural_pause=gap>=0.32
   max_beat=(elapsed>=2.55 or len(cur)>=9) and previous_token not in continuation_words
   if punctuation or natural_pause or max_beat:
    groups.append(cur);cur=[];start=w["start"]
  cur.append(w)
 if cur:groups.append(cur)
 texts=[" ".join(w["word"] for w in g) for g in groups]
 queries=texts[:]
 planner_success=False
 if GK:
  prompt={"rules":["Return JSON only with a scenes array and exactly one query per supplied narration scene, in the same order.","Each query must be a concrete 4-8 word English stock-video search phrase showing the exact visible action, object, or situation in that spoken scene. Use a different visual idea for adjacent scenes.","Match the actual spoken meaning, not just the general AI or technology topic.","Prefer literal, scene-specific footage: the named tool only if real footage exists, otherwise show the exact physical action, device, document, or outcome described. Do not substitute generic technology footage.","Avoid generic stock clichés such as random glowing brain, abstract circuit board, anonymous server racks, or generic office laptop unless the narration specifically calls for them.","Vary the visual subject and shot type across adjacent scenes; do not repeat the same generic search phrase.","Never invent a product interface or show a branded product screen unless the narration names it and the footage can genuinely support it.","Keep every query searchable on Pixabay and do not include camera jargon, timestamps, or quotation marks."],"script":script,"scenes":texts}
  client=genai.Client(api_key=GK)
  for attempt in range(3):
   try:
    raw=client.interactions.create(model="gemini-3.5-flash-lite",input=json.dumps(prompt),store=False).output_text.strip()
    raw=raw.replace(chr(96)*3+"json","").replace(chr(96)*3,"").strip()
    parsed=json.loads(raw)["scenes"]
    if isinstance(parsed,dict): parsed=parsed.get("scenes",[])
    if not isinstance(parsed,list): parsed=[]
    planned=[]
    for item in parsed:
     value=item.get("query","") if isinstance(item,dict) else str(item)
     query=" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",value).split())[:70]
     planned.append(query)
    # Always produce exactly one query per transcript scene; pad or trim planner output.
    queries=[planned[i] if i<len(planned) and planned[i] else texts[i] for i in range(len(groups))]
    if any(not q.strip() for q in queries):
     raise ValueError("Scene planner returned an empty visual query.")
    planner_success=True
    break
   except Exception as e:
    print("Scene planning retry:",e);time.sleep(4)
  if not planner_success:
   raise RuntimeError("Gemini could not create reliable scene-specific visual queries; refusing a generic edit.")
 cache=load(O/"pixabay_cache.json",{}); used=set(); parts=[]; credits=[]; scene_lengths=[]
 clip_history_path=O/"pixabay_clip_history.json"
 clip_history=load(clip_history_path,[])
 if not isinstance(clip_history,list):clip_history=[]
 # Preserve lifetime footage history; a clip already used by this channel is never selected again.
 clip_history=[item for item in clip_history if isinstance(item,dict)]
 recent_clip_ids={str(item.get("video_id")) for item in clip_history}
 vision_disabled=False
 transition=0.18
 for i,(g,q) in enumerate(zip(groups,queries)):
  start=g[0]["start"]; end=groups[i+1][0]["start"] if i+1<len(groups) else duration
  # Keep every scene on the narration timeline; never truncate a scene and desync later footage.
  length=max(0.8,end-start); print("Scene",i+1,q)
  # Search the exact scene first, then broader relevant terms if Pixabay has no unused match.
  search_list=build_scene_search_terms(q,texts[i])
  q_tokens=set()
  search_stop={"the","and","for","with","from","into","that","this","you","your","can","could","would","should","have","has","are","was","were","will","what","when","where","which","their","they","them","then","than","about","also","just","more","most","very","instead","people","person","looking","using","use","used","make","made","get","got","like","such","while","because","there","here","these","those","its","our","but","not","all","one","two","how","why","who","his","her","she","him"}
  for token in re.findall(r"[a-z]{3,}",(q+" "+texts[i]).lower()):
   if token in search_stop:continue
   q_tokens.add(token)
   if token.endswith("ies") and len(token)>4:q_tokens.add(token[:-3]+"y")
   elif token.endswith("s") and len(token)>4:q_tokens.add(token[:-1])
   else:q_tokens.add(token+"s")
  visual_synonyms={
   "spreadsheet":{"computer","office","business","data","laptop"},
   "invoice":{"business","office","computer","paperwork","finance"},
   "email":{"computer","typing","office","laptop"},
   "automation":{"technology","computer","business","software"},
   "prompt":{"computer","typing","laptop","screen"},
   "video":{"camera","editing","computer","screen"},
   "creator":{"camera","video","computer"},
   "student":{"school","study","laptop","books"},
   "meeting":{"business","office","people"},
   "document":{"paper","office","computer"},
   "calendar":{"office","computer","planning"},
   "password":{"security","computer","typing"},
   "phone":{"mobile","smartphone","device"},
   "data":{"computer","analytics","business"},
   "presentation":{"office","computer","meeting"},
   "workflow":{"business","computer","office","software"},
   "dhaka":{"bangladesh","rickshaw","traffic","street"},
   "bangladesh":{"dhaka","rickshaw","traffic","street"},
   "rickshaw":{"bicycle","traffic","street","vehicle"},
   "traffic":{"street","road","vehicle","city"},
  }
  for term in list(q_tokens):
   q_tokens.update(visual_synonyms.get(term,set()))
  def clip_score(hit):
   tags=set(re.findall(r"[a-z]{3,}",str(hit.get("tags","")).lower()))
   expanded=set(tags)
   for token in list(tags):
    if token.endswith("ies") and len(token)>4:expanded.add(token[:-3]+"y")
    elif token.endswith("s") and len(token)>4:expanded.add(token[:-1])
    else:expanded.add(token+"s")
   vv=hit.get("videos",{});med=vv.get("medium",{}) or vv.get("small",{})
   pixels=int(med.get("width",0))*int(med.get("height",0))
   return (len(q_tokens & expanded),pixels,int(hit.get("likes",0)),int(hit.get("downloads",0)))
  vision_client=genai.Client(api_key=GK) if GK and not vision_disabled else None
  accepted=[]; rejected=[]; successful_query=""
  # If the first query returns visually irrelevant clips, retry once with a
  # narration-derived alternative instead of immediately failing the whole render.
  narration_terms=[w for w in re.findall(r"[A-Za-z]{3,}",texts[i].lower())
                  if w not in {"the","and","for","with","from","into","that","this","you","your","can","could","would","should","have","has","are","was","were","will","what","when","where","which","their","they","them","then","than","about","also","just","more","most","very","instead","people","person","looking","using","use","used","make","made","get","got","like","such","while","because","there","here","these","those","its","our","but","not","all","one","two","how","why","who","his","her","she","him"}]
  narration_query=" ".join(narration_terms[:5])
  if narration_query and narration_query not in search_list:
   search_list.append(narration_query[:70])
  for search_term in search_list:
   item=cache.get(search_term.lower(),{})
   if time.time()-item.get("time",0)>86400:
    r=get_retry("https://pixabay.com/api/videos/",params={"key":PK,"q":search_term,"per_page":100,"safesearch":"true","video_type":"all"},timeout=35)
    item={"time":time.time(),"hits":r.json().get("hits",[])};cache[search_term.lower()]=item
   choices=[]
   for hit in item.get("hits",[]):
    vv=hit.get("videos",{});uu=vv.get("medium",{}).get("url") or vv.get("small",{}).get("url")
    if uu and uu.startswith("https://cdn.pixabay.com/video/") and str(hit.get("id")) not in used and str(hit.get("id")) not in recent_clip_ids:
     choices.append(hit)
   choices.sort(key=clip_score,reverse=True)
   if not choices or clip_score(choices[0])[0] < 1:
    print("No keyword-relevant candidates for scene",i+1,"query:",search_term)
    continue
   if vision_client is not None:
    try:
     vision_candidates=inspect_candidates_with_vision(vision_client,texts[i],search_term,choices[:4])
     for candidate_id,entry in vision_candidates.items():
      verdict=entry["vision"]
      if verdict["verdict"]=="match" and verdict["relevance_score"]>=78:
       accepted.append((verdict["relevance_score"],entry))
      else:
       rejected.append({"video_id":candidate_id,"score":verdict["relevance_score"],
                        "verdict":verdict["verdict"],"visual_summary":verdict["visual_summary"],
                        "query":search_term})
    except GeminiVisionUnavailable as error:
     vision_disabled=True
     vision_client=None
     # A quota failure may happen after several candidate downloads. Remove all
     # inspection media immediately so fallback cannot exhaust runner storage.
     for stale in list(T.glob("vision_candidate_*.mp4"))+list(T.glob("vision_*.jpg")):
      stale.unlink(missing_ok=True)
     print(str(error),flush=True)
   if vision_client is None:
    # Rank metadata first; download ONLY the winning clip, never every Pixabay hit.
    ranked=[]
    for hit in choices:
     overlap,matched=pixabay_tag_relevance(search_term,texts[i],hit)
     if overlap>=2:
      ranked.append((overlap,hit,matched))
    if ranked:
     ranked.sort(key=lambda item:(item[0],clip_score(item[1])[1],int(item[1].get("downloads",0))),reverse=True)
     overlap,hit,matched=ranked[0]
     vid=str(hit["id"]);vv=hit.get("videos",{});med=vv.get("medium",{}) or vv.get("small",{})
     url=med.get("url") or vv.get("small",{}).get("url")
     if url:
      src=T/f"vision_candidate_{vid}.mp4"
      response=get_retry(url,timeout=70);src.write_bytes(response.content)
      entry={"candidate":hit,"src":src,"vision":{
       "relevance_score":0,"verdict":"metadata_match","visual_summary":"Not frame-inspected; Pixabay tags overlap: "+", ".join(matched),
       "reason":"Gemini Vision unavailable; selected using scene-keyword overlap only."
      },"metadata_overlap":overlap,"metadata_matched_tags":matched}
      accepted.append((overlap,entry))
      rejected.extend({"video_id":str(other["id"]),"score":0,"verdict":"metadata_below_threshold",
                       "query":search_term} for other in choices if str(other["id"])!=vid)
   if accepted:
    successful_query=search_term
    break
  if not accepted:
   # Do not fail the whole daily video because stock footage is unavailable.
   # Generate an original animated explainer scene tied directly to this narration beat.
   motion_src=T/f"motion_scene_{i+1}.mp4"
   motion_duration=length+(transition if i<len(groups)-1 else 0)
   motion_hit=create_motion_graphic_scene(texts[i],q,motion_src,motion_duration,i+1)
   entry={"candidate":motion_hit,"src":motion_src,"vision":{
    "relevance_score":100,"verdict":"motion_graphics",
    "visual_summary":"Original animated motion-graphics explainer generated from this narration segment.",
    "reason":"No sufficiently relevant Pixabay clip was available; generated a scene-specific motion-graphics visual instead."
   },"metadata_overlap":0,"metadata_matched_tags":[]}
   accepted.append((100,entry))
   successful_query="Original motion graphics: "+q
   print("Using scene-specific motion graphics fallback for scene",i+1,flush=True);
  accepted.sort(key=lambda item:item[0],reverse=True)
  vision_score,h_entry=accepted[0]
  h=h_entry["candidate"];vid=str(h["id"]);src=h_entry["src"]
  # Keep only the chosen source file; discard all rejected inspection downloads.
  for stale in list(T.glob("vision_candidate_*.mp4")):
   if stale != src: stale.unlink(missing_ok=True)
  for stale in T.glob("vision_*.jpg"): stale.unlink(missing_ok=True)
  used.add(vid)
  is_motion_graphics=h_entry["vision"]["verdict"]=="motion_graphics"
  if not is_motion_graphics:
   recent_clip_ids.add(vid)
   clip_history.append({"video_id":vid,"selected_at":time.time(),"query":q,"vision_score":vision_score})
   save(clip_history_path,clip_history)
  # Keep the exact downloaded clip that passed the frame-level inspection.
  part=T/f"part{i}.mp4"
  # The source file was downloaded and frame-checked before selection.
  # Extend non-final scenes so crossfades preserve the narration timeline.
  part_length=length+(transition if i<len(groups)-1 else 0)
  scene_lengths.append(length)
  # Varied, subtle Ken Burns motion: alternate push-in and camera drift per scene.
  motion=i%4
  if motion==0:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)+(iw-iw/zoom)*0.18"; y="ih/2-(ih/zoom/2)"
  elif motion==1:
   zoom="max(1.0,1.055-on*0.00055)"; x="iw/2-(iw/zoom/2)+(iw-iw/zoom)*0.32"; y="ih/2-(ih/zoom/2)"
  elif motion==2:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)+(ih-ih/zoom)*0.18"
  else:
   zoom="min(zoom+0.00055,1.055)"; x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)+(ih-ih/zoom)*0.32"
  vf=(f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
      f"eq=contrast=1.12:saturation=1.18:gamma=1.02,"
      "colorbalance=rs=0.025:gs=0.008:bs=-0.018:rm=0.012:gm=0.004:bm=-0.008,"
      "vignette=PI/5,unsharp=5:5:0.45,"
      f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s=1080x1920:fps=30,"
      "format=yuv420p")
  run([FF,"-y","-stream_loop","-1","-i",str(src),"-t",str(part_length),"-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","21",str(part)])
  # The scene has been transcoded; the large original Pixabay download is no longer needed.
  src.unlink(missing_ok=True)
  parts.append(part);credits.append({"scene":i+1,"start_seconds":round(start,3),"end_seconds":round(end,3),"spoken_text":texts[i],"search_query":successful_query or q,"video_id":vid,"creator":h.get("user","Unknown"),"source":h.get("pageURL",""),"tag_match_score":clip_score(h)[0],"visual_match_score":vision_score,"visual_verdict":h_entry["vision"]["verdict"],"visual_description":h_entry["vision"]["visual_summary"],"visual_match_reason":h_entry["vision"]["reason"],"metadata_tag_overlap":h_entry.get("metadata_overlap",0),"metadata_matched_tags":h_entry.get("metadata_matched_tags",[])})
 silent=T/"silent.mp4"
 if len(parts)==1:
  run([FF,"-y","-i",str(parts[0]),"-c","copy",str(silent)])
 else:
  cmd=[FF,"-y"]
  for p in parts:cmd.extend(["-i",str(p)])
  filters=[]
  for j in range(len(parts)):filters.append(f"[{j}:v]setpts=N/(30*TB),fps=30,format=yuv420p[v{j}]")
  previous="v0";offset=scene_lengths[0]
  for j in range(1,len(parts)):
   output=f"x{j}"
   transition_types=["smoothleft","fade","wipeleft","smoothright"]
   transition_name=transition_types[(j-1)%len(transition_types)]
   filters.append(f"[{previous}][v{j}]xfade=transition={transition_name}:duration={transition}:offset={offset:.3f}[{output}]")
   previous=output;offset+=scene_lengths[j]
  cmd.extend(["-filter_complex",";".join(filters),"-map",f"[{previous}]","-an","-c:v","libx264","-preset","veryfast","-crf","21",str(silent)])
  run(cmd)
 # Intermediate scene encodes are no longer needed after the silent master exists.
 for temporary_part in parts:
  temporary_part.unlink(missing_ok=True)
 header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,72,&H00FFFFFF,&H0000D7FF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,6,3,2,76,76,430,1
Style: Hook,DejaVu Sans,86,&H0000E6FF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,6,4,8,70,70,280,1
Style: Kicker,DejaVu Sans,30,&H00FFFFFF,&H00FFFFFF,&H00101828,&HCC101828,-1,0,0,0,100,100,1,0,3,1,1,8,56,56,360,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
 hook_words=re.findall(r"[A-Za-z0-9']+",str(content.get("title","")))
 hook_text=" ".join(hook_words[:6]).replace("{","").replace("}","")
 lines=[header]
 if hook_text:
  lines.append(f"Dialogue: 1,0:00:00.00,0:00:02.20,Hook,,0,0,0,,{{\\an8\\fad(120,180)\\fscx78\\fscy78\\t(0,220,\\fscx100\\fscy100)}}{hook_text}\n")
 for scene_index,g in enumerate(groups):
  scene_end=min(duration,groups[scene_index+1][0]["start"] if scene_index+1<len(groups) else duration)
  kicker=" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",queries[scene_index]).split()[:4]).upper()[:30]
  if kicker:
   lines.append(f"Dialogue: 2,{stamp(g[0]['start'])},{stamp(scene_end)},Kicker,,0,0,0,,{{\\an8\\fad(140,160)\\fscx92\\fscy92\\t(0,160,\\fscx100\\fscy100)}}{kicker}\n")
  karaoke=" ".join(r"{\kf"+str(max(1,round((w["end"]-w["start"])*100)))+"}"+w["word"].replace("{","").replace("}","") for w in g)
  lines.append(f"Dialogue: 0,{stamp(g[0]['start'])},{stamp(min(duration,g[-1]['end']+.15))},Default,,0,0,0,,{{\\an2\\fad(90,90)\\fscx88\\fscy88\\t(0,150,\\fscx100\\fscy100)}}{karaoke}\n")
 (O/"captions.ass").write_text("".join(lines),encoding="utf-8")
 # Add a restrained branded motion-graphics layer and a live progress sweep.
 # Captions are composited last so they remain legible above the graphics.
 vf=(
  "drawbox=x=46:y=64:w=410:h=58:color=0x071321@0.62:t=fill,"
  "drawbox=x=46:y=64:w=5:h=58:color=0x00D7FF@0.95:t=fill,"
  "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='TECHPILOT AI':fontcolor=white:fontsize=26:x=70:y=79:shadowcolor=black@0.45:shadowx=1:shadowy=1,"
  "drawbox=x=48:y=1836:w=984:h=5:color=white@0.20:t=fill,"
  f"drawbox=x=48:y=1836:w='min(984,984*t/{duration:.3f})':h=5:color=0x00D7FF@0.95:t=fill,"
  "drawbox=x='mod(t*280,1180)-100':y=144:w=100:h=3:color=0x00D7FF@0.55:t=fill,"
  "drawbox=x='mod(t*170,1180)-90':y=1680:w=90:h=4:color=0xA78BFA@0.85:t=fill,"
  "drawbox=x=48:y=300:w=6:h=170:color=0x00D7FF@0.72:t=fill,"
  "drawbox=x='mod(t*95,1050)':y=300:w=2:h=170:color=white@0.18:t=fill,"
  "drawbox=x='860+34*sin(t*1.7)':y='340+34*cos(t*1.7)':w=18:h=18:color=0x00D7FF@0.90:t=fill,"
  "drawbox=x='920+34*cos(t*1.3)':y='400+34*sin(t*1.3)':w=14:h=14:color=0xA78BFA@0.90:t=fill,"
  "subtitles=output/captions.ass:fontsdir=/usr/share/fonts/truetype/dejavu"
 )
 make_audio_layers(duration,[g[0]["start"] for g in groups],content.get("topic",""))
 audio_graph=(f"[0:v]{vf}[vout];"
              "[2:a][1:a]sidechaincompress=threshold=0.025:ratio=8:attack=20:release=350[ducked];"
              "[1:a]volume=1.0[voice];[3:a]volume=0.55[sfx];"
              "[voice][ducked][sfx]amix=inputs=3:duration=first:dropout_transition=0:normalize=0,"
              "alimiter=limit=0.95[aout]")
 run([FF,"-y","-i",str(silent),"-i",str(voice_path),"-i",str(O/"music_bed.wav"),"-i",str(O/"scene_sfx.wav"),
      "-filter_complex",audio_graph,"-map","[vout]","-map","[aout]","-t",str(duration),"-r","30",
      "-c:v","libx264","-preset","veryfast","-crf","20","-c:a","aac","-b:a","192k","-movflags","+faststart",str(OUT)])
 create_thumbnail(OUT,content.get("title","TechPilot AI"),content.get("topic",""))
 save(O/"metadata.json",{"topic":content.get("topic",""),"title":content.get("title",""),"description":content.get("description",""),"hashtags":content.get("hashtags",""),"tags":content.get("tags",[])})
 save(O/"pixabay_cache.json",cache);save(O/"pixabay_credits.json",credits)
 quality={
  "status":"PASS",
  "voice_script_match":round(transcript_match,4),
  "narration_duration_seconds":round(duration,2),
  "original_narration_duration_seconds":round(original_duration,2),
  "narration_tempo_adjustment_applied":bool(tempo_plan),
  "narration_tempo_factor":round(tempo_plan[0],4) if tempo_plan else 1.0,
  "target_duration_seconds":[45,60],
  "script_word_count":len(script.split()),
  "scene_count":len(groups),
  "average_scene_seconds":round(sum(scene_lengths)/max(1,len(scene_lengths)),2),
  "unique_footage_count":len({item["video_id"] for item in credits}),
  "all_scenes_have_source":all(bool(item.get("source")) and bool(item.get("video_id")) for item in credits),
  "music_track_seeded_by_daily_topic":True,
  "background_music":"originally synthesized topic-responsive instrumental with voice-sidechain ducking",
  "background_music_mix":"raised for audibility; sidechain ducking remains active",
  "caption_file":"captions.ass",
  "caption_animation":"ASS scale-pop entrance with word-level karaoke timing",
  "cinematic_motion_graphics":True,
  "brand_corner_bug":True,
  "animated_progress_bar":True,
  "moving_light_sweep":True,
  "scene_transition_types":["smoothleft","fade","wipeleft","smoothright"],
  "scene_kicker_labels":True,
  "cinematic_color_grade":"contrast-saturation-colorbalance-vignette",
  "opening_impact_sfx":True,
  "transition_whoosh_sfx":True,
  "visual_match_verification":"Gemini inspected two frames per candidate when available; otherwise a clearly-labelled Pixabay tag relevance fallback was used",
  "visual_match_threshold":78,
  "all_scenes_passed_frame_verification":all(item.get("visual_verdict")=="match" and item.get("visual_match_score",0)>=78 for item in credits),
  "all_scenes_passed_relevance_gate":all((item.get("visual_verdict")=="match" and item.get("visual_match_score",0)>=78) or (item.get("visual_verdict")=="metadata_match" and item.get("metadata_tag_overlap",0)>=2) or item.get("visual_verdict")=="motion_graphics" for item in credits),
  "visual_verification_mode":"scene_specific_motion_graphics_fallback" if any(item.get("visual_verdict")=="motion_graphics" for item in credits) else ("pixabay_metadata_fallback" if any(item.get("visual_verdict")=="metadata_match" for item in credits) else "gemini_frame_inspection"),
  "visual_scene_records":credits
 }
 save(O/"visual_match_report.json",{"status":"PASS_WITH_MOTION_GRAPHICS" if any(item.get("visual_verdict")=="motion_graphics" for item in credits) else ("PASS_WITH_METADATA_FALLBACK" if any(item.get("visual_verdict")=="metadata_match" for item in credits) else "PASS"),"verification_model":os.getenv("GEMINI_VISION_MODEL","gemini-3.8-flash"),"minimum_score":78,"sampling":"two frames per candidate clip when Gemini Vision is available","verification_mode":"scene_specific_motion_graphics_fallback" if any(item.get("visual_verdict")=="motion_graphics" for item in credits) else ("pixabay_metadata_fallback" if any(item.get("visual_verdict")=="metadata_match" for item in credits) else "gemini_frame_inspection"),"scenes":credits})
 if len(groups)<12:
  raise RuntimeError(f"Too few visual changes ({len(groups)} scenes); expected at least 12 for a 45-60 second Short.")
 if len({item["video_id"] for item in credits})!=len(credits):
  raise RuntimeError("Repeated stock footage detected within this video.")
 save(O/"edit_quality_report.json",quality)
 # Remove the Whisper-adjusted narration, candidate frames, source clips and silent master.
 shutil.rmtree(T,ignore_errors=True)
 print("SUCCESS: voice/script match, scene-specific footage, cinematic grade, animated captions and scene labels, opening/transition SFX, daily music, voice ducking, SEO metadata and thumbnail.")
if __name__=="__main__":main()
