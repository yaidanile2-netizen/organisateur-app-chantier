#!/usr/bin/env python3
"""Construit public/cours/index.html à partir de l'app de révision « Réviser le DS » (multi-matières).

Usage : python3 outils/build_cours.py <source.html> [public/cours/index.html]

Adaptations pour l'Organisateur (onglet Cours, chargé dans un cadre de même origine) :
  1. Synchro de la progression par n8n (POST /webhook/revisions, table cours_donnees) au lieu de la base
     de l'artefact Claude : clé « prog:v3-<matière> ». La progression de l'ancienne app (« prog:regulation »)
     est reprise si rien d'autre n'existe. Les modules importés sont aussi synchronisés (« pack:imp-… »).
  2. Programme de révision du jour (blocs d'étude de l'agenda) en haut de l'accueil et de la bibliothèque.
     Chaque révision ouvre directement la bonne préparation, en changeant de matière si besoin :
       - « Préparer le TD de demain » → onglet TD, préparation du bon TD (n° d'après l'avancement des TD) ;
       - DS étape 1 Réviser / 2 Appliquer / 3 Valider → séance 1 / 2 / 3 de l'onglet DS.
  3. window.Cours pour l'organisateur : jour(items), ouvrir(item), contexte() (pour l'assistant IA).
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text(encoding='utf-8')
dest = Path(sys.argv[2] if len(sys.argv) > 2 else 'public/cours/index.html')


def remplacer(texte: str, avant: str, apres: str, n: int = 1) -> str:
    if texte.count(avant) != n:
        raise SystemExit(f'Motif trouvé {texte.count(avant)} fois au lieu de {n} : {avant[:80]!r}')
    return texte.replace(avant, apres)


html = src

# ---------- 1. Synchro n8n ----------
debut = html.index('const DBS={db:null,ok:false,path:SUBJ.db')
fin = html.index('this.busy=false;if(this.pending)this.flush();}};', debut) + len('this.busy=false;if(this.pending)this.flush();}};')
html = html[:debut] + r"""/* Synchro entre appareils par l'Organisateur (n8n → Supabase, table cours_donnees). */
const API_COURS='https://n8n-production-bdf5.up.railway.app/webhook/revisions';
const DBS={ok:false,cle:'prog:v3-'+SUBJ.id,t:null,busy:false,pending:null,
  async post(body){const s=JSON.stringify(body);const r=await fetch(API_COURS,{method:'POST',headers:{'content-type':'application/json'},body:s,keepalive:s.length<60000});if(!r.ok)throw new Error('http '+r.status);return r.json();},
  async init(){try{const d=await this.post({action:'etat'});this.ok=true;const els=d.elements||[];const get=k=>(els.find(e=>e&&e.cle===k)||{}).data;
    const r=get(this.cle);
    if(r&&(r.updatedAt||0)>(ST.updatedAt||0)){ST=mergeST(r);lsSet(KEY,ST);idxUpdate();render();}
    else if(!r&&!ST.updatedAt&&SUBJ.id==='regulation'){const o=get('prog:regulation');if(o&&migrateOld(o)){saveState();render();}}
    else if(ST.updatedAt&&(!r||ST.updatedAt>(r.updatedAt||0)))this.write(ST);
    ORG.imports(els);}catch(e){this.ok=false;}},
  write(st){if(!this.ok)return;this.pending=JSON.parse(JSON.stringify(st));clearTimeout(this.t);this.t=setTimeout(()=>{this.t=null;this.flush();},1200);},
  async flush(){if(this.busy||!this.pending)return;const data=this.pending;this.pending=null;this.busy=true;
    try{await this.post({action:'ecrire',cle:this.cle,data});}catch(e){if(!this.pending)this.pending=data;clearTimeout(this.t);this.t=setTimeout(()=>{this.t=null;this.flush();},15000);}
    this.busy=false;if(this.pending&&!this.t)this.flush();}};
document.addEventListener('visibilitychange',()=>{if(document.hidden&&DBS.pending){clearTimeout(DBS.t);DBS.t=null;DBS.flush();}});""" + html[fin:]

# Modules importés : envoyés en ligne à l'import, retirés à la suppression.
html = remplacer(html, "const imps=lsGet(IMP_KEY,[]).filter(m=>m.id!==id);imps.push(meta);lsSet(IMP_KEY,imps);",
                 "const imps=lsGet(IMP_KEY,[]).filter(m=>m.id!==id);imps.push(meta);lsSet(IMP_KEY,imps);ORG.envoyerImport(meta,r.data);")
html = remplacer(html, "XA.libDel=(d,b)=>twoStep(b,'Appuie encore pour retirer',()=>{",
                 "XA.libDel=(d,b)=>twoStep(b,'Appuie encore pour retirer',()=>{ORG.retirerImport(d.id);")

# Mots clés d'un module importé (<meta name="mots-cles">) : pour que l'agenda retrouve la matière.
html = remplacer(html, "const meta=Object.assign({},r.meta,{id,key:'mt2e:'+id+':v1',db:'progress/'+id});",
                 "const meta=Object.assign({},r.meta,{id,key:'mt2e:'+id+':v1',db:'progress/'+id,mots:(txt.match(/<meta\\s+name=\"mots-cles\"\\s+content=\"([^\"]*)\"/i)||[])[1]||''});")

# Correctif : le mini DS bouclait sans fin quand une matière a moins de 8 QCM.
html = remplacer(html, "const qs=[];let k=0;while(qs.length<8){", "const qs=[];let k=0;while(qs.length<8&&by.some(a=>a.length)){")

# Modules : un TD peut couvrir plusieurs chapitres (XTD.mods) ou des notions précises (XTD.notions).
html = remplacer(html, "notions:notions.filter(n=>n.secteur===mod).map(n=>n.id)",
                 "notions:(Array.isArray(t.notions)&&t.notions.length?t.notions.map(String).filter(id=>notions.some(n=>n.id===id)):notions.filter(n=>(Array.isArray(t.mods)&&t.mods.length?t.mods.map(String):[mod]).includes(n.secteur)).map(n=>n.id))")
# « Ce qu'il faut revoir pour le DS » en haut de l'onglet DS.
html = remplacer(html, 'return `<div class="fade"><div class="eyebrow">DS · ${esc(PK.court||SUBJ.titre)}</div>',
                 'return `<div class="fade">${ORG.dsHTML(true)}<div class="eyebrow">DS · ${esc(PK.court||SUBJ.titre)}</div>')

# Réviser : tuile, sous-menu et vues « DS corrigés ».
html = remplacer(html, "['exercices','✍️','Exercices corrigés','TD et DS corrigés étape par étape'],",
                 "['exercices','✍️','Exercices corrigés','TD et DS corrigés étape par étape'],['dscorr','📝','DS corrigés',ORG.dscSous()],")
html = remplacer(html, "const XREV_TOP=['cours','quiz','flash','comp','exercices','examen','fiches'];",
                 "const XREV_TOP=['cours','quiz','flash','comp','exercices','dscorr','examen','fiches'];")
html = remplacer(html, "['exercices','✍️ Exercices'],", "['exercices','✍️ Exercices'],['dscorr','📝 DS corrigés'],")
html = remplacer(html, "reglages:vReglages,lib:vLib,", "reglages:vReglages,lib:vLib,dscorr:()=>ORG.vDsc(),'dscorr-ex':()=>ORG.vDscEx(),")

# ---------- 2. Programme du jour sur l'accueil et la bibliothèque ----------
html = remplacer(html, "  return `<div class=\"fade\">\n  <section class=\"card hero-dark\">\n    <div class=\"eyebrow\" style=\"color:var(--gold)\">Es-tu prêt pour le DS ?</div>",
                 "  return `<div class=\"fade\">${ORG.html()}${ORG.dsHTML(false)}\n  <section class=\"card hero-dark\">\n    <div class=\"eyebrow\" style=\"color:var(--gold)\">Es-tu prêt pour le DS ?</div>")
html = remplacer(html, "  return `<div class=\"fade\"><div class=\"eyebrow\">Tes matières</div><h2 class=\"disp\">Choisis ta matière</h2>",
                 "  return `<div class=\"fade\">${ORG.html()}<div class=\"eyebrow\">Tes matières</div><h2 class=\"disp\">Choisis ta matière</h2>")

# Bibliothèque : modèle de module à télécharger, et texte sur la synchro des modules importés.
html = remplacer(html, """<label class="btn primary block x-file">➕ Importer un module (.html)<input type="file" accept=".html,.htm,text/html" id="libFile"></label>
   <p class="small mut" style="margin-top:8px">Un module importé reste sur cet appareil. Pour l’avoir partout, mets-le dans la banque du projet et demande à Claude de l’ajouter.</p>""",
  """<label class="btn primary block x-file">➕ Importer un module (.html)<input type="file" accept=".html,.htm,text/html" id="libFile"></label>
   <a class="btn ghost block" href="modele-module.html" download="modele-module-revision.html" style="margin-top:8px;text-decoration:none">📄 Télécharger le modèle de module</a>
   <p class="small mut" style="margin-top:8px">Le modèle explique quoi remplir (tu peux le donner à Claude avec tes cours). Ouvre-le dans un navigateur pour vérifier qu’il est bon avant de l’importer. Un module importé est synchronisé sur ton téléphone et ton PC.</p>""")

# ---------- 3. Pont avec l'Organisateur ----------
ORG = r"""
/* =============================================================================
   ██  ORGANISATEUR : programme de révision du jour (blocs d'étude de l'agenda),
       ouverture directe de la bonne préparation (TD la veille, séances de DS),
       contexte de l'écran pour l'assistant IA.
   ============================================================================= */
const ORG={items:[],
  /* nom du module dans l'emploi du temps → matière de l'app */
  motsCles:{regulation:/r[ée]gulation|r3[.\s]?08/i,climatisation:/traitement.{0,6}air|climatisation|\bclim\b/i,rayonnement:/rayonnement|transferts?.{0,14}(ray|conv)/i,
    electrothermie:/[ée]lectrothermi/i,hydroaero:/hydro|a[ée]rauli|r[ée]seaux|r3[.\s]?05/i,carbone:/carbone|r3[.\s]?09/i,re2020:/re\s?2020|r[ée]glementation/i},
  norm(s){return String(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();},
  sujet(it){if(!it)return null;const t=(it.matiere||'')+' '+(it.titre||'');const all=allSubjects();
    for(const m of all){const re=ORG.motsCles[m.id];if(re&&re.test(t))return m;}
    const nt=ORG.norm(t);
    for(const m of all){const mc=String(m.mots||'').split(/[,;]/).map(x=>ORG.norm(x).trim()).filter(x=>x.length>2);if(mc.some(k=>nt.includes(k)))return m;}
    /* noms proches : abréviation, faute, pluriel, mots dans le désordre, même code de module */
    let best=null,bs=0.66;for(const m of all){const noms=[m.titre,m.court,m.sous,m.code].concat(String(m.mots||'').split(/[,;]/)).filter(Boolean);
      for(const x of noms){const sc=ORG.sim(it.matiere,x);if(sc>=bs){bs=sc+1e-9;best=m;}}}
    return best;},
  /* même algorithme que similarite() de l'organisateur (src/suiviTD.ts) */
  vides:new Set(['de','des','du','la','le','les','et','en','aux','au','un','une','pour','sur','dans','avec','cours','td','tp','ds','cm','semestre','module']),
  codes(t){return [...String(t||'').matchAll(/\b([rs]\d)\s*[.,]?\s*(\d{2})\b/gi)].map(m=>(m[1]+m[2]).toLowerCase());},
  mots(t){return ORG.norm(String(t||'').replace(/\b[rs]\d\s*[.,]?\s*\d{2}\b/gi,' ')).replace(/[^a-z0-9]+/g,'-').split('-').filter(w=>w.length>=3&&!ORG.vides.has(w)&&!/^\d+$/.test(w));},
  dist(a,b){const d=Array.from({length:b.length+1},(_,i)=>i);for(let i=1;i<=a.length;i++){let p=d[0];d[0]=i;for(let j=1;j<=b.length;j++){const t=d[j];d[j]=Math.min(d[j]+1,d[j-1]+1,p+(a[i-1]===b[j-1]?0:1));p=t;}}return d[b.length];},
  proches(a,b){if(a===b)return true;let p=0;while(p<a.length&&p<b.length&&a[p]===b[p])p++;if(p>=4&&p>=Math.min(a.length,b.length)-1)return true;
    const l=Math.min(a.length,b.length);return l>=5&&ORG.dist(a,b)<=(l>=8?2:1);},
  sim(x,y){const cx=ORG.codes(x);if(cx.length&&ORG.codes(y).some(c=>cx.includes(c)))return 1;const a=ORG.mots(x),b=ORG.mots(y);if(!a.length||!b.length)return 0;
    const [pe,gr]=a.length<=b.length?[a,b]:[b,a];return pe.filter(w=>gr.some(v=>ORG.proches(w,v))).length/pe.length;},
  /* ce qu'ouvre chaque révision de l'agenda */
  action(it){const e=ORG.norm(it.etape),t=it.type;
    if(t==='td'||t==='tp'||/prepar/.test(e))return{k:'td',td:+it.td||0,l:'Préparer le '+(t==='tp'?'TP':'TD')+(it.td?' '+it.td:'')};
    if(t==='ds'){const n=/appliq/.test(e)?2:/valid/.test(e)?3:1;return{k:'seance',n,l:'DS · séance '+n+' de 30 min'};}
    return{k:'home',l:'Ouvrir la matière'};},
  tdPour(n){if(n){const re=new RegExp('\\bTD\\s*'+n+'\\b','i');const t=XTD.find(x=>x.id==='td'+n||re.test(x.titre));if(t)return t;}
    return XTD.find(t=>!XS().td[t.id])||XTD[0]||null;},
  faire(a){
    if(a.k==='seance'&&XDS.some(s=>s.n===a.n)){tab('ds');XA.openDs({n:a.n});return;}
    if(a.k==='td'){const t=ORG.tdPour(a.td);tab('td');if(t){XA.openTd({id:t.id});toast('Préparation : '+t.titre);}return;}
    tab('home');},
  ouvrir(it){const m=ORG.sujet(it);const a=ORG.action(it);
    if(!m){tab('home');toast('Pas encore de cours pour « '+(it.matiere||'cette matière')+' » dans l’app');return;}
    if(m.id!==SUBJ.id){lsSet('org:action',{a,at:Date.now()});switchSubject(m.id);return;}
    ORG.faire(a);},
  /* après un changement de matière (rechargement), on termine l'ouverture demandée */
  boot(){const p=lsGet('org:action',null);if(!p)return;try{localStorage.removeItem('org:action');}catch(e){}
    if(Date.now()-(p.at||0)<60000)setTimeout(()=>ORG.faire(p.a),30);},
  html(){if(!ORG.items.length)return '';
    return `<section class="card"><div class="eyebrow">📅 Ton programme de révision</div>
    <p class="small mut" style="margin-top:4px">Tes révisions de l’agenda. Touche-en une pour ouvrir directement la bonne préparation.</p>
    ${ORG.items.map((it,i)=>{const m=ORG.sujet(it);const a=ORG.action(it);const ic=it.fait?'✓':a.k==='td'?'📝':a.k==='seance'?'🎯':'📚';
      return `<button class="x-row2" data-x="orgGo" data-i="${i}" style="border-top:1px dashed var(--line)"><span class="ic" style="${it.fait?'background:var(--green-bg);color:var(--green)':''}">${ic}</span>
        <span style="flex:1;min-width:0"><b>${esc(it.quand)} · ${esc(m?(m.court||m.titre):it.matiere)}</b><small>${esc(a.l)}${it.echeance?' · '+esc(it.echeance):''}${m?(m.id===SUBJ.id?'':' · change de matière'):' · pas encore dans l’app'}</small></span><span class="arr" style="color:var(--faint);font-size:20px">›</span></button>`;}).join('')}
    </section><div class="sp"></div>`;},
  /* modules importés : partagés entre appareils */
  imports(els){let n=0,maj=0;const imps=lsGet(IMP_KEY,[]);
    els.forEach(e=>{if(!e||!/^pack:imp-/.test(e.cle)||!e.data||!e.data.meta||!e.data.raw)return;const id=e.cle.slice(5);
      /* déjà là : on le remplace si la version en ligne est plus récente (meta.maj), sinon rien */
      const k=imps.findIndex(m=>m.id===id);if(k>=0&&!((e.data.meta.maj||0)>(imps[k].maj||0)))return;
      if(!lsSet2('mt2e:imp:'+id,e.data.raw))return;if(k>=0){imps[k]=e.data.meta;if(SUBJ&&SUBJ.id===id)maj=1;}else imps.push(e.data.meta);n++;});
    if(n){lsSet(IMP_KEY,imps);if(maj){toast('Matière mise à jour');setTimeout(()=>location.reload(),900);return;}if(route.v==='lib')render();}},
  envoyerImport(meta,raw){const data={meta,raw};if(JSON.stringify(data).length<380000)DBS.post({action:'ecrire',cle:'pack:'+meta.id,data}).catch(()=>{});},
  retirerImport(id){DBS.post({action:'supprimer',cle:'pack:'+id}).catch(()=>{});}
};
/* ---------- Préparer le DS d'après les TD : quels cours revoir, lesquels laisser ----------
   Lien TD ↔ cours : les TD numérotés (id « td3 » ou titre « TD 3 »), les exercices et les méthodes
   dont le titre cite « TD n (ex. k) ». L'avancement noté dans l'Organisateur (td.avancement, même
   origine) dit jusqu'où la classe est arrivée et quels exos sont à revoir ou importants ; la prévision
   jusqu'au DS arrive par td.previsions. */
ORG.refs=function(txt){const out=[];String(txt||'').replace(/\bTD\s*(?:n°\s*)?(\d+)(?:[^\d<]{0,16}?\bex(?:ercice|o|\.)?\s*(\d+))?/gi,(m,a,b)=>{out.push([+a,b?+b:0]);return m;});return out;};
ORG.carteTD=function(){if(ORG._carte)return ORG._carte;const C={};
  const add=(td,k,ids)=>{const c=C[td]||(C[td]={all:new Set(),exo:{}});ids.forEach(id=>{if(!NBY[id])return;c.all.add(id);if(k)(c.exo[k]||(c.exo[k]=new Set())).add(id);});};
  XTD.forEach(t=>{const r=/^td(\d+)$/i.exec(String(t.id));const n=r?+r[1]:(ORG.refs(t.titre)[0]||[])[0];if(n)add(n,0,t.notions||[]);});
  EXERCICES.forEach(e=>{const ids=NOT.filter(x=>x.secteur===e.m).map(x=>x.id);ORG.refs(e.titre).forEach(([n,k])=>add(n,k,ids));});
  METH.forEach(m=>{ORG.refs((m.sous||'')+' '+(m.titre||'')).forEach(([n,k])=>add(n,k,m.notions||[]));});
  return ORG._carte=C;};
ORG.monSuivi=function(){const a=lsGet('td.avancement',null);if(!a||!a.matieres)return null;
  for(const [cle,m] of Object.entries(a.matieres)){const sj=ORG.sujet({matiere:m.nom});if(sj&&sj.id===SUBJ.id)return{cle,m};}return null;};
ORG.planDS=function(){const su=ORG.monSuivi();if(!su)return null;const s=su.m;const C=ORG.carteTD();const nums=Object.keys(C).map(Number).sort((a,b)=>a-b);
  const der=(s.seances||[]).slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).pop();
  const prev=(lsGet('td.previsions',{})||{})[su.cle]||null;
  const an=ORG.annonce(s);
  const T=an&&an.tdMax?an.tdMax:Math.max(der?der.td:0,prev&&new Date(prev.date)>new Date()?prev.td:0);
  const coursVu=(s.cours||[]).slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).pop()||null;
  const base={cle:su.cle,nom:s.nom,T,prev:prev&&new Date(prev.date)>new Date()?prev:null,der,coursVu,annonce:an};
  const lim=ORG.limiteNotion(an);base.limite=lim;
  // Programme annoncé « jusqu'à <notion> » sans TD reliés : on révise toutes les notions jusqu'à celle-là.
  if((!nums.length||!T)&&lim){return Object.assign(base,{T:T||1,prio:[],voir:NOT.filter(x=>x.num<=lim.num).map(x=>x.id),laisser:NOT.filter(x=>x.num>lim.num).map(x=>x.id),seul:[],tdsApres:[]});}
  if(!nums.length||!T)return Object.assign(base,{vide:!nums.length});
  const need=new Set(),prio=new Map();
  nums.filter(n=>n<=T).forEach(n=>C[n].all.forEach(id=>need.add(id)));
  Object.entries(s.tds||{}).forEach(([n,info])=>{const c=C[+n];if(!c)return;
    const mark=(k,why)=>{const ids=c.exo[k]&&c.exo[k].size?c.exo[k]:c.all;ids.forEach(id=>{need.add(id);const r=prio.get(id)||[];if(!r.includes(why))r.push(why);prio.set(id,r);});};
    Object.entries(info.exos||{}).forEach(([k,et])=>{if(et==='revoir')mark(+k,'🔁 TD '+n+' ex. '+k);});
    Object.keys(info.importants||{}).forEach(k=>mark(+k,'⭐ TD '+n+' ex. '+k));});
  const inTD=new Set();nums.forEach(n=>C[n].all.forEach(id=>inTD.add(id)));
  const later=NOT.filter(x=>!need.has(x.id)&&nums.some(n=>n>T&&C[n].all.has(x.id))).map(x=>x.id);
  const seul=NOT.filter(x=>!inTD.has(x.id)).map(x=>x.id);
  if(lim){NOT.forEach(x=>{if(x.num<=lim.num)need.add(x.id);else{need.delete(x.id);prio.delete(x.id);}});}
  const laisser=lim?NOT.filter(x=>x.num>lim.num).map(x=>x.id):later;
  return Object.assign(base,{prio:NOT.filter(x=>prio.has(x.id)).map(x=>({id:x.id,why:prio.get(x.id)})),voir:NOT.filter(x=>need.has(x.id)&&!prio.has(x.id)).map(x=>x.id),laisser,seul,tdsApres:nums.filter(n=>n>T)});};
/* « jusqu'à retour sur investissement » : la notion du module qui correspond (par son titre) */
ORG.limiteNotion=function(an){if(!an)return null;const q=String(an.jusqua||'').trim();if(!q)return null;
  const nrm=t=>String(t).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9 ]/g,' ');
  const mots=nrm(q).split(/\s+/).filter(w=>w.length>=3&&!['les','des','sur','une','par','pour','avec','dans','partie','chapitre'].includes(w));
  if(!mots.length)return null;let best=null,bs=0;
  NOT.forEach(x=>{const t=nrm(x.titre+' '+(x.sous||''));const sc=mots.filter(w=>t.includes(w)||t.split(/\s+/).some(u=>u.length>=4&&(u.startsWith(w.slice(0,5))||w.startsWith(u.slice(0,5))))).length/mots.length;if(sc>bs){bs=sc;best=x;}});
  return bs>=0.6?best:null;};
ORG.parModule=function(ids){const by={};ids.forEach(id=>{const n=NBY[id];(by[n.secteur]=by[n.secteur]||[]).push(n);});
  return SECT.filter(sc=>by[sc.id]).map(sc=>`<div class="x-dsmod"><b>${esc(sc.nom)}</b><div class="x-exos">${by[sc.id].map(n=>`<button class="chip" data-x="openN" data-n="${esc(n.id)}">${n.num}. ${esc(n.titre)}</button>`).join('')}</div></div>`).join('');};
/* Programme annoncé par le prof (noté dans l'Agenda ou dit à l'assistant) : il passe avant la prévision */
ORG.annonce=function(s){const auj=Date.now()-864e5;const l=(s&&s.programmes||[]).filter(p=>p.quand?new Date(p.quand+'T12:00:00').getTime()>=auj:new Date(p.date).getTime()>Date.now()-60*864e5);
  return l.sort((a,b)=>String(a.date).localeCompare(String(b.date))).pop()||null;};
ORG.annonceHTML=function(P){const a=P&&P.annonce;if(!a)return '';const q=a.quand?' du '+new Date(a.quand+'T12:00:00').toLocaleDateString('fr-FR',{day:'numeric',month:'long'}):'';
  const quoi=[a.jusqua?(/^[\d.]+$/.test(a.jusqua)?'cours jusqu’à la partie ':'cours jusqu’à « ')+esc(a.jusqua)+(/^[\d.]+$/.test(a.jusqua)?'':' »'):'',a.tdMax?'TD 1 à '+a.tdMax:'',a.chapitres?esc(a.chapitres):''].filter(Boolean).join(' · ')||esc(String(a.texte).slice(0,140));
  const lim=P.limite?` <span class="mut">→ jusqu’à la notion ${P.limite.num}. ${esc(P.limite.titre)} (les suivantes : pas besoin).</span>`:'';
  return `<p class="small" style="margin-top:6px">🎯 <b>Programme annoncé pour le ${esc(a.evaluation)}${q} :</b> ${quoi}.${lim}</p>`;};
ORG.coursVuHTML=function(P){const c=P&&P.coursVu;if(!c)return '';const q=new Date(c.date).toLocaleDateString('fr-FR',{day:'numeric',month:'long'});
  return `<p class="small" style="margin-top:6px">📖 <b>Cours vu en classe :</b> ${c.partie?'jusqu’à la partie '+esc(c.partie):esc(String(c.texte).slice(0,120))} (le ${q}).${c.resume?' <span class="mut">'+esc(c.resume)+'</span>':''}</p>`;};
/* Mini DS et séances : seulement ce qui a déjà été vu (chapitres des TD faits ou prévus d'ici le DS) */
ORG.poolVu=function(pool){try{const P=ORG.planDS();if(!P||!P.T||!(P.voir||[]).length&&!(P.prio||[]).length)return pool;
  const vus=new Set(P.voir.concat(P.prio.map(x=>x.id)));const secs=new Set([...vus].map(id=>NBY[id]&&NBY[id].secteur).filter(Boolean));
  const f=pool.filter(q=>q.n?vus.has(q.n):secs.has(q.m));return f.length>=8?f:pool;}catch(e){return pool;}};
ORG.dsHTML=function(dansDS){const P=ORG.planDS();
  if(!P){return dansDS?`<section class="card tight"><div class="eyebrow">🎯 Quoi réviser pour le DS</div><p class="small mut" style="margin-top:4px">Note ton avancement après chaque TD (Agenda → « jusqu’où es-tu arrivé ? ») : je te dirai ici quels cours revoir pour le DS, et lesquels laisser de côté.</p></section><div class="sp"></div>`:'';}
  if(P.vide||!P.T)return dansDS?`<section class="card tight"><div class="eyebrow">🎯 Quoi réviser pour le DS</div><p class="small mut" style="margin-top:4px">${P.vide?'Ce module ne relie pas encore ses TD au cours (TD numérotés « td1 », « td2 »… avec leurs chapitres). Demande à Claude de l’ajouter avec le modèle de module.':'Note d’abord jusqu’où tu es arrivé dans un TD.'}</p>${ORG.annonceHTML(P)}${ORG.coursVuHTML(P)}</section><div class="sp"></div>`:'';
  ORG.cacheDS(P);
  const jusqua=P.limite?`${P.annonce&&P.annonce.tdMax?'TD '+P.T+', ':''}notion ${P.limite.num}. ${P.limite.titre} (annoncé par le prof)`:P.annonce&&P.annonce.tdMax?`TD ${P.T} (annoncé par le prof)`:P.prev?`TD ${P.prev.td}${P.prev.exo?' ex. '+P.prev.exo:''} (prévu au DS du ${new Date(P.prev.date).toLocaleDateString('fr-FR',{day:'numeric',month:'long'})})`:`TD ${P.T} (là où tu en es)`;
  const nb=P.prio.length+P.voir.length;
  return `<section class="card" style="border-left:4px solid var(--accent)"><div class="eyebrow">🎯 Quoi réviser pour le DS</div>
   <p class="small mut" style="margin-top:4px">${P.annonce&&(P.annonce.tdMax||P.limite)?'D’après le programme annoncé':'D’après tes TD'} : programme jusqu’au ${esc(jusqua)}. ${nb} notion${nb>1?'s':''} à revoir${P.laisser.length?', '+P.laisser.length+' à laisser de côté':''}. Touche une notion pour l’ouvrir. Le mini DS ne pose que des questions sur ce que tu as déjà vu.</p>${ORG.annonceHTML(P)}${ORG.coursVuHTML(P)}
   ${P.prio.length?`<h3 class="mt12">En priorité</h3><p class="small mut">Liées à tes exos à revoir ou importants.</p><div class="x-exos">${P.prio.map(x=>{const n=NBY[x.id];return `<button class="chip warn" data-x="openN" data-n="${esc(n.id)}">${n.num}. ${esc(n.titre)} <small>· ${esc(x.why.join(', '))}</small></button>`;}).join('')}</div>`:''}
   ${P.voir.length?`<h3 class="mt12">À revoir</h3><p class="small mut">Le cours des TD faits (ou prévus d’ici le DS).</p>${ORG.parModule(P.voir)}`:''}
   ${P.laisser.length?`<h3 class="mt12">Pas besoin pour ce DS</h3><p class="small mut">Pas encore traité en TD (TD ${P.tdsApres.join(', ')}). À laisser de côté, sauf si le prof l’annonce au programme.</p>${ORG.parModule(P.laisser)}`:''}
   ${P.seul.length?`<details class="mt12"><summary class="small">Cours sans TD (${P.seul.length}) : à survoler</summary><p class="small mut">Aucun TD n’y renvoie : il peut tomber en question de cours.</p>${ORG.parModule(P.seul)}</details>`:''}
  </section><div class="sp"></div>`;};
/* résumé pour les révisions planifiées de l'Organisateur (consignes des blocs DS) */
ORG.cacheDS=function(P){try{const c=lsGet('cours.ds',{})||{};const noms=ids=>[...new Set(ids.map(id=>SBY[NBY[id].secteur].nom))];
  c[P.cle]={sujet:SUBJ.titre,T:P.T,prio:P.prio.map(x=>NBY[x.id].titre).slice(0,8),voir:noms(P.voir.concat(P.prio.map(x=>x.id))),laisser:noms(P.laisser).filter(x=>!noms(P.voir.concat(P.prio.map(y=>y.id))).includes(x)),at:Date.now()};lsSet('cours.ds',c);}catch(e){}};
window.addEventListener('storage',e=>{if(['td.avancement','td.previsions'].includes(e.key)&&['home','ds'].includes(route.v))render();});
/* ---------- Réviser → DS corrigés : les sujets de DS, exercice par exercice et dans l'ordre ----------
   Exercices dont le titre commence par « DS 2025 — », « DS1 — », « Contrôle — »… (ils restent aussi dans
   « Exercices corrigés »), et pour les matières intégrées, les vrais sujets de l'onglet DS. */
ORG.DSRE=/^\s*((?:DS|D\.S\.|devoir surveill[ée]|contr[ôo]le(?: continu)?|partiel|examen)(?![a-zà-ÿ])[^—:–]*?)\s*[—:–]/i;
ORG.dsCorr=function(){if(ORG._dsc)return ORG._dsc;const G=new Map();
  const annee=t=>{const y=(String(t).match(/(?:19|20)\d{2}/g)||[]).map(Number);return y.length?Math.max(...y):0;};
  const num=t=>{const m=String(t).match(/\bex(?:ercice|o|\.)?\s*(\d+)/i);return m?+m[1]:99;};
  const add=(label,it)=>{const k=String(label).replace(/\s+/g,' ').trim();if(!G.has(k))G.set(k,{label:k,items:[]});G.get(k).items.push(it);};
  if(!PK.legacy)(PK.ds||[]).filter(d=>!d.gen&&Array.isArray(d.exercices)&&d.exercices.length).forEach(d=>d.exercices.forEach((e,i)=>add(d.titre,{k:'sujet',ds:d.id,i,titre:e.titre,n:i+1,pts:e.points,nq:(e.questions||[]).length})));
  const sujets=[...G.keys()].map(k=>ORG.norm(k));
  EXERCICES.forEach((e,j)=>{const ex=(e.meth&&e.meth.exemple)||{};const m=ORG.DSRE.exec(e.titre)||ORG.DSRE.exec((ex.source||'')+' —');if(!m)return;
    /* « DS d'entraînement, exercice 2 » : le n° d'exercice ne fait pas partie du nom du sujet */
    const nx=m[1].match(/[,;]?\s*\bex(?:ercice|o|\.)?\s*(\d+)\s*$/i);const label=nx?m[1].slice(0,nx.index):m[1];
    /* déjà dans un vrai sujet corrigé de la matière (matières intégrées) : pas de doublon */
    if(sujets.some(k=>k.startsWith(ORG.norm(label).trim())))return;
    add(label,{k:'exo',id:e.id,titre:e.titre.replace(ORG.DSRE,'').trim()||e.titre,n:nx?+nx[1]:num(e.titre),j,nq:(ex.etapes||[]).length});});
  const out=[...G.values()];out.forEach(g=>{g.y=annee(g.label);g.items.sort((a,b)=>a.n-b.n||(a.j||0)-(b.j||0));});
  out.sort((a,b)=>b.y-a.y||a.label.localeCompare(b.label,'fr',{numeric:true}));
  return ORG._dsc=out;};
ORG.dscSous=function(){const G=ORG.dsCorr();const n=G.reduce((s,g)=>s+g.items.length,0);
  return G.length?G.length+' sujet'+(G.length>1?'s':'')+' · '+n+' exercice'+(n>1?'s':'')+' corrigé'+(n>1?'s':'')+', dans l’ordre':'Les sujets de DS corrigés, exercice par exercice';};
ORG.vDsc=function(){const G=ORG.dsCorr();
  const carte=(it,i)=>it.k==='exo'
    ?`<button class="mod ${ST.doneEx[it.id]?'done':''}" data-ex="${esc(it.id)}"><span class="num c" style="--c:var(--accent)">${it.n<99?it.n:i+1}</span><span class="mt"><h3>${esc(it.titre)}</h3><span class="small mut">${it.nq} étape${it.nq>1?'s':''} corrigée${it.nq>1?'s':''}${ST.doneEx[it.id]?' · ✓ compris':''}</span></span><span class="arr">›</span></button>`
    :`<button class="mod" data-x="dscEx" data-ds="${esc(it.ds)}" data-i="${it.i}"><span class="num c" style="--c:var(--accent)">${it.n}</span><span class="mt"><h3>${esc(it.titre)}</h3><span class="small mut">${it.nq} question${it.nq>1?'s':''}${it.pts?' · '+it.pts+' pts':''}</span></span><span class="arr">›</span></button>`;
  return `<div class="fade"><div class="eyebrow">Réviser</div><h2 class="disp">DS corrigés</h2>
  <p class="lead">Les sujets de DS, exercice par exercice et dans l’ordre, avec leur corrigé. Ils restent aussi dans « Exercices corrigés ».</p>
  ${G.length?G.map(g=>`<div class="eyebrow" style="margin:18px 0 8px">📝 ${esc(g.label)} · ${g.items.length} exercice${g.items.length>1?'s':''}</div><div class="grid">${g.items.map(carte).join('')}</div>`).join('')
    :`<div class="card"><p class="small mut">Pas encore de sujet de DS corrigé dans cette matière. Dans un module, titre les exercices « DS 2025 — Exercice 1 : … » pour qu’ils apparaissent ici.</p></div>`}
  <div class="sp"></div><button class="btn ghost block" data-go="ds">🎯 Faire un DS en conditions réelles</button></div>`;};
XA.dscEx=d=>go('dscorr-ex',{ds:d.ds,i:+d.i});
ORG.vDscEx=function(){const def=(PK.ds||[]).find(x=>x.id===route.ds);const e=def&&def.exercices&&def.exercices[route.i];if(!e)return ORG.vDsc();
  return withK(()=>`<div class="fade" data-scope><div class="eyebrow">${esc(def.titre)} · exercice ${route.i+1}/${def.exercices.length}</div><h2 class="disp">${rich(e.titre)}</h2>
  ${e.enonce?`<div class="exo-enonce"><div class="eyebrow mut">Énoncé</div><div style="margin-top:6px">${rich(e.enonce)}</div></div>`:''}
  <p class="small mut" style="margin-bottom:8px">Cherche d’abord sur ton brouillon, puis ouvre le corrigé de chaque question.</p>
  ${(e.questions||[]).map((q,k)=>`<div class="exo-step"><div class="exo-head"><span class="stepnum">${k+1}</span><h3>${rich(q.q)}</h3></div><details><summary class="small">Voir le corrigé${q.pts?' ('+q.pts+' pt'+(q.pts>1?'s':'')+')':''}</summary><div class="exo-calc" style="margin-top:8px">${rich(q.corrige||'')}</div></details></div>`).join('')}
  <div class="btnrow">${route.i>0?`<button class="btn ghost" style="flex:1" data-x="dscEx" data-ds="${esc(def.id)}" data-i="${route.i-1}">‹ Exercice ${route.i}</button>`:''}${route.i<def.exercices.length-1?`<button class="btn primary" style="flex:1" data-x="dscEx" data-ds="${esc(def.id)}" data-i="${route.i+1}">Exercice ${route.i+2} ›</button>`:''}</div>
  <div class="sp"></div><button class="btn ghost block" data-go="dscorr">← Tous les DS corrigés</button></div>`);};
XA.orgGo=d=>ORG.ouvrir(ORG.items[+d.i]);
window.Cours={
  jour(items){ORG.items=Array.isArray(items)?items:[];if(['home','lib'].includes(route.v))render();},
  actualiser(){if(['home','ds','lib'].includes(route.v))render();},
  ouvrir(it){ORG.ouvrir(it);},
  contexte(){const h=document.querySelector('#view h2');const v=document.getElementById('view');
    return{vue:route.v,matiere:SUBJ.titre,titre:h?h.textContent.trim():route.v,texte:(v&&v.innerText||'').replace(/\n{3,}/g,'\n\n').slice(0,2500)};}
};

/* ---------- Démarrage ---------- */"""
html = remplacer(html, "\n/* ---------- Démarrage ---------- */", ORG)
html = remplacer(html, "function boot(){loadState();render();DBS.init();}", "function boot(){loadState();render();ORG.boot();DBS.init();}")

# Styles des ajouts (quoi réviser pour le DS)
html = remplacer(html, "</style>\n</head>", ".x-dsmod{margin:8px 0 4px}.x-dsmod>b{display:block;font-size:13.5px;margin-bottom:2px}.x-dsmod .chip,.x-exos .chip{display:inline-block;border:0;text-align:left;line-height:1.35}.x-exos .chip small{font-weight:500;opacity:.85}\n</style>\n</head>")

# Titre de l'onglet du navigateur
html = remplacer(html, "document.title=m.titre+' — Réviser le DS';", "document.title=m.titre+' — Mes cours';")

dest.parent.mkdir(parents=True, exist_ok=True)
# ---------- 4. Application (16/11/2026) : exos à chiffres faciles, schémas pas à pas, 1re action, variantes ----------
# Le moteur est dans outils/application.js (XP). Un module peut définir XAPP, XSCHEMA, XTETE et XVARIANTES ;
# la Régulation reçoit ses schémas (boucle, 1er ordre, sens d'action) et 3 exos de compréhension.
xp_js = (Path(__file__).parent / 'application.js').read_text(encoding='utf-8')
html = remplacer(html, "let SUBJ=null,PK=null,XTRA=null,LEG=null;", xp_js + "\nlet SUBJ=null,PK=null,XTRA=null,LEG=null;")
html = remplacer(html, "else{const a=L0.adaptLegacy(raw,meta);PK=a.PK;XTRA=a.XTRA;LEG=a.LEG;}SUBJ=meta;};",
                 "else{const a=L0.adaptLegacy(raw,meta);PK=a.PK;XTRA=a.XTRA;LEG=a.LEG;}SUBJ=meta;try{XP.charger(raw,meta);}catch(e){try{console.warn('ajouts du module illisibles',e);}catch(_){}}};")
html = remplacer(html, "['XFLASH','XD','XESS','XFICHE','XTD','ABQ_IN']", "['XFLASH','XD','XESS','XFICHE','XTD','ABQ_IN','XAPP','XSCHEMA','XTETE','XVARIANTES','XEXPLIQUE']")
html = remplacer(html, "function genExo(cid,level,seed){const c=APPL.find(x=>x.id===cid);",
                 "function genExo(cid,level,seed){const c=APPL.find(x=>x.id===cid);if(c&&c.gen==='tpl')return Object.assign({cid,level,seed},XP.exo(c,level,rng(seed)));")
# Partie 3 : accessible librement depuis Réviser, avec les schémas et la 1re action en tête.
html = remplacer(html, "function vP3(){const as=appState(),p=PR(),un=unlocked(3);", "function vP3(){const as=appState(),p=PR(),un=unlocked(3)||XP.libre;")
html = remplacer(html, "  ${un?'':lockCard(3)}", "  ${un?'':lockCard(3)}${XP.libre?XP.schemasHTML()+XP.teteHTML():''}")
html = remplacer(html, '<div class="exo-enonce mt8"><div class="eyebrow mut">Énoncé · niveau ${l}</div>',
                 '${XP.schemaPour(c,l)}<div class="exo-enonce mt8"><div class="eyebrow mut">Énoncé · niveau ${l}</div>')
html = remplacer(html, "${(PK.legacy?['','Niveau 1 : une seule étape, la méthode est donnée.'", "${(c.gen==='tpl'?XP.NIV:PK.legacy?['','Niveau 1 : une seule étape, la méthode est donnée.'")
html = remplacer(html, "${PK.legacy?'↻ Nouvel essai':'↻ Autres chiffres'}", "${PK.legacy&&c.gen!=='tpl'?'↻ Nouvel essai':'↻ Autres chiffres'}")
html = remplacer(html, "(PK.legacy?'lis la correction, puis fais un nouvel essai.'", "(PK.legacy&&c.gen!=='tpl'?'lis la correction, puis fais un nouvel essai.'")
html = remplacer(html, "${ap&&unlocked(3)?", "${ap&&(unlocked(3)||XP.libre)?")
html = remplacer(html, "if(['td','td-run','p2','methode','p3','app','melange'].includes(v)||(v==='pq'&&SS&&SS.qk==='tete'))return 'td';",
                 "if(['td','td-run','p2','methode','p3','app','melange'].includes(v)||(v==='pq'&&SS&&SS.qk==='tete'))return XP.libre?'reviser':'td';")
html = remplacer(html, "function tab(v){Prof.stop();", "function tab(v){Prof.stop();XP.libre=(v==='appli');")
html = remplacer(html, "['dscorr','📝','DS corrigés',ORG.dscSous()],", "['appli','🧮','Application',XP.sous()],['dscorr','📝','DS corrigés',ORG.dscSous()],")
html = remplacer(html, "const XREV_TOP=['cours','quiz','flash','comp','exercices','dscorr','examen','fiches'];",
                 "const XREV_TOP=['cours','quiz','flash','comp','exercices','appli','dscorr','examen','fiches'];")
html = remplacer(html, "['dscorr','📝 DS corrigés'],", "['appli','🧮 Application'],['dscorr','📝 DS corrigés'],")
html = remplacer(html, "reglages:vReglages,lib:vLib,", "reglages:vReglages,lib:vLib,appli:()=>{XP.libre=true;return vP3();},")
# Schémas dans le cours, variantes et « où ça tombe » dans les méthodes.
html = remplacer(html, '<div class="x-leg">${n.html}</div>', '<div class="x-leg">${n.html}</div>${XP.pourNotion(n.id)}')
html = remplacer(html, '    ${ill}\n', '    ${ill}${XP.pourNotion(n.id)}\n')
html = remplacer(html, "${(m.pieges||[]).length?", "${XP.tombeHTML(m)}${(m.pieges||[]).length?")
# Préparer un TD : le schéma illustré juste sous « L'essentiel » (axe gradué, boîte à moustaches, boucle…).
html = remplacer(html, "<p class=\"small mut\">Lis-le une fois, puis cache l’écran et redis les 5 lignes de mémoire.</p>`;}",
                 "<p class=\"small mut\">Lis-le une fois, puis cache l’écran et redis les 5 lignes de mémoire.</p>${XP.pourTD(t)}`;}")
html = remplacer(html, "</style>\n</head>", """/* Schémas pas à pas (Organisateur) */
.xs{margin:14px 0;padding:12px;border:1px solid var(--line);border-radius:var(--radius);background:var(--card)}
.xs-t{font-weight:700;font-size:14.5px;margin-bottom:8px}
.xs-svg{overflow-x:auto;cursor:pointer}.xs-svg svg{display:block;width:100%;height:auto;min-width:300px;max-height:340px}
.xs svg text{fill:var(--ink);font-family:var(--font-body);font-size:12px}.xs svg .ts{font-size:10.5px;fill:var(--muted)}.xs svg .tb{font-weight:700;font-size:13px}
.xs svg .bx{fill:var(--card);stroke:var(--ink);stroke-width:1.6}.xs svg .ln{fill:none;stroke:var(--ink);stroke-width:1.7}.xs svg .ax{stroke:var(--muted);stroke-width:1.2}
.xs svg .dsh{stroke-dasharray:4 4;stroke:var(--muted);stroke-width:1.2}.xs svg .pt{fill:var(--accent)}.xs-head{fill:var(--ink)}
.xs svg .ac{stroke:var(--accent)}.xs svg text.ac{fill:var(--accent);stroke:none}.xs svg .wa{stroke:var(--red)}.xs svg text.wa{fill:var(--red);stroke:none}.xs svg .gr{stroke:var(--green)}.xs svg text.gr{fill:var(--green);stroke:none}
.xs svg [data-k]{transition:opacity .35s,filter .35s}
.xs.pas svg [data-k]{opacity:.12}.xs.pas svg [data-k].vu{opacity:.45}.xs.pas svg [data-k].on{opacity:1;filter:drop-shadow(0 0 2.5px var(--accent))}
.xs svg .anim{stroke-dasharray:6 5;animation:xsflow 1s linear infinite}.xs.pas svg .anim:not(.on){animation-play-state:paused}
@keyframes xsflow{to{stroke-dashoffset:-11}}
.xs svg .trace{stroke-width:2.6;stroke-dasharray:100;stroke-dashoffset:0}.xs svg .trace.on{animation:xsdraw 1.8s ease-out}
@keyframes xsdraw{from{stroke-dashoffset:100}}
.xs svg .pulse.on{animation:xspulse 1.2s ease-in-out infinite}@keyframes xspulse{50%{opacity:.4}}
@media (prefers-reduced-motion:reduce){.xs svg .anim,.xs svg .trace.on,.xs svg .pulse.on{animation:none}}
.xs-step{margin-top:10px;font-size:14.5px;line-height:1.5;min-height:3.2em}.xs-k{color:var(--accent);margin-right:4px}
.xs-f{margin-top:7px;padding:7px 11px;border-radius:10px;background:var(--accent-bg);color:var(--ink);font-weight:700;font-size:14px}
.xs-ctl{display:flex;gap:8px;margin-top:10px}.xs-b{border:1.5px solid var(--line);border-radius:10px;padding:8px 14px;font-weight:700;background:var(--card)}
.xs-b.pl{flex:1;background:var(--accent);border-color:var(--accent);color:#fff}
.xs-dots{display:flex;gap:5px;justify-content:center;margin-top:8px}.xs-dots i{width:7px;height:7px;border-radius:50%;background:var(--line)}.xs-dots i.on{background:var(--accent)}
.xs-det{margin:8px 0}.xs-det>summary{cursor:pointer;font-weight:700;padding:8px 2px;color:var(--accent)}.xs-det .xs{margin-top:6px}
</style>
</head>""")

# ---------- 5. « Je n'ai pas compris » : explication qui se déroule (bref → pas à pas → tout en détail) ----------
html = remplacer(html, "${xMediaHTML('n:'+n.id)}", "${XP.derNotion(n)}${xMediaHTML('n:'+n.id)}", 2)
html = remplacer(html, '<div class="btnrow"><button class="btn ghost" style="flex:1" data-x="openM" data-m="${e.methId||m.id}">',
                 '${XP.derExo(e)}<div class="btnrow"><button class="btn ghost" style="flex:1" data-x="openM" data-m="${e.methId||m.id}">')
html = remplacer(html, '<div class="btnrow mt8"><button class="btn sm ghost" data-x="openM" data-m="${k.id}">▶ La méthode en action</button></div>',
                 '${XP.derMeth(me)}<div class="btnrow mt8"><button class="btn sm ghost" data-x="openM" data-m="${k.id}">▶ La méthode en action</button></div>')
html = remplacer(html, "<section class=\"card\">${ex.parts.map((pt,k)=>partHtml(pt,k,ss)).join('')}</section><div class=\"sp\"></div>",
                 "<section class=\"card\">${ex.parts.map((pt,k)=>partHtml(pt,k,ss)).join('')}</section>${ss.checked?'':XP.derApp(c,ex,false)}<div class=\"sp\"></div>")
html = remplacer(html, "${ex.correction?`<div class=\"x-corr\">${rich(ex.correction)}</div>`:''}\n    <div class=\"btnrow\"><button class=\"btn primary\" style=\"flex:1\" data-x=\"aNew\">",
                 "${ex.correction?`<div class=\"x-corr\">${rich(ex.correction)}</div>`:''}${XP.derApp(c,ex,true)}\n    <div class=\"btnrow\"><button class=\"btn primary\" style=\"flex:1\" data-x=\"aNew\">")
html = remplacer(html, "</style>\n</head>", """/* « Je n'ai pas compris » (Organisateur) */
.xd{margin:12px 0}.xd-go,.xd-more{display:block;width:100%;text-align:left;padding:11px 14px;border-radius:12px;border:1.5px dashed var(--accent);color:var(--accent);font-weight:700;background:var(--accent-bg)}
.xd-more{margin-top:12px;border-style:solid;background:var(--card)}
.xd-n{margin-top:10px;padding:12px 14px;border-radius:14px;background:var(--card);border:1px solid var(--line);animation:xdin .3s ease-out}
@keyframes xdin{from{opacity:0;transform:translateY(-4px)}}
.xd-h{font-weight:800;font-size:15px;margin-bottom:8px}.xd-n p{margin:6px 0;line-height:1.55}
.xd-s{margin:12px 0}.xd-l.xd-st{display:flex;gap:8px;align-items:center;margin:10px 0 6px}.xd-l.xd-st[hidden]{display:none}.xd-l.xd-src{font-size:13px;color:var(--muted);margin:2px 0 6px}.xd-l.xd-en{font-size:14px;margin-top:6px;padding:6px 10px;border-left:3px solid var(--green);background:var(--green-bg);border-radius:6px}
.xd-src{font-size:13px;color:var(--muted);margin:2px 0 6px}.xd-en{font-size:14px;margin-top:6px;padding:6px 10px;border-left:3px solid var(--green);background:var(--green-bg);border-radius:6px}
.xd-l.xd-f{margin:6px 0;padding:8px 12px;border-radius:10px;background:var(--paper);text-align:center;font-weight:600;overflow-x:auto}
.xd-l.xd-new{animation:xdin .35s ease-out}
.xd-ctl{display:flex;gap:8px;margin-top:10px}.xd-b{flex:1;padding:9px;border-radius:10px;background:var(--accent);color:#fff;font-weight:700}.xd-b.gh{flex:0 0 auto;background:var(--card);color:var(--ink);border:1.5px solid var(--line)}
.xd-ok{margin-top:10px;padding:8px 12px;border-radius:10px;background:var(--green-bg);font-size:14px}
.xd-sub{font-weight:800;font-size:13px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);margin:12px 0 6px}
.xd-tbl td,.xd-tbl th{font-size:13px;vertical-align:top}.xd-rel{margin-top:12px;padding:8px 12px;border-radius:10px;background:var(--accent-bg);font-size:14px}
</style>
</head>""")

# ---------- 6. Grand écran (PC) : toute la largeur, texte à gauche, illustrations à droite ----------
html = remplacer(html, "</style>\n</head>", """/* Grand écran (Organisateur) */
@media (min-width:1100px){
  .hd-in,main,nav.bottom .in{max-width:min(1640px,96vw)}
  main{padding:26px 32px 56px}
  body{font-size:17px}
  .x-tiles{grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
  .grid:not(.cols2):not(.cols3){grid-template-columns:repeat(2,minmax(0,1fr))}
  .xp2{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:32px;align-items:start}
  .xp2-t{min-width:0}.xp2-i{min-width:0;position:sticky;top:96px;max-height:calc(100vh - 120px);overflow-y:auto;padding-bottom:8px}
  .xp2-i{overflow-x:hidden}.xp2-i .xs,.xp2-i .x-ab{margin-top:0;margin-left:0;margin-right:0;padding:12px}.xp2-i .ill{margin-left:0;margin-right:0}
  .xp2-i .x-legend{font-size:14px}
  .xp2-i svg{max-height:62vh}
  .lbody{padding:6px 26px 24px}
  .ill-scroll>svg,.x-leg svg,.xs-svg svg{max-height:66vh;width:100%}
  .x-leg{max-width:1180px}
  .flash{max-width:620px}
  .exo-step,.exo-enonce,.x-pq{font-size:17px}
  #xplayer{max-width:820px}
}
@media (min-width:1700px){.grid:not(.cols2):not(.cols3){grid-template-columns:repeat(3,minmax(0,1fr))}.xp2{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}
</style>
</head>""")

# ---------- 7. Mini DS : seulement ce qui a déjà été vu en TD (d'après l'avancement) ----------
html = remplacer(html, "const pool=QUESTIONS.filter(q=>!q.tete);const by=SECT.map(", "const pool=ORG.poolVu(QUESTIONS.filter(q=>!q.tete));const by=SECT.map(")

# ---------- 8. Flashcards : par partie du cours, ou sélection de cartes choisies une par une, enregistrable (19/11/2026) ----------
FSEL_JS = r"""
/* Flashcards : sur quoi réviser ? (tout, des parties du cours, ou ma sélection de cartes) — sélections enregistrées dans ST.x.fsel (synchronisé) */
const FSEC={};SECT.forEach(s=>FSEC[s.nom]=s.id);
/* la partie d'une carte : sa notion, sa formule, ou son « topic » (titre du chapitre, même approché) */
function fSecDe(t){if(!t)return null;if(FSEC[t])return FSEC[t];if(SBY[t])return t;const nz=x=>String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();const q=nz(t);if(q.length<3)return null;
  const s=SECT.find(s=>{const n=nz(s.nom);return n.startsWith(q)||q.startsWith(n);})||SECT.find(s=>nz(s.nom).includes(q));return s?s.id:null;}
XFLASH.forEach(c=>{let sec=null;if(c.n&&NBY[c.n])sec=NBY[c.n].secteur;else if(c.kind==='formule'){const f=FBY[String(c.id).slice(1)];if(f)sec=f.m;}c.sec=sec||fSecDe(c.topic)||fSecDe(c.m)||'autre';});
const FKIND={formule:'∑',definition:'📘',carte:'📇',explique:'🗣️'};
const FSEL={
  sel(){return X.fsel||{t:'tout'};},
  garde(c){const s=this.sel();if(s.t==='parties')return !s.ids.length||s.ids.includes(c.sec);if(s.t==='cartes')return s.ids.includes(c.id);return true;},
  cle(){return JSON.stringify(this.sel());},
  liste(){const x=XS();if(!Array.isArray(x.fsel))x.fsel=[];return x.fsel;},
  parties(){const l=SECT.map(s=>({id:s.id,nom:s.nom,num:s.num,c:s.couleur}));if(XFLASH.some(c=>c.sec==='autre'))l.push({id:'autre',nom:'Autres cartes',num:'',c:''});return l;},
  nb(ids){return XFLASH.filter(c=>ids.includes(c.sec)).length;},
  txt(c){return String(c.q||'').replace(/<[^>]+>/g,' ').replace(/[*_`$\\\\{}]/g,'').replace(/\s+/g,' ').trim();},
  resume(s){if(s.t==='parties')return s.ids.length?s.ids.map(id=>{const p=this.parties().find(x=>x.id===id);return p?(p.num?p.num+'. ':'')+p.nom:'';}).filter(Boolean).join(', '):'toutes les parties';
    if(s.t==='cartes'){const n=s.ids.filter(id=>XFLASH.some(c=>c.id===id)).length;return n+' carte'+(n>1?'s':'')+' choisie'+(n>1?'s':'');}return 'tout le cours';},
  barre(){const s=this.sel(),L=this.liste();
    const seg=[['tout','📚 Tout le cours'],['parties','🧩 Par partie'],['cartes','🃏 Mes cartes']].map(m=>`<button class="${s.t===m[0]?'on':''}" data-x="fselMode" data-v="${m[0]}">${m[1]}</button>`).join('');
    let corps='';
    if(s.t==='parties')corps=`<p class="small mut" style="margin:8px 0 6px">Touche les parties du cours à réviser${s.ids.length?'':' (aucune choisie = toutes)'} :</p><div class="x-fparts">${this.parties().map(p=>`<button class="chip ${s.ids.includes(p.id)?'on':''}" data-x="fpart" data-v="${p.id}"${p.c?` style="--c:${p.c}"`:''}>${p.num?p.num+'. ':''}${esc(p.nom)} <small>${this.nb([p.id])}</small></button>`).join('')}</div>`;
    if(s.t==='cartes')corps=`<p class="small" style="margin:8px 0 6px">${s.ids.length?'🃏 <b>'+this.resume(s)+'</b>':'Choisis tes cartes une par une.'}</p><button class="btn sm ${s.ids.length?'ghost':'primary'}" data-x="fpickOpen">✏️ ${s.ids.length?'Modifier ma sélection':'Choisir mes cartes'}</button>`;
    const peutSauver=(s.t==='parties'&&s.ids.length)||(s.t==='cartes'&&s.ids.length);
    const sauver=peutSauver?`<div class="x-fsave"><input id="fselNom" type="text" maxlength="40" placeholder="Nom (ex. Avant le DS 2)" value="${esc(s.nom||'')}"><button class="btn sm dark" data-x="fselSave">💾 Enregistrer</button></div>`:'';
    const enr=L.length?`<div class="eyebrow" style="margin-top:12px">Mes sélections enregistrées</div><div class="x-fsaved">${L.map(e=>`<span class="x-fsv ${s.id===e.id?'on':''}"><button data-x="fselLoad" data-v="${e.id}">${e.t==='parties'?'🧩':'🃏'} ${esc(e.nom)} <small>${this.resume(e)}</small></button><button class="x-fdel" data-x="fselDel" data-v="${e.id}" aria-label="Supprimer la sélection ${esc(e.nom)}">×</button></span>`).join('')}</div>`:'';
    return `<div class="card tight x-fsel"><div class="eyebrow">Sur quoi ?</div><div class="x-seg" style="margin-top:6px">${seg}</div>${corps}${sauver}${enr}</div><div class="sp"></div>`;},
  choix(){const ids=new Set(X.fpickIds||[]);
    const groupes=this.parties().map(p=>({p,cs:XFLASH.filter(c=>c.sec===p.id)})).filter(g=>g.cs.length);
    return `<div class="fade" data-scope><div class="eyebrow">Flashcards · ma sélection</div><h2 class="disp">Choisis tes cartes</h2>
    <p class="lead">Coche les cartes une par une, ou une partie entière. Tu pourras enregistrer la sélection pour la refaire plus tard.</p>
    ${this.barreChoix(ids)}
    <input type="search" class="x-fsearch" placeholder="🔎 Chercher une carte…" oninput="FSEL.filtre(this.value)">
    ${groupes.map(g=>{const tous=g.cs.every(c=>ids.has(c.id));return `<div class="card tight x-fgrp"><div class="x-fgrp-t"><b>${g.p.num?g.p.num+'. ':''}${esc(g.p.nom)}</b><button class="btn sm ghost" data-x="fpickPart" data-v="${g.p.id}">${tous?'Tout décocher':'Tout cocher'}</button></div>
      ${g.cs.map(c=>`<button class="x-fcard ${ids.has(c.id)?'on':''}" data-x="fpickToggle" data-v="${esc(c.id)}" data-txt="${esc(this.txt(c).toLowerCase())}"><span class="bx">✓</span><span class="k">${FKIND[c.kind]||'🃏'}</span><span class="q">${esc(this.txt(c).slice(0,140))}</span></button>`).join('')}</div>`;}).join('')}
    ${this.barreChoix(ids)}</div>`;},
  barreChoix(ids){return `<div class="x-fbar"><span class="fpickN">${ids.size} carte${ids.size>1?'s':''}</span><button class="btn ghost sm" data-x="fpickCancel">Annuler</button><button class="btn primary sm fpickGoB" data-x="fpickGo" ${ids.size?'':'disabled'}>▶ Réviser ces cartes</button></div>`;},
  filtre(q){q=String(q||'').toLowerCase().trim();document.querySelectorAll('.x-fcard').forEach(b=>{b.style.display=!q||b.dataset.txt.includes(q)?'':'none';});},
  majCompteur(){const n=(X.fpickIds||[]).length;document.querySelectorAll('.fpickN').forEach(e=>e.textContent=n+' carte'+(n>1?'s':''));document.querySelectorAll('.fpickGoB').forEach(g=>g.disabled=!n);}
};
window.FSEL=FSEL;
XA.fselMode=d=>{const s=FSEL.sel();if(s.t===d.v&&!s.id)return;X.fsel=d.v==='tout'?null:d.v==='parties'?{t:'parties',ids:s.t==='parties'?s.ids:[]}:{t:'cartes',ids:s.t==='cartes'?s.ids:[]};X.fdeck=null;
  if(d.v==='cartes'&&!X.fsel.ids.length){X.fpickIds=[];X.fpick=true;}render();};
XA.fpart=d=>{const s=FSEL.sel();const ids=s.t==='parties'?s.ids.slice():[];const i=ids.indexOf(d.v);if(i>=0)ids.splice(i,1);else ids.push(d.v);X.fsel={t:'parties',ids};X.fdeck=null;render();};
XA.fpickOpen=()=>{const s=FSEL.sel();X.fpickIds=s.t==='cartes'?s.ids.slice():[];X.fpick=true;render();window.scrollTo(0,0);};
XA.fpickToggle=(d,b)=>{const l=X.fpickIds||(X.fpickIds=[]);const i=l.indexOf(d.v);if(i>=0)l.splice(i,1);else l.push(d.v);b.classList.toggle('on',i<0);FSEL.majCompteur();};
XA.fpickPart=d=>{const l=X.fpickIds||(X.fpickIds=[]);const cs=XFLASH.filter(c=>c.sec===d.v).map(c=>c.id);const tous=cs.every(id=>l.includes(id));
  X.fpickIds=tous?l.filter(id=>!cs.includes(id)):l.concat(cs.filter(id=>!l.includes(id)));const y=window.scrollY;render();window.scrollTo(0,y);};
XA.fpickCancel=()=>{X.fpick=false;if(FSEL.sel().t==='cartes'&&!FSEL.sel().ids.length)X.fsel=null;render();window.scrollTo(0,0);};
XA.fpickGo=()=>{const ids=(X.fpickIds||[]).slice();if(!ids.length)return;const s=FSEL.sel();X.fsel={t:'cartes',ids,id:s.t==='cartes'?s.id:undefined,nom:s.t==='cartes'?s.nom:undefined};X.fpick=false;X.fmode='all';X.fdeck=null;render();window.scrollTo(0,0);};
XA.fselSave=()=>{const s=FSEL.sel();if(s.t==='tout'||!s.ids.length)return;const el=document.getElementById('fselNom');const L=FSEL.liste();
  const nom=(el&&el.value.trim())||(s.t==='parties'?'Parties : '+FSEL.resume(s):'Ma sélection '+(L.filter(e=>e.t==='cartes').length+1));
  let e=s.id&&L.find(x=>x.id===s.id);if(e){e.nom=nom;e.ids=s.ids.slice();e.t=s.t;e.date=new Date().toISOString();}
  else{e={id:'s'+Date.now().toString(36),nom,t:s.t,ids:s.ids.slice(),date:new Date().toISOString()};L.push(e);}
  X.fsel=Object.assign({},s,{id:e.id,nom});saveState();toast('Sélection enregistrée : '+nom);render();};
XA.fselLoad=d=>{const e=FSEL.liste().find(x=>x.id===d.v);if(!e)return;X.fsel={t:e.t,ids:e.ids.filter(id=>e.t==='parties'||XFLASH.some(c=>c.id===id)),id:e.id,nom:e.nom};X.fmode='all';X.fdeck=null;render();};
XA.fselDel=d=>{const L=FSEL.liste();const i=L.findIndex(x=>x.id===d.v);if(i<0)return;if(!confirm('Supprimer la sélection « '+L[i].nom+' » ?'))return;L.splice(i,1);
  if(FSEL.sel().id===d.v)X.fsel=Object.assign({},FSEL.sel(),{id:undefined,nom:undefined});saveState();render();};
"""
html = remplacer(html, "function xFlashPool(kind){return XFLASH.filter(c=>kind==='mix'||c.kind===kind);}",
                 FSEL_JS + "\nfunction xFlashPool(kind){return XFLASH.filter(c=>(kind==='mix'||c.kind===kind)&&FSEL.garde(c));}")
html = remplacer(html, "function vFlash(){\n  const kind=X.fkind||'mix',mode=X.fmode||'due';", "function vFlash(){if(X.fpick)return FSEL.choix();\n  const kind=X.fkind||'mix',mode=X.fmode||'due';")
html = remplacer(html, "if(!X.fdeck||X.fmodeUsed!==mode+kind){", "if(!X.fdeck||X.fmodeUsed!==mode+kind+FSEL.cle()){")
html = remplacer(html, "X.fi=0;X.frev=false;X.fok=0;X.fchk={};X.fmodeUsed=mode+kind;}", "X.fi=0;X.frev=false;X.fok=0;X.fchk={};X.fmodeUsed=mode+kind+FSEL.cle();}")
html = remplacer(html, "<p class=\"lead\">Réponds de tête avant de retourner. Ratée : elle revient vite ; sue : dans 1, 3, 7 puis 14 jours.</p>",
                 "<p class=\"lead\">Réponds de tête avant de retourner. Ratée : elle revient vite ; sue : dans 1, 3, 7 puis 14 jours.</p>${FSEL.barre()}")
html = remplacer(html, "<b>Plus rien à revoir ici aujourd’hui 🎉</b><p class=\"small mut\" style=\"margin-top:6px\">Passe en « Toutes » pour t’entraîner quand même.</p>",
                 "<b>${pool.length?'Plus rien à revoir ici aujourd’hui 🎉':'Aucune carte dans ce choix'}</b><p class=\"small mut\" style=\"margin-top:6px\">${pool.length?'Passe en « Toutes » pour t’entraîner quand même.':'Change de partie, de type de carte ou de sélection.'}</p>")
html = remplacer(html, "</style>\n</head>", """.x-fparts{display:flex;flex-wrap:wrap;gap:6px}.x-fparts .chip{border:1px solid var(--line);cursor:pointer;background:#fff;text-align:left}.x-fparts .chip.on{background:var(--c,var(--accent));border-color:var(--c,var(--accent));color:#fff}.x-fparts .chip small{opacity:.75}
.x-fsave{display:flex;gap:6px;margin-top:10px}.x-fsave input{flex:1;min-width:0;padding:8px 10px;border:1px solid var(--line);border-radius:10px;font:inherit;font-size:14px}
.x-fsaved{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.x-fsv{display:inline-flex;align-items:center;border:1px solid var(--line);border-radius:999px;background:#fff;overflow:hidden}.x-fsv.on{border-color:var(--accent);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent) 25%,transparent)}
.x-fsv button{border:0;background:none;padding:7px 10px;font:inherit;font-size:13px;cursor:pointer;text-align:left;color:inherit}.x-fsv small{color:var(--muted)}.x-fsv .x-fdel{padding:7px 10px 7px 4px;color:var(--muted);font-size:16px}
.x-fsearch{width:100%;box-sizing:border-box;padding:10px 12px;border:1px solid var(--line);border-radius:12px;font:inherit;margin:4px 0 12px}
.x-fgrp{margin-bottom:10px}.x-fgrp-t{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px}
.x-fcard{display:flex;width:100%;gap:10px;align-items:flex-start;text-align:left;border:0;border-top:1px solid var(--line);background:none;padding:9px 2px;font:inherit;font-size:14px;cursor:pointer;color:inherit}
.x-fcard .bx{flex:0 0 22px;height:22px;border:2px solid var(--line);border-radius:6px;display:flex;align-items:center;justify-content:center;color:transparent;font-size:13px;font-weight:800}
.x-fcard.on .bx{background:var(--accent);border-color:var(--accent);color:#fff}.x-fcard .k{flex:0 0 auto}.x-fcard .q{flex:1;min-width:0}
.x-fbar{display:flex;gap:8px;align-items:center;padding:8px 0 12px}.x-fbar span{flex:1;font-weight:700}
</style>
</head>""")

# ---------- 9. Mode sombre (07/12/2026) : même choix que l'app (bouton 🌓 : Automatique / Clair / Sombre) ----------
# La classe « sombre » sur <html> remplace les couleurs claires (jetons de la matière compris, d'où les !important
# qui passent devant les couleurs posées par applyIdentity). Les schémas et figures restent sur une feuille claire.
THEME_CSS = """
/* ===== Mode sombre (07/12/2026) ===== */
html.sombre{color-scheme:dark;
  --paper:#0E1116!important;--card:#171B22!important;--ink:#ECE7DF!important;--muted:#A9A196!important;--faint:#7E776D!important;--line:#2B313B!important;
  --accent:var(--accent-hi,#5AA0E0)!important;--accent-bg:color-mix(in srgb,var(--accent-hi,#5AA0E0) 20%,#171B22)!important;
  --green:#46B97A!important;--green-bg:#15301F!important;--red:#E8695C!important;--red-bg:#3A1C18!important;--blue:#6AA6D6!important;--blue-bg:#16263A!important;
  --hl-soft:rgba(255,215,106,.18)!important;--shadow:0 1px 2px rgba(0,0,0,.4),0 10px 28px rgba(0,0,0,.35)!important}
html.sombre body{background:var(--paper);color:var(--ink)}
:where(html.sombre) .btn.ghost,:where(html.sombre) .opt,:where(html.sombre) .qmap button,:where(html.sombre) .flash .face,:where(html.sombre) .ficheitem,
:where(html.sombre) .x-sub button,:where(html.sombre) .x-opt,:where(html.sombre) .x-exbox,:where(html.sombre) .x-seg button,:where(html.sombre) .x-sect,
:where(html.sombre) .x-pt,:where(html.sombre) .x-var,:where(html.sombre) .x-lv button.chip.cur,:where(html.sombre) .x-inp input,:where(html.sombre) .x-field select,
:where(html.sombre) .x-segw button,:where(html.sombre) .x-fparts .chip,:where(html.sombre) .x-fsv,:where(html.sombre) .x-ab,:where(html.sombre) .x-vis,:where(html.sombre) .x-form{background:var(--card)}
:where(html.sombre) .chip,:where(html.sombre) .opt .k,:where(html.sombre) .seg,:where(html.sombre) .chip.lock{background:#252B34}
:where(html.sombre) .chip.warn{color:#F2A66E}
:where(html.sombre) .lbody p{color:var(--ink)}
:where(html.sombre) .lbody th{background:#20262F}
:where(html.sombre) .opt.sel,:where(html.sombre) .x-opt.sel{background:#232A35}
:where(html.sombre) .seg button.on{background:#323A46;color:var(--ink)}
:where(html.sombre) .exo-calc,:where(html.sombre) .x-corr{background:#1C2130}
:where(html.sombre) .explain.ok{border-color:#2D5A3D}:where(html.sombre) .explain.ko{border-color:#6A2E28}
:where(html.sombre) .explain.mid{background:#33290F;border-color:#6B5824}
:where(html.sombre) .x-pfb.ok{color:#8FE0AE}:where(html.sombre) .x-pfb.ko{color:#F5A99F}
:where(html.sombre) .x-mf{background:#162436;border-color:#264A6E}
:where(html.sombre) .x-form{border-color:#264A6E}:where(html.sombre) .x-form .x-fhead{background:#162436}:where(html.sombre) .x-form .x-fmath{background:#131D2B}
:where(html.sombre) .x-decl span{background:#20262F}
:where(html.sombre) .x-part.lock .x-snum,:where(html.sombre) .x-switch i{background:#3A414C}
:where(html.sombre) .x-reading{background:rgba(255,215,106,.2)!important}
:where(html.sombre) .x-fsave input,:where(html.sombre) .x-fsearch{background:var(--card);color:var(--ink)}
/* Schémas et figures : une feuille claire, avec les couleurs claires d'origine pour leurs traits et leurs textes */
html.sombre :is(figure.dg,.ill-scroll,.ill,.x-fig,.x-map,.x-ab svg,.xs-svg,.lbody svg,.exo-enonce svg,.exo-step svg,.x-corr svg){background:#FBF8F2;border-radius:10px;color:#211710;
  --paper:#F5F1EA!important;--card:#FFFFFF!important;--ink:#211710!important;--muted:#6B5C4E!important;--faint:#A6957F!important;--line:#E6E0D4!important}
html.sombre :is(figure.dg,.ill-scroll,.ill,.x-fig,.x-map,.xs-svg) svg{background:transparent}
html.sombre .xs-svg{padding:4px}
"""
THEME_HEAD = """<script>/* mode sombre : appliqué avant l'affichage (même choix que l'app) */
(function(){try{var t=localStorage.getItem('app.theme');var s=t==='sombre'||(t!=='clair'&&window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches);if(s)document.documentElement.classList.add('sombre');}catch(e){}})();
</script>
"""
THEME_JS = """<script>/* mode sombre piloté par l'Organisateur (window.Cours.theme) ou par le téléphone en automatique */
(function(){var mq=window.matchMedia?matchMedia('(prefers-color-scheme: dark)'):null;var force=null;
function lire(){try{return localStorage.getItem('app.theme')||'auto';}catch(e){return 'auto';}}
function appliquer(s){var r=document.documentElement;r.classList.toggle('sombre',!!s);var tc=document.querySelector('meta[name="theme-color"]');if(tc&&s)tc.setAttribute('content','#0E1116');}
function auto(){if(force!==null)return;var t=lire();appliquer(t==='sombre'||(t!=='clair'&&mq&&mq.matches));}
if(window.Cours)window.Cours.theme=function(s){force=!!s;appliquer(force);};
if(mq&&mq.addEventListener)mq.addEventListener('change',auto);
window.addEventListener('storage',function(e){if(e.key==='app.theme'){force=null;auto();}});auto();})();
</script>
"""
html = remplacer(html, "</style>\n</head>", THEME_CSS + "</style>\n" + THEME_HEAD + "</head>")
html = remplacer(html, "</body>", THEME_JS + "</body>")

# ---------- 10. Dire où j'en suis : sous-onglet de Réviser (08/12/2026) ----------
# TD, dernier exo fini, nombre d'exos, exos à revoir et jusqu'où va le cours : à tout moment, sans attendre la
# question de fin de TD. Dans l'Organisateur, c'est l'app qui l'enregistre (window.parent.Organisateur.noterAvancement :
# carte Avancement, synchro, révisions) ; ouvert seul (fichier du Bureau), on l'écrit directement en ligne.
OUJ_JS = r"""
/* ---------- Réviser → 📍 Où j'en suis ---------- */
ORG.tdNums=function(){const n=new Set();XTD.forEach(t=>{const r=/^td(\d+)$/i.exec(String(t.id));const k=r?+r[1]:(ORG.refs(t.titre)[0]||[])[0];if(k)n.add(k);});
  EXERCICES.forEach(e=>ORG.refs(e.titre).forEach(([k])=>n.add(k)));return [...n].sort((a,b)=>a-b);};
ORG.oujIci=function(){const su=ORG.monSuivi();const s=su&&su.m;
  const der=s&&(s.seances||[]).slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).pop();
  const dc=s&&(s.cours||[]).slice().sort((a,b)=>String(a.date).localeCompare(String(b.date))).pop();
  const quand=d=>new Date(d).toLocaleDateString('fr-FR',{day:'numeric',month:'short'});
  return {s,der,dc,td:der?`TD ${der.td}${der.jusqua?' · jusqu’à l’ex. '+der.jusqua+((s.tds[der.td]||{}).total?'/'+s.tds[der.td].total:''):' · pas encore d’exo fini'} <span class="mut">(noté le ${quand(der.date)})</span>`:'',
    cours:dc?`${dc.partie?'jusqu’à la partie '+esc(dc.partie):esc(String(dc.texte).slice(0,90))} <span class="mut">(noté le ${quand(dc.date)})</span>`:''};};
function vOuj(){const I=ORG.oujIci();const s=I.s,der=I.der;
  const nums=ORG.tdNums();const max=Math.max(12,...nums);const tdDef=der?der.td:(nums[0]||1);
  const opts=Array.from({length:max},(_,i)=>i+1).map(n=>`<option value="${n}" ${n===tdDef?'selected':''}>TD ${n}${nums.includes(n)?'':' (pas dans le module)'}</option>`).join('');
  const nots=NOT.map(n=>`<option value="${esc(n.num+'. '+n.titre)}">`).join('');
  const rev=der&&s.tds[der.td]?Object.entries(s.tds[der.td].exos||{}).filter(([,e])=>e==='revoir').map(([k])=>k).join(', '):'';
  return `<div class="fade"><div class="eyebrow">Réviser</div><h2 class="disp">Où j’en suis</h2>
  <p class="lead">Dis où tu en es quand tu veux, même sans séance dans l’agenda : tes révisions et « Quoi réviser pour le DS » suivent.</p>
  <section class="card tight x-ouj"><div class="eyebrow">Noté pour ${esc(PK.court||SUBJ.titre)}</div>
   <p class="small" style="margin-top:6px">📝 <b>TD :</b> ${I.td||'<span class="mut">rien de noté</span>'}</p>
   <p class="small" style="margin-top:4px">📖 <b>Cours :</b> ${I.cours||'<span class="mut">rien de noté</span>'}</p>
   ${rev?`<p class="small" style="margin-top:4px">🔁 <b>À revoir :</b> ex. ${esc(rev)}</p>`:''}</section><div class="sp"></div>
  <section class="card x-ouj-f"><div class="eyebrow">📍 Mettre à jour</div>
   <p class="small mut" style="margin:4px 0 10px">Remplis ce que tu sais : le TD, le cours, ou les deux.</p>
   <label class="x-field"><span class="small"><b>TD</b></span><select id="oujTd"><option value="">— pas de TD —</option>${opts}</select></label>
   <div class="x-ouj-row"><label class="x-field"><span class="small">Dernier exo fini</span><input id="oujEx" type="number" inputmode="numeric" min="0" max="40" value="${der?der.jusqua:''}" placeholder="ex. 4"></label>
   <label class="x-field"><span class="small">Sur (nb d’exos)</span><input id="oujTot" type="number" inputmode="numeric" min="1" max="40" value="${der&&s.tds[der.td]&&s.tds[der.td].total||''}" placeholder="?"></label></div>
   <label class="x-field"><span class="small">Exos à revoir (ex. 2, 4)</span><input id="oujRev" type="text" inputmode="numeric" placeholder="facultatif"></label>
   <label class="x-field"><span class="small"><b>Cours</b> : jusqu’où le prof est allé</span><input id="oujCours" type="text" list="oujNots" placeholder="ex. 3.2 ou une notion du cours"><datalist id="oujNots">${nots}</datalist></label>
   <button class="btn primary block mt12" data-x="oujSave">Enregistrer</button></section>
  <div class="sp"></div><button class="btn ghost block" data-go="ds">🎯 Voir quoi réviser pour le DS</button>
  <p class="small mut" style="margin-top:10px">Tu peux aussi le dire à l’assistant ✨ (« en ${esc(PK.court||SUBJ.titre)} j’ai fini l’exo 4 du TD 3 »).</p></div>`;}
XA.oujSave=async()=>{const v=id=>{const e=document.getElementById(id);return e?String(e.value).trim():'';};
  const td=+v('oujTd')||0,ex=+v('oujEx')||0,tot=+v('oujTot')||0,cours=v('oujCours');const revoir=(v('oujRev').match(/\d+/g)||[]).map(Number).filter(n=>n>0&&n<=40);
  if(!td&&!cours){toast('Choisis un TD ou écris jusqu’où va le cours.');return;}
  const su=ORG.monSuivi();const d={matiere:su?su.m.nom:(PK.court||SUBJ.titre),cle:su?su.cle:undefined,td:td||undefined,jusqua:ex,total:tot||undefined,revoir,cours:cours||undefined};
  let msg='';
  try{const O=window.parent!==window&&window.parent.Organisateur;
    if(O&&O.noterAvancement)msg=O.noterAvancement(d);else msg=await ORG.noterEnLigne(d);}
  catch(e){toast('⚠️ Pas pu noter : '+(e&&e.message||'erreur'));return;}
  render();window.scrollTo(0,0);toast(msg||'Noté ✓');};
/* Ouvert seul (sans l'Organisateur autour) : lecture puis écriture de l'avancement en ligne */
ORG.noterEnLigne=async function(d){const cle='prog:avancement-td';
  const et=await DBS.post({action:'etat'});const el=(et.elements||[]).find(x=>x&&x.cle===cle);
  const a=Object.assign({v:1,updatedAt:0,matieres:{},ignores:[]},el&&el.data||lsGet('td.avancement',null)||{});
  const slug=t=>String(t).normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');
  let k=d.cle&&a.matieres[d.cle]?d.cle:Object.keys(a.matieres).find(c=>{const sj=ORG.sujet({matiere:a.matieres[c].nom});return sj&&sj.id===SUBJ.id;})||slug(d.matiere);
  const m=a.matieres[k]||(a.matieres[k]={nom:d.matiere,tds:{},seances:[]});const now=new Date().toISOString();const idn=Date.now().toString(36);const out=[];
  if(d.td){const info=m.tds[d.td]||(m.tds[d.td]={exos:{}});if(d.total)info.total=d.total;for(let e=1;e<=d.jusqua;e++)if(!info.exos[e])info.exos[e]='fait';(d.revoir||[]).forEach(e=>info.exos[e]='revoir');
    m.seances=(m.seances||[]).concat([{cle:'dit|'+idn,date:now,td:d.td,jusqua:d.jusqua}]).slice(-60);out.push('TD '+d.td+(d.jusqua?' jusqu’à l’ex. '+d.jusqua:''));}
  if(d.cours){const t=/^jusqu/i.test(d.cours)?d.cours:'jusqu’à '+d.cours;const pm=t.match(/\b(\d+(?:[.,]\d+){1,4})\b/);
    m.cours=(m.cours||[]).concat([{id:idn+'c',date:now,texte:t.slice(0,600),partie:pm?pm[1].replace(/,/g,'.'):undefined}]).slice(-40);out.push('cours '+t);}
  a.updatedAt=Date.now();lsSet('td.avancement',a);await DBS.post({action:'ecrire',cle,data:a});
  return '📈 '+d.matiere+' : '+out.join(' · ');};
"""
OUJ_CSS = """.eyebrow .chip{text-transform:none;letter-spacing:0;font-size:12px;padding:3px 9px;border:0;cursor:pointer;white-space:nowrap;flex:0 0 auto}
.x-ouj-f .x-field{display:block;margin-bottom:10px}.x-ouj-f .x-field>span{display:block;margin-bottom:4px}
.x-ouj-f input{width:100%;box-sizing:border-box;font:inherit;font-size:16px;border:1.5px solid var(--line);border-radius:10px;padding:10px;background:var(--card);color:var(--ink)}
.x-ouj-row{display:flex;gap:10px}.x-ouj-row .x-field{flex:1;min-width:0}
"""
html = remplacer(html, "\n/* ---------- Démarrage ---------- */", OUJ_JS + "\n/* ---------- Démarrage ---------- */")
html = remplacer(html, "</style>\n", OUJ_CSS + "</style>\n")
# Sous-onglet de Réviser (en premier), tuile de Réviser, vue.
html = remplacer(html, "const XREV_TOP=['cours',", "const XREV_TOP=['ouj','cours',")
html = remplacer(html, "const XSUB=[['cours','📖 Cours'],", "const XSUB=[['ouj','📍 Où j’en suis'],['cours','📖 Cours'],")
html = remplacer(html, "reglages:vReglages,lib:vLib,", "reglages:vReglages,lib:vLib,ouj:vOuj,")
html = remplacer(html, "const tiles=[['cours','📖','Cours',", "const tiles=[['ouj','📍','Où j’en suis','TD, exos et cours : dis où tu en es, quand tu veux'],['cours','📖','Cours',")
# Onglet DS : un lien vers le sous-onglet.
html = remplacer(html, "ORG.dsHTML=function(dansDS){const P=ORG.planDS();", "ORG.dsHTML=function(dansDS){const h=ORG.dsHTML0(dansDS);return dansDS&&h?h.replace('<div class=\"eyebrow\">🎯 Quoi réviser pour le DS</div>','<div class=\"eyebrow\" style=\"display:flex;justify-content:space-between;gap:8px;align-items:center\"><span>🎯 Quoi réviser pour le DS</span><button class=\"chip\" data-go=\"ouj\">📍 Où j’en suis</button></div>'):h;};\nORG.dsHTML0=function(dansDS){const P=ORG.planDS();")
html = remplacer(html, "Note ton avancement après chaque TD (Agenda → « jusqu’où es-tu arrivé ? ») : je te dirai ici",
                 "Note où tu en es (Réviser → 📍 Où j’en suis, l’Agenda ou l’assistant ✨) : je te dirai ici")
html = remplacer(html, "if(['td.avancement','td.previsions'].includes(e.key)&&['home','ds'].includes(route.v))render();",
                 "if(['td.avancement','td.previsions'].includes(e.key)&&['home','ds','ouj'].includes(route.v))render();")

# ---------- 11. Design « moderne et coloré » (08/12/2026) : le même relief que l'Organisateur ----------
# Chaque matière garde ses couleurs (accent, nuit) ; on ajoute les dégradés, les ombres douces, les pastilles
# et la barre du bas en pilule, comme la semaine de l'Agenda. Coins imbriqués : rayon intérieur = extérieur − marge.
DESIGN_CSS = """
/* ===== Design moderne et coloré (08/12/2026) ===== */
:root{--grad:linear-gradient(135deg,var(--accent),color-mix(in srgb,var(--accent-hi,var(--accent)) 70%,#a855f7));--radius:18px}
.card,.x-tile{border-radius:18px;box-shadow:0 8px 24px -14px color-mix(in srgb,var(--accent) 35%,transparent),0 1px 2px rgba(0,0,0,.04)}
.x-tile{transition:transform .12s}.x-tile:active{transform:scale(.98)}
.btn{border-radius:14px}
.btn.primary,.x-cta,.xs-b.pl,.xd-b{background:var(--grad);box-shadow:0 6px 16px -6px color-mix(in srgb,var(--accent) 70%,transparent)}
.btn.primary:hover{background:var(--grad);filter:brightness(1.05)}
.btn.green{background:linear-gradient(135deg,var(--green),color-mix(in srgb,var(--green) 65%,#0f766e));box-shadow:0 6px 16px -6px color-mix(in srgb,var(--green) 60%,transparent)}
.x-sub button{border-radius:999px;transition:background .15s,color .15s}
.x-sub button.on,.x-seg button.on,.x-segw button.on,.x-fparts .chip.on{background:var(--grad);border-color:transparent;color:#fff;box-shadow:0 5px 14px -6px color-mix(in srgb,var(--accent) 70%,transparent)}
.stepnum,.x-snum{background:var(--grad)}
nav.bottom{border-top:0;background:color-mix(in srgb,var(--night) 92%,transparent);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);box-shadow:0 -8px 24px -16px rgba(0,0,0,.5)}
nav.bottom button{border-radius:14px;margin:4px 2px;transition:background .2s,color .2s}
nav.bottom button.on{background:color-mix(in srgb,var(--accent-hi,var(--accent)) 22%,transparent);color:#fff}
nav.bottom button.on svg{stroke:#fff}
.opt{border-radius:14px}.opt.good .k,.opt.bad .k{box-shadow:0 4px 10px -4px rgba(0,0,0,.3)}
.chip{font-weight:700}
.timer,.x-stimer{background:var(--grad)}
html.sombre .card,html.sombre .x-tile{box-shadow:0 10px 28px -16px rgba(0,0,0,.8)}
"""
html = remplacer(html, "</style>\n", DESIGN_CSS + "</style>\n")

# ---------- 12. Ergonomie téléphone (08/12/2026) ----------
# Dans l'Organisateur, l'app de révision est un cadre entre la barre du haut et la barre d'onglets de l'app :
# en-tête compact, barre Accueil/TD/DS/Réviser en « dock » flottant arrondi (plus de bande vide sous les
# boutons ni de double barre collée), contenu plus large. Ouvert seul, même dock au-dessus de la zone du geste.
ERGO_CSS = """
/* ===== Ergonomie téléphone (08/12/2026) ===== */
header{background:linear-gradient(135deg,var(--night),color-mix(in srgb,var(--night) 72%,var(--accent)))}
.hd-in{padding:10px 14px;gap:10px}
.hd-t{min-width:0}
.hd-t .disp{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hd-t small{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hd-back{padding:7px 12px;font-size:13px;flex:0 0 auto}
.spectrum-stripe{height:3px}
main{padding:16px 14px 24px}
nav.bottom{left:10px;right:10px;bottom:calc(8px + env(safe-area-inset-bottom));max-width:560px;margin:0 auto;padding:5px;border-radius:20px;border:1px solid rgba(255,255,255,.08);
  background:color-mix(in srgb,var(--night) 88%,transparent);backdrop-filter:blur(16px) saturate(1.3);-webkit-backdrop-filter:blur(16px) saturate(1.3);box-shadow:0 14px 32px -12px rgba(0,0,0,.6)}
nav.bottom .in{gap:4px}
nav.bottom button{margin:0;min-height:48px;padding:6px 4px 5px;border-radius:15px;gap:2px;font-size:10.5px;color:rgba(255,255,255,.62)}
nav.bottom button svg{width:20px;height:20px;stroke:currentColor}
nav.bottom button.on{background:var(--grad);color:#fff;box-shadow:0 6px 16px -6px color-mix(in srgb,var(--accent) 75%,transparent)}
nav.bottom button.on svg{stroke:#fff}
body{padding-bottom:calc(86px + env(safe-area-inset-bottom))}
.x-sub{position:sticky;top:0;z-index:20;margin:-6px -14px 12px;padding:8px 14px;background:color-mix(in srgb,var(--paper) 88%,transparent);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px)}
.x-sub button{padding:7px 12px;font-size:13px}
/* Dans l'Organisateur : en-tête plus bas, pas de zone du geste (la barre de l'app est en dessous) */
html.integre header{padding-top:0;position:sticky}
html.integre .hd-in{padding:8px 12px}
html.integre .logo-sign{width:30px;height:30px}
html.integre .hd-t .disp{font-size:15px}
html.integre .hd-t small{font-size:11px}
/* Plus de double barre : dans l'Organisateur, Accueil / TD / DS / Réviser passent en haut, dans l'en-tête */
html.integre nav.bottom{position:static;left:auto;right:auto;bottom:auto;max-width:none;margin:0;padding:0 10px 8px;border:0;border-radius:0;background:transparent;backdrop-filter:none;-webkit-backdrop-filter:none;box-shadow:none}
html.integre nav.bottom .in{max-width:980px;margin:0 auto;gap:6px;padding:3px;border-radius:14px;background:rgba(255,255,255,.08)}
html.integre nav.bottom button{min-height:36px;flex-direction:row;justify-content:center;gap:6px;padding:6px 4px;border-radius:11px;font-size:12.5px}
html.integre nav.bottom button svg{width:17px;height:17px}
html.integre body{padding-bottom:24px}
html.integre .x-sub{top:var(--hd-h,0px)}
.x-toast{bottom:calc(92px + env(safe-area-inset-bottom))!important}
html.integre .x-toast{bottom:16px!important}
@media(min-width:900px){nav.bottom{max-width:620px}}
"""
ERGO_HEAD = """<script>/* dans l'Organisateur (cadre) : mise en page compacte */try{if(window.parent!==window)document.documentElement.classList.add('integre');}catch(e){document.documentElement.classList.add('integre');}</script>
"""
ERGO_JS = """<script>/* dans l'Organisateur : la barre Accueil/TD/DS/Réviser va dans l'en-tête (une seule barre en bas : celle de l'app) */
(function(){if(!document.documentElement.classList.contains('integre'))return;var h=document.querySelector('header'),n=document.querySelector('nav.bottom');if(h&&n)h.appendChild(n);
function mesure(){if(h)document.documentElement.style.setProperty('--hd-h',h.offsetHeight+'px');}mesure();if(window.ResizeObserver&&h)new ResizeObserver(mesure).observe(h);window.addEventListener('resize',mesure);})();
</script>
"""
html = remplacer(html, "</body>", ERGO_JS + "</body>")
html = remplacer(html, "</style>\n", ERGO_CSS + "</style>\n" + ERGO_HEAD)

# ---------- 13. Préparer un TD (08/12/2026) : un programme d'après les exos du TD ----------
# Demande de Daniel : d'abord le cours sur les notions dont les exos du TD ont besoin, puis un QCM dessus, puis les
# exos corrigés. Le programme s'adapte au type d'exos (question de cours, application/calcul, méthode, graphe).
# Un module peut décrire ses TD exo par exo : XTD[i].exos = [{n, titre, type, notions:[ids], ex?}] ; sinon on le
# déduit des exercices corrigés titrés « TD n — Exercice k » (étapes avec calcul → application).
html = remplacer(html, "return{id:String(t.id),titre:t.title||t.titre||SB[mod].nom,",
  "const exosTD=Array.isArray(t.exos)&&t.exos.length?t.exos.map((x,i)=>({n:+x.n||i+1,titre:xfmt(x.titre||x.title||x.t||''),type:['cours','application','methode','graphe'].includes(x.type)?x.type:'application',notions:(Array.isArray(x.notions)?x.notions:[]).map(String).filter(id=>notions.some(n=>n.id===id)),ex:EX[x.ex]?x.ex:null})):null;\n"
  "      const nUnion=exosTD?[...new Set(exosTD.flatMap(x=>x.notions))]:[];\n"
  "      return{exos:exosTD,id:String(t.id),titre:t.title||t.titre||SB[mod].nom,")
html = remplacer(html, "notions:(Array.isArray(t.notions)&&t.notions.length?t.notions.map(String).filter(id=>notions.some(n=>n.id===id)):notions.filter(",
  "notions:(Array.isArray(t.notions)&&t.notions.length?t.notions.map(String).filter(id=>notions.some(n=>n.id===id)):nUnion.length?nUnion:notions.filter(")
TD_JS = r"""
/* ---------- Préparer un TD : ce que demandent les exos → le cours à connaître → QCM → exos corrigés → bilan ---------- */
const TDTYPE={cours:{ic:'📖',l:'Question de cours'},application:{ic:'🧮',l:'Application (calcul)'},methode:{ic:'🧠',l:'Méthode, raisonnement'},graphe:{ic:'📊',l:'Lire un graphe ou un schéma'}};
function tdNum(t){const r=/^td(\d+)$/i.exec(String(t.id));return r?+r[1]:((ORG.refs(t.titre)[0]||[])[0]||0);}
function tdExos(t){if(t._exos)return t._exos;let l=Array.isArray(t.exos)&&t.exos.length?t.exos.map(x=>Object.assign({},x)):null;
  if(!l){const n=tdNum(t);const tied=n?EXERCICES.filter(e=>ORG.refs(e.titre).some(([a])=>a===n)):[];
    l=tied.map((e,i)=>{const r=ORG.refs(e.titre).find(([a])=>a===n)||[];const ex=(e.meth&&e.meth.exemple)||{};const calc=(ex.etapes||[]).some(s=>s.calc&&String(s.calc).trim());
      return{n:r[1]||i+1,titre:String(e.titre).replace(/^\s*TD\s*\d+\s*[—–:-]\s*/i,''),type:calc?'application':'cours',notions:NOT.filter(x=>x.secteur===e.m&&(t.notions||[]).includes(x.id)).map(x=>x.id),ex:e.id};});
    if(!l.length&&t.ex){const m=exoById(t.ex);if(m)l=[{n:1,titre:m.titre,type:((m.exemple||{}).etapes||[]).some(s=>s.calc)?'application':'cours',notions:(t.notions||[]).slice(),ex:t.ex}];}}
  l.forEach(x=>{if(!x.notions||!x.notions.length)x.notions=(t.notions||[]).slice();});
  return t._exos=l.sort((a,b)=>a.n-b.n);}
function tdNotions(t){const s=new Set(tdExos(t).flatMap(x=>x.notions||[]));(t.notions||[]).forEach(id=>s.add(id));return NOT.filter(n=>s.has(n.id));}
function tdQcm(t){if(t._qcm)return t._qcm;const ns=tdNotions(t);const ids=new Set(ns.map(n=>n.id)),secs=new Set(ns.map(n=>n.secteur));
  let pool=QUESTIONS.filter(q=>!q.tete&&(q.n?ids.has(q.n):secs.has(q.m)));(t.pre||[]).forEach(id=>{const q=QBYID[id];if(q&&!pool.includes(q))pool.unshift(q);});
  return t._qcm=shuffle(pool,rng(hashStr(t.id))).slice(0,6);}
function tdMain(t){const ex=tdExos(t).map(x=>x.ex).filter(id=>id&&exoById(id));if(!t.ex||!exoById(t.ex))t.ex=ex[0]||t.ex;return t.ex&&exoById(t.ex)?t.ex:null;}
function xTdBlocks(t){const ns=tdNotions(t),q=tdQcm(t);const b=[{k:'plan',t:'Ce que demande ce TD',m:1}];
  if(ns.length||(t.ess||[]).length)b.push({k:'cours',t:'Le cours à connaître'+(ns.length?' · '+ns.length+' notion'+(ns.length>1?'s':''):''),m:Math.min(14,2+2*ns.length)});
  (t.abq||[]).forEach(a=>{if(PK.abq&&PK.abq[a])b.push({k:'abq',t:'Abaque : '+PK.abq[a].title,m:4,abq:a});});
  if(q.length)b.push({k:'qcm',t:'QCM sur ces notions · '+q.length+' question'+(q.length>1?'s':''),m:Math.ceil(q.length*0.7)+1});
  if(tdMain(t))b.push({k:'ex',t:'Les exos corrigés du TD',m:12});
  b.push({k:'bil',t:'Bilan',m:2});return b;}
function tdTypesResume(t){const c={};tdExos(t).forEach(x=>c[x.type]=(c[x.type]||0)+1);return Object.keys(TDTYPE).filter(k=>c[k]).map(k=>TDTYPE[k].ic+'×'+c[k]).join(' ');}
function tdConseil(t){const c={};tdExos(t).forEach(x=>c[x.type]=(c[x.type]||0)+1);const tot=tdExos(t).length||1;const out=[];
  if(c.cours)out.push((c.cours===tot?'Ce TD, ce sont des questions de cours : ':'')+'📖 pour les questions de cours, apprends les définitions et les encadrés « À retenir » : on te les demande presque mot pour mot.');
  if(c.application)out.push('🧮 Pour les applications, repère chaque formule, ce que veut dire chaque lettre et son unité : c’est ce que tu vas appliquer, puis tu le vois faire dans l’exo corrigé.');
  if(c.methode)out.push('🧠 Pour les exos de méthode, retiens la démarche dans l’ordre (par quoi on commence, ce qu’on vérifie à la fin).');
  if(c.graphe)out.push('📊 Pour les graphes et schémas, regarde comment on les lit : les axes, les unités, ce que représente chaque bloc ou chaque courbe.');
  return out;}
function tdNotionCorps(n){const i=NOT.indexOf(n);const nav=notionNav(n,!!ST.lessons[n.id],NOT[i-1],NOT[i+1]);let h=notionBody(n);if(h.endsWith(nav))h=h.slice(0,-nav.length);return h;}
function tdPlanHTML(t,bl){const ex=tdExos(t);const nt=id=>NBY[id];
  return `<section class="card"><div class="eyebrow">Les exos de ce TD</div>${ex.length?ex.map(x=>{const ty=TDTYPE[x.type]||TDTYPE.application;
     return `<div class="x-tdex"><span class="x-tdex-ic" title="${esc(ty.l)}">${ty.ic}</span><div class="x-tdex-t"><b>Ex. ${x.n}</b>${x.titre?' · '+rich(x.titre):''}<small>${esc(ty.l)}${(x.notions||[]).length?' · '+x.notions.map(id=>nt(id)?'notion '+nt(id).num:'').filter(Boolean).join(', '):''}</small></div></div>`;}).join('')
     :'<p class="small mut">Ce module ne détaille pas encore les exos de ce TD : je te fais travailler les notions du TD.</p>'}</section>
   ${tdConseil(t).length?`<section class="card tight"><div class="eyebrow">Comment t’y prendre</div><ul class="x-ess">${tdConseil(t).map(c=>'<li>'+c+'</li>').join('')}</ul></section>`:''}
   <section class="card tight"><div class="eyebrow">Ton programme · ≈ ${bl.reduce((s,b)=>s+b.m,0)} min</div><ol class="x-tdprog">${bl.slice(1).map(b=>`<li><b>${esc(b.t)}</b> <span class="mut">≈ ${b.m} min</span></li>`).join('')}</ol></section>`;}
function tdCoursHTML(t){const ex=tdExos(t);const ns=tdNotions(t);
  const role=id=>{const ty=new Set(ex.filter(x=>(x.notions||[]).includes(id)).map(x=>x.type));return [ty.has('cours')?'<span class="chip warn">📖 à savoir par cœur</span>':'',ty.has('application')?'<span class="chip">🧮 sert au calcul</span>':'',ty.has('methode')?'<span class="chip">🧠 méthode</span>':'',ty.has('graphe')?'<span class="chip">📊 lecture</span>':''].join('');};
  return `${(t.ess||[]).length?essHTML(t):''}<p class="small mut" style="margin:10px 0 8px">Les notions dont les exos ont besoin, dans l’ordre du cours. Ouvre-les une par une, puis coche « Lu ».</p>
   ${ns.map((n,i)=>`<details class="x-tdn card" ${i===0?'open':''} data-scope><summary><span class="x-tdn-n">${ST.lessons[n.id]?'✓':n.num}</span><span class="x-tdn-t">${esc(n.titre)}<span class="x-tdn-r">${role(n.id)}</span></span></summary>
     <div class="x-tdn-c">${tdNotionCorps(n)}<button class="btn ${ST.lessons[n.id]?'ghost':'green'} sm mt12" data-x="tdLu" data-n="${n.id}">${ST.lessons[n.id]?'✓ Lu':'✓ Lu, notion suivante'}</button></div></details>`).join('')}`;}
XA.tdLu=d=>{ST.lessons[d.n]=1;saveState();const t=XTD.find(x=>x.id===route.id);const ns=tdNotions(t);const i=ns.findIndex(n=>n.id===d.n);render();
  const els=[...document.querySelectorAll('details.x-tdn')];els.forEach((e,k)=>e.open=k===i+1);const nx=els[i+1];if(nx)nx.scrollIntoView({block:'start',behavior:'smooth'});};
function tdQcmHTML(t){const qs=tdQcm(t);const rep=Object.keys(X.tdAns||{}).length;const ok=qs.filter((q,i)=>X.tdAns[i]===q.a).length;
  return qs.map((q,i)=>{const a=X.tdAns[i];return `<section class="card"><div class="eyebrow">Question ${i+1}/${qs.length}</div><div class="x-q">${md(q.q)}</div><div class="x-opts">${q.c.map((c,j)=>`<button class="x-opt ${a!=null?(j===q.a?'good':j===a?'bad':''):''}" ${a!=null?'disabled':''} data-x="tdAns" data-i="${i}" data-v="${j}">${md(c)}</button>`).join('')}</div>${a!=null?`<p class="small mt8">${md(q.e)}</p>`:''}</section>`;}).join('')
   +(rep===qs.length&&qs.length?`<div class="x-okbox"><b>${ok}/${qs.length}</b> ${ok===qs.length?'— parfait, tu peux passer aux exos.':'— les erreurs sont gardées pour le bilan.'}</div>`:'');}
function tdExHTML(t){const main=tdMain(t);const autres=tdExos(t).filter(x=>x.ex&&x.ex!==main&&exoById(x.ex));const appli=tdExos(t).some(x=>x.type==='application')&&(typeof APPL!=='undefined'&&APPL.length);
  return (main?xExSteps(exoById(main),t.id):'')+(autres.length?`<section class="card tight"><div class="eyebrow">Les autres exos corrigés de ce TD</div><div class="x-exos">${autres.map(x=>`<button class="chip" data-ex="${esc(x.ex)}">Ex. ${x.n}${x.titre?' · '+esc(String(x.titre).replace(/<[^>]+>/g,'').slice(0,40)):''}</button>`).join('')}</div></section>`:'')
   +(appli?`<button class="btn ghost block mt12" data-go="appli">🧮 S’entraîner aux calculs (autres chiffres)</button>`:'');}
function vTdRun(){const t=XTD.find(x=>x.id===route.id);const bl=xTdBlocks(t);const b=bl[route.b]||bl[0];
  const dots=bl.map((x,i)=>`<i class="${i<route.b?'on':i===route.b?'cur':''}"></i>`).join('');let body='';
  if(b.k==='plan')body=tdPlanHTML(t,bl);
  if(b.k==='cours')body=tdCoursHTML(t);
  if(b.k==='abq')body=`<section class="card">${abHTML(b.abq)}</section>`;
  if(b.k==='qcm')body=tdQcmHTML(t);
  if(b.k==='ex')body=tdExHTML(t);
  if(b.k==='bil'){const mine=XS().review.filter(r=>r.src===t.id);body=`<section class="card"><div class="eyebrow">À retenir pour demain</div>${mine.length?`<ul class="x-ess">${mine.map(r=>`<li>${rich(r.q)}<div class="small mut">${rich(r.a)}</div></li>`).join('')}</ul>`:'<div class="x-okbox">Rien à revoir : tu es prêt·e pour le TD.</div>'}</section><button class="btn green block" data-x="tdDone">Terminer ✓</button>`;}
  const last=route.b===bl.length-1;
  return `<div class="fade"><div class="eyebrow">${esc(t.titre)} · étape ${route.b+1}/${bl.length}</div><h2 class="disp">${esc(b.t)}</h2><p class="small mut">≈ ${b.m} min</p><div class="x-dots">${dots}</div>${body}${b.k==='bil'?'':`<div class="sp"></div><button class="btn primary block" data-x="tdNext">${last?'Terminer':'Suivant →'}</button>`}</div>`;}
"""
i = html.index("function xTdBlocks(t){")
j = html.index("function vTD(){", i)
html = html[:i] + html[j:]
i = html.index("function vTdRun(){")
j = html.index("/* exercice déroulé étape par étape", i)
html = html[:i] + TD_JS + html[j:]
html = remplacer(html, "XA.tdAns=d=>{const t=XTD.find(x=>x.id===route.id);const q=QBYID[t.pre[+d.i]];",
                 "XA.tdAns=d=>{const t=XTD.find(x=>x.id===route.id);const q=tdQcm(t)[+d.i];")
i = html.index('<p class="small mut" style="margin-bottom:10px">Un seul chemin')
j = html.index('</p>', i) + 4
html = html[:i] + '<p class="small mut" style="margin-bottom:10px">Pour chaque TD : ce que demandent ses exos → le cours à connaître pour les faire → un QCM sur ces notions → les exos corrigés → bilan. Le programme s’adapte au type d’exos (📖 cours, 🧮 calcul, 🧠 méthode, 📊 graphe).</p>' + html[j:]
html = remplacer(html, "<h3>${esc(t.titre)}</h3><p class=\"small mut\">${bl.reduce((s,b)=>s+b.m,0)} min · ${bl.length} étapes</p>",
                 "<h3>${esc(t.titre)}</h3><p class=\"small mut\">${bl.reduce((s,b)=>s+b.m,0)} min · ${bl.length} étapes${tdTypesResume(t)?' · '+tdTypesResume(t):''}</p>")
TD_CSS = """.x-tdex{display:flex;gap:10px;align-items:flex-start;padding:9px 0;border-top:1px solid var(--line)}.x-tdex:first-of-type{border-top:0}
.x-tdex-ic{flex:0 0 34px;height:34px;border-radius:10px;display:grid;place-items:center;font-size:18px;background:color-mix(in srgb,var(--accent) 12%,var(--card))}
.x-tdex-t{min-width:0;font-size:14.5px;line-height:1.35}.x-tdex-t small{display:block;color:var(--muted);font-size:12px;margin-top:2px}
.x-tdprog{margin:6px 0 0 18px;padding:0}.x-tdprog li{margin:4px 0;font-size:14px}
details.x-tdn{padding:0;overflow:hidden;margin-bottom:10px}details.x-tdn>summary{list-style:none;display:flex;gap:10px;align-items:center;padding:12px 14px;cursor:pointer}
details.x-tdn>summary::-webkit-details-marker{display:none}
.x-tdn-n{flex:0 0 28px;height:28px;border-radius:8px;display:grid;place-items:center;font-weight:800;font-size:13px;color:#fff;background:var(--grad,var(--accent))}
.x-tdn-t{font-weight:700;font-size:14.5px;min-width:0}.x-tdn-r{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.x-tdn-r .chip{font-size:11px;padding:2px 8px}
.x-tdn-c{padding:0 14px 14px;border-top:1px solid var(--line)}
"""
html = remplacer(html, "</style>\n", TD_CSS + "</style>\n")
# Un module réimporté porte sa date : les autres appareils prennent la nouvelle version (voir ORG.imports).
html = remplacer(html, "const meta=Object.assign({},r.meta,{id,key:'mt2e:'+id+':v1',", "const meta=Object.assign({},r.meta,{maj:Date.now(),id,key:'mt2e:'+id+':v1',")

# ---------- 14. Ranger les listes (08/12/2026) : par partie, par TD, ou ce qui reste à faire d'abord ----------
# Demande de Daniel : pouvoir changer l'ordre de rangement du cours, des exercices, des TD et des formules.
# Le choix est gardé sur l'appareil (localStorage « mt2e:tri »), pour toutes les matières.
i = html.index('<div class="eyebrow" style="margin:18px 0 8px">Les ${SECWS} · ${coursState().vus}')
j = html.index('<div class="sp"></div>${coursCtl()}', i)
COURS_PARTIE = html[i:j]
html = html[:i] + "${triBar('cours')}${coursListe()}" + html[j:]
i = html.index("${COURSE.map(m=>{const exs=EXERCICES.filter(e=>e.m===m.id);")
j = html.index("</div>`;}\nfunction stepHTML", i)
html = html[:i] + "${triBar('ex')}${exListe()}" + html[j:]
i = html.index("${XTD.map((t,i)=>{const dn=XS().td[t.id];const bl=xTdBlocks(t);")
j = html.index('\n  <p class="small mut">Le cours de chaque TD', i)
html = html[:i] + "${XTD.length>1?triBar('td'):''}${tdListe()}" + html[j:]
i = html.index("${SECT.map(s=>{const fs=FORMULAS.filter(x=>x.m===s.id);")
j = html.index("</div>`;\n  if(!FS||", i)
html = html[:i] + "${triBar('fx')}${fxListe()}" + html[j:]
TRI_JS = r"""
/* ---------- Ranger les listes : par partie, par TD, ou ce qui reste à faire d'abord ---------- */
let TRI=Object.assign({cours:'partie',ex:'partie',td:'ordre',fx:'partie'},lsGet('mt2e:tri',{}));
const TRI_OPT={cours:[['partie','📚 Partie'],['td','✏️ TD'],['avoir','🔁 À voir']],
  ex:[['partie','📚 Partie'],['td','✏️ TD'],['afaire','🔁 À faire']],
  td:[['ordre','🔢 Ordre'],['partie','📚 Partie'],['afaire','🔁 À préparer']],
  fx:[['partie','📚 Partie'],['td','✏️ TD']]};
function triVal(k){const o=TRI_OPT[k].filter(x=>x[0]!=='td'||k==='td'||XTD.length);const v=TRI[k];return o.some(x=>x[0]===v)?v:o[0][0];}
function triBar(k){const o=TRI_OPT[k].filter(x=>x[0]!=='td'||k==='td'||XTD.length);if(o.length<2)return'';const v=triVal(k);
  return `<div class="x-tri" role="group" aria-label="Ranger"><span>Ranger par</span>${o.map(x=>`<button class="${x[0]===v?'on':''}" data-x="tri" data-k="${k}" data-v="${x[0]}">${x[1]}</button>`).join('')}</div>`;}
XA.tri=d=>{TRI[d.k]=d.v;lsSet('mt2e:tri',TRI);render();};
function triTitre(t){return String(t.titre||'').replace(/^\s*TD\s*\d+\s*[—–:-]\s*/i,'');}
function triTds(){return XTD.slice().sort((a,b)=>(tdNum(a)||99)-(tdNum(b)||99));}
function triGroupe(titre,sous,corps){return `<div class="x-trig"><div class="eyebrow">${titre}</div>${sous?`<span class="small mut">${sous}</span>`:''}</div>${corps}`;}
/* Cours */
function coursPartie(){return `__COURS_PARTIE__`;}
function nRow(n){const s=SBY[n.secteur]||{};const vu=!!ST.lessons[n.id];
  return `<button class="mod ${vu?'done':''}" data-x="openN" data-n="${n.id}"><span class="num c" style="--c:${s.couleur||'var(--accent)'}">${String(n.num).padStart(2,'0')}</span><span class="mt"><h3>${esc(n.titre)}</h3><span class="small mut">${esc(s.nom||'')}${vu?' · ✓ vue':''}</span></span><span class="arr">›</span></button>`;}
function coursListe(){const v=triVal('cours');if(v==='partie')return coursPartie();
  if(v==='td'){const dans=new Set();const out=triTds().map(t=>{const ns=tdNotions(t);ns.forEach(n=>dans.add(n.id));const vus=ns.filter(n=>ST.lessons[n.id]).length;
      return triGroupe(esc(t.titre),`${ns.length} notion${ns.length>1?'s':''} · ${vus}/${ns.length} vues · <button class="x-link" data-x="openTd" data-id="${esc(t.id)}">Préparer ce TD →</button>`,ns.length?`<div class="grid">${ns.map(nRow).join('')}</div>`:'<p class="small mut">Pas de notion reliée à ce TD.</p>');}).join('');
    const sans=NOT.filter(n=>!dans.has(n.id));
    return out+(sans.length?triGroupe('Pas dans un TD','à survoler',`<div class="grid">${sans.map(nRow).join('')}</div>`):'');}
  const a=NOT.filter(n=>!ST.lessons[n.id]),b=NOT.filter(n=>ST.lessons[n.id]);
  return (a.length?triGroupe('À voir · '+a.length,'dans l’ordre du cours',`<div class="grid">${a.map(nRow).join('')}</div>`):'<div class="x-okbox">Toutes les notions sont vues.</div>')
    +(b.length?triGroupe('Déjà vues · '+b.length,'',`<div class="grid">${b.map(nRow).join('')}</div>`):'');}
/* Exercices */
function exCard(e){const m=COURSE.find(c=>c.id===e.m)||{color:'var(--accent)'};const ex=(e.meth&&e.meth.exemple)||{};
  return `<button class="mod ${ST.doneEx[e.id]?'done':''}" data-ex="${e.id}"><span class="num c" style="--c:${m.color}">${String(e.num).padStart(2,'0')}</span>
    <span class="mt"><h3>${esc(e.titre)}</h3><span class="small mut">${esc(ex.source||'')}${ex.source?' · ':''}${(ex.etapes||[]).length} étapes${ST.doneEx[e.id]?' · ✓ compris':''}</span></span><span class="arr">›</span></button>`;}
function exTd(e){for(const t of XTD){const x=tdExos(t).find(y=>y.ex===e.id);if(x)return[tdNum(t),x.n,t];}const r=ORG.refs(e.titre)[0];return r?[r[0],r[1],null]:null;}
function exListe(){const v=triVal('ex');
  if(v==='partie')return COURSE.map(m=>{const exs=EXERCICES.filter(e=>e.m===m.id);return exs.length?`<div class="eyebrow" style="margin:18px 0 8px">${m.num}. ${esc(m.title)}</div><div class="grid">${exs.map(exCard).join('')}</div>`:'';}).join('');
  if(v==='td'){const g=new Map(),ds=new Map(),autres=[];
    EXERCICES.forEach(e=>{const r=exTd(e);if(r&&r[0]){if(!g.has(r[0]))g.set(r[0],{t:r[2],l:[]});const G=g.get(r[0]);if(!G.t&&r[2])G.t=r[2];G.l.push([r[1]||99,e]);return;}
      const d=/^\s*((?:DS|Contr[ôo]le|Examen|Partiel)[^—–:]*)/i.exec(String(e.titre));if(d){const k=d[1].trim();if(!ds.has(k))ds.set(k,[]);ds.get(k).push(e);}else autres.push(e);});
    const td=[...g.keys()].sort((a,b)=>a-b).map(n=>{const G=g.get(n);const t=G.t||XTD.find(x=>tdNum(x)===n);const l=G.l.sort((a,b)=>a[0]-b[0]).map(x=>x[1]);const ok=l.filter(e=>ST.doneEx[e.id]).length;
      return triGroupe(t?esc(t.titre):'TD '+n,`${l.length} exo${l.length>1?'s':''} · ${ok}/${l.length} compris${t?` · <button class="x-link" data-x="openTd" data-id="${esc(t.id)}">Préparer ce TD →</button>`:''}`,`<div class="grid">${l.map(exCard).join('')}</div>`);}).join('');
    return td+[...ds.keys()].map(k=>triGroupe(esc(k),'sujet de DS',`<div class="grid">${ds.get(k).map(exCard).join('')}</div>`)).join('')
      +(autres.length?triGroupe('Autres exercices','',`<div class="grid">${autres.map(exCard).join('')}</div>`):'');}
  const a=EXERCICES.filter(e=>!ST.doneEx[e.id]),b=EXERCICES.filter(e=>ST.doneEx[e.id]);
  return (a.length?triGroupe('À faire · '+a.length,'pas encore marqués « compris »',`<div class="grid">${a.map(exCard).join('')}</div>`):'<div class="x-okbox">Tous les exercices sont compris.</div>')
    +(b.length?triGroupe('Compris · '+b.length,'',`<div class="grid">${b.map(exCard).join('')}</div>`):'');}
/* TD à préparer */
function tdRow(t,lab){const dn=XS().td[t.id];const bl=xTdBlocks(t);
  return `<section class="card x-sess ${dn?'dn':''}"><div class="x-snum">${dn?'✓':lab}</div><div class="x-stx"><h3>${esc(t.titre)}</h3><p class="small mut">${bl.reduce((s,b)=>s+b.m,0)} min · ${bl.length} étapes${tdTypesResume(t)?' · '+tdTypesResume(t):''}</p></div><button class="btn ${dn?'ghost':'primary'} sm" data-x="openTd" data-id="${t.id}">${dn?'Refaire':'Préparer'}</button></section>`;}
function tdListe(){const v=triVal('td');const lab=(t,i)=>tdNum(t)||i+1;
  if(v==='ordre')return XTD.map((t,i)=>tdRow(t,lab(t,i))).join('');
  if(v==='afaire'){const a=XTD.filter(t=>!XS().td[t.id]),b=XTD.filter(t=>XS().td[t.id]);
    return (a.length?triGroupe('À préparer · '+a.length,'',a.map(t=>tdRow(t,lab(t,XTD.indexOf(t)))).join('')):'<div class="x-okbox">Tous les TD sont préparés.</div>')+(b.length?triGroupe('Déjà préparés · '+b.length,'',b.map(t=>tdRow(t,lab(t,XTD.indexOf(t)))).join('')):'');}
  const sec=t=>{const ns=tdNotions(t);if(ns.length){const c={};ns.forEach(n=>c[n.secteur]=(c[n.secteur]||0)+1);return Object.keys(c).sort((a,b)=>c[b]-c[a]||SBY[a].num-SBY[b].num)[0];}return SBY[t.mod]?t.mod:(t.mods||[]).find(m=>SBY[m])||'';};
  return SECT.map(s=>{const l=XTD.filter(t=>sec(t)===s.id);return l.length?triGroupe(s.num+'. '+esc(s.nom),'',l.map(t=>tdRow(t,lab(t,XTD.indexOf(t)))).join('')):'';}).join('')
    +(XTD.some(t=>!SBY[sec(t)])?triGroupe('Autres TD','',XTD.filter(t=>!SBY[sec(t)]).map(t=>tdRow(t,lab(t,XTD.indexOf(t)))).join('')):'');}
/* Formules */
function fCard(x){return `<div class="x-form"><div class="x-fhead">${md(x.n)} · <span style="text-transform:none;letter-spacing:0;font-weight:600;color:var(--muted)">${esc(x.nt)}</span></div><div class="x-fmath">${x.f}</div>${x.d?`<div class="x-fbody small mut">${md(x.d)}</div>`:''}</div>`;}
function fxListe(){const v=triVal('fx');
  if(v==='partie')return SECT.map(s=>{const fs=FORMULAS.filter(x=>x.m===s.id);return fs.length?`<h3 style="margin:18px 0 8px">${esc(s.nom)}</h3><div class="grid">${fs.map(fCard).join('')}</div>`:'';}).join('');
  const vues=new Set();const out=triTds().map(t=>{const ns=tdNotions(t);const ids=new Set(ns.map(n=>n.id)),secs=new Set(ns.map(n=>n.secteur));
    const fs=FORMULAS.filter(x=>x.nid?ids.has(x.nid):secs.has(x.m));fs.forEach(x=>vues.add(x.id));
    return fs.length?triGroupe(esc(t.titre),fs.length+' formule'+(fs.length>1?'s':''),`<div class="grid">${fs.map(fCard).join('')}</div>`):'';}).join('');
  const reste=FORMULAS.filter(x=>!vues.has(x.id));
  return out+(reste.length?triGroupe('Pas dans un TD','',`<div class="grid">${reste.map(fCard).join('')}</div>`):'');}
"""
TRI_JS = TRI_JS.replace('__COURS_PARTIE__', COURS_PARTIE)
i = html.index("/* exercice déroulé étape par étape")
html = html[:i] + TRI_JS + html[i:]
TRI_CSS = """.x-tri{display:flex;flex-wrap:nowrap;align-items:center;gap:6px;margin:16px -16px 4px;padding:2px 16px 4px;overflow-x:auto;scrollbar-width:none}.x-tri::-webkit-scrollbar{display:none}
.x-tri>span{flex:none;font-size:11.5px;font-weight:800;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-right:2px}
.x-tri button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:999px;padding:6px 11px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;white-space:nowrap;flex:none;transition:transform .12s}
.x-tri button:active{transform:scale(.96)}
.x-tri button.on{background:var(--grad,var(--accent));color:#fff;border-color:transparent;box-shadow:0 6px 14px -8px var(--accent)}
.x-trig{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 10px;margin:18px 0 8px}.x-trig .eyebrow{margin:0}
.x-trig .x-link{font-size:12.5px;padding:0;background:none;border:0;color:var(--accent);font-weight:700;cursor:pointer}
"""
html = remplacer(html, "</style>\n", TRI_CSS + "</style>\n")

# ---------- 15. Progression pondérée par importance (08/12/2026) ----------
# Demande de Daniel : au lieu que chaque notion compte pareil, les notions importantes comptent plus que les détails.
# Importance automatique : nombre d'exos de TD qui s'en servent, exos de DS du chapitre, exos ⭐ et à revoir notés
# dans l'avancement. Essentiel ×3, normal ×2, détail ×1 (une notion qui ne sert dans aucun TD ni DS).
# Le poids des exos de TD est aussi donné à l'Organisateur (localStorage « td.importance », même origine).
html = remplacer(html, "function modLessonPct(m){const t=m.lessons.length;const r=m.lessons.filter(l=>ST.lessons[l.id]).length;return Math.round(100*r/t);}",
  "function modLessonPct(m){const t=m.lessons.reduce((s,l)=>s+impW(l.id),0)||1;const r=m.lessons.filter(l=>ST.lessons[l.id]).reduce((s,l)=>s+impW(l.id),0);return Math.round(100*r/t);}")
html = remplacer(html, "function globalLessonPct(){return Math.round(100*NOT.filter(l=>ST.lessons[l.id]).length/NOT.length);}",
  "function globalLessonPct(){return Math.round(100*impPart(l=>ST.lessons[l.id]));}")
html = remplacer(html, "function globalQuizPct(){return Math.round(COURSE.reduce((s,m)=>s+modQuizPct(m),0)/COURSE.length);}",
  "function globalQuizPct(){const W=m=>m.lessons.reduce((s,l)=>s+impW(l.id),0)||1;const tot=COURSE.reduce((s,m)=>s+W(m),0)||1;return Math.round(COURSE.reduce((s,m)=>s+modQuizPct(m)*W(m),0)/tot);}")
html = remplacer(html, "Math.round(70*cs.vus/cs.total+20*cs.fl/cs.total+10*PR().qcm.best)",
  "Math.round(70*impPart(n=>ST.lessons[n.id])+20*impPart(n=>PR().flash[n.id]==='ok')+10*PR().qcm.best)")
html = remplacer(html, "<span>DS et examens</span></div></div>", "<span>DS et examens</span></div></div>${impLigne()}")
IMP_JS = r"""
/* ---------- Importance des notions : essentiel ×3, normal ×2, détail ×1 (calculée d'après les TD, les DS et l'avancement) ---------- */
const IMPW={e:3,n:2,d:1};const IMPL={e:'⭐ Essentiel',n:'Normal',d:'Détail'};
let _imp=null,_impT=0;
function impCalc(){if(_imp&&Date.now()-_impT<1500)return _imp;
  try{const sc={},why={},star=new Set();NOT.forEach(n=>{sc[n.id]=0;why[n.id]={td:new Set(),ex:0,ds:0,st:[],rv:0};});
    XTD.forEach(t=>{const num=tdNum(t);const ex=tdExos(t);
      if(ex.length)ex.forEach(x=>(x.notions||[]).forEach(id=>{if(id in sc){sc[id]+=1;why[id].ex++;why[id].td.add(num||t.titre);}}));
      else(t.notions||[]).forEach(id=>{if(id in sc){sc[id]+=1;why[id].td.add(num||t.titre);}});});
    const aucunTD=NOT.every(n=>!sc[n.id]);
    EXERCICES.filter(e=>/^\s*(DS|Contr[ôo]le|Examen|Partiel)/i.test(String(e.titre))).forEach(e=>NOT.filter(n=>n.secteur===e.m).forEach(n=>{if(aucunTD||sc[n.id]>0){sc[n.id]+=1;why[n.id].ds++;}}));
    const su=ORG.monSuivi();if(su){const C=ORG.carteTD();Object.entries(su.m.tds||{}).forEach(([n,info])=>{const c=C[+n];if(!c)return;
      const ids=k=>c.exo[k]&&c.exo[k].size?c.exo[k]:c.all;
      Object.keys(info.importants||{}).forEach(k=>ids(+k).forEach(id=>{if(id in sc){star.add(id);why[id].st.push('TD '+n+' ex. '+k);}}));
      Object.entries(info.exos||{}).forEach(([k,et])=>{if(et==='revoir')ids(+k).forEach(id=>{if(id in sc){sc[id]+=1;why[id].rv++;}});});});}
    const pos=NOT.map(n=>sc[n.id]).filter(x=>x>0).sort((a,b)=>a-b);const cls={};
    if(!pos.length&&!star.size)NOT.forEach(n=>cls[n.id]='n');
    else{const thr=Math.max(2,pos[Math.floor(pos.length*0.6)]||2);const base=new Set();METH.forEach(m=>(m.notions||[]).forEach(id=>base.add(id)));NOT.forEach(n=>{if((n.formules||[]).length)base.add(n.id);});
      NOT.forEach(n=>cls[n.id]=star.has(n.id)||sc[n.id]>=thr?'e':sc[n.id]>0||base.has(n.id)?'n':'d');}
    _imp={cls,sc,why,actif:NOT.some(n=>cls[n.id]!=='n')};_impT=Date.now();impVersOrganisateur(su);return _imp;}
  catch(e){return{cls:{},sc:{},why:{},actif:false};}}
function impW(id){return IMPW[impCalc().cls[id]||'n'];}
function impPart(pred){const tot=NOT.reduce((s,n)=>s+impW(n.id),0)||1;return NOT.filter(pred).reduce((s,n)=>s+impW(n.id),0)/tot;}
function impPourquoi(id){const w=(impCalc().why||{})[id];if(!w)return'';const o=[];
  if(w.ex)o.push(w.ex+' exo'+(w.ex>1?'s':'')+' de TD');else if(w.td.size)o.push('TD '+[...w.td].join(', '));
  if(w.ds)o.push('sujet de DS');if(w.st.length)o.push('⭐ '+w.st.join(', '));if(w.rv)o.push('🔁 à revoir');return o.join(' · ')||(impCalc().cls[id]==='n'?'formule ou méthode du cours, sans exo de TD':'dans aucun TD ni DS');}
/* Poids des exos de TD pour l'Organisateur : moyenne des poids de leurs notions (1 à 3) */
function impVersOrganisateur(su){try{if(!su)return;const all=lsGet('td.importance',{})||{};const m={};
    XTD.forEach(t=>{const num=tdNum(t);if(!num||!Array.isArray(t.exos)&&!tdExos(t).length)return;tdExos(t).forEach(x=>{const ns=(x.notions||[]).filter(id=>_imp.cls[id]);if(!ns.length)return;
      const w=Math.round(ns.reduce((s,id)=>s+IMPW[_imp.cls[id]],0)/ns.length);(m[num]=m[num]||{})[x.n]=w;});});
    if(JSON.stringify(all[su.cle])!==JSON.stringify(m)){all[su.cle]=m;lsSet('td.importance',all);}}catch(e){}}
function impCompte(){const c={e:0,n:0,d:0};NOT.forEach(n=>c[impCalc().cls[n.id]||'n']++);return c;}
function impLigne(){const I=impCalc();if(!I.actif)return'';const c=impCompte();
  return `<button class="x-impline" data-x="impVoir">⚖️ Pondéré par importance : <b>${c.e}</b> essentielle${c.e>1?'s':''} ×3 · <b>${c.n}</b> normale${c.n>1?'s':''} ×2 · <b>${c.d}</b> détail${c.d>1?'s':''} ×1 <span>›</span></button>`;}
XA.impVoir=()=>{TRI.cours='imp';lsSet('mt2e:tri',TRI);go('cours');};
"""
i = html.index("/* exercice déroulé étape par étape")
html = html[:i] + IMP_JS + html[i:]
# Ranger le cours par importance, et l'importance sur chaque notion.
html = remplacer(html, "const TRI_OPT={cours:[['partie','📚 Partie'],['td','✏️ TD'],['avoir','🔁 À voir']],",
                 "const TRI_OPT={cours:[['partie','📚 Partie'],['td','✏️ TD'],['imp','⚖️ Importance'],['avoir','🔁 À voir']],")
html = remplacer(html, "function triVal(k){const o=TRI_OPT[k].filter(x=>x[0]!=='td'||k==='td'||XTD.length);",
                 "function triVal(k){const o=TRI_OPT[k].filter(x=>(x[0]!=='td'||k==='td'||XTD.length)&&(x[0]!=='imp'||impCalc().actif));")
html = remplacer(html, "function triBar(k){const o=TRI_OPT[k].filter(x=>x[0]!=='td'||k==='td'||XTD.length);",
                 "function triBar(k){const o=TRI_OPT[k].filter(x=>(x[0]!=='td'||k==='td'||XTD.length)&&(x[0]!=='imp'||impCalc().actif));")
html = remplacer(html, "function nRow(n){const s=SBY[n.secteur]||{};const vu=!!ST.lessons[n.id];",
                 "function nRow(n,det){const s=SBY[n.secteur]||{};const vu=!!ST.lessons[n.id];const im=impCalc().actif?impCalc().cls[n.id]:'';")
html = remplacer(html, "<span class=\"small mut\">${esc(s.nom||'')}${vu?' · ✓ vue':''}</span></span><span class=\"arr\">›</span></button>`;}",
                 "<span class=\"small mut\">${im==='e'?'<span class=\"x-imp e\">⭐ essentiel</span> ':im==='d'?'<span class=\"x-imp d\">détail</span> ':''}${esc(s.nom||'')}${vu?' · ✓ vue':''}</span>${det?`<span class=\"small mut x-impw\">${esc(impPourquoi(n.id))}</span>`:''}</span><span class=\"arr\">›</span></button>`;}")
html = remplacer(html, "function coursListe(){const v=triVal('cours');if(v==='partie')return coursPartie();",
  "function coursListe(){const v=triVal('cours');if(v==='partie')return coursPartie();\n"
  "  if(v==='imp'){const I=impCalc();const sous={e:'comptent ×3 dans ta progression',n:'comptent ×2',d:'comptent ×1 : à survoler'};\n"
  "    return `<p class=\"small mut\" style=\"margin:8px 0 0\">L’importance vient de tes TD (combien d’exos se servent de la notion), des sujets de DS et de tes exos ⭐ ou à revoir.</p>`+['e','n','d'].map(k=>{const l=NOT.filter(n=>(I.cls[n.id]||'n')===k);const vus=l.filter(n=>ST.lessons[n.id]).length;\n"
  "      return l.length?triGroupe(IMPL[k]+' · '+l.length,`${vus}/${l.length} vues · ${sous[k]}`,`<div class=\"grid\">${l.map(n=>nRow(n,1)).join('')}</div>`):'';}).join('');}")
IMP_CSS = """.x-impline{display:flex;flex-wrap:wrap;gap:4px;align-items:center;width:100%;margin-top:10px;padding:9px 12px;border:0;border-radius:12px;background:rgba(255,255,255,.1);color:rgba(255,255,255,.86);font:inherit;font-size:12.5px;text-align:left;cursor:pointer}
.x-impline b{color:#fff}.x-impline span{margin-left:auto;font-size:16px}
.x-imp{display:inline-block;font-size:11px;font-weight:800;border-radius:999px;padding:1px 7px;margin-right:2px;vertical-align:1px}
.x-imp.e{background:color-mix(in srgb,#f59e0b 20%,transparent);color:#b45309}.x-imp.d{background:color-mix(in srgb,var(--muted) 16%,transparent);color:var(--muted)}
html.sombre .x-imp.e{color:#fbbf24}
.x-impw{display:block;margin-top:2px;font-size:12px}
"""
html = remplacer(html, "</style>\n", IMP_CSS + "</style>\n")

# ---------- 16. Séances enregistrées (09/12/2026) ----------
# Daniel enregistre ses cours et TD avec Recorder Plus (raccourcis « Début TD » / « Fin de td »). n8n reçoit l'audio
# (/webhook/td-audio), le fait transcrire par Groq Whisper, puis l'IA en tire résumé, ce que le prof dit en plus du cours,
# annonces, exos et où on s'est arrêté (table td_seances). Ici : sous-onglet de Réviser « 🎙️ Séances » (/webhook/seances).
# La matière d'une séance vient de l'emploi du temps gardé par l'Organisateur (cache.cours, même origine), sinon de l'IA.
SE_JS = r"""
/* ---------- Séances enregistrées : transcription et résumé des cours et TD enregistrés ---------- */
const SE_URL='https://n8n-production-bdf5.up.railway.app/webhook/seances';
const SE={liste:lsGet('mt2e:seances',null),charge:false,err:'',tout:false,ouvert:null,texte:{},suppr:null,t:0,poll:0};
const SE_ST={transcription:['⏳','Transcription…'],analyse:['🧠','Analyse…'],pret:['✅','Prête'],erreur:['⚠️','Erreur'],vide:['🔇','Rien entendu']};
function sePost(b){return fetch(SE_URL,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());}
async function seCharger(){if(SE.charge)return;SE.charge=true;
  try{const j=await sePost({action:'liste'});if(Array.isArray(j)){SE.liste=j;SE.err='';lsSet('mt2e:seances',j);}else if(!SE.liste)SE.liste=[];}
  catch(e){SE.err='Pas de réseau : voici la dernière liste connue.';if(!SE.liste)SE.liste=[];}
  SE.charge=false;SE.t=Date.now();if(route.v==='seances')render();
  clearTimeout(SE.poll);if((SE.liste||[]).some(s=>['transcription','analyse'].includes(s.statut))&&route.v==='seances')SE.poll=setTimeout(seCharger,20000);}
function seCours(s){try{const c=JSON.parse(localStorage.getItem('cache.cours')||'null');const items=(c&&c.items)||[];
    const d=new Date(s.debut||s.fin).getTime(),f=new Date(s.fin).getTime();let best=null,bo=0;
    items.forEach(x=>{const a=new Date(x.date_debut).getTime(),b=new Date(x.date_fin).getTime();const o=Math.min(b,f)-Math.max(a,d);if(o>bo){bo=o;best=x;}});return best;}catch(e){return null;}}
function seMatiere(s){const c=seCours(s);const ia=s.analyse||{};return{nom:s.matiere||(c&&c.titre)||ia.matiere_probable||'',type:(c&&c.type)||ia.type||''};}
function seDeLaMatiere(s){const m=seMatiere(s);const sj=ORG.sujet({matiere:m.nom,titre:(s.analyse&&s.analyse.matiere_probable)||''});return !!(sj&&sj.id===SUBJ.id);}
function seHeure(iso){const d=new Date(iso);return d.getHours()+'h'+String(d.getMinutes()).padStart(2,'0');}
function seDate(iso){return new Date(iso).toLocaleDateString('fr-FR',{weekday:'long',day:'numeric',month:'short'});}
function seDuree(sec){const m=Math.round((sec||0)/60);return m>=60?Math.floor(m/60)+' h '+String(m%60).padStart(2,'0'):m+' min';}
function seListe(titre,ic,l,cls){return l&&l.length?`<div class="x-se-bloc ${cls||''}"><b>${ic} ${titre}</b><ul>${l.map(x=>'<li>'+esc(x)+'</li>').join('')}</ul></div>`:'';}
function seCarte(s){const m=seMatiere(s);const a=s.analyse||{};const st=SE_ST[s.statut]||['•',s.statut||''];const ouvert=SE.ouvert===s.id;
  return `<section class="card x-se ${ouvert?'on':''}"><button class="x-se-tete" data-x="seOuvrir" data-id="${esc(s.id)}" aria-expanded="${ouvert}"><span class="x-se-ic">🎙️</span>
    <span class="x-se-t"><b>${esc(m.nom||'Séance enregistrée')}${m.type?' · '+esc(m.type):''}</b><small>${esc(seDate(s.debut||s.fin))} · ${s.debut?seHeure(s.debut)+'–':''}${seHeure(s.fin)}${s.duree?' · '+seDuree(s.duree):''}</small></span>
    <span class="chip ${s.statut==='pret'?'ok':s.statut==='erreur'?'warn':''}">${st[0]} ${st[1]}</span></button>
    ${ouvert?`<div class="x-se-corps">${s.statut==='erreur'?`<p class="small mut">${esc(s.erreur||'Un problème est survenu.')}</p>`:''}${['transcription','analyse'].includes(s.statut)?'<p class="small mut">Le texte et le résumé arrivent dans 1 à 3 minutes (un peu plus pour un long cours).</p>':''}
      ${a.resume?`<p>${esc(a.resume)}</p>`:''}
      ${a.ou_on_en_est?`<div class="x-okbox">📍 Arrêté à : <b>${esc(a.ou_on_en_est)}</b><br><button class="x-link" data-go="ouj">Noter où j’en suis →</button></div>`:''}
      ${seListe('À retenir pour le DS','⭐',a.a_retenir,'imp')}${seListe('Dit en plus du cours','💬',a.dit_en_plus,'plus')}${seListe('Annonces','📢',a.annonces,'ann')}${seListe('Exos','✏️',a.exos)}${seListe('Questions en classe','❓',a.questions)}
      ${(a.sujets||[]).length?`<div class="x-exos mt8">${a.sujets.map(x=>`<span class="chip">${esc(x)}</span>`).join('')}</div>`:''}
      <div class="btnrow mt12">${s.longueur?`<button class="btn ghost sm" style="flex:1" data-x="seTexte" data-id="${esc(s.id)}">${SE.texte[s.id]?'Masquer le texte':'📄 Texte complet'}</button>`:''}<button class="btn ghost sm" style="flex:1" data-x="seSuppr" data-id="${esc(s.id)}">${SE.suppr===s.id?'Confirmer la suppression':'🗑️ Supprimer'}</button></div>
      ${SE.texte[s.id]?`<div class="x-se-texte">${esc(SE.texte[s.id]).replace(/\n/g,'<br>')}</div>`:''}</div>`:''}</section>`;}
function seAide(){return `<details class="card x-se-aide" ${(SE.liste||[]).length?'':'open'}><summary><b>🎙️ Comment enregistrer une séance</b></summary><ol class="x-ess mt8">
  <li>Au début du cours, lance le raccourci <b>« Début TD »</b> : Recorder Plus enregistre, même iPhone verrouillé.</li>
  <li>À la fin, le raccourci <b>« Fin de td »</b> arrête l’enregistrement et envoie le fichier.</li>
  <li>1 à 3 minutes après, la séance apparaît ici : résumé, ce que le prof a dit en plus du cours, annonces, exos.</li></ol>
  <p class="small mut">Demande l’accord du prof avant d’enregistrer. La transcription (Groq Whisper) et le résumé restent gratuits.</p></details>`;}
function vSeances(){if(!SE.charge&&Date.now()-SE.t>15000)setTimeout(seCharger,0);
  const l=SE.liste||[];const mien=l.filter(seDeLaMatiere);const vue=SE.tout?l:mien;
  return `<div class="fade"><div class="eyebrow">Réviser</div><h2 class="disp">Séances enregistrées</h2>
  <p class="lead">Tes cours et TD enregistrés en classe, transcrits et résumés, avec ce que le prof a dit à l’oral et qui n’est pas dans le cours.</p>
  <div class="x-tri"><span>Voir</span><button class="${!SE.tout?'on':''}" data-x="seTout" data-v="0">📚 ${esc(SUBJ.court||SUBJ.titre)} · ${mien.length}</button><button class="${SE.tout?'on':''}" data-x="seTout" data-v="1">🗂️ Toutes · ${l.length}</button><button data-x="seMaj" aria-label="Actualiser">↻</button></div>
  ${SE.err?`<p class="small mut">${esc(SE.err)}</p>`:''}${SE.liste===null?'<p class="small mut">Chargement…</p>':''}
  ${vue.length?vue.map(seCarte).join(''):SE.liste===null?'':`<section class="card"><p class="small mut">${l.length?'Aucune séance de cette matière pour l’instant. Touche « Toutes » pour voir les autres.':'Aucune séance enregistrée pour l’instant.'}</p></section>`}
  ${seAide()}</div>`;}
XA.seOuvrir=d=>{SE.ouvert=SE.ouvert===d.id?null:d.id;SE.suppr=null;render();};
XA.seTout=d=>{SE.tout=d.v==='1';render();};
XA.seMaj=()=>{SE.t=0;seCharger();};
XA.seTexte=async d=>{if(SE.texte[d.id]){delete SE.texte[d.id];render();return;}
  try{const j=await sePost({action:'texte',id:d.id});SE.texte[d.id]=j.texte||'(texte vide)';}catch(e){toast('Pas de réseau');}render();};
XA.seSuppr=async d=>{if(SE.suppr!==d.id){SE.suppr=d.id;render();return;}
  try{await sePost({action:'supprimer',id:d.id});SE.liste=(SE.liste||[]).filter(s=>s.id!==d.id);lsSet('mt2e:seances',SE.liste);toast('Séance supprimée');}catch(e){toast('Pas de réseau');}
  SE.suppr=null;SE.ouvert=null;render();};
"""
i = html.index("/* exercice déroulé étape par étape")
html = html[:i] + SE_JS + html[i:]
html = remplacer(html, "const XREV_TOP=['ouj',", "const XREV_TOP=['ouj','seances',")
html = remplacer(html, "const XSUB=[['ouj','📍 Où j’en suis'],", "const XSUB=[['ouj','📍 Où j’en suis'],['seances','🎙️ Séances'],")
html = remplacer(html, "lib:vLib,ouj:vOuj,", "lib:vLib,ouj:vOuj,seances:vSeances,")
html = remplacer(html, "const tiles=[['ouj','📍','Où j’en suis','TD, exos et cours : dis où tu en es, quand tu veux'],",
  "const tiles=[['ouj','📍','Où j’en suis','TD, exos et cours : dis où tu en es, quand tu veux'],['seances','🎙️','Séances enregistrées','Tes cours et TD enregistrés : résumé et ce que le prof a dit en plus'],")
SE_CSS = """.x-se{padding:0;overflow:hidden;margin-bottom:10px}
.x-se-tete{display:flex;gap:10px;align-items:center;width:100%;padding:12px 14px;background:none;border:0;font:inherit;color:inherit;text-align:left;cursor:pointer}
.x-se-ic{flex:0 0 36px;height:36px;border-radius:11px;display:grid;place-items:center;font-size:18px;background:color-mix(in srgb,var(--accent) 14%,var(--card))}
.x-se-t{flex:1;min-width:0}.x-se-t b{display:block;font-size:14.5px;line-height:1.3}.x-se-t small{color:var(--muted);font-size:12px}
.x-se-tete .chip{flex:none;font-size:11px;white-space:nowrap}
.x-se-corps{padding:0 14px 14px;border-top:1px solid var(--line)}.x-se-corps>p{margin:10px 0;line-height:1.5}
.x-se-bloc{margin-top:10px}.x-se-bloc ul{margin:4px 0 0 18px;padding:0}.x-se-bloc li{margin:3px 0;font-size:14px;line-height:1.4}
.x-se-bloc.plus{background:color-mix(in srgb,var(--accent) 9%,transparent);border-radius:12px;padding:8px 10px}
.x-se-bloc.imp{background:color-mix(in srgb,#f59e0b 12%,transparent);border-radius:12px;padding:8px 10px}
.x-se-texte{margin-top:10px;max-height:50vh;overflow:auto;font-size:13.5px;line-height:1.55;padding:10px 12px;border-radius:12px;background:color-mix(in srgb,var(--muted) 9%,transparent)}
.x-se-aide summary{cursor:pointer;list-style:none}.x-se-aide summary::-webkit-details-marker{display:none}
"""
html = remplacer(html, "</style>\n", SE_CSS + "</style>\n")

# ---------- 17. Enregistrement adapté au cours (09/12/2026) ----------
# Règles de Daniel (clé prog:enregistrement, lues par n8n pour les notifications de début, pause et fin) : types de
# cours (TD, CM, TP, SAE), TP et SAE seulement à l'étage 1 (« 1/ » : A1/, D1/, F1/…), matières ou
# salles exclues, coupure des cours longs (limite de 25 Mo). Prochains enregistrements (aperçu n8n), parties d'un même
# cours regroupées, et « 📍 Noter » qui met l'avancement à jour d'après la séance.
html = remplacer(html, "function seMatiere(s){const c=seCours(s);const ia=s.analyse||{};return{nom:s.matiere||(c&&c.titre)||ia.matiere_probable||'',type:(c&&c.type)||ia.type||''};}",
  "function seMatiere(s){const ia=s.analyse||{};const k=ia.cours;const c=k?null:seCours(s);return{nom:seNom(s.matiere||(k&&k.titre)||(c&&c.titre)||ia.matiere_probable||''),type:(k&&k.type)||(c&&c.type)||ia.type||''};}")
html = remplacer(html, "ORG.imports(els);}catch(e){this.ok=false;}},",
  "ORG.imports(els);try{SE.regles=(els.find(e=>e&&e.cle==='prog:enregistrement')||{}).data||SE.regles||null;if(route.v==='seances')render();}catch(e2){}}catch(e){this.ok=false;}},")
html = remplacer(html, "${a.ou_on_en_est?`<div class=\"x-okbox\">📍 Arrêté à : <b>${esc(a.ou_on_en_est)}</b><br><button class=\"x-link\" data-go=\"ouj\">Noter où j’en suis →</button></div>`:''}",
  "${a.ou_on_en_est||a.td?`<div class=\"x-okbox\">📍 Arrêté à : <b>${esc(a.ou_on_en_est||('TD '+a.td+(a.exo?' · exo '+a.exo:'')))}</b><br>${a.td||a.cours_jusqua?`<button class=\"x-link\" data-x=\"seNoter\" data-id=\"${esc(s.id)}\">${SE.notees[s.id]?'✓ Noté dans ton avancement':'Noter dans mon avancement'+(a.td?' : TD '+a.td+(a.exo?' · exo '+a.exo:''):'')+' →'}</button>`:'<button class=\"x-link\" data-go=\"ouj\">Noter où j’en suis →</button>'}</div>`:''}")
html = remplacer(html, "  ${vue.length?vue.map(seCarte).join(''):SE.liste===null?",
  "  ${seAVenir()}${seReglesHTML()}\n  ${vue.length?seGroupes(vue).map(g=>g.length>1?`<div class=\"x-se-groupe\"><div class=\"eyebrow\">Même cours · ${g.length} parties</div>${g.map(seCarte).join('')}</div>`:seCarte(g[0])).join(''):SE.liste===null?")
i = html.index("function seAide(){")
j = html.index("function vSeances(){", i)
html = html[:i] + r"""function seAide(){return `<details class="card x-se-aide" ${(SE.liste||[]).length?'':'open'}><summary><b>🎙️ Comment ça marche</b></summary><ol class="x-ess mt8">
  <li>Au début de chaque cours à enregistrer (d’après ton emploi du temps et tes réglages), une notification arrive : touche-la, puis « Lancer l’enregistrement » (raccourci <b>Début TD</b>).</li>
  <li>À la pause des cours longs : « Envoyer et relancer » (raccourci <b>Coupure TD</b> = Fin de td puis Début TD), pour rester sous 25 Mo par fichier.</li>
  <li>À la fin : « Arrêter et envoyer » (raccourci <b>Fin de td</b>). 1 à 3 minutes après, la séance arrive ici, analysée selon le type de cours (CM, TD, TP, SAE).</li></ol>
  <p class="small mut">Demande l’accord du prof avant d’enregistrer. Transcription (Groq Whisper) et résumé gratuits.</p></details>`;}
""" + html[j:]
SE17_JS = r"""
/* ---------- Enregistrement adapté au cours : règles, prochains enregistrements, parties, avancement ---------- */
const SE_REG_DEF={actif:true,types:['TD','CM','TP','SAE'],sallesTP:['1/'],exclusMatieres:[],exclusSalles:[],maxMin:100};
SE.regles=null;SE.apercu=null;SE.apT=0;SE.notees=lsGet('mt2e:seances-notees',{});
function seRegles(){return Object.assign({},SE_REG_DEF,SE.regles||{});}
function seNom(t){return String(t||'').replace(/^MT-(A-)?[RS]\d+\.[A-Z]+\.\d+-/,'').trim();}
async function seApercu(){SE.apT=Date.now();try{const j=await sePost({action:'apercu'});if(Array.isArray(j)){SE.apercu=j;if(route.v==='seances')render();}}catch(e){}}
function seHm(iso){return seHeure(iso).replace(/h00$/,'h');}
function seAVenir(){if(Date.now()-SE.apT>60000)setTimeout(seApercu,0);const R=seRegles();
  const deb=(SE.apercu||[]).filter(e=>e.quoi==='debut').slice(0,8);const coup=(SE.apercu||[]).filter(e=>e.quoi==='coupure');
  return `<section class="card tight x-se-avenir"><div class="eyebrow">📅 Prochains enregistrements</div>
    ${!R.actif?'<p class="small mut mt8">Enregistrement en pause (réglages ci-dessous).</p>':SE.apercu===null?'<p class="small mut mt8">Chargement…</p>':deb.length?`<ul class="x-se-av">${deb.map(e=>{const c=coup.find(x=>x.titre===e.titre&&x.debut===e.debut);
      return `<li><b>${esc(seNom(e.titre))}</b> <span class="chip">${esc(e.genre)}</span><small>${esc(seDate(e.debut))} · ${seHm(e.debut)}–${seHm(e.fin)}${e.lieu?' · '+esc(e.lieu):''}${c?' · ✂️ coupure vers '+seHm(c.quand):''}</small></li>`;}).join('')}</ul>`:'<p class="small mut mt8">Aucun cours à enregistrer dans les 8 prochains jours.</p>'}</section>`;}
function seMatieresConnues(){const s=new Set();try{const c=JSON.parse(localStorage.getItem('cache.cours')||'null');((c&&c.items)||[]).forEach(x=>{if(x&&x.titre&&!/^divers$/i.test(x.titre))s.add(seNom(x.titre));});}catch(e){}
  (SE.apercu||[]).forEach(x=>s.add(seNom(x.titre)));seRegles().exclusMatieres.forEach(m=>s.add(m));return [...s].filter(Boolean).sort((a,b)=>a.localeCompare(b,'fr'));}
function seReglesHTML(){const R=seRegles();const T=[['TD','✏️ TD'],['CM','🎓 CM'],['TP','🧪 TP'],['SAE','🧩 SAE']];
  return `<details class="card x-se-reg" ${SE.regOuvert?'open':''}><summary data-x="seRegToggle"><b>⚙️ Quand enregistrer</b><small class="mut"> · ${R.actif?R.types.join(', '):'en pause'}</small></summary>
    <label class="x-se-ligne"><input type="checkbox" id="seActif" ${R.actif?'checked':''}> Me proposer d’enregistrer mes cours</label>
    <div class="eyebrow mt12">Types de cours</div><div class="x-exos mt8">${T.map(([k,l])=>`<label class="x-se-puce"><input type="checkbox" data-se-type="${k}" ${R.types.includes(k)?'checked':''}> ${l}</label>`).join('')}</div>
    <div class="eyebrow mt12">TP et SAE : seulement dans ces salles</div><input class="x-se-champ" id="seSalles" value="${esc(R.sallesTP.join(', '))}" placeholder="1/"><p class="small mut">« 1/ » = toutes les salles de l’étage 1 (A1/32, D1/30, F1/33…). Les TP du rez-de-chaussée (labos) ne sont pas proposés.</p>
    <div class="eyebrow mt12">Matières à ne pas enregistrer</div><div class="x-exos mt8">${seMatieresConnues().map(m=>`<label class="x-se-puce ${R.exclusMatieres.includes(m)?'off':''}"><input type="checkbox" data-se-excl="${esc(m)}" ${R.exclusMatieres.includes(m)?'checked':''}> ${esc(m)}</label>`).join('')||'<span class="small mut">Ouvre l’Agenda une fois pour charger ton emploi du temps.</span>'}</div>
    <div class="eyebrow mt12">Salles à ne pas enregistrer</div><input class="x-se-champ" id="seExSalles" value="${esc(R.exclusSalles.join(', '))}" placeholder="ex. F-H0/, A0/20">
    <div class="eyebrow mt12">Couper les cours de plus de</div><div class="x-se-ligne"><input class="x-se-champ x-se-min" id="seMax" type="number" min="40" max="200" value="${R.maxMin}"> min <small class="mut">(25 Mo ≈ 1 h 40 d’enregistrement)</small></div>
    <button class="btn primary block mt12" data-x="seRegSave">Enregistrer ces réglages</button></details>`;}
XA.seRegToggle=()=>{SE.regOuvert=!SE.regOuvert;render();};
XA.seRegSave=async()=>{const R=seRegles();const liste=id=>String((document.getElementById(id)||{}).value||'').split(/[,;]/).map(x=>x.trim()).filter(Boolean);
  const data={actif:!!(document.getElementById('seActif')||{}).checked,types:[...document.querySelectorAll('[data-se-type]')].filter(e=>e.checked).map(e=>e.dataset.seType),
    sallesTP:liste('seSalles'),exclusMatieres:[...document.querySelectorAll('[data-se-excl]')].filter(e=>e.checked).map(e=>e.dataset.seExcl),exclusSalles:liste('seExSalles'),
    maxMin:Math.max(40,Math.min(200,+((document.getElementById('seMax')||{}).value)||R.maxMin)),updatedAt:Date.now()};
  try{await DBS.post({action:'ecrire',cle:'prog:enregistrement',data});SE.regles=data;SE.regOuvert=false;SE.apercu=null;toast('Réglages enregistrés');seApercu();}catch(e){toast('Pas de réseau : réessaie');}render();};
document.addEventListener('change',e=>{const t=e.target;if(t&&t.dataset&&t.dataset.seExcl!=null){const l=t.closest('.x-se-puce');if(l)l.classList.toggle('off',t.checked);}});
function seGroupes(l){const out=[],by={};l.forEach(s=>{const c=s.analyse&&s.analyse.cours;const k=c&&c.id?c.id+'|'+String(c.debut||'').slice(0,10):null;
  if(k&&by[k]){by[k].push(s);}else{const g=[s];if(k)by[k]=g;out.push(g);}});out.forEach(g=>g.sort((a,b)=>String(a.debut||a.fin).localeCompare(String(b.debut||b.fin))));return out;}
XA.seNoter=async d=>{const s=(SE.liste||[]).find(x=>x.id===d.id);if(!s)return;const a=s.analyse||{};
  const su=seDeLaMatiere(s)?ORG.monSuivi():null;const nom=su?su.m.nom:((a.cours&&a.cours.nom)||seMatiere(s).nom||PK.court||SUBJ.titre);
  const dd={matiere:nom,cle:su?su.cle:undefined,td:a.td||undefined,jusqua:a.exo||0,cours:a.cours_jusqua||undefined,revoir:[]};
  let msg='';try{const O=window.parent!==window&&window.parent.Organisateur;if(O&&O.noterAvancement)msg=O.noterAvancement(dd);else msg=await ORG.noterEnLigne(dd);
    SE.notees[s.id]=1;lsSet('mt2e:seances-notees',SE.notees);toast(msg||'Avancement noté');}catch(e){toast('Impossible de noter : réessaie');}render();};
"""
i = html.index("/* exercice déroulé étape par étape")
html = html[:i] + SE17_JS + html[i:]
SE17_CSS = """.x-se-av{list-style:none;margin:8px 0 0;padding:0}.x-se-av li{padding:7px 0;border-top:1px solid var(--line);font-size:14px}.x-se-av li:first-child{border-top:0}
.x-se-av small{display:block;color:var(--muted);font-size:12px;margin-top:2px}.x-se-av .chip{font-size:10.5px;padding:1px 7px;margin-left:4px}
.x-se-reg summary{cursor:pointer;list-style:none}.x-se-reg summary::-webkit-details-marker{display:none}
.x-se-ligne{display:flex;align-items:center;gap:8px;margin-top:10px;font-size:14px}
.x-se-puce{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:5px 10px;font-size:13px;cursor:pointer;background:var(--card)}
.x-se-puce.off{text-decoration:line-through;opacity:.6}
.x-se-champ{width:100%;box-sizing:border-box;margin-top:6px;padding:9px 11px;border:1px solid var(--line);border-radius:12px;font:inherit;font-size:14px;background:var(--card);color:var(--ink)}
.x-se-min{width:90px;margin-top:0}
.x-se-groupe{border-left:3px solid var(--accent);padding-left:8px;margin-bottom:10px}.x-se-groupe>.eyebrow{margin:4px 0 6px}
"""
html = remplacer(html, "</style>\n", SE17_CSS + "</style>\n")

# ---------- 18. Calculs d'exercice bien affichés (10/12/2026) ----------
# Demande de Daniel : les calculs des corrigés ne doivent plus être une simple ligne de texte. Chaque ligne de calcul
# devient une ligne de formule : fractions empilées (pour « a / b » avec espaces), signes = alignés, résultat encadré.
# Une ligne qui contient $…$ ou $$…$$ est rendue en TeX (KaTeX chargé à la demande). Dans tout le texte des révisions
# (leçons, résumés, QCM, méthodes), une formule écrite « h = Nu·λ/D » est aussi affichée en formule (xfTexte dans md). Vaut pour tous les modules,
# y compris les modules importés (Convection : EXERCICES[].etapes[].calc).
XC_JS = r"""/* calculs d'exercice bien affichés (10/12/2026) */
function xcProt(s,box){return s.replace(/\$\$[\s\S]+?\$\$|\$[^$]+?\$|<math[\s\S]*?<\/math>|<su[pb]>[\s\S]*?<\/su[pb]>|<[^>]+>/g,m=>{box.push(m);return '\u0001'+(box.length-1)+'\u0002';});}
function xcRest(s,box){return s.replace(/\u0001(\d+)\u0002/g,(_,k)=>box[+k]);}
function xcTop(s,re){const out=[];let d=0,cur='';for(let i=0;i<s.length;i++){const c=s[i];if(c==='('||c==='[')d++;else if((c===')'||c===']')&&d>0)d--;
  if(!d){const m=s.slice(i).match(re);if(m&&m.index===0){out.push(cur,m[0]);cur='';i+=m[0].length-1;continue;}}cur+=c;}out.push(cur);return out;}
function xcNu(t){t=t.trim();if(/^\(.*\)$/.test(t)&&xcTop(t.slice(1,-1),/^[()]/).length===1)t=t.slice(1,-1).trim();return t;}
function xcSeg(t,box){const p=xcTop(t,/^ \/ /);const f=x=>md(xcRest(x.trim(),box));
  if(p.length===3&&p[0].trim()&&p[2].trim())return '<span class="xc-fr"><span class="xc-n">'+f(xcNu(p[0]))+'</span><span class="xc-d">'+f(xcNu(p[2]))+'</span></span>';return xfFrac(t.trim(),x=>md(xcRest(x,box)));}
function xcLigne(l){const box=[];let t=xcProt(l,box).trim();if(!t)return '';
  if(/^\s*<b>\s*→/.test(l)){const inner=l.replace(/^\s*<b>\s*→?\s*/,'').replace(/<\/b>\s*$/,'');return '<div class="xc-l xc-res"><span class="xc-fl">→</span>'+xcLigne(inner).replace(/^<div class="xc-l">|<\/div>$/g,'')+'</div>';}
  const parts=xcTop(t,/^\s*(=|≈|≃|⇒)\s*/);let h='';parts.forEach((x,k)=>{h+=k%2?'<span class="xc-op">'+x.trim()+'</span>':'<span class="xc-t">'+xcSeg(x,box)+'</span>';});return '<div class="xc-l">'+h+'</div>';}
function calcHTML(s){s=String(s==null?'':s);if(/\$/.test(s)&&!window.katex&&!KXF)loadKatex().then(()=>render(),()=>{});
  return '<div class="xc">'+s.split(/<br\s*\/?>|\n/).map(l=>/\$/.test(l)&&window.katex?'<div class="xc-l xc-tex">'+rich(l)+'</div>':xcLigne(l)).join('')+'</div>';}/* formules dans le texte (10/12/2026) : « h = Nu·λ/D » est affiché comme une formule (police maths, fractions empilées) */
const XF_L='A-Za-zΑ-Ωα-ω';
const XF_SYM='(?:Δ?['+XF_L+'][a-zα-ω₀-₉]{0,3})';
const XF_TOK='(?:[0-9'+XF_L+'₀-₉⁰-⁹²³⁻⁺′\'∞]|\u0001\\d+\u0002|[(),.\\[\\]])';
const XF_UNIT='(?:\\s(?:[kMmµc]?(?:W|m|s|K|J|Pa|N|g|L|h|°C|kg)(?:[²³⁰-⁹⁻]+)?(?:[·/][a-zA-Z°]+[²³⁰-⁹⁻]*)*)(?![A-Za-z]))';
const XF_RHS='(?:'+XF_TOK+'+(?:(?:\\s?[=≈×·+−\\-/]\\s?|\\s(?=\\d{3}\\b))'+XF_TOK+'+)*'+XF_UNIT+'?)';
const XF_RE=new RegExp('(^|[\\s(:«;])('+XF_SYM+'(?:\u0001\\d+\u0002)*\\s?(?:=|≈)\\s?'+XF_RHS+'(?:\\s?(?:=|≈)\\s?'+XF_RHS+')*)','g');
function xfFrac(seg,f){if(/ \/ /.test(seg)){const p=xcTop(seg,/^ \/ /);if(p.length===3&&p[0].trim()&&p[2].trim())return '<span class="xc-fr"><span class="xc-n">'+f(xcNu(p[0]))+'</span><span class="xc-d">'+f(xcNu(p[2]))+'</span></span>';return f(seg);}
  const p=xcTop(seg,/^\//);if(p.length!==3)return f(seg);const L=p[0],R=p[2];let lm=L.match(/(\S+)$/);if(/\)$/.test(L)){let d=0,k=L.length-1;for(;k>=0;k--){if(L[k]===')')d++;else if(L[k]==='('&&!--d)break;}if(k>=0){const w=L.slice(0,k).match(/(\S*)$/);lm=[0,w[1]+L.slice(k)];}}const rm=R.match(/^(\([^()]*\)|\S+)/);if(!lm||!rm)return f(seg);
  const avant=L.slice(0,L.length-lm[1].length);if(/[\d⁰-⁹²³]\s$/.test(avant)||/^\d/.test(rm[1])&&/[a-zA-Z]$/.test(lm[1])&&/\d\s*$/.test(avant))return f(seg);
  return f(avant)+'<span class="xc-fr"><span class="xc-n">'+f(xcNu(lm[1]))+'</span><span class="xc-d">'+f(xcNu(rm[1]))+'</span></span>'+f(R.slice(rm[1].length));}
function xfForm(F,box){const f=x=>xcRest(x,box);const parts=xcTop(F,/^\s?(=|≈)\s?/);let h='';parts.forEach((x,k)=>{h+=k%2?' <span class="xc-op">'+x.trim()+'</span> ':xfFrac(x.trim(),f);});return '<span class="xf">'+h+'</span>';}
function xfTexte(s){s=String(s==null?'':s);if(!/[=≈]/.test(s))return s;const box=[];
  const t=s.replace(/<math[\s\S]*?<\/math>|<su[pb]>[\s\S]*?<\/su[pb]>|<[^>]+>/g,m=>{box.push(m);return /^<su[pb]>/.test(m)?'\u0001'+(box.length-1)+'\u0002':'\u0003'+(box.length-1)+'\u0004';});
  return t.replace(XF_RE,(m,a,F)=>{let q='';const n=c=>(F.match(new RegExp('\\'+c,'g'))||[]).length;while(/[.,;:]$/.test(F)||(/\)$/.test(F)&&n(')')>n('('))){q=F.slice(-1)+q;F=F.slice(0,-1);}return a+xfForm(F,box)+q;}).replace(/\u0003(\d+)\u0004/g,(_,k)=>box[+k]).replace(/\u0001(\d+)\u0002/g,(_,k)=>box[+k]);}
/* toute la partie révision : les formules écrites dans le texte passent par le même rendu */
md=(function(m0){return function(x){return xfTexte(m0(x));};})(md);
"""
i = html.index("/* exercice déroulé étape par étape")
html = html[:i] + XC_JS + html[i:]
html = remplacer(html, '${st.calc?`<div class="exo-calc">${md(st.calc)}</div>`:\'\'}', '${st.calc?`<div class="exo-calc">${calcHTML(st.calc)}</div>`:\'\'}')
html = remplacer(html, '${s.calc?`<div class="exo-calc">${md(s.calc)}</div>`:\'\'}', '${s.calc?`<div class="exo-calc">${calcHTML(s.calc)}</div>`:\'\'}')
XC_CSS = """.xc{line-height:1.35}.xc-l{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;padding:7px 0;border-top:1px dashed var(--line)}.xc-l:first-child{border-top:0}
.xc-op{font-weight:700;color:var(--accent)}.xc-t{display:inline}.xc-t sup,.xf sup{font-size:.72em;vertical-align:super;line-height:0}
.xc-fr{display:inline-flex;flex-direction:column;align-items:stretch;text-align:center;vertical-align:middle;margin:0 2px}
.xc-n{border-bottom:1.6px solid currentColor;padding:0 6px 2px}.xc-d{padding:2px 6px 0}
.xc-res{margin-top:6px;padding:8px 10px;border:0;border-radius:10px;background:var(--green-bg);color:var(--green);font-weight:700}
.xc-fl{font-weight:800;margin-right:2px}.xc-tex{overflow-x:auto}
.xf{font-family:"Cambria Math","STIX Two Math","Times New Roman",serif;font-size:1.06em;white-space:nowrap;display:inline}
.xf .xc-op{margin:0 3px}.xf .xc-fr{font-size:.84em;margin:0 2px}.xf .xc-n{padding:0 3px 1px;border-bottom-width:1.3px}.xf .xc-d{padding:1px 3px 0}
"""
html = remplacer(html, "</style>\n", XC_CSS + "</style>\n")

# ---------- 19. Copie du Bureau qui se met à jour toute seule (10/12/2026) ----------
# « Reviser le DS.html » sur le Bureau : ouvert depuis le PC (file:), il ouvre la version en ligne si internet marche.
BUREAU_JS = r"""<script>/* Copie du Bureau (10/12/2026) : si internet marche, on ouvre la version en ligne, toujours à jour. Sinon, cette copie sert de secours,
   avec un bandeau pour ouvrir la version en ligne à la main. « ?local » pour rester ici. */
(function(){if(location.protocol!=='file:'||/[?&]local\b/.test(location.search))return;var u='https://organisateur-app-chantier.vercel.app/cours/';var fini=false;
function bandeau(pourquoi){if(fini)return;fini=true;var go=function(){var b=document.createElement('a');b.href=u;b.textContent='📴 Copie du Bureau (secours) · Ouvrir la version à jour ↗';b.title=pourquoi;
  b.style.cssText='position:fixed;left:50%;transform:translateX(-50%);top:6px;z-index:99999;background:#4f46e5;color:#fff;font:600 13px system-ui,sans-serif;padding:7px 14px;border-radius:999px;text-decoration:none;box-shadow:0 4px 14px rgba(0,0,0,.3)';document.body.appendChild(b);};
  if(document.body)go();else document.addEventListener('DOMContentLoaded',go);}
var c=window.AbortController?new AbortController():null;var t=setTimeout(function(){c&&c.abort();bandeau('test réseau : trop lent');},8000);
fetch('https://organisateur-app-chantier.vercel.app/favicon.svg?'+Date.now(),{mode:'no-cors',cache:'no-store',signal:c?c.signal:undefined}).then(function(){clearTimeout(t);fini=true;location.replace(u);}).catch(function(e){clearTimeout(t);bandeau('test réseau : '+(e&&e.message||'erreur'));});})();</script>
"""
html = html.replace("<head>", "<head>\n" + BUREAU_JS, 1)

dest.write_text(html, encoding='utf-8')
print(f'{dest} : {len(html.encode())} octets')
