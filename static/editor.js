// Master Clip 4 - editor a pantalla completa: paneles, vista en vivo, historial y linea de tiempo.
const V=$("#edVideo"),ED=$("#editor"),LV={n:0,base:"",url:"",busy:false},HIS={cur:null,undo:[],redo:[],clean:""};
let TOK=[],PICK=null,ZL=1,SNAP=store.get("snap",true),LOADING=true,HASLOGO=false,LTAB="text",STRIP="";
const opened=()=>ED.classList.contains("open");
// ---------------- estructura
(function build(){const sheet=ED.querySelector(".sheet"),P=k=>ED.querySelector(`.pane[data-p="${k}"]`),up=q=>$(q).closest(".field"),lab=k=>ED.querySelector(`[data-o="${k}"]`).closest("label");
  const box=(t,...n)=>{const b=mk(`<div class="box"><b>${t}</b></div>`);hid.append(b);b.append(...n.filter(Boolean));return b},row=(...n)=>{const r=mk('<div class="row"></div>');r.append(...n);return r};
  const cols=(p,...n)=>{const c=mk('<div class="cols"></div>');c.append(...n);p.append(c)};
  const mont=[...P("mont").children],[bIntro,bIns,bMus,bLook,bOut]=mont,fr=[...P("frame").children],[fAsp,fLay,fFr,fX,bCam,bZoom]=fr;
  const oldText=P("text"),oldLook=P("look"),oldVoice=P("voice"),oldReact=P("react"),oldMeme=P("meme"),oldPost=P("post"),oldTrim=P("trim"),oldFrame=P("frame"),oldMont=P("mont");
  const N={};["text","hook","frame","fx","voice","cover","post","ia","clips"].forEach(k=>N[k]=k==="cover"||k==="post"?P(k):hid.appendChild(mk(`<div class="pane" data-p="${k}_"></div>`)));
  // subtitulos
  const L=mk('<div></div>'),R=mk('<div></div>');N.text.append(L,R);L.append(mk('<div id="stG"></div>'));
  const cu=mk('<details class="orders" style="margin-top:12px"><summary>Colores, letra y posición</summary></details>');cu.append(row(up("#edSwColor"),up("#edSwKw")),row(up("#edFont"),up("#edSize"),up("#edCapY")),row(up("#edStyleName"),$("#edStyleSave")));cu.querySelectorAll(".row").forEach(r=>r.style.marginBottom="10px");L.append(cu);
  const all=mk('<details class="orders" style="margin-top:12px"><summary>Editar todo el texto junto</summary></details>');all.append(up("#edText"));
  R.append(mk('<div class="small-note" style="margin-bottom:8px">Escribe sobre una línea para corregirla. La papelera la quita de la pantalla (la voz sigue). La llave resalta su palabra más importante.</div>'),mk('<div id="lns"></div>'),all,mk('<div style="height:10px"></div>'),up("#edKw"),row($("#edResetText")));N.text.append(L,R);
  // gancho
  const tit=box("Título en pantalla",up("#edHook"),up("#edTitleSt"),row(up("#edTitleFont"),up("#edTitleSize")),row(up("#edTitleInk"),up("#edTitleBox")),row(up("#edTitleAn"),up("#edTitleSecs")),up("#edTitleY"));$("#edTitleSt").hidden=true;$("#edTitleSt").after(mk('<div id="ttG" class="ttg"></div>'));
  const mm=box("Texto de meme",up("#edMLay"),up("#edMTop"),$("#edMBotW"),mk('<div class="small-note">Con una plantilla de meme, el título no sale.</div>'));N.hook.append(tit);cols(N.hook,bIntro,mm);
  // video
  const trim=box("Recorte",$("#edSegBox"),$("#edTrimBox")),enc=box("Encuadre",fLay,fFr,fX);N.fAsp=fAsp;cols(N.frame,trim,enc,bCam,bLook,bOut);
  // efectos
  const rea=box("Reacciones",...oldReact.children),mc=[...oldMeme.children],iHr=mc.findIndex(x=>x.tagName==="HR"),fx=box("Efectos con sonido",...mc.slice(iHr+1)),br=box("B-roll",lab("broll"),$("#edBrollInfo"));cols(N.fx,bZoom,rea,bIns,fx,br);
  // audio
  const vo=box("Voz en off",up("#edVo"),row(up("#edVoice"),up("#edSpeed")),row($("#edVoHook"),$("#edVoPlay"),$("#edVoNote")),$("#edVoAudio"),lab("vo_hook"));cols(N.voice,bMus,vo,box("Sonido original",lab("audio_enhance")));
  // IA
  const ide=box("Títulos y frases",$("#edIdeas").parentElement,$("#edIdList")),tr=$("#edTrGo").closest(".box"),sg=box("Textos de meme en dominicano",$("#edMSug").parentElement,$("#edMList"));cols(N.ia,ide,tr,sg);
  N.clips.append(mk('<div id="edCl" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px"></div>'));
  const tg=["captions","title_on","logo_on","progress","overlay_on","emojis","upper","remove_silence","remove_fillers"].map(lab);
  hid.append($("#edStyle"),fAsp,$("#edTitle"));[oldText,oldLook,oldVoice,oldReact,oldMeme,oldTrim,oldFrame,oldMont].forEach(p=>p.remove());
  // pestanas
  const TB=$("#edTabs"),tabs=Object.fromEntries([...TB.children].map(t=>[t.dataset.p,t])),plan=[["text","text","Subtítulos"],["look","hook","Gancho"],["frame","frame","Video"],["react","fx","Efectos"],["voice","voice","Audio"],["cover","cover","Portada"],["post","post","Publicar"],["meme","ia","IA"],["mont","clips","Clips"]];
  plan.forEach(([o,k,n])=>{const t=tabs[o];t.dataset.p=k;t.textContent=n;t.setAttribute("role","tab");t.tabIndex=0;t.onkeydown=e=>{if(e.key==="Enter")t.click()};TB.append(t);N[k].dataset.p=k;N[k].classList.remove("on")});tabs.trim.remove();
  const eed=mk('<div class="pan" id="eed"><div class="pb0"></div></div>');eed.prepend(TB);plan.forEach(([,k])=>eed.lastElementChild.append(N[k]));
  const prop=mk(`<div class="pan" id="eprop"><div class="ph1">Propiedades<span class="g"></span></div><div class="pb0"><div class="pr0" id="prS" hidden></div><div class="pr0" id="prC"><h4>Clip</h4><div class="sg fill" id="prA">${["9:16","1:1","4:5","16:9"].map(a=>`<button data-a="${a}" style="padding:7px 4px">${a}</button>`).join("")}</div><select id="prL" aria-label="Encuadre"></select><div class="small-note" id="prD"></div><hr><h4>Mostrar</h4></div></div></div>`);
  prop.querySelector("#prC").append(...tg.slice(0,7),mk("<hr>"),mk("<h4>Limpiar</h4>"),...tg.slice(7),mk('<div class="small-note">Haz clic en un bloque de la línea de tiempo y sus opciones salen aquí.</div>'));
  const prev=mk(`<div class="pan" id="epv"><div class="ph1"><span id="pvS"><i></i><span></span></span><span class="g"></span><button class="ib on" id="pvE" title="Mostrar las guías para mover">${ic("eye")}</button><button class="ib" id="pvZ" title="Zonas que tapan los botones de TikTok y Reels">${ic("safe")}</button><button class="ib" id="pvM" title="Agrandar">${ic("max")}</button></div><div class="st"><div id="pvB"><div class="safe"><i></i><i></i><i></i></div><div class="hd" id="hdT"><span>Título</span></div><div class="hd" id="hdC"><span>Subtítulos</span></div><div class="hd" id="hdL"><span>Logo</span></div></div></div></div>`);
  prev.querySelector("#pvB").prepend(V,$("#edBusy"));V.controls=false;
  const top=mk(`<div id="etop"><button class="ib" id="etB" title="Volver al proyecto">${ic("back")}</button><div class="ti"><input id="etT" aria-label="Título del clip" maxlength="200"><div><span id="etP"></span><button id="etV" title="Clip anterior">${ic("left")}</button><span id="etN"></span><button id="etX" title="Clip siguiente">${ic("right")}</button></div></div>
    <button class="ib" id="etU" title="Deshacer (Ctrl Z)">${ic("undo")}</button><button class="ib" id="etR" title="Rehacer (Ctrl Y)">${ic("redo")}</button><button class="ib" id="etK" title="Atajos del teclado">${ic("key")}</button><button class="btn ghost small" id="etL">${ic("panel")}Paneles</button><button class="btn ghost small star" id="etS">${ic("star")}<span></span></button><button class="btn ghost sq" id="etM" title="Más opciones">${ic("dots")}</button></div>`);
  top.querySelector("#etU").before($("#edNote"));$("#edSave").classList.add("small");$("#edSave").innerHTML=ic("down")+"Exportar";$("#edSave").title="Guardar los cambios y exportar el video (Ctrl S)";top.append($("#edSave"));hid.append($("#edPremiere"),$("#edDl"));
  const tl=mk(`<div class="pan" id="etl"><div class="tb0"><button class="btn ghost small" id="tAdd">${ic("plus")}Añadir</button><button class="ib" id="tCut" title="Cambiar de cámara aquí (C)">${ic("cut")}</button><button class="ib" id="tDel" title="Borrar el bloque elegido (Supr)">${ic("trash")}</button><button class="ib" id="tSnap" title="Imán: pega los bloques al cabezal y a las palabras">${ic("mag")}</button><span class="g"></span>
    <button class="ib" id="tSt" title="Ir al principio">${ic("start")}</button><button id="pp" title="Reproducir (espacio)">${ic("play")}</button><span class="tm0"><b id="tN">0:00.0</b> / <span id="tD"></span></span><input type="range" id="tV" min="0" max="1" step=".05" value="1" style="width:80px" title="Volumen al escuchar" aria-label="Volumen al escuchar"><span class="g"></span>
    <button class="ib" id="tZo" title="Alejar">${ic("zout")}</button><input type="range" id="tZ" min="0" max="100" value="0" style="width:110px" aria-label="Acercar la línea de tiempo"><button class="ib" id="tZi" title="Acercar">${ic("zin")}</button><button class="ib" id="tMx" title="Agrandar">${ic("max")}</button></div><div id="tlw"><div id="tln"></div><div id="tls"></div></div></div>`);
  tl.querySelector("#tls").append($("#edLine"));
  const main=mk('<div id="emain"></div>');main.append(eed,prop,mk('<div class="gut" id="gX" title="Arrastra para cambiar el ancho"></div>'),prev);sheet.innerHTML="";sheet.append(top,main,mk('<div class="gut v" id="gY" title="Arrastra para cambiar el alto"></div>'),tl);
  const s=ED.style;s.setProperty("--tlh",store.get("tlh",innerHeight<820?250:290)+"px");s.setProperty("--pvw",store.get("pvw",innerWidth<1500?270:330)+"px");
  const grip=(q,f)=>$(q).onpointerdown=e=>{e.preventDefault();const m=v=>{f(v);fit()},u=()=>{removeEventListener("pointermove",m);removeEventListener("pointerup",u);drawLine()};addEventListener("pointermove",m);addEventListener("pointerup",u)};
  grip("#gX",e=>{const w=Math.round(Math.max(170,Math.min(innerWidth*.5,innerWidth-e.clientX-12)));s.setProperty("--pvw",w+"px");store.set("pvw",w)});grip("#gY",e=>{const h=Math.round(Math.max(140,Math.min(innerHeight*.62,innerHeight-e.clientY-44)));s.setProperty("--tlh",h+"px");store.set("tlh",h)});
  if(store.get("nop",false))main.classList.add("nop")})();
$("#edIdeas").textContent="Ideas de títulos";
const MAPT={trim:"frame",look:"hook",mont:"hook",react:"fx",meme:"hook"};
const _st=showTab;showTab=function(n){n=MAPT[n]||n;_st(n);LTAB=n;if(n==="hook"&&CLIP&&HIS.cur)titles()};
$("#edTabs").addEventListener("click",e=>{const t=e.target.closest(".tab");if(t){LTAB=t.dataset.p;if(LTAB==="hook")titles()}});

// ---------------- vista previa
function fit(){const st=$("#epv .st"),[a,b]=($("#edAspect").value||"9:16").split(":").map(Number),w=st.clientWidth-16,h=st.clientHeight-16;if(w<20||h<20)return;const k=Math.min(w/a,h/b);$("#pvB").style.width=a*k+"px";$("#pvB").style.height=b*k+"px"}
new ResizeObserver(fit).observe($("#epv .st"));
const say=(c,t)=>{$("#pvS").className=c;$("#pvS span").textContent=t};
const maxT=(b,q)=>$(b).onclick=()=>{$(q).classList.toggle("max");setTimeout(()=>{fit();drawLine()},30)};maxT("#pvM","#epv");maxT("#tMx","#etl");
$("#pvE").onclick=e=>{$("#pvB").classList.toggle("clean");e.currentTarget.classList.toggle("on")};$("#pvZ").onclick=e=>{$("#pvB .safe").classList.toggle("on");e.currentTarget.classList.toggle("on")};
const play=()=>V.paused?V.play().catch(()=>{}):V.pause();V.onclick=$("#pp").onclick=play;["play","pause"].forEach(k=>V.addEventListener(k,()=>$("#pp").innerHTML=ic(V.paused?"play":"pause")));$("#tSt").onclick=()=>V.currentTime=0;$("#tV").oninput=e=>V.volume=+e.target.value;
function guides(){const dos=($("#edLayout input:checked")||{}).value==="dos",tall=($("#edAspect").value||"").split(":").reduce((a,b)=>b/a),ty=+$("#edTitleY").value||(dos?.055:tall>1.5?.15:.11),cy=+$("#edCapY").value||(dos?.5:tall>1.5?.68:tall>1.1?.77:.87);
  const T=$("#hdT"),C=$("#hdC"),L=$("#hdL"),on=k=>$(`[data-o=${k}]`).checked;T.hidden=!on("title_on")||!$("#edHook").value.trim();C.hidden=!on("captions");L.hidden=!on("logo_on")||!HASLOGO;T.style.top=Math.max(0,ty*100-5.5)+"%";C.style.top=Math.min(89,cy*100-5.5)+"%";
  const p=EDIT.ov?.logo_pos||"tr";L.style.top=p[0]==="t"?"2%":"89%";L.style.left=p[1]==="l"?"3%":"73%"}
[["#hdT","#edTitleY"],["#hdC","#edCapY"]].forEach(([q,r])=>$(q).onpointerdown=e=>{e.preventDefault();const h=$(q),b=$("#pvB").getBoundingClientRect(),y0=e.clientY,t0=parseFloat(h.style.top);let mv=false;h.classList.add("mv");
  const m=v=>{if(Math.abs(v.clientY-y0)>3)mv=true;if(mv)h.style.top=Math.max(0,Math.min(89,t0+(v.clientY-y0)/b.height*100))+"%"},u=()=>{removeEventListener("pointermove",m);removeEventListener("pointerup",u);h.classList.remove("mv");if(!mv){showTab(q==="#hdT"?"hook":"text");return}$(r).value=((parseFloat(h.style.top)+5.5)/100).toFixed(2);rng(r.slice(1));touch()};addEventListener("pointermove",m);addEventListener("pointerup",u)});
$("#hdL").onpointerdown=e=>{e.preventDefault();const b=$("#pvB").getBoundingClientRect();const m=v=>{EDIT.ov.logo_pos=((v.clientY-b.top)/b.height<.5?"t":"b")+((v.clientX-b.left)/b.width<.5?"l":"r");guides()},u=()=>{removeEventListener("pointermove",m);removeEventListener("pointerup",u);touch()};addEventListener("pointermove",m);addEventListener("pointerup",u)};

// ---------------- cambios, historial y vista en vivo
const _eb=editorBody;editorBody=function(){const b=_eb();if(CLIP.timeline)b.timeline=CLIP.timeline;return b};
const FIELDS=["edStart","edEnd","edHook","edPTitle","edDesc","edTags","edKw","edAspect","edStyle","edTitleSecs","edX","edVo","edVoice","edSpeed","edRMax","edRSecs","edRVol","edMTop","edMBot","edMVol","edText",...Object.keys(VALS),...Object.keys(NUMS)];
const RADIO=["edLayout","edRStyle","edMLay"],cp=x=>JSON.parse(JSON.stringify(x??null)),EK=["ov","pins","pinsDirty","seed","autoAgain","fx","fxDirty","zooms","zDirty","cams","ins","introAt","segs","text0"];
const snap=()=>{const s={f:{},r:{},o:{},e:{},tl:cp(CLIP.timeline),tok:cp(TOK)};FIELDS.forEach(i=>s.f[i]=$("#"+i).value);RADIO.forEach(i=>s.r[i]=($(`#${i} input:checked`)||{}).value);ED.querySelectorAll("[data-o]").forEach(i=>s.o[i.dataset.o]=i.checked);EK.forEach(k=>s.e[k]=cp(EDIT[k]));return s};
const sig=s=>JSON.stringify([s.f,s.r,s.o,s.e]);
function paint(s){LOADING=true;FIELDS.forEach(i=>$("#"+i).value=s.f[i]);RADIO.forEach(i=>$$(`#${i} input`).forEach(x=>x.checked=x.value===s.r[i]));ED.querySelectorAll("[data-o]").forEach(i=>i.checked=s.o[i.dataset.o]);
  if(EDIT.segs&&s.e.segs){EDIT.segs.splice(0,99,...cp(s.e.segs))}EK.filter(k=>k!=="segs").forEach(k=>{const v=cp(s.e[k]);if(v===null)delete EDIT[k];else EDIT[k]=v});CLIP.timeline=cp(s.tl);TOK=cp(s.tok);
  Object.keys(NUMS).forEach(rng);["edSpeed","edRSecs","edRVol","edMVol"].forEach(i=>$("#"+i).dispatchEvent(new Event("input")));swatches($("#edSwColor"),COLORS,EDIT.ov.color,c=>EDIT.ov.color=c);swatches($("#edSwKw"),COLORS,EDIT.ov.kw_color,c=>EDIT.ov.kw_color=c);
  if(EDIT.segs)segRows($("#edSegs"),EDIT.segs,window.segDraw,segPlay);drawWords();drawWin();introTxt();memeLayoutUI();drawPins();drawFx();drawIns();drawZooms();drawCams();PICK=null;redraw();LOADING=false}
const segPlay=s=>{LV.url="";playSrc(V,PROJECT.id,s)};window.segDraw=()=>segRows($("#edSegs"),EDIT.segs,window.segDraw,segPlay);
let tT=0;function touch(){if(LOADING||!opened())return;clearTimeout(tT);tT=setTimeout(commit,260)}
function commit(){if(LOADING||!opened()||!CLIP)return;const s=snap(),k=sig(s);if(!HIS.cur||k===sig(HIS.cur))return;HIS.undo.push(HIS.cur);if(HIS.undo.length>80)HIS.undo.shift();HIS.redo=[];HIS.cur=s;redraw();live()}
function step(a,b){clearTimeout(tT);commit();if(!a.length)return;b.push(HIS.cur);HIS.cur=a.pop();paint(HIS.cur);live()}
const undo=()=>step(HIS.undo,HIS.redo),redo=()=>step(HIS.redo,HIS.undo);$("#etU").onclick=undo;$("#etR").onclick=redo;
const dirty=()=>!!HIS.cur&&sig(snap())!==HIS.clean;
["input","change","click","keyup"].forEach(ev=>ED.addEventListener(ev,e=>{if(e.target.closest&&e.target.closest("#tls,#epv,#tlw"))return;touch()}));
function buttons(){$("#etU").disabled=!HIS.undo.length;$("#etR").disabled=!HIS.redo.length;$("#tDel").disabled=!PICK||PICK.k==="cap"}
function liveBody(){const b=editorBody();if(TOK.length&&!EDIT.segs)b.span=[TOK[0].s,TOK[TOK.length-1].e];return b}
async function live(warm){const my=++LV.n,name=CLIP.name,ok=()=>my===LV.n&&opened()&&CLIP&&CLIP.name===name,body=liveBody(),u=cpath();if(warm)body.warm=true;else say("w","Actualizando…");
  try{let r=await post(u+"/vista",body);while(r.job){if(!ok())return;let j;try{j=await api("/api/jobs/"+encodeURIComponent(r.job))}catch{j={status:"error"}}
        if(j.status==="done"||j.status==="cancelled"||j.status==="error")r=await post(u+"/vista",body);else{say("w",warm?`Preparando la vista en vivo… ${Math.round(j.progress||0)}%`:`Rehaciendo el montaje… ${Math.round(j.progress||0)}%`);await wait(600)}}
    if(!ok())return;if(warm){say("","Vista en vivo lista");return}
    // si mientras tanto se cambio algo mas, esta respuesta ya es vieja
    if(HIS.cur&&sig(snap())!==sig(HIS.cur)){clearTimeout(tT);commit();return}adopt(r,body)}
  catch(e){if(ok())say("e",await errText(e))}}
function adopt(r,body){Object.entries(r.moved||{}).forEach(([k,v])=>{EDIT.ov[k]=v});const m=r.moved||{};
  if(m.react_pins)EDIT.pins=cp(m.react_pins);else if(!EDIT.pinsDirty)EDIT.pins=(r.reactions||[]).map(p=>({id:p.id,t:p.t,secs:p.secs}));if(m.meme_fx_pins)EDIT.fx=cp(m.meme_fx_pins);else if(!EDIT.fxDirty)EDIT.fx=(r.fx||[]).map(f=>({type:f.type,t:f.t,sfx:f.sfx}));
  if(m.zooms)EDIT.zooms=cp(m.zooms);else if(!EDIT.zDirty)EDIT.zooms=(r.zooms||[]).map(x=>({...x}));if(m.cams)EDIT.cams=cp(m.cams);
  CLIP.timeline=r.timeline;CLIP.final_duration=r.final_duration;
  // el texto sigue marcado como cambiado si lo estaba
  const edited=body.text!==undefined;TOK=r.words||TOK;const t=TOK.map(w=>w.w).join(" ");if(document.activeElement!==$("#edText")){$("#edText").value=t;if(!edited)EDIT.text0=t}
  LOADING=true;drawPins();drawFx();drawZooms();drawCams();drawIns();LOADING=false;HIS.cur=snap();
  const nb=r.base!==LV.base;LV.base=r.base;swap(r.url);redraw();if(nb)media();say("","Vista en vivo")}
function swap(u){LV.url=u;const t=V.currentTime,on=!V.paused&&!V.ended;V.src=u;V.onloadedmetadata=()=>{V.onloadedmetadata=null;V.currentTime=Math.min(t,Math.max(0,V.duration-.05));if(on)V.play().catch(()=>{})}}
// tira de fotogramas y onda de la voz
let WV=[];async function media(){const n=CLIP.name,q=(LV.base?`base=${LV.base}&`:"")+`v=${CLIP.version||0}`,w=$("#tls").clientWidth||1000,[a,b]=$("#edAspect").value.split(":").map(Number);STRIP=`${cpath()}/tira?${q}&d=${CLIP.final_duration}&n=${Math.max(8,Math.min(60,Math.round(w/(62*a/b))))}`;const s=$("#edLine .stp0");if(s)s.style.backgroundImage=`url("${STRIP}")`;
  try{const x=await api(`${cpath()}/onda?${q}`);if(CLIP.name===n){WV=x;wave($("#wvC"),WV,"#39c59a",38)}}catch{}}

// ---------------- abrir, cerrar y moverse entre clips
leaveEditor=()=>{if(!opened())return true;clearTimeout(tT);if(HIS.cur&&dirty()&&!confirm("Hay cambios sin exportar en este clip. ¿Salir y perderlos?"))return false;LV.n++;V.pause();ED.classList.remove("open");["#epv","#etl"].forEach(q=>$(q).classList.remove("max"));HIS.cur=null;return true};
$("#etB").onclick=()=>{if(leaveEditor()){document.body.dataset.page="proyecto";SIG="";renderClips(PROJECT);mark()}};
const _oe=openEditor;let OPN=0;openEditor=async function(name,tab){const my=++OPN;LOADING=true;clearTimeout(tT);LV.n++;Object.assign(LV,{base:"",url:""});Object.assign(HIS,{cur:null,undo:[],redo:[],clean:""});TOK=[];PICK=null;WV=[];STRIP="";say("off","Abriendo…");
  await _oe(name,tab||LTAB);if(my!==OPN)return;fit();if(LTAB==="cover")fillCover().then(()=>COVER&&(COVER._c=CLIP.name));await ready();if(my!==OPN)return;
  const [t,b]=await Promise.all([api(cpath()+"/text"),api("/api/brand")]);if(my!==OPN)return;TOK=t.words;HASLOGO=!!b.has_logo;if(EDIT.segs)window.segDraw();
  $("#etT").value=CLIP.title;$("#prL").innerHTML=$$("#edLayout input").map(i=>`<option value="${i.value}">${esc(i.nextElementSibling.textContent)}</option>`).join("");drawStyles();drawClips();settle();media();say("off","Clip exportado");setTimeout(()=>{if(my===OPN&&opened()&&HIS.cur&&!dirty())live(true)},900)};
const ready=async()=>{for(let i=0;i<200&&$("#edSave").disabled;i++)await wait(50)};
function settle(){LOADING=false;HIS.cur=snap();HIS.clean=sig(HIS.cur);redraw()}
const order=()=>viewClips(PROJECT).length?viewClips(PROJECT):PROJECT.clips,at=()=>order().findIndex(c=>c.name===CLIP.name);
function jump(n){if(!n||n===CLIP.name)return;if(HIS.cur&&dirty()&&!confirm("Hay cambios sin exportar en este clip. ¿Cambiar de clip y perderlos?"))return;openEditor(n,LTAB)}
$("#etV").onclick=()=>jump(order()[at()-1]?.name);$("#etX").onclick=()=>jump(order()[at()+1]?.name);
$("#etT").oninput=()=>$("#edPTitle").value=$("#etT").value;$("#edPTitle").addEventListener("input",()=>$("#etT").value=$("#edPTitle").value);
$("#etS").onclick=async()=>{const c=PROJECT.clips.find(x=>x.name===CLIP.name);CLIP.star=c.star=!c.star;top0();await post(cpath()+"/marcar",{star:c.star})};
$("#etK").onclick=e=>keysPop(e.currentTarget);$("#etL").onclick=e=>{const m=$("#emain");pop(e.currentTarget,[{i:"panel",t:m.classList.contains("nop")?"Mostrar propiedades":"Ocultar propiedades",f:()=>{m.classList.toggle("nop");store.set("nop",m.classList.contains("nop"))}},{i:"max",t:"Agrandar la vista previa",f:()=>$("#pvM").onclick()},{i:"list",t:"Agrandar la línea de tiempo",f:()=>$("#tMx").onclick()},"-",{i:"undo",t:"Tamaños originales",f:()=>{["tlh","pvw"].forEach(k=>localStorage.removeItem("mc4_"+k));ED.style.setProperty("--tlh","290px");ED.style.setProperty("--pvw","300px");m.classList.remove("nop");store.set("nop",false);drawLine()}}])};
$("#etM").onclick=e=>pop(e.currentTarget,[{i:"down",t:"Descargar el último exportado",href:$("#edDl").href},{i:"cam",t:"Llevar a Premiere (XML)",href:$("#edPremiere").href},{i:"folder",t:"Mostrar en la carpeta",f:()=>$("#edReveal").onclick()},{i:"cal",t:"Publicar o programar",f:()=>showTab("post")}]);
function top0(){const o=order(),i=at(),s=PROJECT.clips.find(c=>c.name===CLIP.name)?.star;$("#etP").textContent=(PROJECT.title||"").slice(0,46)+" ·";$("#etN").textContent=`clip ${i+1} de ${o.length}`;$("#etS").classList.toggle("on",!!s);$("#etS span").textContent=s?"Seleccionado":"Seleccionar"}
const _wr=waitRender;waitRender=async function(j){LV.n++;const n=CLIP.name;await _wr(j);if(!opened()||CLIP.name!==n||!$("#edNote").textContent.startsWith("✅")){say("e","No se pudo exportar");return}
  HIS.cur=null;LOADING=true;const st=CLIP.settings;await fillReactPane(st);await fillMemePane(st);await fillMontage(st);const t=await api(cpath()+"/text");TOK=t.words;$("#edText").value=EDIT.text0=t.text;HIS.undo=[];HIS.redo=[];LV.base="";settle();media();say("","Exportado");notify(`Clip exportado: ${CLIP.title}`);live(true)};
$("#edResetText").onclick=async()=>{await post(cpath()+"/reset-text");await retext();touch()};
async function retext(){const t=await api(cpath()+"/text");TOK=t.words;$("#edText").value=EDIT.text0=t.text}
const _tr=$("#edTrGo").onclick;$("#edTrGo").onclick=async()=>{const b=$("#edText").value;await _tr();if($("#edText").value!==b){await retext();HIS.cur=snap();redraw();live()}};
[...$$("#edIdList")].forEach(d=>d.addEventListener("click",()=>$("#etT").value=$("#edPTitle").value));

// ---------------- estilos a la vista y clips
function drawStyles(){const cur=$("#edStyle").value;$("#stG").innerHTML=Object.entries(STATUS.styles).map(([k,n])=>`<div class="gs ${k===cur?"on":""}" data-e="${attr(k)}" role="button" tabindex="0"><div class="gi"><img src="/api/styles/${encodeURIComponent(k)}/muestra" alt="" loading="lazy"><video muted loop playsinline preload="none"></video></div><span>${esc(n)}</span></div>`).join("");
  $$("#stG .gs").forEach(d=>{const v=d.querySelector("video");d.onmouseenter=()=>{if(!v.src)v.src=`/api/styles/${encodeURIComponent(d.dataset.e)}/muestra?anim=1`;v.play().then(()=>v.classList.add("on")).catch(()=>{})};d.onmouseleave=()=>{v.pause();v.classList.remove("on")};d.onclick=()=>{$("#edStyle").value=d.dataset.e;$("[data-o=captions]").checked=true};d.onkeydown=e=>{if(e.key==="Enter")d.click()}})}
const _ss=setStyles;setStyles=function(r){_ss(r);drawStyles()};
function drawClips(){$("#edCl").innerHTML=order().map(c=>mini(PROJECT,c)).join("");$$("#edCl .mini").forEach(b=>{b.style.outline=b.dataset.c===CLIP.name?"2px solid var(--accent)":"";b.querySelector("small").textContent=fmt(PROJECT.clips.find(c=>c.name===b.dataset.c).final_duration);b.onclick=()=>jump(b.dataset.c)})}

// ---------------- subtitulos por lineas
let LINES=[];
function mkLines(){LINES=[];let c=[];const cut=()=>{if(c.length)LINES.push(c);c=[]};TOK.forEach((w,i)=>{if(w.x)return;const p=c.length?TOK[c[c.length-1]]:null;if(p&&(c.length>=4||w.t-p.u>.6||w.t<p.t-.1||/[.?!…]$/.test(p.w)))cut();c.push(i)});cut()}
const lt=l=>l.map(i=>TOK[i].w).join(" ");
const setText=()=>{$("#edText").value=TOK.map(w=>w.w).join(" ")};
function editLine(l,txt){const n=txt.trim().split(/\s+/).filter(Boolean);if(n.join(" ")===lt(l))return;if(n.length===l.length)l.forEach((i,k)=>TOK[i].w=n[k]);
  else{const a=TOK[l[0]],z=TOK[l[l.length-1]],mix=(p,q,k)=>+(p+(q-p)*k/n.length).toFixed(3),neu=n.map((w,k)=>({w,s:mix(a.s,z.e,k),e:mix(a.s,z.e,k+1),t:mix(a.t,z.u,k),u:mix(a.t,z.u,k+1),x:false}));const S=new Set(l);TOK=[...TOK.slice(0,l[0]),...neu,...TOK.slice(l[0]).filter((_,k)=>!S.has(k+l[0]))]}setText();redraw();touch()}
function drawLines(){const el=$("#lns");if(el.contains(document.activeElement)&&document.activeElement.tagName==="INPUT"&&el.children.length===LINES.length){return}
  const kw=new Set($("#edKw").value.split(/[\s,]+/).map(norm1).filter(Boolean));el.innerHTML=LINES.map((l,i)=>`<div class="ln" data-l="${i}"><button class="tm" title="Ir a esta frase">${fmt1(TOK[l[0]].t)}</button><input value="${attr(lt(l))}" aria-label="Subtítulo ${i+1}"><button class="ib ${l.some(k=>kw.has(norm1(TOK[k].w)))?"k":""}" data-h title="Resaltar su palabra clave">${ic("bolt")}</button><button class="ib" data-d title="Quitar de la pantalla">${ic("trash")}</button></div>`).join("")||'<div class="empty">Este clip no tiene texto.</div>';
  el.querySelectorAll(".ln").forEach(d=>{const l=LINES[+d.dataset.l],i=d.querySelector("input");d.querySelector(".tm").onclick=()=>V.currentTime=TOK[l[0]].t+.02;i.onchange=()=>editLine(l,i.value);i.onfocus=()=>{V.pause();V.currentTime=TOK[l[0]].t+.02};i.onkeydown=e=>{e.stopPropagation();if(e.key==="Enter"){i.blur()}};d.querySelector("[data-d]").onclick=()=>editLine(l,"");
    d.querySelector("[data-h]").onclick=()=>{const w=l.map(k=>norm1(TOK[k].w)).sort((a,b)=>b.length-a.length)[0],c=$("#edKw").value.split(/[\s,]+/).filter(Boolean),has=l.map(k=>norm1(TOK[k].w)),n=c.filter(x=>!has.includes(norm1(x)));if(n.length===c.length)n.push(w);$("#edKw").value=n.join(", ");redraw();touch()}})}
const norm1=t=>String(t).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[^a-z0-9ñ]/g,""),fmt1=t=>{t=Math.max(0,t);return Math.floor(t/60)+":"+(t%60).toFixed(1).padStart(4,"0")};
$("#edText").addEventListener("change",()=>{const n=$("#edText").value.trim().split(/\s+/);if(n.length===TOK.length)TOK.forEach((w,i)=>w.w=n[i]);redraw()});

// ---------------- linea de tiempo
const D=()=>CLIP.final_duration||1,pps=()=>Math.max(1,($("#tls").clientWidth-26)/D())*ZL;
const CAMN={auto:"Sigue a quien habla",track:"Siempre recortado",fixed:"Encuadre fijo",fit:"Completo con fondo",dos:"2 pantallas"};
drawLine=function(){if(!CLIP||!opened())return;const p=pps(),d=D(),W0=Math.ceil(d*p),box=$("#edLine"),seg=!!EDIT.segs,st=[.1,.25,.5,1,2,5,10,15,30,60,120].find(x=>x*p>=56)||300;box.style.width=W0+26+"px";
  const bl=(k,i,a,len,t,m)=>`<button class="bk1 ${k} ${m?"dr":""} ${PICK&&PICK.k===k&&PICK.i===i?"sel":""}" data-k="${k}" data-i="${i}" style="left:${(a*p).toFixed(1)}px;width:${Math.max(5,len*p-1.5).toFixed(1)}px" title="${attr(t)}">${esc(t)}${m===2?"<i></i>":""}</button>`;
  const lay=($("#edLayout input:checked")||{}).value,cams=EDIT.cams||[],mus=$("#edMusic").value,rn=x=>(rItem(x.id)||{}).title;
  let rl="";for(let t=0;t<=d+.001;t+=st)rl+=`<span style="left:${t*p}px">${st<1?fmt1(t):fmt(t)}</span>`;
  box.innerHTML=`<div class="rl" style="width:${W0}px">${rl}</div>
   <div class="tk mt" data-e="${$("[data-o=captions]").checked?"":"Subtítulos apagados"}">${$("[data-o=captions]").checked?LINES.map((l,i)=>{const a=TOK[l[0]].t,z=TOK[l[l.length-1]].u;return bl("cap",i,a,Math.max(.1,z-a),lt(l))}).join(""):""}</div>
   <div class="tk v"><div class="stp0" style="width:${W0}px;${STRIP?`background-image:url('${STRIP}')`:""}"></div>${(EDIT.zooms||[]).map((z,i)=>bl("zoom",i,z.t,z.d,(STATUS.zooms[z.type]||"Zoom").replace(/^\P{L}+/u,"")+" "+Math.round((z.amt||.16)*100)+"%",2)).join("")}${seg?"":`<div class="trm" data-e="0" style="left:0" title="Arrastra para cambiar el inicio">‹</div><div class="trm" data-e="1" style="left:${W0}px" title="Arrastra para cambiar el final">›</div>`}</div>
   <div class="tk">${(!cams.length||cams[0].t>.05)?bl("camb",0,0,cams.length?cams[0].t:d,CAMN[lay]||"Automático",0).replace("camb","cam"):""}${cams.map((c,i)=>bl("cam",i,c.t,((cams[i+1]||{}).t??d)-c.t,(STATUS.cams[c.layout]||"").replace(/^\P{L}+/u,""),1)).join("")}</div>
   <div class="tk mt" data-e="${(EDIT.pins||[]).length+(EDIT.ins||[]).length+(EDIT.fx||[]).length?"":"Sin reacciones ni efectos. Agrégalos con «Añadir»"}">${(EDIT.pins||[]).map((x,i)=>bl("pin",i,+x.t,+x.secs||1.6,rn(x)||"Reacción",2)).join("")}${(EDIT.ins||[]).map((x,i)=>bl("ins",i,toFinal(x.at),x.secs||2,"Pausa: "+(rn(x)||"meme"),2)).join("")}${(EDIT.fx||[]).map((x,i)=>bl("fx",i,+x.t,.9,((MEMES&&MEMES.fx[x.type])||x.type).replace(/^\P{L}+/u,""),1)).join("")}</div>
   <div class="tk a"><canvas id="wvC" style="width:${W0}px"></canvas></div><div class="tk mt" data-e="${mus?"":"Sin música"}">${mus?bl("mus",0,0,d,mus,0):""}</div><div id="ph9"></div>`;
  $("#tln").innerHTML=`<div class="r0"></div><div><small>S1</small>Subtítulos</div><div class="v"><small>V1</small>Video</div><div><small>C1</small>Cámaras</div><div><small>E1</small>Efectos</div><div class="a"><small>A1</small>Voz</div><div><small>A2</small>Música</div>`;
  wave($("#wvC"),WV,"#39c59a",38);$("#tD").textContent=fmt1(d);bind(box,p);buttons()};
const GET={zoom:()=>EDIT.zooms,cam:()=>EDIT.cams,ins:()=>EDIT.ins,pin:()=>EDIT.pins,fx:()=>EDIT.fx},LEN=k=>k==="zoom"?"d":"secs",MARK=k=>{if(k==="zoom")EDIT.zDirty=true;if(k==="pin"){EDIT.pinsDirty=true;EDIT.autoAgain=false}if(k==="fx")EDIT.fxDirty=true},RED={zoom:()=>drawZooms(),cam:()=>drawCams(),ins:()=>drawIns(),pin:()=>drawPins(),fx:()=>drawFx()};
const snapT=(t,p,me)=>{if(!SNAP)return t;let b=t,m=8/p;const c=[0,D(),V.currentTime,...LINES.map(l=>TOK[l[0]].t)];["zoom","cam","pin"].forEach(k=>(GET[k]()||[]).forEach(x=>x!==me&&c.push(+x.t)));c.forEach(x=>{if(Math.abs(x-t)<m){m=Math.abs(x-t);b=x}});return b};
function bind(box,p){const seek=e=>V.currentTime=Math.max(0,Math.min(D()-.03,(e.clientX-box.getBoundingClientRect().left)/p));
  const drag=(m,u)=>{const up=e=>{removeEventListener("pointermove",m);removeEventListener("pointerup",up);u&&u(e)};addEventListener("pointermove",m);addEventListener("pointerup",up)};
  box.querySelector(".rl").onpointerdown=e=>{e.preventDefault();V.pause();seek(e);drag(seek)};box.querySelectorAll(".tk").forEach(t=>t.onpointerdown=e=>{if(e.target.closest(".bk1,.trm"))return;PICK=null;seek(e);drag(seek,()=>{props();drawLine()})});
  box.querySelectorAll(".trm").forEach(h=>h.onpointerdown=e=>{e.preventDefault();e.stopPropagation();const end=h.dataset.e==="1",x0=e.clientX,l0=parseFloat(h.style.left);let dt=0;h.classList.add("mv");drag(v=>{dt=(v.clientX-x0)/p;h.style.left=l0+dt*p+"px";h.dataset.d=`${dt>0?"+":""}${dt.toFixed(1)} s`},()=>{h.classList.remove("mv");if(Math.abs(dt)<.05)return drawLine();const f=end?$("#edEnd"):$("#edStart"),a=+$("#edStart").value,b=+$("#edEnd").value,v=Math.max(0,+f.value+dt);if(end?v-a<1:b-v<1){toast("El clip tiene que durar al menos 1 segundo");return drawLine()}f.value=v.toFixed(2);drawWords();touch()})});
  box.querySelectorAll(".bk1").forEach(b=>b.onpointerdown=e=>{e.preventDefault();const k=b.dataset.k,i=+b.dataset.i;if(k==="cap"){PICK={k,i};V.currentTime=TOK[LINES[i][0]].t+.02;showTab("text");props();drawLine();$(`#lns [data-l="${i}"]`)?.scrollIntoView({block:"center"});return}if(k==="mus"){showTab("voice");return}if(k==="camb"){PICK=null;showTab("frame");return}
    const x=GET[k]()[i],x0=e.clientX,s=e.target.tagName==="I",f=LEN(k),t0=k==="ins"?toFinal(x.at):+x.t,d0=+(x[f]||1.6);let mv=false;
    drag(v=>{const q=(v.clientX-x0)/p;if(Math.abs(v.clientX-x0)>2)mv=true;if(!mv)return;if(s){x[f]=+Math.max(.4,Math.min(D()-t0,snapT(t0+d0+q,p,x)-t0)).toFixed(2);b.style.width=x[f]*p+"px"}else{const t=Math.max(0,Math.min(D()-.2,snapT(t0+q,p,x)));if(k==="ins")x.at=+toBase(t).toFixed(2);else x.t=+t.toFixed(2);b.style.left=t*p+"px"}},
      ()=>{if(mv){MARK(k);if(k!=="ins")GET[k]().sort((a,c)=>a.t-c.t);RED[k]()}else V.currentTime=t0+.01;PICK={k,i:GET[k]().indexOf(x)};props();drawLine();touch()})})}
function props(){const S=$("#prS"),C=$("#prC"),k=PICK&&PICK.k,x=k&&k!=="cap"?GET[k]()[PICK.i]:null;if(k==="cap"&&!LINES[PICK.i]||(k&&k!=="cap"&&!x))PICK=null;S.hidden=!PICK;C.hidden=!!PICK;buttons();
  $$("#prA button").forEach(b=>b.classList.toggle("on",b.dataset.a===$("#edAspect").value));$("#prL").value=($("#edLayout input:checked")||{}).value;const a=+$("#edStart").value,b=+$("#edEnd").value,o=EDIT.segs?EDIT.segs.reduce((t,s)=>t+s.end-s.start,0):b-a;$("#prD").textContent=`Dura ${D().toFixed(1)} s (en el original, ${o.toFixed(1)} s)`;
  if(!PICK)return;const NM={zoom:"Zoom",cam:"Cámara",pin:"Reacción",ins:"Meme con pausa",fx:"Efecto",cap:"Subtítulo"},r=(f,n,v,mn,mx,s,u)=>`<div><label class="r">${n}<b data-v="${f}">${u(v)}</b></label><input type="range" data-g="${f}" min="${mn}" max="${mx}" step="${s}" value="${v}" aria-label="${n}"></div>`,se=v=>(+v).toFixed(1)+" s",pc=v=>Math.round(v*100)+"%",sl=(f,h)=>`<select data-g="${f}">${h}</select>`;
  let h=`<h4>${NM[k]}</h4>`;if(k==="cap"){const l=LINES[PICK.i];h+=`<textarea rows="3" data-cap>${esc(lt(l))}</textarea><div class="small-note">De ${fmt1(TOK[l[0]].t)} a ${fmt1(TOK[l[l.length-1]].u)}</div>`}
  else{const t=k==="ins"?toFinal(x.at):+x.t;if(k==="zoom")h+=sl("type",sel(STATUS.zooms,x.type))+r("amt","Fuerza",x.amt||.16,.05,.6,.01,pc);if(k==="cam")h+=sl("layout",sel(STATUS.cams,x.layout))+(x.layout==="fixed"?r("x","Posición",x.x??.5,0,1,.01,pc):x.layout==="dos"?'<button class="btn ghost small" data-two>Elegir a las 2 personas</button>':"");if(k==="pin"||k==="ins")h+=sl("id",rOpts(x.id));if(k==="fx")h+=sl("type",Object.entries(MEMES.fx).map(([a,n])=>`<option value="${a}" ${a===x.type?"selected":""}>${esc(n)}</option>`).join(""))+sl("sfx",sndOpts(x.sfx||MEMES.fx_sfx[x.type]));
    h+=r("t","Empieza",t,0,Math.max(.1,D()-.2),.1,se);if(k!=="cam"&&k!=="fx")h+=r(LEN(k),"Dura",x[LEN(k)]||1.6,.4,k==="zoom"?12:8,.1,se);h+=`<button class="btn ghost small" data-rmv>${ic("trash")}Quitar</button>`}
  S.innerHTML=h+'<button class="lk" data-bk style="text-align:left;padding:0">Volver a las opciones del clip</button>';S.querySelector("[data-bk]").onclick=()=>{PICK=null;props();drawLine()};const c=S.querySelector("[data-cap]");if(c){c.onchange=()=>editLine(LINES[PICK.i],c.value);return}
  S.querySelector("[data-rmv]").onclick=del;const two=S.querySelector("[data-two]");if(two)two.onclick=()=>{showTab("frame");pickTwo(x)};
  S.querySelectorAll("[data-g]").forEach(n=>{const f=n.dataset.g,o=S.querySelector(`[data-v="${f}"]`);n.oninput=()=>{const v=n.type==="range"?+n.value:n.value;if(o)o.textContent=["amt","x"].includes(f)?pc(v):se(v);if(f==="t"&&k==="ins")x.at=+toBase(v).toFixed(2);else x[f]=v;MARK(k);if(k==="fx"&&f==="type")x.sfx=MEMES.fx_sfx[v]};n.onchange=()=>{n.oninput();if(f==="t"&&k!=="ins")GET[k]().sort((a,b)=>a.t-b.t);PICK.i=GET[k]().indexOf(x);RED[k]();if(n.tagName==="SELECT")props();drawLine()}})}
function del(){if(!PICK||PICK.k==="cap")return;const k=PICK.k;GET[k]().splice(PICK.i,1);MARK(k);PICK=null;RED[k]();props();drawLine();touch()}
$$("#prA button").forEach(b=>b.onclick=()=>{$("#edAspect").value=b.dataset.a;drawWin();fit();props()});$("#prL").onchange=()=>{const v=$("#prL").value;$$("#edLayout input").forEach(i=>i.checked=i.value===v);drawWin();if(v==="fixed")showTab("frame")};
const titles=()=>titleGrid($("#ttG"),"#ed",EDIT.ov.brand_color||BRAND.brand_color||"#C8FF3D",$("#edHook").value,()=>{$("[data-o=title_on]").checked=true;V.currentTime=1});
function redraw(){if(!CLIP||!opened())return;if(LTAB==="hook")titles();mkLines();drawLines();$$("#stG .gs").forEach(d=>d.classList.toggle("on",d.dataset.e===$("#edStyle").value));fit();guides();props();drawLine();top0()}
$("#tDel").onclick=del;$("#tCut").onclick=()=>{const t=now(),l=[...EDIT.cams].reverse().find(c=>c.t<=t)?.layout||($("#edLayout input:checked")||{}).value||"auto",o=Object.keys(STATUS.cams);if(EDIT.cams.some(c=>Math.abs(c.t-t)<.2)){toast("Ya hay un cambio de cámara ahí");return}const n={t,layout:o.find(k=>k!==l&&k==="fit")||o.find(k=>k!==l)};EDIT.cams.push(n);EDIT.cams.sort((a,b)=>a.t-b.t);PICK={k:"cam",i:EDIT.cams.indexOf(n)};drawCams();props();drawLine();touch()};
const snapB=()=>$("#tSnap").classList.toggle("on",SNAP);snapB();$("#tSnap").onclick=()=>{SNAP=!SNAP;store.set("snap",SNAP);snapB()};
$("#tAdd").onclick=e=>{const add=(q,t,k)=>()=>{const n=k?GET[k]().length:0;$(q).click();showTab(t);if(k&&GET[k]().length>n){PICK={k,i:GET[k]().length-1};const at0=now(),i=GET[k]().findIndex(x=>x.t!==undefined&&Math.abs(x.t-at0)<.06);if(i>=0)PICK.i=i;props();drawLine()}touch()};
  pop(e.currentTarget,[{i:"zin",t:"Zoom",f:add("#edZAdd","fx","zoom")},{i:"cam",t:"Cambio de cámara",f:()=>$("#tCut").onclick()},{i:"smile",t:"Reacción",f:add("#edRAdd","fx","pin")},{i:"pause",t:"Meme que pausa el video",f:add("#edInsAdd","fx","ins")},{i:"bolt",t:"Efecto con sonido",f:add("#edFxAdd","fx","fx")},"-",{i:"music",t:"Música de fondo",f:()=>showTab("voice")},{i:"text",t:"Voz en off",f:()=>showTab("voice")}])};
const setZ=v=>{v=Math.max(0,Math.min(100,v));$("#tZ").value=v;const o=pps();ZL=Math.pow(1.035,v);const s=$("#tls"),c=V.currentTime*o-s.scrollLeft;drawLine();s.scrollLeft=V.currentTime*pps()-c};$("#tZ").oninput=e=>setZ(+e.target.value);$("#tZi").onclick=()=>setZ(+$("#tZ").value+15);$("#tZo").onclick=()=>setZ(+$("#tZ").value-15);
$("#tls").addEventListener("wheel",e=>{if(e.ctrlKey){e.preventDefault();setZ(+$("#tZ").value-Math.sign(e.deltaY)*8)}else if(!e.shiftKey&&Math.abs(e.deltaY)>Math.abs(e.deltaX)&&ZL>1){e.preventDefault();$("#tls").scrollLeft+=e.deltaY}},{passive:false});
let lastN=-1;(function loop(){requestAnimationFrame(loop);if(!CLIP||!opened())return;const h=$("#ph9");if(!h||V.src.endsWith("/fuente"))return;const t=V.currentTime,p=pps(),x=t*p,s=$("#tls");h.style.transform=`translateX(${x}px)`;$("#tN").textContent=fmt1(t);if(!V.paused&&ZL>1&&(x<s.scrollLeft||x>s.scrollLeft+s.clientWidth-60))s.scrollLeft=x-60;
  const n=LINES.findIndex(l=>t>=TOK[l[0]]?.t-.03&&t<=TOK[l[l.length-1]]?.u+.12);if(n!==lastN){lastN=n;$$("#edLine .cap").forEach((b,i)=>b.classList.toggle("now",i===n));$$("#lns .ln").forEach((b,i)=>b.classList.toggle("on",i===n));if(n>=0&&!V.paused&&LTAB==="text")$(`#lns [data-l="${n}"]`)?.scrollIntoView({block:"nearest"})}})();

// ---------------- atajos
addEventListener("keydown",e=>{if(!opened()||$("#find")||$("#rev")||$(".modal.open:not(#editor)"))return;const c=e.ctrlKey||e.metaKey,k=e.key.toLowerCase(),wr=e.target.closest("input:not([type=range]):not([type=checkbox]):not([type=radio]),textarea,select,[contenteditable=true]");
  if(c&&k==="s"){e.preventDefault();if(!$("#edSave").disabled){document.activeElement.blur();setTimeout(()=>$("#edSave").click(),30)}return}if(wr)return;
  if(c&&k==="z"&&!e.shiftKey){e.preventDefault();undo()}else if(c&&(k==="y"||(k==="z"&&e.shiftKey))){e.preventDefault();redo()}else if(c)return;
  else if(k===" "){if(e.target.tagName==="BUTTON")e.target.blur();e.preventDefault();play()}else if(k==="arrowleft"||k==="arrowright"){if(e.target.type==="range")return;e.preventDefault();V.currentTime=Math.max(0,Math.min(D(),V.currentTime+(k==="arrowleft"?-.5:.5)))}else if(k==="c")$("#tCut").onclick();else if(k==="delete"||k==="backspace")del();else if(k==="escape"&&PICK){PICK=null;props();drawLine()}});
addEventListener("keyup",e=>{if(opened()&&e.key===" "&&e.target.tagName==="BUTTON")e.preventDefault()});
addEventListener("resize",()=>{if(opened()){fit();drawLine()}});
addEventListener("beforeunload",e=>{if(opened()&&HIS.cur&&dirty()){e.preventDefault();e.returnValue=""}});

// ---------------- portadas: cada diseno con el cuadro del clip
const _fc=fillCover;let CVQ=0;fillCover=async function(){const my=++CVQ;await _fc();if(!COVER)return;const u=cpath(),asp=$("#edAspect").value;$$("#cvDesigns label").forEach(l=>l.prepend(mk('<img alt="">')));
  for(const l of $$("#cvDesigns label")){if(my!==CVQ||!opened())return;try{const r=await fetch(u+"/portada/ver",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({cover:{...COVER,design:l.querySelector("input").value,color:"",accent:""},aspect:asp})});if(!r.ok)continue;const s=URL.createObjectURL(await r.blob()),i=l.querySelector("img");i.onload=()=>URL.revokeObjectURL(s);i.src=s}catch{}}};
async function initEditor(){}
