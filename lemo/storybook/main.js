// Entry: ?content=<json> (default content.json). The page size is the render size (--size WxH).
const cv = document.createElement('canvas');
cv.id = 'gl'; cv.width = innerWidth; cv.height = innerHeight; document.body.appendChild(cv);
const Q = new URLSearchParams(location.search);
const data = await (await fetch(Q.get('content') || 'content.json')).json();
await Promise.all(['400 40px "Patrick Hand"', '700 40px Gaegu'].map(f => document.fonts.load(f)));
const { makeComp } = await import('./gl.js');
const { BOIL } = await import('./crayon.js');
const B = await import('./book.js');
const comp = makeComp(cv);
B.init(data);
window.DUR = data.dur;
window.render = t => { BOIL.step = Math.floor(t * 12 + 1e-6); B.frame(comp, t); };
window.READY = true;
