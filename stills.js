const { chromium } = require('playwright'); const fs=require('fs'), path=require('path');
(async()=>{const [specPath,outDir,...ts]=process.argv.slice(2);
const spec=JSON.parse(fs.readFileSync(specPath)); const timing=JSON.parse(fs.readFileSync(path.join(outDir,'timing.json')));
const icon='data:image/png;base64,'+fs.readFileSync((spec.iconPath ? path.resolve(spec.iconPath) : path.join(__dirname,'assets/icons',spec.icon))).toString('base64');
const images = (spec.images || []).map(f => 'data:image/' + (/\.png$/i.test(f) ? 'png' : 'jpeg') + ';base64,' + fs.readFileSync(path.resolve(f)).toString('base64'));
const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1080,height:1920}});
await p.addInitScript(([s,t,i,im])=>{window.__SPEC=s;window.__TIMING=t;window.__ICON=i;window.__IMAGES=im},[spec,timing,icon,images]);
await p.goto('file://'+path.join(__dirname,'template.html')); await p.waitForFunction(()=>window.__ready);
for(const t of ts){await p.evaluate(t=>renderFrame(t),+t); await p.screenshot({path:path.join(outDir,`still-${t}.png`)});}
await b.close();})();
