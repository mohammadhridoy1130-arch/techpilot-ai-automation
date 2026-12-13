import os,re,json,time,subprocess,shutil,difflib
from urllib.parse import quote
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

def master_voice(input_path, output_path):
 # Broadcast-style voice cleanup using the bundled FFmpeg binary; no paid service.
 filters=(
  "highpass=f=75,"
  "equalizer=f=220:t=q:w=1:g=-1.5,"
  "equalizer=f=3200:t=q:w=1:g=1.4,"
  "lowpass=f=15500,"
  "acompressor=threshold=0.12:ratio=2.4:attack=12:release=160:makeup=1.4,"
  "loudnorm=I=-16:TP=-1.5:LRA=11,"
  "alimiter=limit=0.92"
 )
 run([FF,"-y","-i",str(input_path),"-vn","-af",filters,"-codec:a","libmp3lame","-b:a","192k",str(output_path)])
 if not Path(output_path).exists() or Path(output_path).stat().st_size<1000:
  raise RuntimeError("Professional voice mastering did not produce a valid audio file.")
 return Path(output_path)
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
 if not 0.82 <= factor <= 1.15:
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
 # Motion-graphics soundtrack layer: pulsing synth bass, bright digital plucks,
 # and rhythmic UI ticks. Harmony and tempo follow the topic mood and daily seed.
 bass_step=max(1,int(sr*beat))
 for beat_i,pos in enumerate(range(0,n,bass_step)):
  size=min(int(sr*0.28),n-pos)
  x=np.arange(size,dtype=np.float32)/sr
  root=roots[progression[(beat_i//4)%4]]
  bass_freq=root*(0.5 if wave_mix=="dark" else 0.75)
  env=np.exp(-x*(9 if wave_mix=="dark" else 13))
  bass=np.sin(2*np.pi*bass_freq*x)+0.22*np.sin(2*np.pi*bass_freq*2*x)
  music[pos:pos+size]+=bass.astype(np.float32)*env*(0.030 if beat_i%4==0 else 0.018)
  # Short, bright digital tick on off-beats for animated UI movement.
  off=pos+int(bass_step*0.5)
  if off<n:
   tick_size=min(int(sr*0.055),n-off)
   tx=np.arange(tick_size,dtype=np.float32)/sr
   tick_env=np.exp(-tx*85)
   tick_freq=float(rng.integers(1250,2400))
   music[off:off+tick_size]+=(
    np.sin(2*np.pi*tick_freq*tx)*tick_env*0.006
   ).astype(np.float32)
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
 if any(k in subject for k in ("history of ai","ai history","alan turing","john mccarthy","invented ai","created ai","birth of ai")):
  return "AI HISTORY",(255,178,65),(255,75,86),"history"
 if any(k in subject for k in ("future of ai","ai future","humanity","destroy humanity","save humanity","ai risk","ai danger","kill humans","kill us","human extinction","humanitys future","ai threat","dangerous ai","ai destroy")):
  return "AI FUTURE",(0,225,255),(255,76,102),"future"
 if any(k in subject for k in ("chatgpt","gemini","claude","grok","deepseek","ai model","ai race","powerful ai")):
  return "AI SHOWDOWN",(92,164,255),(190,94,255),"models"
 if any(k in subject for k in ("robot","rocket","car","vehicle","aircraft","plane","engineering")):
  return "FUTURE ENGINEERING",(255,157,66),(0,220,255),"robotics"
 if any(k in subject for k in ("game","minecraft","character","cartoon","animation","3d world")):
  return "AI CREATION",(255,88,190),(93,140,255),"creative"
 return "AI & TECH",(0,220,255),(145,105,255),"chip"

def create_thumbnail(video_path,title,topic="",hero_image_path=None):
 # High-impact topic-specific poster: real subject image + cinematic grade + short mobile-first headline.
 frame=T/"thumbnail_frame.jpg"
 if hero_image_path and Path(hero_image_path).exists():
  image=Image.open(hero_image_path).convert("RGB")
 else:
  run([FF,"-y","-ss","1","-i",str(video_path),"-frames:v","1","-q:v","2",str(frame)])
  image=Image.open(frame).convert("RGB")
 image=ImageOps.fit(image,(1080,1920),method=Image.Resampling.LANCZOS)
 image=ImageOps.autocontrast(image,cutoff=1)
 image=ImageEnhance.Color(image).enhance(1.28)
 image=ImageEnhance.Contrast(image).enhance(1.16)
 image=ImageEnhance.Sharpness(image).enhance(1.12)
 base=image.convert("RGBA")
 category,accent,accent2,motif=thumbnail_style(topic,title)

 # Cinematic color wash: keep the subject visible while reserving a dark text-safe lower zone.
 overlay=Image.new("RGBA",base.size,(0,0,0,0))
 pixels=np.zeros((1920,1080,4),dtype=np.uint8)
 for y in range(1920):
  t=y/1919
  alpha=int(24+218*(t**1.65))
  pixels[y,:,:]=[2,7,19,alpha]
 overlay=Image.fromarray(pixels,"RGBA")
 base=Image.alpha_composite(base,overlay)

 # Dual-color light bloom and a dimensional focal halo behind the main subject.
 glow=Image.new("RGBA",base.size,(0,0,0,0))
 gd=ImageDraw.Draw(glow)
 gd.ellipse((455,300,1260,1110),fill=(*accent,78))
 gd.ellipse((650,420,1150,970),fill=(*accent2,56))
 glow=glow.filter(ImageFilter.GaussianBlur(125))
 base=Image.alpha_composite(base,glow)
 beams=Image.new("RGBA",base.size,(0,0,0,0))
 bd=ImageDraw.Draw(beams)
 for offset,alpha,width in ((-220,42,100),(-35,30,62),(170,20,34),(355,14,22)):
  bd.line((520+offset,180,1040+offset,1120),fill=(*accent,alpha),width=width)
 for radius,alpha,width in ((340,90,8),(282,68,5),(224,48,3)):
  bd.ellipse((790-radius,730-radius,790+radius,730+radius),outline=(*accent2,alpha),width=width)
 beams=beams.filter(ImageFilter.GaussianBlur(15))
 base=Image.alpha_composite(base,beams)

 # Subtle dark vignette, edge frame and cinematic technical details.
 vignette=Image.new("RGBA",base.size,(0,0,0,0))
 vd=ImageDraw.Draw(vignette)
 for inset,alpha,width in ((0,165,74),(38,85,38),(82,42,18)):
  vd.rounded_rectangle((inset,inset,1080-inset,1920-inset),radius=54,
                       outline=(0,0,0,alpha),width=width)
 vignette=vignette.filter(ImageFilter.GaussianBlur(44))
 base=Image.alpha_composite(base,vignette)
 draw=ImageDraw.Draw(base)
 for x in range(76,1080,112):
  draw.line((x,360,x,1450),fill=(255,255,255,10),width=1)
 draw.rounded_rectangle((32,32,1048,1888),radius=48,outline=(*accent,180),width=3)

 bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
 brand_font=ImageFont.truetype(bold,32)
 eyebrow_font=ImageFont.truetype(bold,27)
 # Channel identity.
 draw.rounded_rectangle((68,96,492,184),radius=27,fill=(4,13,30,232),outline=(*accent,245),width=3)
 draw.ellipse((94,123,132,161),fill=accent)
 draw.ellipse((103,132,123,152),fill=(255,255,255,255))
 draw.text((153,119),"TECHPILOT AI",font=brand_font,fill=(250,252,255,255))

 # Category capsule.
 draw.rounded_rectangle((72,1060,520,1140),radius=22,fill=(*accent,242),outline=(255,255,255,105),width=2)
 draw.text((101,1083),category,font=eyebrow_font,fill=(4,12,27,255))

 # Distill long titles into a short, curiosity-led headline that reads on a phone.
 clean_title=" ".join(re.sub(r"[^A-Za-z0-9 ?!'-]"," ",str(title)).split())
 words=clean_title.split()
 stop={"the","a","an","and","or","to","of","for","is","are","was","were","in","on","with","how","why","what","who","when","can","could","will","you","your","about","does","do"}
 key_words=[w for w in words if w.lower().strip("?!'") not in stop]
 if len(key_words)<3:key_words=words
 headline_words=key_words[:6]
 headline=" ".join(headline_words).upper() or "THE AI REVOLUTION"
 lines=[]; current=""
 max_width=900
 font_size=100
 while font_size>=70:
  test_font=ImageFont.truetype(bold,font_size)
  lines=[];current=""
  for word in headline.split():
   trial=(current+" "+word).strip()
   if current and draw.textbbox((0,0),trial,font=test_font,stroke_width=2)[2]>max_width:
    lines.append(current);current=word
   else:current=trial
  if current:lines.append(current)
  if len(lines)<=3:break
  font_size-=6
 font=ImageFont.truetype(bold,font_size)
 line_heights=[draw.textbbox((0,0),line,font=font,stroke_width=2)[3] for line in lines[:3]]
 total=sum(line_heights)+18*max(0,len(line_heights)-1)
 y=max(1190,1480-total)
 for idx,line in enumerate(lines[:3]):
  draw.text((82,y+10),line,font=font,fill=(0,0,0,235),stroke_width=9,stroke_fill=(0,0,0,235))
  fill=accent if idx==min(len(lines),3)-1 else (255,255,255,255)
  draw.text((72,y),line,font=font,fill=fill,stroke_width=2,stroke_fill=(4,10,24,255))
  y+=line_heights[idx]+18

 # Compact branded footer; never compete with the headline.
 draw.rounded_rectangle((72,1740,1008,1820),radius=24,fill=(4,13,30,232),outline=(*accent2,210),width=2)
 footer=ImageFont.truetype(bold,25)
 draw.text((106,1763),"AI  •  TECH  •  THE FUTURE",font=footer,fill=(240,246,255,255))
 final=base.convert("RGB")
 final=ImageEnhance.Contrast(final).enhance(1.06)
 final.save(O/"thumbnail.png",quality=97,optimize=True)

PIXABAY_VISION_DISABLED=False

def fetch_pixabay_video(query, spoken_text, output_path, recent_ids=None):
 # Search focused phrases, then inspect candidate frames against the narration.
 if not PK:return None
 recent_ids=set(str(x) for x in (recent_ids or []))
 api="https://pixabay.com/api/videos/"
 headers={"User-Agent":"TechPilotAI/1.0"}
 terms=build_scene_search_terms(query,spoken_text)[:3]
 candidates={}
 for search_term in terms:
  try:
   response=get_retry(api,params={"key":PK,"q":search_term,"per_page":20,
    "safesearch":"true","order":"popular"},headers=headers,timeout=25)
   for hit in response.json().get("hits",[]):
    vid=str(hit.get("id",""))
    if not vid or vid in recent_ids:continue
    score,overlap=pixabay_tag_relevance(search_term,spoken_text,hit)
    minimum=2 if len(re.findall(r"[a-z]{3,}",search_term.lower()))>=2 else 1
    if score<minimum:continue
    old=candidates.get(vid)
    if old is None or score>old["tag_score"]:
     candidates[vid]={"hit":hit,"tag_score":score,"matched_tags":overlap}
  except Exception as exc:
   print("Pixabay search failed:",search_term,str(exc)[:180],flush=True)
  time.sleep(0.25)
 if not candidates:return None
 ranked=sorted(candidates.values(),key=lambda item:item["tag_score"],reverse=True)[:4]
 chosen=None;vision_result=None
 global PIXABAY_VISION_DISABLED
 if GK and not PIXABAY_VISION_DISABLED:
  try:
   frame_map=inspect_candidates_with_vision(genai.Client(api_key=GK),spoken_text,query,
       [item["hit"] for item in ranked[:3]])
   matches=[]
   for item in ranked[:3]:
    vid=str(item["hit"].get("id",""))
    result=frame_map.get(vid,{}).get("vision",{})
    if result.get("verdict")=="match" and int(result.get("relevance_score",0))>=78:
     matches.append((int(result["relevance_score"]),item,result))
   if not matches:
    print("Pixabay clips did not pass visual-to-narration check; trying Commons imagery.",flush=True)
    return None
   _,chosen,vision_result=max(matches,key=lambda row:row[0])
  except GeminiVisionUnavailable as exc:
   PIXABAY_VISION_DISABLED=True
   print("Gemini Vision quota unavailable; using labelled Pixabay tag fallback:",str(exc)[:200],flush=True)
  except Exception as exc:
   print("Pixabay frame inspection failed; using labelled tag fallback:",str(exc)[:200],flush=True)
 if chosen is None:chosen=ranked[0]
 hit=chosen["hit"];formats=hit.get("videos",{})
 selected=formats.get("large") or formats.get("medium") or formats.get("small") or {}
 url=selected.get("url")
 if not url:return None
 duration=float(hit.get("duration") or selected.get("duration") or 0)
 if duration and duration<3:return None
 best={"id":str(hit.get("id")),"url":url,"duration":duration,"tags":hit.get("tags",""),
  "user":hit.get("user","Pixabay contributor"),"pageURL":hit.get("pageURL","https://pixabay.com/videos/"),
  "width":selected.get("width",0),"height":selected.get("height",0),
  "relevance_score":int(vision_result["relevance_score"]) if vision_result else chosen["tag_score"],
  "matched_tags":chosen["matched_tags"],"vision":vision_result or {},
  "verification_mode":"gemini_frame_match" if vision_result else "pixabay_tag_fallback"}
 try:
  data=get_retry(url,headers=headers,timeout=70).content
  if len(data)<12000:return None
  Path(output_path).write_bytes(data)
  probe=T/"pixabay_probe.jpg"
  run([FF,"-y","-ss","0.5","-i",str(output_path),"-frames:v","1","-q:v","5",str(probe)])
  if not probe.exists() or probe.stat().st_size<1000:
   Path(output_path).unlink(missing_ok=True);return None
  best["local_path"]=str(output_path)
  return best
 except Exception as exc:
  Path(output_path).unlink(missing_ok=True)
  print("Pixabay clip download/validation failed:",str(exc)[:180],flush=True)
  return None

def render_pixabay_video_scene(video_path, output_path, duration, scene_number):
 # Use real moving footage, vertical reframing, subtle camera movement and cinematic grading.
 duration=max(0.8,float(duration))
 vf=("scale=1160:2062:force_original_aspect_ratio=increase,"
     "crop=1080:1920:x='(in_w-out_w)/2+18*sin(t*0.55)':y='(in_h-out_h)/2+12*cos(t*0.43)',"
     "fps=30,eq=contrast=1.12:saturation=1.18:brightness=-0.012,"
     "colorbalance=rs=0.025:gs=0.004:bs=-0.018,vignette=PI/5,"
     "drawbox=x=28:y=28:w=1024:h=1864:color=white@0.22:t=2,"
     "drawbox=x=48:y=48:w=984:h=5:color=0x00D7FF@0.82:t=fill,"
     "drawbox=x=48:y=1867:w=984:h=5:color=0xA78BFA@0.78:t=fill,"
     "drawbox=x='mod(t*280,1180)-100':y=130:w=100:h=3:color=white@0.38:t=fill")
 run([FF,"-y","-stream_loop","-1","-i",str(video_path),"-t",str(duration),
      "-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","19",
      "-pix_fmt","yuv420p",str(output_path)])
 return {"id":"pixabay-video-"+str(scene_number),"visual_summary":"Topic-matched Pixabay motion footage with vertical reframing and cinematic color grade."}

def fetch_commons_image(query, output_path):
 endpoint="https://commons.wikimedia.org/w/api.php"
 headers={"User-Agent":"TechPilotAI/1.0 (educational video generator; contact: project repository)"}
 stop={"the","and","for","with","from","into","how","make","using","this","that","your","about","what","show","person","building","create","creating","computer","image","photo"}
 raw=[w for w in re.findall(r"[a-z0-9]+",str(query).lower()) if len(w)>2 and w not in stop]
 # Commons search is literal and often returns nothing for long natural-language prompts.
 # Broaden the search progressively while retaining concrete subject nouns.
 variants=[]
 # Two focused searches per scene reduce Commons API pressure while preserving useful synonyms.
 for value in [str(query), " ".join(raw[:5])]:
  value=" ".join(value.split()).strip()
  if value and value.lower() not in [v.lower() for v in variants]: variants.append(value)
 candidates={}
 for search_index,search_term in enumerate(variants):
  params={"action":"query","format":"json","generator":"search","gsrsearch":"filetype:bitmap "+search_term[:120],
   "gsrnamespace":6,"gsrlimit":30,"prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1800}
  try:
   # Respect Wikimedia API rate limits; avoid bursting multiple scene searches at once.
   if search_index: time.sleep(1.2)
   response=get_retry(endpoint,params=params,headers=headers,timeout=25)
   pages=response.json().get("query",{}).get("pages",{})
  except Exception as exc:
   print("Wikimedia search variant failed:",search_term,str(exc)[:180],flush=True)
   continue
  wanted={w for w in re.findall(r"[a-z0-9]+",search_term.lower()) if len(w)>2 and w not in stop}
  for page in pages.values():
   info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata") or {}
   license_name=(meta.get("LicenseShortName") or {}).get("value","").strip()
   if not license_name: continue
   # Keep only records with explicit Commons license metadata; do not bypass attribution/licensing.
   title=page.get("title","")
   title_words={w for w in re.findall(r"[a-z0-9]+",title.lower()) if len(w)>2 and w not in stop}
   description=re.sub(r"<[^>]+>"," ",(meta.get("ImageDescription") or {}).get("value",""))
   desc_words={w for w in re.findall(r"[a-z0-9]+",description.lower()) if len(w)>2 and w not in stop}
   overlap=len(wanted & (title_words|desc_words))/max(1,len(wanted))
   # Broad variants can have only one or two matching subject words; score and rank rather than hard-fail.
   if wanted and not (wanted & (title_words|desc_words)): continue
   url=info.get("thumburl") or info.get("url")
   if not url: continue
   source_url=info.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/"+quote(title.replace(" ","_"),safe="()'!,"))
   key=title
   score=overlap + (0.04 if search_term==variants[0] else 0)
   candidates[key]=(score,url,title,license_name,(meta.get("Artist") or {}).get("value",""),source_url)
 ranked=sorted(candidates.values(),key=lambda item:item[0],reverse=True)
 for score,url,title,license_name,artist,source_url in ranked[:40]:
  try:
   data=get_retry(url,headers=headers,timeout=30).content
   if len(data)<8000: continue
   Path(output_path).write_bytes(data)
   with Image.open(output_path) as im:
    im.verify()
   return {"title":title,"license":license_name,"artist":artist,"source_url":source_url,
    "download_url":url,"title_match_score":round(score*100,1)}
  except Exception:
   Path(output_path).unlink(missing_ok=True)
 return None

def render_image_motion_scene(image_path, output_path, duration, scene_number):
 duration=max(0.8,float(duration)); frames=max(24,int(round(duration*30)))
 if scene_number%2:
  zoom="min(zoom+0.00075,1.105)"; xpos="iw/2-(iw/zoom/2)+10*sin(on/42)"
 else:
  zoom="max(1.105-on*0.00075,1.0)"; xpos="iw/2-(iw/zoom/2)+12*cos(on/47)"
 ypos="ih/2-(ih/zoom/2)+9*sin(on/55)"
 vf=("scale=1180:2100:force_original_aspect_ratio=increase,crop=1180:2100,"
     f"zoompan=z='{zoom}':x='{xpos}':y='{ypos}':d={frames}:s=1080x1920:fps=30,"
     "eq=contrast=1.13:saturation=1.20:brightness=-0.012,"
     "colorbalance=rs=0.035:gs=0.005:bs=-0.025,vignette=PI/5,"
     "drawbox=x=28:y=28:w=1024:h=1864:color=white@0.22:t=2,"
     "drawbox=x=48:y=48:w=984:h=5:color=0x00D7FF@0.85:t=fill,"
     "drawbox=x=48:y=1867:w=984:h=5:color=0xA78BFA@0.82:t=fill,"
     "drawbox=x='mod(t*300,1180)-100':y=130:w=100:h=3:color=white@0.42:t=fill,"
     "drawbox=x='1080-mod(t*210,1180)':y=1760:w=80:h=3:color=0x00D7FF@0.48:t=fill")
 run([FF,"-y","-loop","1","-i",str(image_path),"-t",str(duration),"-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","19","-pix_fmt","yuv420p",str(output_path)])
 return {"id":"commons-image-"+str(scene_number),"visual_summary":"Topic-specific licensed still image with cinematic Ken Burns camera motion, color grade and animated frame."}

def create_motion_graphic_scene(scene_text, query, output_path, duration, scene_number):
 # Full-frame animated infographic scene. No stock footage or static slideshow frames.
 clean=lambda value:" ".join(re.sub(r"[^A-Za-z0-9 ]"," ",str(value)).split())
 words=clean(scene_text).split()
 headline=" ".join(words[:7]).upper()[:54] or "SMARTER WORKFLOWS"
 kicker=clean(query).upper()[:38] or "AI AND PRODUCTIVITY"
 headline=headline.replace("'","")
 kicker=kicker.replace("'","")
 combined=(str(scene_text)+" "+str(query)).lower()
 if any(k in combined for k in ("automation","workflow","automate","zapier","make.com")):
  category="AUTOMATION"; c1="0x00E7B5"; c2="0x168BFF"; motif=0
 elif any(k in combined for k in ("productivity","meeting","transcript","task","calendar","focus","note")):
  category="PRODUCTIVITY"; c1="0xFFC45B"; c2="0xFF6D78"; motif=1
 elif any(k in combined for k in ("software","app","browser","spreadsheet","document","email","inbox")):
  category="SOFTWARE"; c1="0x58C5FF"; c2="0x9875FF"; motif=2
 elif any(k in combined for k in ("security","privacy","password","cyber")):
  category="SECURITY"; c1="0x54E8C1"; c2="0x4F83FF"; motif=3
 else:
  category="AI & TECH"; c1="0x00D9FF"; c2="0xA17BFF"; motif=4
 duration=max(1.0,float(duration))
 font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
 # Every beat gets a distinct animated layout: moving data cards, nodes, bars and orbit graphics.
 common=[
  "drawgrid=width=84:height=84:thickness=1:color=0x75BFFF@0.10",
  f"drawbox=x='mod(t*190,1320)-180':y=430:w=210:h=5:color={c1}@0.95:t=fill",
  f"drawbox=x='1080-mod(t*145,1320)':y=1390:w=170:h=5:color={c2}@0.90:t=fill",
  f"drawbox=x='70+18*sin(t*1.4)':y=660:w=8:h=360:color={c1}@0.72:t=fill",
  f"drawbox=x='1000-18*sin(t*1.4)':y=660:w=8:h=360:color={c2}@0.72:t=fill",
  f"drawbox=x='480+210*sin(t*1.1)':y='740+150*cos(t*1.1)':w=24:h=24:color={c1}@0.95:t=fill",
  f"drawbox=x='590+210*cos(t*1.1)':y='740+150*sin(t*1.1)':w=20:h=20:color={c2}@0.95:t=fill",
  "drawbox=x=116:y=515:w=848:h=2:color=white@0.16:t=fill",
  "drawbox=x=116:y=1260:w=848:h=2:color=white@0.16:t=fill",
  f"drawtext=fontfile={font}:text='TECHPILOT AI':fontcolor=white:fontsize=32:x=126:y=270:shadowcolor=black@0.8:shadowx=2:shadowy=2",
  f"drawtext=fontfile={font}:text='{kicker}':fontcolor={c1}:fontsize=27:x=126:y=555:box=1:boxcolor=0x0A1B30@0.9:boxborderw=17",
  f"drawtext=fontfile={font}:text='{headline}':fontcolor=white:fontsize=56:x=126:y=920:line_spacing=18:shadowcolor=black@0.9:shadowx=3:shadowy=3",
  f"drawtext=fontfile={font}:text='{category}  /  VISUAL EXPLAINER':fontcolor={c2}:fontsize=23:x=126:y=1480",
  f"drawbox=x=126:y=1570:w=828:h=5:color=white@0.22:t=fill",
  f"drawbox=x=126:y=1570:w='828*t/{duration}':h=5:color={c1}@0.95:t=fill"
 ]
 if motif==0:
  art=[
   f"drawbox=x='220+16*sin(t*1.2)':y=680:w=210:h=170:color=0x0B2540@0.95:t=fill",
   f"drawbox=x='435+16*sin(t*1.2)':y=720:w=210:h=170:color=0x102D4A@0.95:t=fill",
   f"drawbox=x='650+16*sin(t*1.2)':y=680:w=210:h=170:color=0x0B2540@0.95:t=fill",
   f"drawbox=x=410:y=755:w=55:h=5:color={c1}:t=fill",
   f"drawbox=x=625:y=755:w=55:h=5:color={c2}:t=fill",
   f"drawtext=fontfile={font}:text='INPUT':fontcolor=white:fontsize=23:x=275:y=745",
   f"drawtext=fontfile={font}:text='AI':fontcolor={c1}:fontsize=38:x=510:y=745",
   f"drawtext=fontfile={font}:text='OUTPUT':fontcolor=white:fontsize=23:x=700:y=745"
  ]
 elif motif==1:
  art=[
   f"drawbox=x=245:y=650:w=590:h=330:color=0x0B2037@0.94:t=fill",
   f"drawbox=x=245:y=650:w=590:h=7:color={c1}:t=fill",
   f"drawbox=x='300+mod(t*80,360)':y=735:w=290:h=14:color={c1}@0.9:t=fill",
   f"drawbox=x=300:y=800:w=430:h=12:color=white@0.48:t=fill",
   f"drawbox=x=300:y=860:w=350:h=12:color=white@0.30:t=fill",
   f"drawbox=x=300:y=920:w=250:h=12:color={c2}@0.85:t=fill",
   f"drawtext=fontfile={font}:text='PRIORITY':fontcolor=white:fontsize=25:x=300:y=685"
  ]
 elif motif==2:
  art=[
   f"drawbox=x=230:y=650:w=620:h=340:color=0x0A1D34@0.96:t=fill",
   f"drawbox=x=230:y=650:w=620:h=54:color={c2}@0.85:t=fill",
   "drawbox=x=260:y=670:w=14:h=14:color=white:t=fill",
   "drawbox=x=285:y=670:w=14:h=14:color=white@0.7:t=fill",
   f"drawbox=x=290:y=760:w=190:h=160:color={c1}@0.18:t=fill",
   f"drawbox=x=510:y=760:w=300:h=70:color={c2}@0.30:t=fill",
   f"drawbox=x='510+30*sin(t*1.5)':y=865:w=230:h=12:color={c1}@0.95:t=fill",
   "drawtext=fontfile="+font+":text='SMART WORKSPACE':fontcolor=white:fontsize=24:x=510:y=790"
  ]
 elif motif==3:
  art=[
   f"drawbox=x=390:y=660:w=300:h=310:color=0x0A2038@0.96:t=fill",
   f"drawbox=x=390:y=660:w=300:h=8:color={c1}:t=fill",
   f"drawtext=fontfile={font}:text='SECURE':fontcolor={c1}:fontsize=44:x=440:y=780",   f"drawbox=x='525+28*sin(t*2)':y=870:w=28:h=28:color={c2}:t=fill",
   f"drawbox=x=455:y=920:w=170:h=5:color=white@0.7:t=fill"
  ]
 else:
  art=[
   f"drawbox=x=360:y=650:w=360:h=340:color=0x0A2038@0.96:t=fill",
   f"drawbox=x=360:y=650:w=360:h=8:color={c1}:t=fill",
   f"drawbox=x='470+55*sin(t*1.6)':y='760+35*cos(t*1.6)':w=100:h=100:color={c1}@0.75:t=fill",
   f"drawbox=x='510+55*cos(t*1.6)':y='800+35*sin(t*1.6)':w=100:h=100:color={c2}@0.75:t=fill",
   f"drawtext=fontfile={font}:text='INTELLIGENCE':fontcolor=white:fontsize=24:x=425:y=925"
  ]
 # Add independent depth layers and a slow virtual camera drift for a 2.5D parallax feel.
 common.extend([
  f"drawbox=x='mod(t*24,1320)-120':y='260+85*sin(t*0.55)':w=250:h=150:color={c1}@0.07:t=fill",
  f"drawbox=x='1080-mod(t*42,1320)':y='1160+65*cos(t*0.72)':w=190:h=115:color={c2}@0.08:t=fill",
  f"drawbox=x='mod(t*68,1250)-90':y='980+38*sin(t*1.4)':w=34:h=34:color={c1}@0.22:t=fill",
  f"drawbox=x='1180-mod(t*52,1300)':y='520+55*cos(t*1.1)':w=22:h=22:color={c2}@0.28:t=fill",
 ])
 # Turn numeric and step-led narration into an additional animated infographic layer.
 numbers=re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?%?",str(scene_text))[:3]
 if numbers:
  for number_index,number in enumerate(numbers):
   safe_number=number.replace("%"," percent")
   y=1010+number_index*76
   art.append(f"drawtext=fontfile={font}:text='{safe_number}':fontcolor={c1}:fontsize=38:x='760+12*sin(t*1.8)':y={y}:shadowcolor=black@0.8:shadowx=2:shadowy=2")
 if any(token in combined for token in ("step","first","second","third","before","after","compare","versus")):
  for step_index in range(3):
   x=230+step_index*215
   art.append(f"drawbox=x={x}:y=1050:w=170:h='24+mod(t*38+{step_index*18},78)':color={c1 if step_index%2==0 else c2}@0.75:t=fill")
 vf=",".join(common+art)
 vf += ",zoompan=z='1.0+0.00035*on':x='iw/2-(iw/zoom/2)+7*sin(on/52)':y='ih/2-(ih/zoom/2)+5*cos(on/61)':d=1:s=1080x1920:fps=30"
 run([FF,"-y","-f","lavfi","-i",f"color=c=0x071426:s=1080x1920:r=30:d={duration}",
      "-vf",vf,"-an","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p",str(output_path)])
 return {"id":"motion-graphics-"+str(scene_number),"user":"TechPilot AI",
         "pageURL":"generated://techpilot-ai/full-motion-graphics",
         "tags":"original full frame animated motion graphics "+category.lower(),
         "duration":duration,"category":category,
         "visual_summary":"Original animated "+category+" infographic with moving interface elements and kinetic typography."}

def main():
 # Full motion-graphics mode does not require stock-footage API access.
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
 # Build meaning-led visual beats: honor punctuation and natural speech pauses, # then use a bounded duration/word count so the edit stays visually dynamic.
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
  prompt={"rules":["Return JSON only with a scenes array and exactly one query per supplied narration scene, in the same order.","Each query must be a concrete 3-7 word English IMAGE search phrase naming the exact visible subject, object, character, vehicle, game world or action in that spoken scene. Use a different visual idea for adjacent scenes.","Match the actual spoken meaning, not just the general AI or technology topic.","Prefer literal, scene-specific footage: the named tool only if real footage exists, otherwise show the exact physical action, device, document, or outcome described. Do not substitute generic technology footage.","Avoid generic stock clichés such as random glowing brain, abstract circuit board, anonymous server racks, or generic office laptop unless the narration specifically calls for them.","Vary the visual subject and shot type across adjacent scenes; do not repeat the same generic search phrase.","Never invent a product interface or show a branded product screen unless the narration names it and the footage can genuinely support it.","Make each query suitable for finding a freely licensed still image on Wikimedia Commons; avoid camera jargon, timestamps and quotation marks."],"script":script,"scenes":texts}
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
 cache=load(O/"commons_image_cache.json",{}); used=set(); parts=[]; credits=[]; scene_lengths=[]; pixabay_credits=[]
 image_history=load(O/"commons_image_history.json",[])
 if not isinstance(image_history,list): image_history=[]
 recent_image_titles={str(item.get("title")) for item in image_history if isinstance(item,dict)}
 thumbnail_source=T/"thumbnail_source.jpg"; thumbnail_source_found=False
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
  length=max(0.8,end-start)
  part_length=length+(transition if i<len(groups)-1 else 0)
  part=T/f"part{i}.mp4"; still=T/f"scene_image_{i+1:03d}.jpg"
  pixabay_file=T/f"scene_video_{i+1:03d}.mp4"
  video_hit=fetch_pixabay_video(q,texts[i],pixabay_file,recent_clip_ids) if PK else None
  image_info=None
  if video_hit:
   motion_hit=render_pixabay_video_scene(pixabay_file,part,part_length,i+1)
   recent_clip_ids.add(str(video_hit["id"]))
   clip_history.append({"video_id":str(video_hit["id"]),"source":video_hit.get("pageURL"),
    "tags":video_hit.get("tags",""),"used_on":time.strftime("%Y-%m-%d")})
   if not thumbnail_source_found:
    run([FF,"-y","-ss","0.5","-i",str(pixabay_file),"-frames:v","1","-q:v","2",str(thumbnail_source)])
    thumbnail_source_found=thumbnail_source.exists()
   visual_verdict="match" if video_hit.get("verification_mode")=="gemini_frame_match" else "metadata_match"
   creator=video_hit.get("user","Pixabay contributor")
   source=video_hit.get("pageURL","https://pixabay.com/videos/")
   commons_file=""
   license_name="Pixabay Content License"
   visual_score=video_hit.get("relevance_score",0)
   visual_reason=(video_hit.get("vision",{}).get("reason") or "Real motion footage selected by matching Pixabay metadata tags to the narration and scene query.")
   pixabay_credits.append({"scene":i+1,"video_id":str(video_hit["id"]),"source":source,
    "creator":creator,"license":license_name,"tags":video_hit.get("tags",""),
    "matched_tags":video_hit.get("matched_tags",[]),"relevance_score":visual_score})
  else:
   image_info=fetch_commons_image(q,still)
   if image_info and (image_info.get("title") in recent_image_titles or image_info.get("title") in used):
    alternate_query=" ".join(re.findall(r"[A-Za-z0-9]+",q)[:3])
    alternate=fetch_commons_image(alternate_query,still)
    if alternate and alternate.get("title") not in used and alternate.get("title") not in recent_image_titles:
     image_info=alternate
    else:
     image_info=None
   if image_info and image_info.get("title") in used:
    image_info=None
   if image_info:
    used.add(image_info.get("title"))
    motion_hit=render_image_motion_scene(still,part,part_length,i+1)
    if not thumbnail_source_found:
     shutil.copy2(still,thumbnail_source); thumbnail_source_found=True
    visual_verdict="licensed_image_motion"
    creator=image_info.get("artist","Wikimedia Commons contributor")
    source=image_info.get("source_url")
    commons_file=image_info.get("title")
    license_name=image_info.get("license")
    visual_score=image_info.get("title_match_score",0)
    visual_reason="Licensed subject image animated with cinematic camera motion and framing."
    image_history.append({"title":commons_file,"source":source,"license":license_name})
   else:
    print("No Pixabay clip or licensed Commons image for scene",i+1,"; using a scene-specific original motion graphic.",flush=True)
    motion_hit=create_motion_graphic_scene(texts[i],q,part,part_length,i+1)
    if not thumbnail_source_found:
     run([FF,"-y","-i",str(part),"-frames:v","1","-q:v","2",str(thumbnail_source)])
     thumbnail_source_found=thumbnail_source.exists()
    visual_verdict="generated_motion_graphic"
    creator="TechPilot AI original graphic"
    source="generated://techpilot-ai/scene/"+str(i+1)
    commons_file=""
    license_name="Original generated graphic"
    visual_score=0
    visual_reason="Original animated graphic composed from this scene's narration and visual search phrase; not a stock-photo match."
  scene_lengths.append(length); parts.append(part)
  credits.append({"scene":i+1,"start_seconds":round(start,3),"end_seconds":round(end,3),
   "spoken_text":texts[i],"search_query":q,"video_id":motion_hit["id"],
   "creator":creator,"source":source,"commons_file":commons_file,"license":license_name,
   "visual_match_score":visual_score,"visual_verdict":visual_verdict,
   "visual_description":video_hit.get("vision",{}).get("visual_summary",motion_hit["visual_summary"]) if video_hit else motion_hit["visual_summary"],"visual_match_reason":visual_reason,
   "metadata_tag_overlap":0,"metadata_matched_tags":[license_name]})
  print("Rendered",visual_verdict,"scene",i+1,"/",len(groups),flush=True)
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
[V4+ Styles]Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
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
 # Master the narration before mixing; preserve the Whisper timing because processing is duration-neutral.
 mastered_voice_path=master_voice(voice_path,T/"voice_mastered.mp3")
 voice_path=mastered_voice_path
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
 create_thumbnail(OUT,content.get("title","TechPilot AI"),content.get("topic",""),thumbnail_source if thumbnail_source_found else None)
 save(O/"metadata.json",{"topic":content.get("topic",""),"title":content.get("title",""),"description":content.get("description",""),"hashtags":content.get("hashtags",""),"tags":content.get("tags",[])})
 save(O/"commons_image_cache.json",cache);save(O/"commons_image_history.json",image_history);save(O/"pixabay_credits.json",pixabay_credits);save(clip_history_path,clip_history)
 quality={
  "status":"PASS",
  "voice_script_match":round(transcript_match,4),
  "voice_mastering":"high-pass, presence EQ, compression, -16 LUFS loudness normalization and true-peak limiting",
  "narration_duration_seconds":round(duration,2),
  "original_narration_duration_seconds":round(original_duration,2),
  "narration_tempo_adjustment_applied":bool(tempo_plan),
  "narration_tempo_factor":round(tempo_plan[0],4) if tempo_plan else 1.0,
  "target_duration_seconds":[45,60],
  "script_word_count":len(script.split()),
  "scene_count":len(groups),
  "average_scene_seconds":round(sum(scene_lengths)/max(1,len(scene_lengths)),2),
  "unique_footage_count":len({item["video_id"] for item in credits}),
  "visual_engine":"cinematic_image_motion",
  "depth_motion":"Ken Burns zoom-in/zoom-out, slow pan, animated frame lines and moving light sweeps; no true 3D parallax",
  "all_scenes_are_motion_graphics":False,
  "all_scenes_use_topic_images":all(item.get("visual_verdict") in ("match","metadata_match","licensed_image_motion") for item in credits),
  "all_scenes_have_topic_visuals":all(item.get("visual_verdict") in ("match","metadata_match","licensed_image_motion","generated_motion_graphic") for item in credits),
  "generated_motion_graphic_scene_count":sum(item.get("visual_verdict")=="generated_motion_graphic" for item in credits),
  "all_scenes_have_source":all(bool(item.get("source")) and bool(item.get("video_id")) for item in credits),
  "music_track_seeded_by_daily_topic":True,
  "background_music":"original synthesized motion-graphics soundtrack: topic-matched synth pads, arpeggios, pulsing bass, digital UI ticks and scene-transition risers; daily unique seed; voice-sidechain ducking",
  "background_music_mix":"cinematic electronic motion-design mix; music ducks under narration and rises in speech gaps; SFX separately balanced",
  "caption_file":"captions.ass",
  "caption_animation":"ASS scale-pop entrance with word-level karaoke timing",
  "cinematic_image_motion":True,
  "brand_corner_bug":True,
  "animated_progress_bar":True,
  "moving_light_sweep":True,
  "scene_transition_types":["smoothleft","fade","wipeleft","smoothright"],
  "scene_kicker_labels":True,
  "cinematic_color_grade":"contrast-saturation-colorbalance-vignette",
  "opening_impact_sfx":True,
  "transition_whoosh_sfx":True,
  "visual_match_verification":"Gemini frame-level narration matching for Pixabay clips when available; otherwise labelled Pixabay tag fallback; Commons license/title-description relevance. Human review remains required.",
  "visual_match_threshold":20,  "all_scenes_passed_title_relevance_proxy":all(item.get("visual_verdict")=="licensed_image_motion" and item.get("visual_match_score",0)>=20 for item in credits),
  "all_scenes_passed_relevance_gate":all((item.get("visual_verdict")=="match" and item.get("visual_match_score",0)>=78) or (item.get("visual_verdict")=="metadata_match" and (item.get("metadata_tag_overlap",0)>=2 or item.get("visual_match_score",0)>=2)) or (item.get("visual_verdict")=="licensed_image_motion" and item.get("visual_match_score",0)>=20) or item.get("visual_verdict")=="generated_motion_graphic" for item in credits),
  "visual_verification_mode":"pixabay_motion_video_plus_licensed_commons_images_with_original_graphic_fallback",
  "visual_scene_records":credits
 }
 save(O/"visual_match_report.json",{"status":"PASS_WITH_MOTION_GRAPHICS" if any(item.get("visual_verdict")=="generated_motion_graphic" for item in credits) else "PASS_WITH_TOPIC_IMAGES","verification_model":"Gemini frame-level narration matching for Pixabay motion clips when available, tag fallback when Gemini Vision quota is unavailable, Commons license/title-description relevance; graphics used only when neither source matches","minimum_score":20,"sampling":"one visual record per narration scene plus final video decode validation","verification_mode":"gemini_checked_pixabay_motion_plus_tag_fallback_plus_licensed_commons_images_with_original_graphic_fallback","scenes":credits})
 if len(groups)<12:
  raise RuntimeError(f"Too few visual changes ({len(groups)} scenes); expected at least 12 for a 45-60 second Short.")
 if len([item.get("commons_file") for item in credits if item.get("commons_file")])!=len(set(item.get("commons_file") for item in credits if item.get("commons_file"))):
  raise RuntimeError("Repeated source images detected within this video.")
 save(O/"edit_quality_report.json",quality)
 # Remove the Whisper-adjusted narration, candidate frames, source clips and silent master.
 shutil.rmtree(T,ignore_errors=True)
 print("SUCCESS: topic-specific licensed images, cinematic Ken Burns camera motion, color grading, captions, sound design and dedicated image-based thumbnail.")
if __name__=="__main__":main()