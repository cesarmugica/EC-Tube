// EC-Tube 6.4.0 🎞 Crear IO-Short (Intro / Outro corto): tu logo con animación, un texto y un sonido.
// draw() dibuja un instante t; la vista previa la llama en vivo y «Crear video» cuadro por cuadro (30 por segundo),
// así el video sale idéntico a lo que ves. Usa $, t, tf, api, esc, fmt2, parseTime, Fx, Edit, showTab y ECFX de la página.
(function () {
  'use strict';
  const STYLES = {
    chisme:   {icon: '💅', name: 'Chismes', bg: ['#ff2d87', '#4a0f6e'], text: '#ffffff', accent: '#ffd1ea', font: 'Arial Black', logo: 'pop', textAnim: 'letters', glow: '#ff2d87'},
    revista:  {icon: '📰', name: 'Revista', bg: ['#f7f2e8', '#e6dccb'], text: '#141414', accent: '#c8102e', font: 'Georgia', logo: 'flash', textAnim: 'slide', glow: ''},
    docu:     {icon: '🎞', name: 'Documental', bg: ['#2b2118', '#050403'], text: '#f3e9d2', accent: '#d9a441', font: 'Georgia', logo: 'fade', textAnim: 'fade', glow: 'rgba(0,0,0,.6)'},
    terror:   {icon: '👻', name: 'Terror', bg: ['#2a0303', '#000000'], text: '#ececec', accent: '#b30000', font: 'Courier New', logo: 'flicker', textAnim: 'glitch', glow: '#c00000'},
    noticias: {icon: '📺', name: 'Noticias', bg: ['#0c2f78', '#020a22'], text: '#ffffff', accent: '#e11d2a', font: 'Segoe UI Black', logo: 'camera', textAnim: 'slide', glow: 'rgba(0,0,0,.5)'},
    gamer:    {icon: '🎮', name: 'Gamer', bg: ['#170b34', '#05040d'], text: '#ffffff', accent: '#25f4ee', font: 'Impact', logo: 'glitch', textAnim: 'zoom', glow: '#25f4ee'},
    sencillo: {icon: '⚪', name: 'Sencillo', bg: ['#16181d', '#0b0c0f'], text: '#ffffff', accent: '#8569ff', font: 'Segoe UI', logo: 'deep', textAnim: 'up', glow: 'rgba(0,0,0,.5)'},
  };
  const LOGO_ANIMS = [['drop', '⬇ Cae desde arriba y rebota'], ['fade', '🌫 Aparece poco a poco'], ['deep', '🔭 Viene desde el fondo'], ['camera', '📷 Viene desde la cámara'],
    ['slide', '➡ Entra desde un lado'], ['spin', '🌀 Gira y aparece'], ['pop', '💥 Brinca (elástico)'], ['flash', '📸 Flash de cámara'],
    ['reveal', '🪟 Se descubre de lado a lado'], ['glitch', '📺 Con falla de señal'], ['flicker', '💡 Parpadea como foco']];
  const TEXT_ANIMS = [['up', '⬆ Sube suave'], ['fade', '🌫 Aparece poco a poco'], ['type', '⌨ Máquina de escribir'], ['letters', '🔤 Letra por letra'],
    ['slide', '➡ Entra de lado'], ['zoom', '🔍 De grande a normal'], ['glitch', '📺 Con falla de señal'], ['none', 'Sin animación']];
  const FONTS = ['Segoe UI', 'Segoe UI Black', 'Arial', 'Arial Black', 'Impact', 'Georgia', 'Times New Roman', 'Trebuchet MS', 'Verdana', 'Courier New', 'Comic Sans MS', 'Bahnschrift'];
  const FORMATS = {'16:9': [1920, 1080], '9:16': [1080, 1920], '1:1': [1080, 1080]};

  // ---------- utilidades ----------
  const cl = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const easeOutCubic = p => 1 - Math.pow(1 - p, 3);
  const easeInOut = p => p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
  const easeOutExpo = p => p >= 1 ? 1 : 1 - Math.pow(2, -10 * p);
  const easeOutBack = p => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2); };
  const easeOutElastic = p => p <= 0 ? 0 : p >= 1 ? 1 : Math.pow(2, -10 * p) * Math.sin((p * 10 - 0.75) * (2 * Math.PI) / 3) + 1;
  const easeOutBounce = p => { const n = 7.5625, d = 2.75; if (p < 1 / d) return n * p * p; if (p < 2 / d) return n * (p -= 1.5 / d) * p + 0.75; if (p < 2.5 / d) return n * (p -= 2.25 / d) * p + 0.9375; return n * (p -= 2.625 / d) * p + 0.984375; };
  const rnd = (a, b = 0) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); };  // al azar, pero siempre igual
  const mk = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, w); c.height = Math.max(1, h); return c; };

  // texturas que se hacen una vez: grano, niebla
  let GRAIN = null, FOG = null;
  function grain() {
    if (GRAIN) return GRAIN;
    const c = mk(256, 256), x = c.getContext('2d'), d = x.createImageData(256, 256);
    for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; }
    x.putImageData(d, 0, 0); return (GRAIN = c);
  }
  function fog() {
    if (FOG) return FOG;
    const c = mk(512, 512), x = c.getContext('2d');
    for (let i = 0; i < 70; i++) {
      const cx = rnd(i, 1) * 512, cy = rnd(i, 2) * 512, r = 60 + rnd(i, 3) * 150, g = x.createRadialGradient(cx, cy, 0, cx, cy, r);
      g.addColorStop(0, `rgba(255,255,255,${0.05 + rnd(i, 4) * 0.08})`); g.addColorStop(1, 'rgba(255,255,255,0)');
      x.fillStyle = g;
      for (const [ox, oy] of [[0, 0], [512, 0], [-512, 0], [0, 512], [0, -512]]) { x.save(); x.translate(ox, oy); x.fillRect(cx - r, cy - r, 2 * r, 2 * r); x.restore(); }
    }
    return (FOG = c);
  }

  // ---------- el logo: entrada ----------
  function logoState(anim, p, t, W, H, lw, lh, U) {
    const s = {dx: 0, dy: 0, s: 1, r: 0, a: 1, blur: 0, wipe: 1, glitch: 0, flash: 0, shadow: 0};
    const q = cl(p);
    switch (anim) {
      case 'drop': s.dy = -(1 - easeOutBounce(q)) * (H / 2 + lh); s.shadow = easeOutBounce(q); s.a = q > 0 ? 1 : 0; break;
      case 'fade': s.a = easeInOut(q); s.s = 0.94 + 0.06 * easeOutCubic(q); s.blur = (1 - q) * 14 * U; break;
      case 'deep': { const e = easeOutCubic(q); s.s = 0.04 + 0.96 * e; s.a = cl(q * 2.2); s.blur = (1 - e) * 10 * U; s.dy = (1 - e) * -40 * U; break; }
      case 'camera': { const e = easeOutExpo(q); s.s = 4.2 - 3.2 * e; s.a = cl(q * 3); s.blur = Math.pow(1 - e, 2) * 34 * U; break; }
      case 'slide': s.dx = -(1 - easeOutBack(q)) * (W / 2 + lw); s.blur = (1 - q) * 6 * U; s.a = q > 0 ? 1 : 0; break;
      case 'spin': s.r = (1 - easeOutBack(q)) * -Math.PI * 1.25; s.s = Math.max(0, easeOutBack(q)); s.a = cl(q * 3); break;
      case 'pop': s.s = Math.max(0, easeOutElastic(q)); s.a = cl(q * 5); break;
      case 'flash': s.a = q < 0.18 ? 0 : 1; s.flash = q < 0.18 ? q / 0.18 : Math.max(0, 1 - (q - 0.18) / 0.5); s.s = q < 0.18 ? 1.2 : 1.2 - 0.2 * easeOutCubic((q - 0.18) / 0.82); break;
      case 'reveal': s.wipe = easeInOut(q); break;
      case 'glitch': { const f = Math.floor(t * 30); s.a = q < 1 ? (rnd(f, 7) > 0.25 + 0.5 * (1 - q) ? 1 : 0.25) : 1; s.glitch = (1 - q); s.dx = (rnd(f, 9) - 0.5) * 60 * U * (1 - q); break; }
      case 'flicker': { const f = Math.floor(t * 20); s.a = q >= 1 ? 1 : (rnd(f, 3) < 0.25 + 0.7 * q ? 1 : 0.08); break; }
    }
    return s;
  }

  function drawLogo(ctx, A, st, cx, cy, lw, lh, U, style) {
    if (!A.logo || st.a <= 0 || st.s <= 0) return;
    ctx.save();
    ctx.translate(cx + st.dx, cy + st.dy);
    if (st.r) ctx.rotate(st.r);
    ctx.scale(st.s, st.s);
    ctx.globalAlpha = cl(st.a);
    if (st.blur > 0.3) ctx.filter = `blur(${st.blur.toFixed(1)}px)`;
    if (style.glow && style.glow.startsWith('#')) { ctx.shadowColor = style.glow; ctx.shadowBlur = 40 * U; }
    if (st.wipe < 1) { ctx.beginPath(); ctx.rect(-lw / 2, -lh / 2, lw * st.wipe, lh); ctx.clip(); }
    if (st.glitch > 0.02) {  // franjas corridas y colores separados
      const f = Math.floor(performance.now() / 1000 * 0) || 0, sl = 7, off = 26 * U * st.glitch;
      ctx.globalCompositeOperation = 'source-over';
      ctx.globalAlpha = cl(st.a) * 0.7; ctx.drawImage(A.red, -lw / 2 - off, -lh / 2, lw, lh); ctx.drawImage(A.cyan, -lw / 2 + off, -lh / 2, lw, lh);
      ctx.globalAlpha = cl(st.a);
      for (let i = 0; i < sl; i++) {
        const y0 = i / sl, sh = 1 / sl, dx = (rnd(i, A.frame) - 0.5) * 2 * off * 1.6;
        ctx.drawImage(A.logo, 0, y0 * A.logo.height, A.logo.width, sh * A.logo.height, -lw / 2 + dx, -lh / 2 + y0 * lh, lw, sh * lh);
      }
      void f;
    } else ctx.drawImage(A.logo, -lw / 2, -lh / 2, lw, lh);
    ctx.restore();
    if (st.wipe > 0.02 && st.wipe < 1) {  // el brillo que acompaña al barrido
      ctx.save(); ctx.globalCompositeOperation = 'lighter';
      const x = cx - lw / 2 + lw * st.wipe, g = ctx.createLinearGradient(x - 40 * U, 0, x + 10 * U, 0);
      g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(1, 'rgba(255,255,255,.55)');
      ctx.fillStyle = g; ctx.fillRect(x - 40 * U, cy - lh / 2, 50 * U, lh); ctx.restore();
    }
  }

  // ---------- el texto ----------
  function textFont(size, font, bold = true) { return `${bold ? '700 ' : ''}${Math.round(size)}px "${font}", "Segoe UI", Arial, sans-serif`; }
  function fitSize(ctx, text, size, font, maxW) {
    ctx.font = textFont(size, font); const w = ctx.measureText(text).width;
    return w > maxW ? size * maxW / w : size;
  }
  function drawText(ctx, text, anim, p, t, cx, cy, size, font, color, style, U, frame) {
    if (!text) return;
    const q = cl(p);
    if (q <= 0 && anim !== 'none') return;
    ctx.save();
    ctx.font = textFont(size, font); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillStyle = color;
    if (style.glow) { ctx.shadowColor = style.glow; ctx.shadowBlur = (style.glow.startsWith('#') ? 26 : 14) * U; ctx.shadowOffsetY = style.glow.startsWith('#') ? 0 : 3 * U; }
    const letters = [...text], total = ctx.measureText(text).width;
    const lettersAt = () => { let x = cx - total / 2; return letters.map(ch => { const w = ctx.measureText(ch).width, o = {ch, x: x + w / 2}; x += w; return o; }); };
    if (anim === 'none' || q >= 1 && anim !== 'type' && anim !== 'glitch') { ctx.fillText(text, cx, cy); ctx.restore(); return; }
    switch (anim) {
      case 'fade': ctx.globalAlpha = easeInOut(q); ctx.fillText(text, cx, cy + (1 - q) * 12 * U); break;
      case 'up': ctx.globalAlpha = cl(q * 1.6); ctx.fillText(text, cx, cy + (1 - easeOutCubic(q)) * 70 * U); break;
      case 'zoom': { const s = 1 + (1 - easeOutCubic(q)) * 1.6; ctx.globalAlpha = cl(q * 2); ctx.translate(cx, cy); ctx.scale(s, s); ctx.fillText(text, 0, 0); break; }
      case 'slide': {
        const e = easeOutExpo(q); ctx.globalAlpha = cl(q * 3); ctx.fillText(text, cx - (1 - e) * 900 * U, cy);
        ctx.shadowBlur = 0; ctx.fillStyle = style.accent; const bw = (total + 40 * U) * easeInOut(q);
        ctx.fillRect(cx - total / 2 - 20 * U, cy + size * 0.62, bw, Math.max(3, 6 * U)); break;
      }
      case 'type': {
        const n = Math.floor(q * letters.length + 0.0001), shown = letters.slice(0, n).join(''); ctx.textAlign = 'left';
        const x0 = cx - total / 2; ctx.fillText(shown, x0, cy);
        if (q < 1) { const w = ctx.measureText(shown).width; ctx.fillRect(x0 + w + 4 * U, cy - size * 0.42, Math.max(2, size * 0.07), size * 0.84); }
        break;
      }
      case 'letters': lettersAt().forEach((o, i) => {
        const d = 0.45, st = i / Math.max(1, letters.length) * (1 - d), lp = cl((q - st) / d); if (lp <= 0) return;
        ctx.save(); ctx.globalAlpha = cl(lp * 2); ctx.translate(o.x, cy - (1 - easeOutBack(lp)) * 90 * U); ctx.fillText(o.ch, 0, 0); ctx.restore();
      }); break;
      case 'glitch': {
        const f = frame, j = (1 - q);
        if (q < 1 && rnd(f, 21) < 0.2 * j + 0.05) { ctx.restore(); return; }
        const off = 14 * U * j * (0.4 + rnd(f, 5));
        ctx.globalAlpha = 0.75; ctx.shadowBlur = 0;
        ctx.fillStyle = 'rgba(255,0,60,.85)'; ctx.fillText(text, cx - off, cy);
        ctx.fillStyle = 'rgba(0,240,255,.85)'; ctx.fillText(text, cx + off, cy);
        ctx.globalAlpha = 1; ctx.fillStyle = color; if (style.glow) { ctx.shadowColor = style.glow; ctx.shadowBlur = 20 * U; }
        ctx.fillText(text, cx + (rnd(f, 8) - 0.5) * 10 * U * j, cy);
        break;
      }
    }
    ctx.restore();
  }

  // ---------- el fondo y los detalles de cada estilo ----------
  function drawBg(ctx, W, H, t, c, st, U, A) {
    const v = A && A.video;
    if (c.bg === 'video' && v && v.readyState >= 2 && v.videoWidth) {  // 🎬 tu video de fondo
      ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H);
      const r = v.videoWidth / v.videoHeight, R = W / H, cover = (c.video && c.video.fit) !== 'contain';
      let w = W, h = H; if (cover ? r > R : r < R) { h = H; w = H * r; } else { w = W; h = W / r; }
      ctx.drawImage(v, (W - w) / 2, (H - h) / 2, w, h);
      const dim = (c.video && c.video.dim != null ? c.video.dim : 25) / 100;
      if (dim > 0) { ctx.fillStyle = `rgba(0,0,0,${dim})`; ctx.fillRect(0, 0, W, H); }
      return;
    }
    const [b1, b2] = c.bg === 'solid' ? [c.bg1, c.bg1] : c.bg === 'gradient' ? [c.bg1, c.bg2] : st.bg;
    if (c.bg === 'gradient') { const g = ctx.createLinearGradient(0, 0, W, H); g.addColorStop(0, b1); g.addColorStop(1, b2); ctx.fillStyle = g; }
    else if (c.bg === 'solid') ctx.fillStyle = b1;
    else { const g = ctx.createRadialGradient(W / 2, H * 0.45, 0, W / 2, H * 0.45, Math.hypot(W, H) * 0.6); g.addColorStop(0, b1); g.addColorStop(1, b2); ctx.fillStyle = g; }
    ctx.fillRect(0, 0, W, H);
  }

  function drawBack(ctx, W, H, t, c, key, st, U) {
    if (!c.details) return;
    ctx.save();
    if (key === 'chisme') {  // rayos de luz girando
      ctx.globalCompositeOperation = 'lighter'; ctx.translate(W / 2, H * 0.45); ctx.rotate(t * 0.25);
      for (let i = 0; i < 12; i++) { ctx.rotate(Math.PI / 6); ctx.fillStyle = 'rgba(255,255,255,.045)'; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.hypot(W, H), -90 * U); ctx.lineTo(Math.hypot(W, H), 90 * U); ctx.fill(); }
    } else if (key === 'noticias') {  // un globo de líneas y rayos que barren
      ctx.globalCompositeOperation = 'lighter'; ctx.strokeStyle = 'rgba(120,180,255,.16)'; ctx.lineWidth = Math.max(1, 2 * U);
      const R = Math.min(W, H) * 0.42; ctx.translate(W / 2, H * 0.45);
      ctx.beginPath(); ctx.arc(0, 0, R, 0, Math.PI * 2); ctx.stroke();
      for (let i = 0; i < 8; i++) { const ph = (i / 8 + t * 0.06) % 1, rx = Math.abs(Math.cos(ph * Math.PI)) * R; ctx.beginPath(); ctx.ellipse(0, 0, Math.max(1, rx), R, 0, 0, Math.PI * 2); ctx.stroke(); }
      for (let i = 1; i < 6; i++) { const y = (i / 6 - 0.5) * 2 * R; ctx.beginPath(); ctx.ellipse(0, y, Math.sqrt(Math.max(0, R * R - y * y)), 12 * U, 0, 0, Math.PI * 2); ctx.stroke(); }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      const x = ((t * 0.5) % 1.4 - 0.2) * W, g = ctx.createLinearGradient(x - 200 * U, 0, x + 200 * U, 0);
      g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(0.5, 'rgba(255,255,255,.08)'); g.addColorStop(1, 'rgba(255,255,255,0)'); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    } else if (key === 'gamer') {  // piso de cuadrícula neón que avanza
      const hz = H * 0.62; ctx.strokeStyle = st.accent; ctx.globalAlpha = 0.55; ctx.lineWidth = Math.max(1, 2 * U); ctx.shadowColor = st.accent; ctx.shadowBlur = 12 * U;
      for (let i = -14; i <= 14; i++) { ctx.beginPath(); ctx.moveTo(W / 2 + i * 40 * U, hz); ctx.lineTo(W / 2 + i * 420 * U, H); ctx.stroke(); }
      for (let k = 0; k < 12; k++) { const z = ((k + (t * 1.2) % 1) / 12), y = hz + (H - hz) * z * z; ctx.globalAlpha = 0.55 * z; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
      ctx.globalAlpha = 1; const g = ctx.createLinearGradient(0, hz - 140 * U, 0, hz + 10 * U); g.addColorStop(0, 'rgba(255,0,200,0)'); g.addColorStop(1, 'rgba(255,0,200,.35)'); ctx.shadowBlur = 0; ctx.fillStyle = g; ctx.fillRect(0, hz - 140 * U, W, 150 * U);
    } else if (key === 'docu') {  // luz cálida que se pasea
      ctx.globalCompositeOperation = 'screen'; const x = W * (0.25 + 0.5 * Math.sin(t * 0.35)), y = H * (0.3 + 0.1 * Math.cos(t * 0.27)), g = ctx.createRadialGradient(x, y, 0, x, y, W * 0.5);
      g.addColorStop(0, 'rgba(255,150,60,.22)'); g.addColorStop(1, 'rgba(255,150,60,0)'); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    } else if (key === 'terror') {  // niebla roja que se arrastra
      const f = fog(), sc = Math.max(W, H) / 512 * 0.9, ox = (t * 40 * U);
      ctx.globalAlpha = 0.55; ctx.globalCompositeOperation = 'lighter';
      ctx.filter = 'brightness(.55) sepia(1) saturate(9) hue-rotate(-48deg)';
      const T = 512 * sc, oy = (t * 8 * U) % T;
      for (let y = -T - oy; y < H; y += T) for (let x = -T + ox % T; x < W; x += T) ctx.drawImage(f, x, y, T, T);
      ctx.filter = 'none';
    } else if (key === 'sencillo') {  // círculos de luz suaves (bokeh)
      ctx.globalCompositeOperation = 'lighter';
      for (let i = 0; i < 14; i++) { const x = rnd(i, 1) * W, y = ((rnd(i, 2) - t * 0.02 * (0.5 + rnd(i, 3))) % 1 + 1) % 1 * H, r = (30 + rnd(i, 4) * 90) * U, g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, `rgba(255,255,255,${0.04 + rnd(i, 5) * 0.05})`); g.addColorStop(1, 'rgba(255,255,255,0)'); ctx.fillStyle = g; ctx.fillRect(x - r, y - r, 2 * r, 2 * r); }
    }
    ctx.restore();
  }

  function star(ctx, x, y, r) { ctx.beginPath(); ctx.moveTo(x, y - r); ctx.quadraticCurveTo(x, y, x + r, y); ctx.quadraticCurveTo(x, y, x, y + r); ctx.quadraticCurveTo(x, y, x - r, y); ctx.quadraticCurveTo(x, y, x, y - r); ctx.fill(); }
  function heart(ctx, x, y, s) { ctx.beginPath(); ctx.moveTo(x, y + s * 0.35); ctx.bezierCurveTo(x - s, y - s * 0.3, x - s * 0.45, y - s, x, y - s * 0.45); ctx.bezierCurveTo(x + s * 0.45, y - s, x + s, y - s * 0.3, x, y + s * 0.35); ctx.fill(); }

  function drawFront(ctx, W, H, t, c, key, st, U, tIn, A) {
    ctx.save();
    if (c.details) {
      if (key === 'chisme') {
        ctx.fillStyle = '#fff';
        for (let i = 0; i < 34; i++) { const tw = Math.pow(Math.max(0, Math.sin(t * (2 + rnd(i, 1) * 3) + i)), 6); if (tw < 0.05) continue; ctx.globalAlpha = tw; star(ctx, rnd(i, 2) * W, rnd(i, 3) * H, (8 + rnd(i, 4) * 18) * U * (0.5 + tw)); }
        ctx.fillStyle = st.accent;
        for (let i = 0; i < 9; i++) { const y = H + 60 * U - ((t * (60 + rnd(i, 6) * 80) * U + rnd(i, 7) * H) % (H + 120 * U)); ctx.globalAlpha = 0.5; heart(ctx, rnd(i, 8) * W + Math.sin(t * 2 + i) * 20 * U, y, (16 + rnd(i, 9) * 20) * U); }
      } else if (key === 'revista') {  // marco fino y flashes de cámaras
        ctx.strokeStyle = st.accent; ctx.lineWidth = Math.max(2, 4 * U); const m = 36 * U, k = easeInOut(cl(t / 0.9));
        ctx.globalAlpha = 0.9; ctx.beginPath(); ctx.moveTo(m, m); ctx.lineTo(m + (W - 2 * m) * k, m); ctx.moveTo(W - m, H - m); ctx.lineTo(W - m - (W - 2 * m) * k, H - m); ctx.stroke();
        ctx.lineWidth = Math.max(1, 1.5 * U); ctx.globalAlpha = 0.5; ctx.strokeRect(m + 12 * U, m + 12 * U, W - 2 * m - 24 * U, H - 2 * m - 24 * U);
        ctx.globalCompositeOperation = 'lighter';
        for (let i = 0; i < 7; i++) { const at = 0.15 + rnd(i, 1) * 1.6, d = t - at; if (d < 0 || d > 0.18) continue; const a = 1 - d / 0.18, x = rnd(i, 2) * W, y = rnd(i, 3) * H, r = (120 + rnd(i, 4) * 160) * U, g = ctx.createRadialGradient(x, y, 0, x, y, r);
          g.addColorStop(0, `rgba(255,255,255,${0.9 * a})`); g.addColorStop(1, 'rgba(255,255,255,0)'); ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(x - r, y - r, 2 * r, 2 * r); }
      } else if (key === 'docu') {  // grano de película, motas y franjas negras arriba y abajo
        const gr = grain(), f = Math.floor(t * 24); ctx.globalAlpha = 0.09; ctx.globalCompositeOperation = 'overlay';
        const pat = ctx.createPattern(gr, 'repeat'); ctx.translate(rnd(f, 1) * 256, rnd(f, 2) * 256); ctx.fillStyle = pat; ctx.fillRect(-256, -256, W + 512, H + 512); ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 0.5; ctx.fillStyle = '#e9dfc8';
        for (let i = 0; i < 5; i++) if (rnd(f, i + 10) > 0.6) ctx.fillRect(rnd(f, i + 20) * W, rnd(f, i + 30) * H, 2 * U, (3 + rnd(f, i) * 12) * U);
        ctx.globalAlpha = 1; ctx.fillStyle = '#000'; const bar = W > H ? H * 0.09 : H * 0.05; ctx.fillRect(0, 0, W, bar); ctx.fillRect(0, H - bar, W, bar);
      } else if (key === 'terror') {  // parpadeo de luz y viñeta fuerte
        const f = Math.floor(t * 15); if (rnd(f, 3) > 0.9) { ctx.fillStyle = 'rgba(0,0,0,.55)'; ctx.fillRect(0, 0, W, H); }
      } else if (key === 'gamer') {  // líneas de pantalla
        ctx.globalAlpha = 0.12; ctx.fillStyle = '#000'; for (let y = 0; y < H; y += Math.max(3, 4 * U)) ctx.fillRect(0, y, W, Math.max(1, 1.5 * U));
      }
    }
    ctx.restore();
    // viñeta (más fuerte en terror y documental)
    const vg = key === 'terror' ? 0.85 : key === 'docu' ? 0.6 : key === 'revista' ? 0.12 : 0.35;
    if (c.details || key === 'terror') {
      const g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.3, W / 2, H / 2, Math.hypot(W, H) * 0.62);
      g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, `rgba(0,0,0,${vg})`); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    }
    // 👻 terror: la interferencia de EC-Tok cuando llega el logo
    if (key === 'terror' && c.details && A.fx) {
      const d = t - tIn * 0.85;
      if (d >= 0 && d < 0.6) { A.fx.renderAt('interferencia', d, 0.6, 75, 0.31); ctx.drawImage(A.fxCv, 0, 0, W, H); }
    }
  }

  // ---------- un instante t de la animación ----------
  function draw(ctx, W, H, t, c, A, hint) {
    const key = STYLES[c.style] ? c.style : 'sencillo', st = STYLES[key], U = Math.min(W, H) / 1080, dur = Math.max(1, c.dur);
    A.frame = Math.floor(t * 30);
    const tOut = c.out ? Math.min(0.8, dur * 0.2) : 0, outQ = tOut ? cl((t - (dur - tOut)) / tOut) : 0;
    const tIn = Math.min(1.5, dur * 0.4);
    ctx.save(); ctx.clearRect(0, 0, W, H);
    // documental: un acercamiento lento a todo el cuadro
    if (key === 'docu' && c.details) { const z = 1 + 0.04 * (t / dur); ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2); }
    drawBg(ctx, W, H, t, c, st, U, A);
    drawBack(ctx, W, H, t, c, key, st, U);
    const title = (c.title || '').trim(), sub = (c.sub || '').trim();
    const hasLogo = !!A.logo, base = Math.min(W, H) * (c.logoSize / 100);
    let lw = 0, lh = 0;
    if (hasLogo) { const r = A.logo.width / A.logo.height; if (r >= 1) { lw = base * Math.min(r, W / H > 1 ? 2.2 : 1.6); lh = lw / r; } else { lh = base; lw = lh * r; } }
    const tSize = fitSize(ctx, title, (W > H ? 92 : 104) * U * (hasLogo ? 1 : 1.35), c.font, W * 0.88), sSize = fitSize(ctx, sub, (W > H ? 46 : 54) * U, c.font, W * 0.86);
    const textH = (title ? tSize * 1.25 : 0) + (sub ? sSize * 1.4 : 0), gap = hasLogo && textH ? 44 * U : 0;
    const blockH = lh + gap + textH, top = H / 2 - blockH / 2;
    const lcx = W / 2, lcy = top + lh / 2;
    // el logo
    if (hasLogo) {
      const ls = logoState(c.logoAnim, t / tIn, t, W, H, lw, lh, U);
      const idle = key === 'chisme' || key === 'gamer' ? 1 + 0.015 * Math.sin(t * 2.4) : 1;
      ls.s *= idle;
      if (outQ > 0) { ls.a *= 1 - outQ; ls.s *= 1 + 0.25 * easeInOut(outQ); ls.blur += outQ * 12 * U; }
      if (ls.shadow > 0 && c.details) { ctx.save(); ctx.globalAlpha = 0.35 * ls.shadow; ctx.fillStyle = '#000'; ctx.beginPath(); ctx.ellipse(lcx, lcy + lh / 2 + 18 * U, lw * 0.42 * ls.shadow, 14 * U, 0, 0, Math.PI * 2); ctx.filter = `blur(${8 * U}px)`; ctx.fill(); ctx.restore(); }
      drawLogo(ctx, A, ls, lcx, lcy, lw, lh, U, st);
      if (ls.flash > 0) { ctx.save(); ctx.globalAlpha = ls.flash * 0.9; ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); ctx.restore(); }
      if (c.logoAnim === 'pop' && key === 'chisme' && t > tIn * 0.12 && t < tIn * 0.4) { ctx.save(); ctx.globalAlpha = 0.5 * (1 - (t - tIn * 0.12) / (tIn * 0.28)); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); ctx.restore(); }
    }
    // el texto
    const t0 = hasLogo ? tIn * 0.65 : 0.15, tl = 0.9;
    const pt = (t - t0) / tl, ps = (t - t0 - 0.3) / tl;
    ctx.save();
    if (outQ > 0) ctx.globalAlpha = 1 - outQ;
    let ty = top + lh + gap;
    if (title) { drawText(ctx, title, c.textAnim, pt, t, W / 2, ty + tSize * 0.62, tSize, c.font, c.color, st, U, A.frame); ty += tSize * 1.25; }
    if (sub) { const sa = c.textAnim === 'letters' || c.textAnim === 'type' ? 'type' : c.textAnim === 'slide' ? 'fade' : c.textAnim; drawText(ctx, sub, sa, ps, t, W / 2, ty + sSize * 0.7, sSize, c.font, c.color, {...st, glow: st.glow && !st.glow.startsWith('#') ? st.glow : ''}, U, A.frame); }
    ctx.restore();
    drawFront(ctx, W, H, t, c, key, st, U, tIn, A);
    if (!hasLogo && !title && !sub && hint) {
      ctx.fillStyle = 'rgba(255,255,255,.75)'; ctx.font = textFont(40 * U, 'Segoe UI', false); ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(hint, W / 2, H / 2);
    }
    // se va: a negro
    if (outQ > 0) { ctx.globalAlpha = easeInOut(outQ); ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); }
    ctx.restore();
  }

  // ---------- la pestaña ----------
  const DEF = {video: null, mode: 'intro', style: 'chisme', logoAnim: 'pop', textAnim: 'letters', title: '', sub: '', font: 'Arial Black', color: '#ffffff',
    bg: 'style', bg1: '#111317', bg2: '#8569ff', details: true, logoSize: 42, dur: 5, format: '16:9', out: false, sound: null};
  const IO = {
    c: {...DEF}, A: {video: null, logo: null, red: null, cyan: null, fx: null, fxCv: null, frame: 0}, ready: false, raf: 0, playing: false, t0: 0, T: 0, audio: new Audio(), busy: false,
    save() { try { localStorage.setItem('ectube-io', JSON.stringify(this.c)); } catch (_) {} },
    load() {
      try { const d = JSON.parse(localStorage.getItem('ectube-io') || 'null'); if (d && typeof d === 'object') this.c = {...DEF, ...d}; } catch (_) {}
      try { const u = localStorage.getItem('ectube-io-logo'); if (u) this.setLogo(u, false); } catch (_) {}
      if (this.c.video && this.c.video.path) this.loadVideo(this.c.video.path, false);
    },
    init() {
      if (!this.ready) {
        this.ready = true; this.load(); this.fill();
        try { const cv = mk(64, 64); const p = new ECFX.Player(cv); p.size = () => {}; if (p.ok) { this.A.fx = p; this.A.fxCv = cv; } } catch (_) {}
      }
      this.resize(); this.play();
    },
    leave() { this.stop(); this.audio.pause(); },
    fmt() { return FORMATS[this.c.format] || FORMATS['16:9']; },
    resize() {
      const [w, h] = this.fmt(), cv = $('#ioCanvas'), box = $('#ioScr');
      box.style.aspectRatio = `${w} / ${h}`; box.style.maxWidth = h > w ? '300px' : h === w ? '420px' : '100%';
      const s = Math.min(1, 960 / Math.max(w, h)); cv.width = Math.round(w * s); cv.height = Math.round(h * s);
      if (this.A.fxCv) { this.A.fxCv.width = cv.width; this.A.fxCv.height = cv.height; }
    },
    fill() {
      const c = this.c;
      $('#ioStyles').innerHTML = Object.entries(STYLES).map(([k, s]) => `<button type="button" class="secondary${c.style === k ? ' on' : ''}" data-style="${k}">${s.icon} ${esc(t(s.name))}</button>`).join('');
      $('#ioLogoAnim').innerHTML = LOGO_ANIMS.map(([k, n]) => `<option value="${k}"${c.logoAnim === k ? ' selected' : ''}>${esc(t(n))}</option>`).join('');
      $('#ioTextAnim').innerHTML = TEXT_ANIMS.map(([k, n]) => `<option value="${k}"${c.textAnim === k ? ' selected' : ''}>${esc(t(n))}</option>`).join('');
      $('#ioFont').innerHTML = FONTS.map(f => `<option value="${esc(f)}"${c.font === f ? ' selected' : ''} style="font-family:'${esc(f)}'">${esc(f)}</option>`).join('');
      document.querySelectorAll('input[name=ioMode]').forEach(r => { r.checked = r.value === c.mode; });
      $('#ioTitle').value = c.title; $('#ioSub').value = c.sub; $('#ioColor').value = c.color;
      $('#ioBg').value = c.bg; $('#ioBg1').value = c.bg1; $('#ioBg2').value = c.bg2; $('#ioBg1').hidden = c.bg === 'style' || c.bg === 'video'; $('#ioBg2').hidden = c.bg !== 'gradient';
      this.fillVideo();
      $('#ioDetails').checked = c.details; $('#ioLogoSize').value = c.logoSize; $('#ioLogoSizePct').textContent = c.logoSize + '%';
      $('#ioDur').value = c.dur; $('#ioFormat').value = c.format; $('#ioOut').checked = c.out;
      this.fillSound(); this.fillLogo();
    },
    fillVideo() {
      const c = this.c, v = c.video;
      $('#ioVidOpts').hidden = c.bg !== 'video';
      $('#ioVidName').textContent = v ? '🎬 ' + v.name : t('Sin video');
      const d = v || {start: 0, fit: 'cover', dim: 25, audio: true, volume: 1};
      $('#ioVidStart').value = fmt2(d.start || 0); $('#ioVidFit').value = d.fit || 'cover';
      $('#ioVidDim').value = d.dim ?? 25; $('#ioVidDimPct').textContent = (d.dim ?? 25) + '%';
      $('#ioVidAudio').checked = d.audio !== false; $('#ioVidVol').value = Math.round((d.volume ?? 1) * 100); $('#ioVidVolPct').textContent = Math.round((d.volume ?? 1) * 100) + '%';
      ['#ioVidStart', '#ioVidFit', '#ioVidDim', '#ioVidAudio', '#ioVidVol'].forEach(x => { $(x).disabled = !v; });
    },
    // 🎬 tu video de fondo (EC-Tube hace una copia compatible si tu navegador no lo puede mostrar)
    async loadVideo(path, fresh, media) {
      try {
        let m = media || (await api('/api/media-path', {path})).media;
        m = await compatMedia(m, txt => { $('#ioMsg').textContent = txt; });
        const el = $('#ioVideo'); this.A.video = el;
        el.muted = true; el.src = '/media/' + m.token; this.token = m.token;
        await new Promise((res, rej) => { el.onloadeddata = res; el.onerror = () => rej(new Error('No pude abrir ese video.')); });
        this.vlen = el.duration || 0;
        if (fresh) {
          const v = this.c.video; v.start = 0;
          this.c.dur = Math.max(2, Math.min(30, Math.floor((this.vlen || 5) * 2) / 2)); $('#ioDur').value = this.c.dur; this.save();
          $('#ioMsg').textContent = this.vlen > 30 ? tf('Tu video dura {0}: el intro usa hasta 30 segundos. Elige desde qué segundo empieza.', fmt2(this.vlen)) : '';
        }
        this.vseek(this.T, true);
      } catch (error) { this.A.video = null; $('#ioMsg').textContent = t(error.message || 'No pude abrir ese video.'); }
    },
    vstart() { return (this.c.video && this.c.video.start) || 0; },
    vOn() { return this.c.bg === 'video' && this.A.video && this.c.video; },
    vseek(T, draw) {  // el video en el momento T del intro
      const v = this.A.video; if (!v || !this.vOn()) { if (draw) this.frameAt(T); return Promise.resolve(); }
      const want = Math.min(Math.max(0, (v.duration || 1e9) - 0.05), this.vstart() + T);
      return new Promise(res => {
        if (Math.abs(v.currentTime - want) < 0.001 && v.readyState >= 2) { if (draw) this.frameAt(T); res(); return; }
        const done = () => { v.removeEventListener('seeked', done); const fin = () => { if (draw) this.frameAt(T); res(); };
          if (v.requestVideoFrameCallback && !v.paused) v.requestVideoFrameCallback(fin); else fin(); };
        v.addEventListener('seeked', done); v.currentTime = want;
      });
    },
    vplay() {
      const v = this.A.video; if (!v || !this.vOn()) return;
      const vd = this.c.video; v.muted = !(vd.audio !== false); v.volume = Math.min(1, vd.volume ?? 1);
      v.currentTime = this.vstart() + this.T; v.play().catch(() => {});
    },
    fillSound() {
      const s = this.c.sound;
      $('#ioSoundName').textContent = s ? '🔊 ' + s.name : t('Sin sonido');
      $('#ioSoundDel').hidden = $('#ioSoundTest').hidden = !s; $('#ioSoundOpts').hidden = !s;
      if (s) { $('#ioSoundAt').value = fmt2(s.at || 0); $('#ioSoundVol').value = Math.round((s.volume ?? 1) * 100); $('#ioSoundVolPct').textContent = Math.round((s.volume ?? 1) * 100) + '%'; }
    },
    fillLogo() {
      const img = $('#ioLogoImg'), has = !!this.A.logo;
      img.hidden = !has; $('#ioLogoNone').hidden = has; $('#ioLogoDel').hidden = !has;
      if (has) img.src = this.A.src;
    },
    setStyle(k) {  // un estilo trae su letra, colores y animaciones (luego puedes cambiarlas)
      const s = STYLES[k]; if (!s) return;
      Object.assign(this.c, {style: k, font: s.font, color: s.text, logoAnim: s.logo, textAnim: s.textAnim, bg: 'style'});
      this.save(); this.fill(); this.restart();
    },
    setLogo(src, store = true) {
      const img = new Image();
      img.onload = () => {
        // una copia de máximo 1024 px (así pesa poco) y sus versiones roja y cian para la falla de señal
        const s = Math.min(1, 1024 / Math.max(img.width, img.height)), w = Math.max(1, Math.round(img.width * s)), h = Math.max(1, Math.round(img.height * s));
        const base = mk(w, h); base.getContext('2d').drawImage(img, 0, 0, w, h);
        const tint = col => { const c = mk(w, h), x = c.getContext('2d'); x.drawImage(base, 0, 0); x.globalCompositeOperation = 'source-in'; x.fillStyle = col; x.fillRect(0, 0, w, h); return c; };
        this.A.logo = base; this.A.red = tint('#ff1e50'); this.A.cyan = tint('#00f0ff'); this.A.src = base.toDataURL('image/png');
        if (store) { try { localStorage.setItem('ectube-io-logo', this.A.src); } catch (_) { $('#ioMsg').textContent = t('El logo es muy pesado para recordarlo al cerrar EC-Tube; para esta vez sí funciona.'); } }
        this.fillLogo(); this.restart();
      };
      img.onerror = () => { $('#ioMsg').textContent = t('No pude abrir esa imagen. Usa un PNG, JPG, WEBP o SVG.'); };
      img.src = src;
    },
    reset() {
      this.stop(); this.c = {...DEF}; this.A.logo = null; this.A.src = ''; this.result = null; this.A.video = null; $('#ioVideo').removeAttribute('src');
      try { localStorage.removeItem('ectube-io'); localStorage.removeItem('ectube-io-logo'); } catch (_) {}
      $('#ioMsg').textContent = ''; $('#ioResult').hidden = true; this.fill(); this.resize(); this.T = 0; this.play();
    },
    hint() { return t('Sube tu logo o escribe un texto'); },
    frameAt(T) { const cv = $('#ioCanvas'); draw(cv.getContext('2d'), cv.width, cv.height, T, this.c, this.A, this.hint()); },
    play() {
      this.stop(); this.playing = true; this.t0 = performance.now() - this.T * 1000; $('#ioPlay').textContent = '⏸ ' + t('Pausa');
      this.soundAt(this.T); this.vplay();
      const tick = now => {
        if (!this.playing) return;
        let T = (now - this.t0) / 1000;
        if (T >= this.c.dur) { if ($('#ioLoop').checked) { this.t0 = now; T = 0; this.soundAt(0); this.vplay(); } else { T = this.c.dur; this.T = T; this.frameAt(T - 0.001); this.stop(); this.seekUi(); return; } }
        this.T = T; this.frameAt(T); this.seekUi(); this.raf = requestAnimationFrame(tick);
      };
      this.raf = requestAnimationFrame(tick);
    },
    stop() { this.playing = false; cancelAnimationFrame(this.raf); this.audio.pause(); if (this.A.video) this.A.video.pause(); clearTimeout(this.sndTimer); if ($('#ioPlay')) $('#ioPlay').textContent = '▶ ' + t('Ver'); },
    restart() { this.T = 0; if (this.playing) this.play(); else { this.vseek(0.0001, true); this.seekUi(); } },
    seekUi() { $('#ioSeek').value = Math.round(this.T / this.c.dur * 1000); $('#ioTime').textContent = fmt2(this.T); },
    soundAt(T) {
      const s = this.c.sound; this.audio.pause(); clearTimeout(this.sndTimer); if (!s) return;
      const at = s.at || 0, go = () => { if (!this.playing) return; this.audio.src = s.url; this.audio.volume = Math.min(1, s.volume ?? 1); this.audio.currentTime = Math.max(0, T - at); this.audio.play().catch(() => {}); };
      if (T >= at) go(); else this.sndTimer = setTimeout(go, (at - T) * 1000);
      clearTimeout(this.sndEnd); this.sndEnd = setTimeout(() => this.audio.pause(), (this.c.dur - T) * 1000);
    },
    // 🎬 crear el video: cada cuadro a tamaño completo, igual que la vista previa
    async create() {
      if (this.busy) return;
      const c = this.c;
      if (!this.A.logo && !(c.title || '').trim() && !(c.sub || '').trim()) { $('#ioMsg').textContent = t('Primero sube tu logo o escribe un texto.'); return; }
      this.busy = true; this.stop(); $('#ioCreate').disabled = true; $('#ioBar').hidden = false; $('#ioResult').hidden = true;
      const bar = $('#ioBar i'); let job = null;
      try {
        const vid = this.vOn() ? {token: this.token, start: this.vstart(), audio: c.video.audio !== false, volume: c.video.volume ?? 1} : null;
        job = await api('/api/ioshort/begin', {video: vid, format: c.format, dur: c.dur, mode: c.mode, title: c.title, sound: c.sound ? {id: c.sound.id, at: c.sound.at || 0, volume: c.sound.volume ?? 1} : null});
        const W = job.width, H = job.height, cv = mk(W, H), ctx = cv.getContext('2d');
        const keep = {w: this.A.fxCv && this.A.fxCv.width, h: this.A.fxCv && this.A.fxCv.height};
        if (this.A.fxCv) { this.A.fxCv.width = W; this.A.fxCv.height = H; }
        const send = async (n, blob) => {
          const r = await fetch(`/api/ioshort/frame?id=${job.id}&n=${n}`, {method: 'POST', headers: {'X-EC-Tube': 'ioshort', 'Content-Type': 'image/jpeg'}, body: blob});
          const d = await r.json().catch(() => ({})); if (!r.ok || !d.ok) throw new Error(d.error || 'No se pudo mandar un cuadro.');
        };
        const pending = new Set();
        for (let n = 0; n < job.frames; n++) {
          if (vid) await this.vseek(n / job.fps, false);
          draw(ctx, W, H, n / job.fps, c, this.A, '');
          const blob = await new Promise(res => cv.toBlob(res, 'image/jpeg', 0.93));
          const p = send(n, blob).finally(() => pending.delete(p)); pending.add(p);
          if (pending.size >= 4) await Promise.race(pending);
          bar.style.width = (n + 1) / job.frames * 90 + '%'; $('#ioMsg').textContent = tf('Dibujando el video… {0} de {1} cuadros', n + 1, job.frames);
        }
        await Promise.all(pending);
        if (this.A.fxCv) { this.A.fxCv.width = keep.w; this.A.fxCv.height = keep.h; }
        $('#ioMsg').textContent = t('Uniendo los cuadros con el sonido…');
        const d = await api('/api/ioshort/end', {id: job.id}); bar.style.width = '100%';
        this.result = d.media;
        $('#ioMsg').textContent = tf('✅ Listo: «{0}», en tu carpeta de videos editados.', d.media.name);
        $('#ioResult').hidden = false;
      } catch (error) {
        if (job) api('/api/ioshort/cancel', {id: job.id}).catch(() => {});
        $('#ioMsg').textContent = t(error.message);
      } finally { this.busy = false; $('#ioCreate').disabled = false; setTimeout(() => { $('#ioBar').hidden = true; bar.style.width = '0'; }, 1200); this.resize(); this.restart(); }
    },
  };

  // ---------- controles ----------
  const on = (sel, ev, fn) => $(sel).addEventListener(ev, fn);
  const set = (k, v, again = true) => { IO.c[k] = v; IO.save(); if (again) IO.restart(); else IO.frameAt(IO.T); };
  on('#ioStyles', 'click', e => { const b = e.target.closest('[data-style]'); if (b) IO.setStyle(b.dataset.style); });
  document.querySelectorAll('input[name=ioMode]').forEach(r => r.addEventListener('change', () => {
    IO.c.mode = r.value;
    if (r.value === 'outro' && !IO.c.out) { IO.c.out = true; $('#ioOut').checked = true; }
    if (r.value === 'outro' && !IO.c.sub) { IO.c.sub = t('¡Gracias por ver! Suscríbete'); $('#ioSub').value = IO.c.sub; }
    IO.save(); IO.restart();
  }));
  on('#ioLogoPick', 'click', () => $('#ioLogoFile').click());
  on('#ioLogoFile', 'change', e => { const f = e.target.files[0]; e.target.value = ''; if (!f) return; const r = new FileReader(); r.onload = () => IO.setLogo(r.result); r.readAsDataURL(f); });
  on('#ioLogoDel', 'click', () => { IO.A.logo = null; IO.A.src = ''; try { localStorage.removeItem('ectube-io-logo'); } catch (_) {} IO.fillLogo(); IO.restart(); });
  on('#ioLogoAnim', 'change', e => set('logoAnim', e.target.value));
  on('#ioTextAnim', 'change', e => set('textAnim', e.target.value));
  on('#ioFont', 'change', e => set('font', e.target.value, false));
  on('#ioColor', 'input', e => set('color', e.target.value, false));
  on('#ioTitle', 'input', e => set('title', e.target.value.slice(0, 60), false));
  on('#ioSub', 'input', e => set('sub', e.target.value.slice(0, 80), false));
  on('#ioLogoSize', 'input', e => { $('#ioLogoSizePct').textContent = e.target.value + '%'; set('logoSize', +e.target.value, false); });
  on('#ioBg', 'change', e => { set('bg', e.target.value, false); $('#ioBg1').hidden = e.target.value === 'style' || e.target.value === 'video'; $('#ioBg2').hidden = e.target.value !== 'gradient'; IO.fillVideo(); IO.vseek(IO.T, true); });
  on('#ioVidPick', 'click', async () => {
    const b = $('#ioVidPick'); b.disabled = true;
    try {
      const d = await api('/api/pick-file', {}); if (!d.media) return;
      if (d.media.kind !== 'video') { $('#ioMsg').textContent = t('Ese archivo no es un video. Elige un video para el fondo.'); return; }
      const m = d.media, sep = m.folder.includes('\\') ? '\\' : '/';
      IO.c.video = {path: m.folder + sep + m.name, name: m.name, start: 0, fit: (IO.c.video && IO.c.video.fit) || 'cover', dim: IO.c.video ? IO.c.video.dim : 25, audio: true, volume: 1};
      IO.c.bg = 'video'; IO.save(); IO.fill(); IO.stop(); IO.T = 0; await IO.loadVideo(IO.c.video.path, true, m); IO.seekUi();
    } catch (error) { $('#ioMsg').textContent = t(error.message); }
    finally { b.disabled = false; }
  });
  on('#ioVidStart', 'change', e => { const v = IO.c.video, n = parseTime(e.target.value); if (v && !isNaN(n)) { v.start = Math.max(0, Math.min(Math.max(0, (IO.vlen || 1e9) - 1), n)); IO.save(); } IO.fillVideo(); IO.stop(); IO.restart(); });
  on('#ioVidFit', 'change', e => { if (IO.c.video) { IO.c.video.fit = e.target.value; IO.save(); IO.frameAt(IO.T); } });
  on('#ioVidDim', 'input', e => { if (IO.c.video) { IO.c.video.dim = +e.target.value; $('#ioVidDimPct').textContent = e.target.value + '%'; IO.save(); IO.frameAt(IO.T); } });
  on('#ioVidAudio', 'change', e => { if (IO.c.video) { IO.c.video.audio = e.target.checked; IO.save(); if (IO.A.video) IO.A.video.muted = !e.target.checked; } });
  on('#ioVidVol', 'input', e => { if (IO.c.video) { IO.c.video.volume = +e.target.value / 100; $('#ioVidVolPct').textContent = e.target.value + '%'; IO.save(); if (IO.A.video) IO.A.video.volume = Math.min(1, IO.c.video.volume); } });
  on('#ioBg1', 'input', e => set('bg1', e.target.value, false));
  on('#ioBg2', 'input', e => set('bg2', e.target.value, false));
  on('#ioDetails', 'change', e => set('details', e.target.checked, false));
  on('#ioOut', 'change', e => set('out', e.target.checked));
  on('#ioDur', 'change', e => { const v = Math.min(30, Math.max(2, parseFloat(e.target.value) || 5)); e.target.value = v; set('dur', v); });
  on('#ioFormat', 'change', e => { IO.c.format = e.target.value; IO.save(); IO.resize(); IO.restart(); });
  on('#ioPlay', 'click', () => { if (IO.playing) IO.stop(); else { if (IO.T >= IO.c.dur - 0.01) IO.T = 0; IO.play(); } });
  on('#ioSeek', 'input', e => { IO.stop(); IO.T = +e.target.value / 1000 * IO.c.dur; IO.vseek(Math.min(IO.T, IO.c.dur - 0.001), true); IO.seekUi(); });
  on('#ioSoundPick', 'click', () => { Fx.pickFor = x => { IO.c.sound = {id: x.id, name: Fx.name(x), url: x.url, at: 0, volume: 1}; IO.save(); IO.fillSound(); IO.restart(); }; Fx.open().then(() => { $('#fxTitle').textContent = t('🔊 Elegir sonido para el IO-Short'); }); });
  on('#ioSoundDel', 'click', () => { IO.c.sound = null; IO.save(); IO.fillSound(); IO.audio.pause(); });
  on('#ioSoundTest', 'click', () => { const s = IO.c.sound; if (s) Fx.play(s.url, 0, null, 'io'); });
  on('#ioSoundAt', 'change', e => { const s = IO.c.sound, v = parseTime(e.target.value); if (s && !isNaN(v)) { s.at = Math.max(0, Math.min(IO.c.dur, v)); IO.save(); } IO.fillSound(); });
  on('#ioSoundVol', 'input', e => { const s = IO.c.sound; if (!s) return; s.volume = +e.target.value / 100; $('#ioSoundVolPct').textContent = e.target.value + '%'; IO.audio.volume = Math.min(1, s.volume); IO.save(); });
  on('#ioCreate', 'click', () => IO.create());
  on('#ioReveal', 'click', () => { if (IO.result) api('/api/ioshort/reveal', {token: IO.result.token}).catch(() => {}); });
  on('#ioToEdit', 'click', () => { if (IO.result) { showTab('edit'); Edit.add(IO.result); } });
  new ResizeObserver(() => { if (!$('#tabIO').hidden && !IO.playing) IO.frameAt(Math.min(IO.T, IO.c.dur - 0.001)); }).observe($('#ioScr'));

  window.IO = IO;
  window.IOANIM = {draw, STYLES};
  if (!$('#tabIO').hidden) IO.init();  // EC-Tube abrió directo en esta pestaña
})();
