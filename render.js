// Render a Short: node render.js specs/x.json out/x  (needs out/x/timing.json + mix.wav from audio.py)
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

(async () => {
  const [specPath, outDir] = process.argv.slice(2);
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const timing = JSON.parse(fs.readFileSync(path.join(outDir, 'timing.json'), 'utf8'));
  const icon = 'data:image/png;base64,' + fs.readFileSync((spec.iconPath ? path.resolve(spec.iconPath) : path.join(__dirname, 'assets/icons', spec.icon))).toString('base64');
  const images = (spec.images || []).map(f => 'data:image/' + (/\.png$/i.test(f) ? 'png' : 'jpeg') + ';base64,' + fs.readFileSync(path.resolve(f)).toString('base64'));
const FPS = 30, W = 1080, H = 1920;
  const frames = Math.ceil(timing.duration * FPS);

  const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.addInitScript(([s, t, i, im]) => { window.__SPEC = s; window.__TIMING = t; window.__ICON = i; window.__IMAGES = im; }, [spec, timing, icon, images]);
  await page.goto('file://' + path.join(__dirname, 'template.html'));
  await page.waitForFunction(() => window.__ready === true);
  await page.evaluate(() => document.fonts.ready);

  const outFile = path.join(outDir, 'video.mp4');
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-i', path.join(outDir, 'mix.wav'),
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', String(FPS),
    '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', outFile], { stdio: ['pipe', 'inherit', 'inherit'] });

  const t0 = Date.now();
  for (let f = 0; f < frames; f++) {
    await page.evaluate((t) => window.renderFrame(t), f / FPS);
    const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if (f % 150 === 0) console.log(`frame ${f}/${frames} (${((Date.now() - t0) / 1000).toFixed(0)}s)`);
  }
  ff.stdin.end();
  await new Promise((res, rej) => ff.on('close', c => c === 0 ? res() : rej(new Error('ffmpeg ' + c))));
  await browser.close();
  console.log('video ok:', outFile, `${timing.duration}s`);
})().catch(e => { console.error(e); process.exit(1); });
