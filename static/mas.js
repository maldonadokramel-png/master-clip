// Master Clip 3: estilos, montaje, portadas, transcribir, publicar, IA y ayuda.
const sel=(o,v)=>Object.entries(o).map(([k,n])=>`<option value="${esc(k)}" ${k===String(v??"")?"selected":""}>${esc(n)}</option>`).join("");
const sendFile=async(u,f)=>{const r=await fetch(u,{method:"POST",headers:{"X-Filename":encodeURIComponent(f.name)},body:f});const j=await r.json();if(!r.ok)throw new Error(j.error||"No se pudo subir");return j};
const flash=(b,t,ms=1600)=>{const o=b.dataset.t||(b.dataset.t=b.textContent);b.textContent=t;setTimeout(()=>b.textContent=o,ms)};
const copyTxt=(t,b)=>navigator.clipboard.writeText(t).then(()=>b&&flash(b,"¡Copiado!"));
const cpath=()=>`/api/projects/${encodeURIComponent(PROJECT.id)}/clips/${encodeURIComponent(CLIP.name)}`;

// ---------------- modo de trabajo
let MODE="clips";
const GO={clips:"Crear clips",subtitulos:"Poner subtítulos",transcribir:"Transcribir"};
const MHELP={clips:"Busca los mejores momentos y crea clips verticales.",subtitulos:"Devuelve el video completo, en su formato, con subtítulos animados.",transcribir:"Solo el texto: con tiempos, SRT, Word y capítulos. También acepta audio."};
$$("#modes input").forEach(i=>i.onchange=()=>{MODE=i.value;$("#go").textContent=GO[MODE];$("#modeHelp").textContent=MHELP[MODE];
  $(".topic").hidden=$("#orders").hidden=MODE!=="clips"});
const baseOpts=opts;
opts=()=>{const o=baseOpts();return Object.assign(o,{mode:MODE,desde:untc($("#pFrom").value||"0")||0,hasta:untc($("#pTo").value||"0")||0,
  look:$("#look").value,music:$("#music").value,layout:$("#two").checked?"dos":"auto"})};
$("#n").oninput=e=>$("#nOut").textContent=+e.target.value?e.target.value:"automático";$("#n").oninput({target:$("#n")});

// ---------------- galeria de estilos
let GAL=null;
function openGallery(target){GAL=target;drawGallery();modal("#styleModal")}
function drawGallery(){const q=$("#gQ").value.trim().toLowerCase(),cur=$(GAL).value;
  $("#gList").innerHTML=Object.entries(STATUS.styles).filter(([,n])=>n.toLowerCase().includes(q)).map(([k,n])=>`<div class="gs ${k===cur?"on":""}" data-g="${esc(k)}" tabindex="0" role="button">
    <div class="gi"><img src="/api/styles/${encodeURIComponent(k)}/muestra" alt="" loading="lazy"><video muted loop playsinline preload="none"></video></div>
    <span>${esc(n)}</span>${STATUS.my_styles.includes(k)?`<button class="x" data-gd="${esc(k)}" title="Borrar este estilo">🗑</button>`:""}</div>`).join("")||'<div class="empty">Ningún estilo con ese nombre.</div>';
  $$("[data-g]").forEach(d=>{const v=d.querySelector("video");
    d.onmouseenter=()=>{if(!v.src)v.src=`/api/styles/${encodeURIComponent(d.dataset.g)}/muestra?anim=1`;v.play().then(()=>v.classList.add("on")).catch(()=>{})};
    d.onmouseleave=()=>{v.pause();v.classList.remove("on")};
    d.onclick=()=>{$(GAL).value=d.dataset.g;$(GAL).dispatchEvent(new Event("change"));$("#styleModal").classList.remove("open")};
    d.onkeydown=e=>{if(e.key==="Enter")d.click()}});
  $$("[data-gd]").forEach(b=>b.onclick=async e=>{e.stopPropagation();if(!confirm("¿Borrar este estilo tuyo?"))return;
    setStyles(await api("/api/styles/"+encodeURIComponent(b.dataset.gd),{method:"DELETE"}));drawGallery()})}
function setStyles(r){STATUS.styles=r.styles;STATUS.my_styles=r.mine;["#style","#edStyle","#bStyle"].forEach(q=>{const v=$(q).value;$(q).innerHTML=sel(r.styles,v)})}
$("#gQ").oninput=drawGallery;$$("[data-gal]").forEach(b=>b.onclick=()=>openGallery(b.dataset.gal));
$("#edStyleSave").onclick=async()=>{const n=$("#edStyleName").value.trim();if(!n){$("#edStyleName").focus();return}
  try{const r=await post("/api/styles",{name:n,settings:{...EDIT.ov,style:$("#edStyle").value,upper:$("[data-o=upper]").checked,cap_font:$("#edFont").value,cap_size:+$("#edSize").value,cap_y:+$("#edCapY").value}});
    setStyles(r);$("#edStyle").value=r.id;$("#edStyleName").value="";$("#edNote").textContent="✅ Estilo guardado. Ya sale en todos los menús."}
  catch(e){$("#edNote").textContent=await errText(e)}};

// ---------------- resultados: buscar, ordenar, marcar, mapa
const VIEW={f:"",s:"score",q:""};
$("#vF").onchange=e=>{VIEW.f=e.target.value;renderClips(PROJECT)};$("#vS").onchange=e=>{VIEW.s=e.target.value;renderClips(PROJECT)};
$("#vQ").oninput=e=>{VIEW.q=e.target.value;clearTimeout(VIEW.t);VIEW.t=setTimeout(()=>renderClips(PROJECT),200)};
function viewClips(p){const plain=t=>String(t||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,""),q=plain(VIEW.q);
  const l=p.clips.filter(c=>(VIEW.f==="star"?c.star:VIEW.f==="pub"?c.published:VIEW.f==="nopub"?!c.published:true)&&(!q||plain(c.title+" "+c.text+" "+(c.hashtags||[]).join(" ")).includes(q)));
  return l.sort(VIEW.s==="time"?(a,b)=>a.start-b.start:VIEW.s==="dur"?(a,b)=>a.final_duration-b.final_duration:(a,b)=>(b.kind?1:0)-(a.kind?1:0)||b.score-a.score)}
function afterClips(p){const stars=p.clips.filter(c=>c.star).length;$("#kitBtn").textContent=stars?`📦 Kit (${stars} ⭐)`:"📦 Kit para redes";
  const d=p.duration;$("#map").hidden=!d||!p.clips.length;
  if(d)$("#map").innerHTML=p.clips.flatMap(c=>(c.segments||[[c.start,c.end]]).map(([a,b])=>`<button title="${esc(c.title)} · ${tc(a)}" data-m="${esc(c.name)}" class="${c.star?"st":""}" style="left:${100*a/d}%;width:${Math.max(.5,100*(b-a)/d)}%"></button>`)).join("")+`<small>0:00</small><small class="r">${fmt(d)}</small>`;
  $$("[data-m]").forEach(b=>b.onclick=()=>{const el=$(`.card[data-name="${b.dataset.m}"]`);if(el){el.scrollIntoView({behavior:"smooth",block:"center"});el.classList.add("hl");setTimeout(()=>el.classList.remove("hl"),1500)}});
  $$("[data-star]").forEach(b=>b.onclick=()=>markClip(b.dataset.star,"star"));$$("[data-done]").forEach(b=>b.onclick=()=>markClip(b.dataset.done,"published"));
  $$("[data-cdel]").forEach(b=>b.onclick=async()=>{if(!confirm("¿Borrar este clip? El video original no se toca."))return;
    await api(`/api/projects/${p.id}/clips/${b.dataset.cdel}`,{method:"DELETE"});p.clips=p.clips.filter(c=>c.name!==b.dataset.cdel);renderClips(p)})}
async function markClip(n,k){const c=PROJECT.clips.find(x=>x.name===n);c[k]=!c[k];await post(`/api/projects/${PROJECT.id}/clips/${n}/marcar`,{[k]:c[k]});renderClips(PROJECT)}

// ---------------- editor: montaje
const toFinal=t=>{const l=CLIP.timeline;if(!l)return t;return (l.intro||0)+t+(l.inserts||[]).filter(([a])=>a<=t-.001).reduce((s,[,d])=>s+d,0)};
const toBase=t=>{const l=CLIP.timeline;if(!l)return t;t-=l.intro||0;if(t<=0)return 0;for(const [a,d] of l.inserts||[]){if(t<=a)break;t=Math.max(a,t-d)}return t};
const now=()=>+($("#edVideo").currentTime||0).toFixed(1);
const VALS={edIntroFx:"intro_fx",edIntroTr:"intro_trans",edIntroSfx:"intro_sfx",edMusic:"music",edOutro:"outro",edLook:"look",edTitleSt:"title_style",edTitleAn:"title_anim",edTitleFont:"title_font",edTitleInk:"title_ink",edTitleBox:"title_box",edFont:"cap_font"};
const NUMS={edIntroSecs:"intro_secs",edMusVol:"music_vol",edOutSecs:"outro_secs",edSize:"cap_size",edCapY:"cap_y",edTitleY:"title_y",edTitleSize:"title_size"};
let MEDIOS={musica:[],cierre:[]};
async function loadMedios(){MEDIOS=await api("/api/medios");const o=(l,n)=>`<option value="">${n}</option>`+l.map(x=>`<option value="${esc(x)}">${esc(x)}</option>`).join("");
  [["#music",MEDIOS.musica,"Sin música"],["#edMusic",MEDIOS.musica,"Sin música"],["#edOutro",MEDIOS.cierre,"(elige un archivo)"],["#bOutro",MEDIOS.cierre,"(ninguno)"]].forEach(([q,l,n])=>{const v=$(q).value;$(q).innerHTML=o(l,n);$(q).value=v})}
$$("[data-add]").forEach(b=>b.onclick=()=>{const [k,q]=b.dataset.add.split(",");const i=document.createElement("input");i.type="file";i.accept=k==="musica"?"audio/*":"image/*,video/*";
  i.onchange=async()=>{if(!i.files[0])return;try{const r=await sendFile("/api/medios/"+k,i.files[0]);await loadMedios();$(q).value=r.name;if(q==="#edOutro")$("[data-o=outro_on]").checked=true}catch(e){$("#edNote").textContent=$("#bNote").textContent=e.message}};i.click()});
const rng=(id)=>{const el=$("#"+id),out=$("#"+id+"Out");if(out)out.textContent=+el.value===0&&(id==="edCapY"||id==="edTitleY")?"auto":["edSize","edTitleSize","edMusVol","edCapY","edTitleY"].includes(id)?Math.round(el.value*100)+"%":(+el.value).toFixed(1)+" s"};
Object.keys(NUMS).forEach(id=>$("#"+id).oninput=()=>rng(id));
async function fillMontage(s){await loadMedios();if(!RLIB.items.length)await loadReact().catch(()=>{});const snd=(MEMES||await api("/api/memes")).sounds;
  $("#edIntroSfx").innerHTML=sel(snd,s.intro_sfx);
  for(const [id,k] of Object.entries(VALS))$("#"+id).value=s[k]??"";for(const [id,k] of Object.entries(NUMS)){$("#"+id).value=s[k]??0;rng(id)}
  EDIT.introAt=s.intro_at??-1;introTxt();
  EDIT.ins=(s.inserts||[]).map(x=>({...x}));EDIT.zooms=(s.zooms&&s.zooms.length?s.zooms:(CLIP.zooms||[])).map(x=>({...x}));EDIT.cams=(s.cams||[]).map(x=>({...x}));
  EDIT.zDirty=false;$("#edSave").disabled=false;drawIns();drawZooms();drawCams();drawLine()}
function introTxt(){$("#edIntroAt").textContent=EDIT.introAt>=0?`Empieza con lo que se dice en el segundo ${EDIT.introAt.toFixed(1)} del clip.`:"Master Clip elige solo la frase más fuerte."}
$("#edIntroSet").onclick=()=>{EDIT.introAt=toBase(now());$("[data-o=intro]").checked=true;introTxt()};$("#edIntroAuto").onclick=()=>{EDIT.introAt=-1;introTxt()};
const rOpts=v=>Object.entries(RLIB.emotions).map(([k,n])=>{const l=RLIB.items.filter(i=>i.emotion===k);return l.length?`<optgroup label="${esc(n)}">${l.map(i=>`<option value="${i.id}" ${i.id===v?"selected":""}>${esc(i.title)}</option>`).join("")}</optgroup>`:""}).join("");
function rows(el,list,html,redraw,dirty){$(el).innerHTML=list.map((x,i)=>`<div class="rpin">${html(x,i)}<button class="x" data-del="${i}" title="Quitar">✕</button></div>`).join("");
  $$(el+" [data-del]").forEach(b=>b.onclick=()=>{list.splice(+b.dataset.del,1);dirty&&dirty();redraw()});
  $$(el+" [data-f]").forEach(n=>n.onchange=()=>{const x=list[+n.dataset.i],k=n.dataset.f;x[k]=n.dataset.at?toBase(+n.value):n.type==="number"||n.type==="range"?+n.value:n.value;dirty&&dirty();redraw()})}
const num=(i,f,v,step=.1,extra="")=>`<input type="number" step="${step}" min="0" data-i="${i}" data-f="${f}" value="${(+v).toFixed(step<.1?2:1)}" ${extra}>`;
function drawIns(){rows("#edInsList",EDIT.ins,(x,i)=>`<select data-i="${i}" data-f="id">${rOpts(x.id)}</select><span class="sub">pausa en</span>${num(i,"at",toFinal(x.at),.1,'data-at="1"')}<span class="sub">dura</span>${num(i,"secs",x.secs||2)}<span class="sub">s</span>`,()=>{drawIns();drawLine()});
  $("#edInsNote").textContent=RLIB.items.length?"El video se congela, sale el meme completo y luego sigue.":"Primero guarda memes o reacciones en la Biblioteca."}
$("#edInsAdd").onclick=()=>{if(!RLIB.items.length){openReact("web");return}const it=RLIB.items[RLIB.items.length-1];EDIT.ins.push({id:it.id,at:+toBase(now()).toFixed(2),secs:+Math.min(it.dur||2,6).toFixed(1)});drawIns();drawLine()};
const zd=()=>EDIT.zDirty=true;
function drawZooms(){rows("#edZList",EDIT.zooms,(x,i)=>`<select data-i="${i}" data-f="type">${sel(STATUS.zooms,x.type)}</select><span class="sub">en</span>${num(i,"t",x.t)}<span class="sub">dura</span>${num(i,"d",x.d)}<span class="sub">fuerza</span><input type="range" min=".05" max=".6" step=".01" data-i="${i}" data-f="amt" value="${x.amt||.16}" style="width:90px">`,()=>{drawZooms();drawLine()},zd);
  $("#edZNote").textContent=EDIT.zooms.length?"":"Sin zooms. Agrega uno o activa los automáticos."}
$("#edZAdd").onclick=()=>{EDIT.zooms.push({t:now(),d:2.5,type:$("#edZType").value,amt:.18});EDIT.zooms.sort((a,b)=>a.t-b.t);zd();drawZooms();drawLine()};
function drawCams(){rows("#edCList",EDIT.cams,(x,i)=>`<span class="sub">desde</span>${num(i,"t",x.t)}<select data-i="${i}" data-f="layout">${sel(STATUS.cams,x.layout)}</select>${x.layout==="fixed"?`<span class="sub">posición</span><input type="range" min="0" max="1" step=".01" data-i="${i}" data-f="x" value="${x.x??.5}" style="width:110px">`:""}${x.layout==="dos"?`<span class="sub">${x.x!=null&&x.x!==""?"personas elegidas a mano":"las 2 personas que más salen"}</span><button class="btn ghost small" data-pick2="${i}">Elegir</button>`:""}`,()=>{drawCams();drawLine()});
  $$("[data-pick2]").forEach(b=>b.onclick=()=>pickTwo(EDIT.cams[+b.dataset.pick2]));
  $("#edCNote").textContent=EDIT.cams.length?"":"Todo el clip usa el encuadre de arriba. Agrega una cámara para cambiar desde un segundo."}
$("#edCAdd").onclick=()=>{EDIT.cams.push({t:now(),layout:$("#edCType").value});EDIT.cams.sort((a,b)=>a.t-b.t);drawCams();drawLine()};
function pickTwo(cam){const f=$("#edFrame"),xs=[];$("#edCNote").textContent="Haz clic sobre las 2 personas en la imagen de arriba (primero la de arriba del clip).";f.scrollIntoView({block:"center",behavior:"smooth"});
  const h=e=>{e.stopImmediatePropagation();const r=f.getBoundingClientRect();xs.push(+((e.clientX-r.left)/r.width).toFixed(3));if(xs.length===2){f.removeEventListener("click",h,true);cam.x=xs[0];cam.x2=xs[1];drawCams();$("#edCNote").textContent="✅ Personas elegidas."}};f.addEventListener("click",h,true)}

// linea de tiempo con bloques que se arrastran y estiran
function drawLine(){const D=CLIP.final_duration||1,box=$("#edLine");const row=(name,l)=>l.length?`<div class="tl"><span>${name}</span><div class="tb">${l.join("")}</div></div>`:"";
  const blk=(k,i,a,d,txt,drag)=>`<button class="${k} ${drag?"dr":""}" data-tk="${k}" data-ti="${i}" style="left:${100*a/D}%;width:${Math.max(.8,100*d/D)}%" title="${esc(txt)} · ${a.toFixed(1)} s">${esc(txt)}${drag===2?"<i></i>":""}</button>`;
  box.innerHTML=row("💬",(CLIP.captions_at||[]).map((c,i)=>blk("cap",i,c.t,c.e-c.t,c.w)))+row("🔍",(EDIT.zooms||[]).map((z,i)=>blk("zoom",i,z.t,z.d,STATUS.zooms[z.type]||"",2)))
   +row("🎥",(EDIT.cams||[]).map((c,i)=>blk("cam",i,c.t,((EDIT.cams[i+1]||{}).t??D)-c.t,STATUS.cams[c.layout],1)))
   +row("⏸",(EDIT.ins||[]).map((x,i)=>blk("ins",i,toFinal(x.at),x.secs||2,(rItem(x.id)||{}).title||"Meme",2)))
   +row("😂",(EDIT.pins||[]).map((x,i)=>blk("pin",i,+x.t,+x.secs||1.6,(rItem(x.id)||{}).title||"Reacción",2)))
   +row("💥",(EDIT.fx||[]).map((x,i)=>blk("fx",i,+x.t,1,(MEMES&&MEMES.fx[x.type])||x.type,1)))+'<div class="ph" id="edPh"></div>';setTimeout(()=>$("#edVideo").dispatchEvent(new Event("timeupdate")),0);
  const g={zoom:()=>EDIT.zooms,cam:()=>EDIT.cams,ins:()=>EDIT.ins,pin:()=>EDIT.pins,fx:()=>EDIT.fx};
  box.querySelectorAll("[data-tk]").forEach(b=>{const k=b.dataset.tk,i=+b.dataset.ti;if(k==="cap"){b.onclick=()=>{$("#edVideo").currentTime=CLIP.captions_at[i].t};return}
    b.onpointerdown=e=>{e.preventDefault();const x=g[k]()[i],w=b.parentElement.clientWidth,x0=e.clientX,st=e.target.tagName==="I",len=k==="zoom"?"d":"secs";
      const t0=k==="ins"?toFinal(x.at):+x.t,d0=+(x[len]||1.6);let mv=false;
      const m=v=>{const dt=(v.clientX-x0)/w*D;if(Math.abs(v.clientX-x0)>2)mv=true;if(!mv)return;
        if(st){x[len]=+Math.max(.4,Math.min(D-t0,d0+dt)).toFixed(1);b.style.width=100*x[len]/D+"%"}
        else{const t=Math.max(0,Math.min(D-.2,t0+dt));if(k==="ins")x.at=+toBase(t).toFixed(2);else x.t=+t.toFixed(1);b.style.left=100*t/D+"%"}};
      const up=()=>{removeEventListener("pointermove",m);removeEventListener("pointerup",up);if(!mv){$("#edVideo").currentTime=t0;return}
        if(k==="zoom")zd();if(k==="pin")EDIT.pinsDirty=true;if(k==="fx")EDIT.fxDirty=true;
        if(k!=="ins")g[k]().sort((a,c)=>a.t-c.t);({zoom:drawZooms,cam:drawCams,ins:drawIns,pin:drawPins,fx:drawFx})[k]();drawLine()};
      addEventListener("pointermove",m);addEventListener("pointerup",up)}})}
$("#edVideo").addEventListener("timeupdate",()=>{const p=$("#edPh"),v=$("#edVideo");if(p&&v.duration&&!v.src.endsWith("/fuente"))p.style.left=`calc(26px + (100% - 26px) * ${v.currentTime/v.duration})`});
$("#edTabs").addEventListener("click",()=>drawLine());
function montageOv(ov){for(const [id,k] of Object.entries(VALS))ov[k]=$("#"+id).value;for(const [id,k] of Object.entries(NUMS))ov[k]=+$("#"+id).value;
  ov.intro_at=EDIT.introAt;ov.inserts=EDIT.ins;ov.cams=EDIT.cams;if(EDIT.zDirty){ov.zooms=EDIT.zooms;if(!EDIT.zooms.length)ov.zoom_auto=false}return ov}
$("#edTrGo").onclick=async()=>{const b=$("#edTrGo");b.disabled=true;$("#edTrNote").textContent="La IA está traduciendo…";
  try{const r=await post(cpath()+"/traducir",{lang:$("#edTrLang").value});$("#edText").value=r.text;EDIT.text0=r.text;$("#edKw").value=r.keywords.join(", ");$("#edTrNote").textContent="✅ Traducido. Revísalo y pulsa «Guardar y exportar»."}
  catch(e){$("#edTrNote").textContent=await errText(e)}b.disabled=false};

// ---------------- editor: portada
let COVER=null,cT=null;
async function fillCover(){COVER=null;const box=$("#cvImg");box.removeAttribute("src");$("#cvNote").textContent="Buscando el mejor fotograma…";
  try{const r=await api(cpath()+"/portada");COVER=r.cover;$("#cvDesigns").innerHTML=Object.entries(STATUS.covers).map(([k,d])=>`<label><input type="radio" name="cvd" value="${k}" ${k===COVER.design?"checked":""}><span>${esc(d.name)}</span></label>`).join("");
    $$("#cvDesigns input").forEach(i=>i.onchange=()=>{COVER.design=i.value;COVER.color=COVER.accent="";cvColors();cvDraw()});
    $("#cvText").value=COVER.text;$("#cvFont").value=COVER.font||"";$("#cvSize").value=COVER.size;$("#cvDark").value=COVER.dark;$("#cvY").value=COVER.y;$("#cvLines").value=COVER.lines||0;
    $("#cvFrames").innerHTML=r.times.map(t=>`<img src="/api/projects/${PROJECT.id}/frame?t=${t}" data-ct="${t}" alt="Fotograma" loading="lazy">`).join("");
    $$("#cvFrames img").forEach(i=>i.onclick=()=>{COVER.frame=+i.dataset.ct;COVER.image="";cvDraw()});
    $("#cvSaved").innerHTML=r.file?`Este clip ya tiene portada. <a href="/media/${PROJECT.id}/${r.file}?dl=1"><b>Descargarla</b></a>`:"";cvColors();cvDraw()}
  catch(e){$("#cvNote").textContent=await errText(e)}}
function cvColors(){const d=STATUS.covers[COVER.design]||{};$("#cvCol").value=COVER.color||d.color;$("#cvAcc").value=COVER.accent||d.accent}
function cvDraw(){clearTimeout(cT);cT=setTimeout(async()=>{if(!COVER)return;try{const r=await fetch(cpath()+"/portada/ver",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({cover:COVER,aspect:$("#edAspect").value})});
    if(!r.ok)throw r;const old=$("#cvImg").src;$("#cvImg").src=URL.createObjectURL(await r.blob());if(old.startsWith("blob:"))URL.revokeObjectURL(old);$("#cvNote").textContent=""}catch(e){$("#cvNote").textContent=await errText(e)}},180)}
[["#cvText","text"],["#cvFont","font"],["#cvSize","size"],["#cvDark","dark"],["#cvY","y"],["#cvLines","lines"],["#cvCol","color"],["#cvAcc","accent"]].forEach(([q,k])=>$(q).oninput=e=>{if(!COVER)return;COVER[k]=["size","dark","y","lines"].includes(k)?+e.target.value:e.target.value;cvDraw()});
$("#cvHere").onclick=()=>{const b=toBase(now());let left=b;const seg=(CLIP.segments||[[CLIP.start,CLIP.end]]);COVER.frame=seg[seg.length-1][1]-.2;for(const [a,z] of seg){if(left<=z-a){COVER.frame=a+left;break}left-=z-a}COVER.image="";cvDraw()};
$("#cvGrid").onchange=e=>$("#cvBox").classList.toggle("grid4",e.target.checked);
$("#cvBg").onclick=()=>{const i=document.createElement("input");i.type="file";i.accept="image/*";i.onchange=async()=>{if(!i.files[0])return;try{COVER.image=(await sendFile(cpath()+"/portada/fondo",i.files[0])).image;cvDraw()}catch(e){$("#cvNote").textContent=e.message}};i.click()};
$("#cvSave").onclick=async()=>{const b=$("#cvSave");b.disabled=true;try{const r=await post(cpath()+"/portada",{cover:COVER,aspect:$("#edAspect").value});CLIP.cover_file=r.file;$("#cvSaved").innerHTML=`✅ Portada guardada junto al clip. <a href="/media/${PROJECT.id}/${r.file}?dl=1"><b>Descargarla</b></a>`}catch(e){$("#cvNote").textContent=await errText(e)}b.disabled=false};
$('#edTabs [data-p="cover"]').addEventListener("click",()=>{if(!COVER||COVER._c!==CLIP.name)fillCover().then(()=>COVER&&(COVER._c=CLIP.name))});

// ---------------- ideas de titulos
const ideaBtns=(l,cls)=>l.map(t=>`<button data-${cls}="${esc(t)}">${esc(t)}</button>`).join("");
$("#edIdeas").onclick=async()=>{const b=$("#edIdeas");b.disabled=true;$("#edIdNote").textContent="Pensando títulos…";
  try{const r=await post(cpath()+"/ideas");$("#edIdNote").textContent=r.note||(r.ai?`Con ${r.ai}. Pulsa una para usarla.`:"");
    $("#edIdList").innerHTML=`<small>Títulos para publicar</small>${ideaBtns(r.titles,"it")}<small>Frases para el video</small>${ideaBtns(r.hooks,"ih")}`;
    $$("[data-it]").forEach(x=>x.onclick=()=>{$("#edPTitle").value=x.dataset.it;if(r.ai){$("#edDesc").value=r.description;$("#edTags").value=r.hashtags.join(" ")}});
    $$("[data-ih]").forEach(x=>x.onclick=()=>{$("#edHook").value=x.dataset.ih;$("[data-o=title_on]").checked=true;$("#edNote").textContent="Título en pantalla cambiado. Pulsa «Guardar y exportar»."})}
  catch(e){$("#edIdNote").textContent=await errText(e)}b.disabled=false};

// ---------------- transcripcion
let TR=null;
async function openTranscript(pid){TR=await api(`/api/projects/${encodeURIComponent(pid)}/transcripcion`);TR.id=pid;$("#tTitle").textContent=""+(TR.title||"Transcripción");$("#tQ").value="";
  $("#tExp").innerHTML=Object.entries(STATUS.exports).map(([k,n])=>`<a class="btn ghost small" href="/api/projects/${encodeURIComponent(pid)}/exportar/${k}">⬇ ${esc(n)}</a>`).join("");
  $("#tChap").value=(TR.chapters||[]).map(c=>`${c.t} ${c.title}`).join("\n");$("#tClips").hidden=!TR.has_video;
  $("#tVid").src=`/api/projects/${encodeURIComponent(pid)}/fuente`;$("#tNote").textContent="";drawIdeas(TR.ideas);drawT();modal("#trModal")}
function drawT(){const plain=t=>t.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,""),q=plain($("#tQ").value.trim());const l=TR.lines.filter(x=>!q||plain(x.text).includes(q));
  $("#tCount").textContent=q?`${l.length} resultado${l.length===1?"":"s"}`:`${TR.lines.length} frases`;
  $("#tLines").innerHTML=l.slice(0,3000).map(x=>`<div data-tl="${x.s}"><b>${tc(Math.floor(x.s))}</b><span>${esc(x.text)}</span></div>`).join("")||'<div class="empty">No aparece esa palabra.</div>'}
$("#tQ").oninput=()=>{clearTimeout(VIEW.tt);VIEW.tt=setTimeout(drawT,200)};
$("#tLines").onclick=e=>{const d=e.target.closest("[data-tl]");if(d){$("#tVid").currentTime=+d.dataset.tl;$("#tVid").play().catch(()=>{})}};
$("#tCopy").onclick=e=>copyTxt(TR.lines.map(x=>x.text).join(" "),e.target);
$("#tChapSave").onclick=async e=>{await post(`/api/projects/${TR.id}/capitulos`,{text:$("#tChap").value});flash(e.target,"✅ Guardado")};
$("#tChapCopy").onclick=e=>copyTxt($("#tChap").value,e.target);
$("#tChat").onclick=async e=>copyTxt((await api(`/api/projects/${TR.id}/para-chat?que=titulos`)).text,e.target);
function drawIdeas(r){$("#tIdeas").innerHTML=r?`${r.note?`<small>${esc(r.note)}</small>`:""}<small>Títulos (clic para copiar)</small>${ideaBtns(r.titles||[],"tc")}<small>Descripción</small>${ideaBtns([[r.description,(r.hashtags||[]).join(" ")].filter(Boolean).join("\n\n")],"tc")}`:"";
  $$("[data-tc]").forEach(b=>b.onclick=()=>copyTxt(b.dataset.tc,b))}
$("#tGen").onclick=async()=>{const b=$("#tGen");b.disabled=true;$("#tNote").textContent="Leyendo el video entero…";try{const r=await post(`/api/projects/${TR.id}/ideas`);drawIdeas(r);if(r.chapters&&r.chapters.length)$("#tChap").value=r.chapters.map(c=>`${c.t} ${c.title}`).join("\n");$("#tNote").textContent=""}catch(e){$("#tNote").textContent=await errText(e)}b.disabled=false};
$("#tClips").onclick=async()=>{try{const o=opts();o.mode="clips";const r=await post("/api/jobs",{project:TR.id,opts:o});current=r.id;closeModal("#trModal");$("#tVid").pause();poll();scrollTo({top:0,behavior:"smooth"})}catch(e){$("#tNote").textContent=await errText(e)}};
const closeModal=q=>$(q).classList.remove("open");
$("#trBtn").onclick=()=>PROJECT&&openTranscript(PROJECT.id);
$("#cChat").onclick=async e=>{await copyTxt((await api(`/api/projects/${PROJECT.id}/para-chat?n=8`)).text,e.target);$("#cWarn").innerHTML="<div>Copiado. Pégalo en ChatGPT, Claude o Gemini, copia su respuesta y pégala arriba.</div>"};

// ---------------- publicaciones
let PUBS=null,ACC=null;
const when=t=>new Date(t*1000).toLocaleString("es-DO",{weekday:"short",day:"numeric",month:"short",hour:"numeric",minute:"2-digit"});
const localDT=ms=>new Date(ms-new Date(ms).getTimezoneOffset()*6e4).toISOString().slice(0,16);
const PST={pendiente:"⏳ Programado (aviso)",toca:"🔔 ¡Toca publicarlo!",subiendo:"⬆ Subiendo",programado:"Programado en Zernio",enviado:"📤 Enviado",borrador:"📝 Borrador en Zernio",publicado:"✅ Publicado",error:"⚠ Falló"};
async function loadPubs(){PUBS=await api("/api/publicaciones");const due=PUBS.items.filter(e=>e.status==="toca");$("#pubBtn").textContent="Publicaciones"+(due.length?` (${due.length})`:"");
  for(const e of due)if(!sessionStorage.getItem("av"+e.id)){sessionStorage.setItem("av"+e.id,1);notify("Toca publicar: "+e.texts.title)}
  if($("#pubModal").classList.contains("open")&&!document.activeElement.closest?.("#pList"))drawPubs()}
function drawPubs(){const up=e=>["pendiente","toca","programado","subiendo","error"].includes(e.status);const L=[...PUBS.items.filter(up).sort((a,b)=>(a.when||a.created)-(b.when||b.created)),...PUBS.items.filter(e=>!up(e))];
  $("#pList").innerHTML=L.length?L.map(e=>`<div class="pub ${e.status}"><img src="/media/${esc(e.project)}/${esc(e.thumb||"")}" alt=""><div class="t"><b>${esc(e.texts.title)}</b>
     <div class="meta">${PST[e.status]||e.status}${e.status==="subiendo"?` ${e.progress}%`:""} · ${esc(e.targets.map(t=>PUBS.nets[t.platform]+(e.via==="zernio"?" @"+t.name:"")).join(", "))}${e.when?" · "+when(e.when):""}</div>${e.error?`<div class="err small-note">${esc(e.error)}</div>`:""}
     <div class="row" style="margin-top:6px">${e.status==="toca"||e.status==="pendiente"?`<button class="btn ghost small" data-pc="${e.id}">Copiar texto</button><button class="btn ghost small" data-pr="${e.id}">📂 Ver video</button>${e.targets.map(t=>`<button class="btn ghost small" data-po="${t.platform}">Abrir ${esc(PUBS.nets[t.platform])} ↗</button>`).join("")}<button class="btn primary small" data-pok="${e.id}">✅ Ya lo publiqué</button>`:""}
      ${e.status==="error"&&e.via==="zernio"?`<button class="btn primary small" data-pre="${e.id}">Reintentar</button>`:""}${["pendiente","toca","programado"].includes(e.status)?`<input type="datetime-local" data-pt="${e.id}" value="${e.when?localDT(e.when*1000):""}" aria-label="Cambiar hora">`:""}</div></div>
     <button class="x" data-px="${e.id}" title="${["pendiente","programado","borrador"].includes(e.status)?"Cancelar":"Quitar de la lista"}">✕</button></div>`).join(""):'<div class="empty">Nada programado. Abre un clip, ve a Publicar y elige día y hora.</div>';
  const by=id=>PUBS.items.find(e=>e.id===id),act=async(f)=>{try{await f();$("#pNote").textContent=""}catch(e){$("#pNote").textContent=await errText(e)}PUBS=await api("/api/publicaciones");drawPubs()};
  $$("[data-pc]").forEach(b=>b.onclick=()=>copyTxt(by(b.dataset.pc).texts.caption,b));$$("[data-po]").forEach(b=>b.onclick=()=>post("/api/open-upload/"+b.dataset.po));
  $$("[data-pr]").forEach(b=>b.onclick=()=>{const e=by(b.dataset.pr);post(`/api/projects/${e.project}/clips/${e.clip}/reveal`)});
  $$("[data-pok]").forEach(b=>b.onclick=()=>act(()=>post(`/api/publicaciones/${b.dataset.pok}/hecho`)));$$("[data-pre]").forEach(b=>b.onclick=()=>act(()=>post(`/api/publicaciones/${b.dataset.pre}/reintentar`)));
  $$("[data-pt]").forEach(i=>i.onchange=()=>{const t=new Date(i.value).getTime()/1000;i.blur();if(t)act(()=>post(`/api/publicaciones/${i.dataset.pt}/hora`,{when:t}))});
  $$("[data-px]").forEach(b=>b.onclick=()=>{const e=by(b.dataset.px);if(["pendiente","programado"].includes(e.status)&&!confirm("¿Cancelar esta publicación?"))return;act(()=>api("/api/publicaciones/"+e.id,{method:"DELETE"}))});
  $("#pZst").innerHTML=PUBS.zernio?"✅ Zernio conectado.":"Sin conectar.";$("#pTst").innerHTML=PUBS.telegram?"✅ Telegram conectado.":"Sin conectar."}
$("#pubBtn").onclick=async()=>{await loadPubs();drawPubs();modal("#pubModal")};
$("#pZsave").onclick=async()=>{const b=$("#pZsave");b.disabled=true;$("#pNote").textContent="Comprobando la clave…";try{const r=await post("/api/publicaciones/conectar",{zernio:$("#pZkey").value});$("#pZkey").value="";ACC=null;await loadPubs();drawPubs();
    $("#pNote").textContent=r.accounts?(r.accounts.length?"✅ Cuentas: "+r.accounts.map(a=>`${PUBS.nets[a.platform]} @${a.name}`).join(", "):"Clave correcta, pero todavía no conectaste ninguna red en zernio.com."):"Zernio desconectado."}catch(e){$("#pNote").textContent=await errText(e)}b.disabled=false};
$("#pTsave").onclick=async()=>{await post("/api/publicaciones/conectar",{telegram_token:$("#pTtok").value,telegram_chat:$("#pTchat").value});$("#pTtok").value="";await loadPubs();drawPubs();$("#pNote").textContent="Guardado."};
async function fillPost(){PUBS=await api("/api/publicaciones");$("#puWhen").value=localDT(Date.now()+36e5);$("#puNote").textContent="";$("#puTg").hidden=!PUBS.telegram;
  $("#puVia").innerHTML=(PUBS.zernio?'<option value="zernio">Publicar solo (Zernio)</option>':"")+'<option value="calendario">Que me avise a la hora (gratis)</option>';puUI()}
async function puUI(){const z=$("#puVia").value==="zernio";$("#puMode").parentElement.hidden=!z;$("#puTt").hidden=$("#puCons").hidden=!z;$("#puWhenW").hidden=z&&$("#puMode").value!=="programar";
  if(z){if(!ACC)try{ACC=(await api("/api/publicaciones/cuentas")).accounts}catch(e){ACC=null;$("#puNote").textContent=await errText(e)}
    $("#puNets").innerHTML=(ACC||[]).map(a=>`<label class="toggle"><input type="checkbox" value="${esc(a.id)}" ${a.ok?"checked":"disabled"}> ${PUBS.nets[a.platform]} @${esc(a.name)}${a.ok?"":" (reconéctala en Zernio)"}</label>`).join("")||'<span class="small-note">Conecta tus redes en zernio.com.</span>'}
  else $("#puNets").innerHTML=Object.entries(PUBS.nets).map(([k,n])=>`<label class="toggle"><input type="checkbox" value="${k}" ${k==="tiktok"||k==="instagram"?"checked":""}> ${n}</label>`).join("");
  $("#puGo").textContent=z?{ahora:"Publicar ahora",programar:"Programar",borrador:"Guardar borrador"}[$("#puMode").value]:"Programar aviso"}
$("#puVia").onchange=$("#puMode").onchange=puUI;
$("#puGo").onclick=async()=>{const z=$("#puVia").value==="zernio",ids=$$("#puNets input:checked").map(i=>i.value),mode=z?$("#puMode").value:"programar";
  if(z&&mode==="ahora"&&!confirm(`¿Publicar este clip ahora en ${ids.length} cuenta${ids.length===1?"":"s"}?`))return;const b=$("#puGo");b.disabled=true;
  try{await post(cpath()+"/publicar",{via:z?"zernio":"calendario",mode,when:new Date($("#puWhen").value).getTime()/1000,accounts:ids,nets:ids,tiktok_inbox:$("#puInbox").checked,title:$("#edPTitle").value,
      caption:[$("#edPTitle").value,$("#edDesc").value!==$("#edPTitle").value?$("#edDesc").value:"",$("#edTags").value,CLIP.settings.footer].map(x=>(x||"").trim()).filter(Boolean).join("\n\n")});
    $("#puNote").textContent="✅ Listo. Míralo en Publicar.";loadPubs()}catch(e){$("#puNote").textContent=await errText(e)}b.disabled=false};
$("#puTg").onclick=async()=>{const b=$("#puTg");b.disabled=true;$("#puNote").textContent="Enviando a Telegram…";try{await post(cpath()+"/telegram");$("#puNote").textContent="✅ Enviado a tu Telegram."}catch(e){$("#puNote").textContent=await errText(e)}b.disabled=false};

// ---------------- proveedor de IA
let IAS=null;
async function iaDraw(){IAS=await api("/api/ia");$("#iaProv").innerHTML=Object.entries(IAS.providers).map(([k,p])=>`<option value="${k}" ${k===IAS.provider?"selected":""}>${esc(p.name)}${p.has_key?" ✓":""}</option>`).join("");iaUI()}
async function iaUI(models){const k=$("#iaProv").value,p=IAS.providers[k];$("#iaLocal").hidden=k!=="local";$("#aiGo").hidden=k!=="local";$("#iaKeyBox").hidden=k==="local";$("#iaNote").textContent="";if(k==="local")return;
  $("#iaWhere").textContent=p.where;$("#iaKey").value="";$("#iaKey").placeholder=p.has_key?"Clave guardada. Pega otra para cambiarla.":"Pega aquí tu clave";$("#iaForget").hidden=!p.has_key;
  $("#iaModel").innerHTML=models?models.map(m=>`<option ${m===p.model?"selected":""}>${esc(m)}</option>`).join(""):p.model?`<option>${esc(p.model)}</option>`:"<option value=''>(primero conecta la clave)</option>"}
$("#iaProv").onchange=async()=>{if($("#iaProv").value==="local"){await post("/api/ia",{provider:"local"});iaChip()}iaUI()};
$("#iaConn").onclick=async()=>{const b=$("#iaConn"),k=$("#iaProv").value;b.disabled=true;$("#iaNote").textContent="Conectando…";try{const r=await post("/api/ia",{provider:k,key:$("#iaKey").value});IAS=r;await iaUI(r.models);$("#iaNote").textContent="✅ Clave correcta. Elige el modelo y pulsa «Usar este modelo»."}catch(e){$("#iaNote").textContent=await errText(e)}b.disabled=false};
$("#iaUse").onclick=async()=>{const k=$("#iaProv").value,m=$("#iaModel").value;if(!m)return;$("#iaNote").textContent="Guardando…";try{const r=await post("/api/ia",{provider:k,model:m});IAS=r;await iaUI(r.models);$("#iaNote").textContent="✅ IA activa: "+r.active;iaChip()}catch(e){$("#iaNote").textContent=await errText(e)}};
$("#iaForget").onclick=async()=>{await post("/api/ia",{provider:$("#iaProv").value,forget:true});await iaDraw();iaChip()};
async function iaChip(){const s=await api("/api/ia");STATUS.ai=s.active;$("#chipAi").innerHTML=`IA: <b>${s.active?esc(s.active):"reglas · activar"}</b>`;$("#chipAi").classList.toggle("on",!!s.active)}

// ---------------- ayuda
$("#helpBtn").onclick=async()=>{modal("#helpModal");const h=await api("/api/hardware");
  $("#hwBox").innerHTML=`<b>Tu ordenador</b><br>${h.card?`Tarjeta ${esc(h.card)} (${h.vram} GB) · `:""}${h.cpu} núcleos · exporta con: ${esc(h.encoder)}.<br>Te recomiendo: transcripción <b>${h.whisper==="medium"?"Buena":"Rápida"}</b> e IA local <b>${esc(h.model)}</b>.`+(h.fast?"":"<br>Sin tarjeta NVIDIA ni Mac M1 o superior la transcripción va más lenta: usa «Solo una parte del video» para probar.")};

// ---------------- marca: opciones nuevas
const BNEW={bLogoScale:"logo_scale",bLogoAlpha:"logo_alpha",bTitleSt:"title_style",bTitleAn:"title_anim",bTitleFont:"title_font",bTitleInk:"title_ink",bTitleBox:"title_box",bTitleSize:"title_size",bCover:"cover_design",bFooter:"footer",bRules:"title_rules",bOutro:"outro"};
const BCHK={bLogoShadow:"logo_shadow",bOutroOn:"outro_on",bCoverAuto:"cover_auto"};
async function fillBrand(b){await loadMedios();for(const [i,k] of Object.entries(BNEW))$("#"+i).value=b[k]??"";for(const [i,k] of Object.entries(BCHK))$("#"+i).checked=!!b[k];
  $("#bOvPrev").style.backgroundImage=b.has_overlay?`url(/brand/marco?v=${Date.now()})`:"none"}
const brandNew=()=>{const o={};for(const [i,k] of Object.entries(BNEW))o[k]=$("#"+i).type==="range"?+$("#"+i).value:$("#"+i).value;for(const [i,k] of Object.entries(BCHK))o[k]=$("#"+i).checked;return o};
$("#bOvPick").onclick=()=>{const i=document.createElement("input");i.type="file";i.accept="image/png";i.onchange=async()=>{if(!i.files[0])return;try{await sendFile("/api/brand/marco",i.files[0]);$("#bOvPrev").style.backgroundImage=`url(/brand/marco?v=${Date.now()})`}catch(e){$("#bNote").textContent=e.message}};i.click()};
$("#bOvDel").onclick=async()=>{await api("/api/brand/marco",{method:"DELETE"});$("#bOvPrev").style.backgroundImage="none"};

async function initMas(){$("#look").innerHTML=$("#edLook").innerHTML=sel(STATUS.looks);$("#edIntroFx").innerHTML=sel(STATUS.intro_fx);$("#edIntroTr").innerHTML=sel(STATUS.intro_trans);$("#edZType").innerHTML=sel(STATUS.zooms);
  $("#edCType").innerHTML=sel(STATUS.cams,"dos");$("#edTitleSt").innerHTML=$("#bTitleSt").innerHTML=sel(STATUS.title_styles);$("#edTitleAn").innerHTML=$("#bTitleAn").innerHTML=sel(STATUS.title_anims);$("#edTrLang").innerHTML=sel(STATUS.langs);
  $("#bCover").innerHTML=sel(Object.fromEntries(Object.entries(STATUS.covers).map(([k,v])=>[k,v.name])));
  $("#edFont").innerHTML=$("#cvFont").innerHTML=$("#edTitleFont").innerHTML=$("#bTitleFont").innerHTML='<option value="">(la del diseño)</option>'+STATUS.fonts.map(f=>`<option>${esc(f)}</option>`).join("");await loadMedios();loadPubs();setInterval(()=>loadPubs().catch(()=>{}),15000)}
