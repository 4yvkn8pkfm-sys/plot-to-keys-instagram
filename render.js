// Renders Plot to Keys Instagram posts (1080x1350) from posts.json
// Usage: node render.js posts.json outdir [id...]
const {chromium}=require('playwright');const fs=require('fs');const path=require('path');
const [,,src,out,...only]=process.argv;
const posts=JSON.parse(fs.readFileSync(src,'utf8'));
fs.mkdirSync(out,{recursive:true});

const LOGO=(fill,ink)=>`<svg viewBox="14 4 72 92" width="54" height="69"><path d="M50 6 C68 6 82 20 82 38 C82 60 50 94 50 94 C50 94 18 60 18 38 C18 20 32 6 50 6 Z" fill="${fill}"/><circle cx="50" cy="34" r="12" fill="none" stroke="${ink}" stroke-width="7"/><path d="M46.5 45 H53.5 V74 L50 79 L46.5 74 Z" fill="${ink}"/><rect x="53" y="58" width="8" height="5" fill="${ink}"/><rect x="53" y="66" width="6" height="5" fill="${ink}"/></svg>`;
const HOUSE=(c1,c2,c3)=>`<svg viewBox="0 0 400 220" width="100%" height="100%" preserveAspectRatio="xMidYMax meet"><path d="M0 200 Q100 170 200 185 T400 175 V220 H0Z" fill="${c3}"/><path d="M120 120 L200 60 L280 120 V200 H120Z" fill="${c1==='#1f5fa6'?'#ffffff':'#ffffff'}" stroke="${c1}" stroke-width="5"/><path d="M105 125 L200 52 L295 125" fill="none" stroke="${c1}" stroke-width="14" stroke-linejoin="round" stroke-linecap="round"/><rect x="185" y="150" width="30" height="50" rx="3" fill="${c2}"/><rect x="140" y="135" width="30" height="26" rx="3" fill="#9fc3d6"/><rect x="230" y="135" width="30" height="26" rx="3" fill="#9fc3d6"/><path d="M310 200 V70 M310 70 H370 M362 70 V96" stroke="${c2}" stroke-width="6" fill="none" stroke-linecap="round"/><circle cx="340" cy="40" r="20" fill="#9cc4ef"/></svg>`;

const FONTDIR=path.join(__dirname,'fonts');
const FONTS=`@font-face{font-family:"Archivo Black";src:url("file://${FONTDIR}/ArchivoBlack-Regular.ttf")}@font-face{font-family:"DM Sans";src:url("file://${FONTDIR}/DMSans.ttf");font-weight:100 1000}`;
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
const md=s=>esc(s).replace(/\*\*(.+?)\*\*/g,'<b>$1</b>');

function page(p){
  const dark=(p.theme==='teal'||p.theme==='blue');
  const bg=dark?'#1f5fa6':(p.theme==='orange'?'#dbe9fb':'#ffffff');
  const ink=dark?'#ffffff':'#14243b';
  const head=dark?'#ffffff':'#1f5fa6';
  const muted=dark?'rgba(255,255,255,.82)':'#4a5568';
  const tagBg=dark?'#4a90e2':'#1f5fa6';
  let body='';
  if(p.layout==='list'){
    body=`<ol class="list">${p.items.map((t,i)=>`<li><span class="n">${i+1}</span><span>${md(t)}</span></li>`).join('')}</ol>`;
  }else if(p.layout==='big'){
    body=`<div class="big">${md(p.big)}</div><p class="sub">${md(p.text||'')}</p>`;
  }else{
    body=`<p class="sub">${md(p.text||'')}</p>`;
  }
  return `<!doctype html><html><head><meta charset="utf-8"><style>${FONTS}
  *{box-sizing:border-box;margin:0}
  body{width:1080px;height:1350px;background:${bg};color:${ink};font-family:"DM Sans",Inter,sans-serif;overflow:hidden;position:relative}
  .wrap{position:absolute;inset:0;padding:96px 88px 0;display:flex;flex-direction:column;gap:40px}
  .tag{align-self:flex-start;background:${tagBg};color:#fff;font:700 30px/1 "DM Sans";letter-spacing:.12em;text-transform:uppercase;padding:16px 26px;border-radius:999px}
  h1{font-family:"Archivo Black",Inter,sans-serif;font-weight:400;font-size:${p.hsize||92}px;line-height:1.04;letter-spacing:-.015em;color:${head}}
  h1 em{font-style:normal;color:${dark?'#dbe9fb':'#4a90e2'}}
  .sub{font-size:44px;line-height:1.38;color:${muted};max-width:900px}
  .sub b,.list b{color:${ink};font-weight:700}
  .big{font-family:"Archivo Black";font-size:190px;white-space:nowrap;line-height:.95;color:${dark?'#dbe9fb':'#4a90e2'};letter-spacing:-.03em}
  .list{list-style:none;padding:0;display:flex;flex-direction:column;gap:22px}
  .list li{display:flex;gap:26px;align-items:center;font-size:44px;line-height:1.2;color:${ink}}
  .list .n{flex:none;width:68px;height:68px;border-radius:50%;background:${dark?'#dbe9fb':'#1f5fa6'};color:${dark?'#1f5fa6':'#fff'};font:700 34px/68px "DM Sans";text-align:center}
  .scene{position:absolute;left:0;right:0;bottom:150px;height:330px;opacity:${p.scene===false?0:1}}
  .foot{position:absolute;left:0;right:0;bottom:0;height:150px;padding:0 88px;display:flex;align-items:center;gap:22px;background:${dark?'#184c88':'#1f5fa6'};color:#fff}
  .foot .name{font-family:"Archivo Black";font-size:44px}.foot .name span{color:#dbe9fb}
  .foot .cta{margin-left:auto;font:700 30px "DM Sans";opacity:.95;text-align:right;line-height:1.25}
  </style></head><body><div class="wrap">
  ${p.tag?`<div class="tag">${esc(p.tag)}</div>`:''}
  <h1>${md(p.headline).replace(/_(.+?)_/g,'<em>$1</em>')}</h1>
  ${body}
  </div>
  ${p.scene===false?'':`<div class="scene">${HOUSE(dark?'#dbe9fb':'#1f5fa6',dark?'#184c88':'#1f5fa6',dark?'#3f7cc4':'#dbe9fb')}</div>`}
  <div class="foot">${LOGO('#ffffff','#1f5fa6')}<div class="name">Plot to <span>Keys</span></div><div class="cta">${esc(p.cta||'Free on the App Store')}</div></div>
  </body></html>`;
}

(async()=>{
  const b=await chromium.launch();const pg=await b.newPage({viewport:{width:1080,height:1350}});
  for(const p of posts){
    if(only.length&&!only.includes(p.id))continue;
    if(!only.length&&process.env.SKIP_EXISTING&&fs.existsSync(path.join(out,p.id+'.png')))continue;
    fs.writeFileSync(path.join(__dirname,'.render.html'),page(p));await pg.goto('file://'+path.join(__dirname,'.render.html'));await pg.evaluate(()=>document.fonts.ready);await pg.waitForTimeout(150);
    const f=path.join(out,p.id+'.png');await pg.screenshot({path:f});
    console.log('ok',f);
  }
  await b.close();
})();
