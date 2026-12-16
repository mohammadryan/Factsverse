/* FACTVERSE Cosmic Canvas, Category SVG Icons, and Fact Artwork Generator */

const CATEGORY_ICONS = {
  globe: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="9"/><path d="M3.6 9h16.8M3.6 15h16.8"/><path d="M12 3a14 14 0 0 0 0 18M12 3a14 14 0 0 1 0 18"/></svg>`,
  planet: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="5"/><ellipse cx="12" cy="12" rx="10" ry="3.8" transform="rotate(-24 12 12)"/></svg>`,
  brain: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M9.5 4.5a3.5 3.5 0 0 0-3.5 3.5c0 .5.1.9.3 1.3A3.5 3.5 0 0 0 5 15.8c.3.9 1.2 1.7 2.5 1.7h2V4.5z"/><path d="M14.5 4.5A3.5 3.5 0 0 1 18 8c0 .5-.1.9-.3 1.3A3.5 3.5 0 0 1 19 15.8c-.3.9-1.2 1.7-2.5 1.7h-2V4.5z"/></svg>`,
  paw: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="7" cy="9" r="1.6"/><circle cx="12" cy="7" r="1.6"/><circle cx="17" cy="9" r="1.6"/><path d="M12 12c-3 0-5 2.3-5 4.6 0 1.4 1.1 2.4 2.5 2.4h5c1.4 0 2.5-1 2.5-2.4 0-2.3-2-4.6-5-4.6z"/></svg>`,
  atom: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="1.8" fill="currentColor"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(30 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(-30 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(90 12 12)"/></svg>`,
  landmark: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M3 20h18M5 20v-8M9 20v-8M15 20v-8M19 20v-8M2 10l10-6 10 6z"/></svg>`,
  waves: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M2 8c2.2 0 2.8-2 5-2s2.8 2 5 2 2.8-2 5-2 2.8 2 5 2"/><path d="M2 14c2.2 0 2.8-2 5-2s2.8 2 5 2 2.8-2 5-2 2.8 2 5 2"/><path d="M2 19c2.2 0 2.8-1.5 5-1.5s2.8 1.5 5 1.5 2.8-1.5 5-1.5 2.8 1.5 5 1.5"/></svg>`,
  eye: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M2 12s3.8-6.5 10-6.5S22 12 22 12s-3.8 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="2.8"/></svg>`,
  bulb: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-4 10.5c.8.8 1.3 1.7 1.5 2.5h5c.2-.8.7-1.7 1.5-2.5A6 6 0 0 0 12 3z"/></svg>`,
  compass: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><circle cx="12" cy="12" r="9"/><polygon points="15.5,8.5 13.5,13.5 8.5,15.5 10.5,10.5" fill="currentColor"/></svg>`,
};

export function getCategoryIconSvg(iconName) {
  return CATEGORY_ICONS[iconName] || CATEGORY_ICONS.compass;
}

export function buildProceduralSvg(fact) {
  const accent = fact?.category?.accent_color || "#22d3ee";
  const secondary = fact?.category?.secondary_color || "#8b5cf6";
  const seed = Number(fact?.id || 17);
  const cx1 = 75 + ((seed * 47) % 210);
  const cy1 = 42 + ((seed * 31) % 90);
  const cx2 = 160 + ((seed * 61) % 190);
  const cy2 = 55 + ((seed * 23) % 85);
  const theme = fact?.visual_theme || "nebula-orbit";
  const uid = `fv-${seed}-${theme}`.replace(/[^a-zA-Z0-9_-]/g, "");

  let motif = "";
  if (theme === "nebula-orbit") {
    motif = `
      <circle cx="${cx2}" cy="${cy1}" r="36" fill="url(#${uid}-orb)" opacity="0.92"/>
      <ellipse cx="${cx2}" cy="${cy1}" rx="78" ry="20" fill="none" stroke="${accent}" stroke-width="1.6" opacity="0.7" transform="rotate(-18 ${cx2} ${cy1})"/>
      <ellipse cx="${cx2}" cy="${cy1}" rx="108" ry="30" fill="none" stroke="${secondary}" stroke-width="1" stroke-dasharray="5 6" opacity="0.5" transform="rotate(14 ${cx2} ${cy1})"/>
    `;
  } else if (theme === "abyssal-current") {
    motif = `
      <path d="M0 125 Q 100 85 200 125 T 400 125" fill="none" stroke="${accent}" stroke-width="2.2" opacity="0.7"/>
      <path d="M0 150 Q 110 110 220 150 T 400 150" fill="none" stroke="${secondary}" stroke-width="1.8" opacity="0.55"/>
      <circle cx="${cx1}" cy="70" r="8" fill="${accent}" opacity="0.85"/>
      <circle cx="${cx2}" cy="92" r="5" fill="#a5f3fc" opacity="0.8"/>
    `;
  } else if (theme === "quantum-lattice" || theme === "prism-matrix") {
    motif = `
      <polygon points="200,26 268,68 268,140 200,178 132,140 132,68" fill="none" stroke="${accent}" stroke-width="1.6" opacity="0.65"/>
      <polygon points="200,48 246,76 246,128 200,156 154,128 154,76" fill="url(#${uid}-orb)" opacity="0.35" stroke="${secondary}" stroke-width="1.3"/>
      <circle cx="200" cy="102" r="10" fill="${accent}"/>
    `;
  } else {
    motif = `
      <circle cx="${cx1}" cy="${cy1}" r="42" fill="url(#${uid}-orb)" opacity="0.65"/>
      <path d="M40 ${cy2} C 120 20, 250 180, 360 ${cy1}" fill="none" stroke="${accent}" stroke-width="2" opacity="0.7"/>
      <circle cx="${cx2}" cy="${cy2}" r="18" fill="none" stroke="${secondary}" stroke-width="2" opacity="0.75"/>
    `;
  }

  return `
    <svg viewBox="0 0 400 200" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${escapeAttr(fact?.category?.name || "Fact visual")}">
      <defs>
        <linearGradient id="${uid}-bg" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stop-color="#050b1f"/>
          <stop offset="55%" stop-color="#0d1738"/>
          <stop offset="100%" stop-color="#040714"/>
        </linearGradient>
        <radialGradient id="${uid}-orb" cx="35%" cy="35%" r="70%">
          <stop offset="0%" stop-color="${accent}"/>
          <stop offset="100%" stop-color="${secondary}"/>
        </radialGradient>
      </defs>
      <rect width="400" height="200" fill="url(#${uid}-bg)"/>
      <g opacity="0.16" stroke="${accent}" stroke-width="0.6">
        <path d="M0 50H400M0 100H400M0 150H400M80 0V200M160 0V200M240 0V200M320 0V200"/>
      </g>
      <circle cx="48" cy="36" r="1.5" fill="#fff" opacity="0.8"/>
      <circle cx="342" cy="42" r="1.8" fill="#a5f3fc" opacity="0.85"/>
      <circle cx="290" cy="162" r="1.4" fill="#ddd6fe" opacity="0.75"/>
      <circle cx="110" cy="164" r="1.3" fill="#fff" opacity="0.7"/>
      ${motif}
    </svg>
  `;
}

export function renderFactVisual(fact) {
  const fallbackSvg = buildProceduralSvg(fact);
  if (fact?.image_url) {
    const safeUrl = escapeAttr(fact.image_url);
    const safeAlt = escapeAttr(fact.headline || "Fact illustration");
    return `
      <div style="position:relative;width:100%;height:100%;">
        <img src="${safeUrl}" alt="${safeAlt}" loading="lazy"
             onerror="this.style.display='none'; if(this.nextElementSibling) this.nextElementSibling.style.display='block';"/>
        <div style="display:none;width:100%;height:100%;">${fallbackSvg}</div>
      </div>
    `;
  }
  return fallbackSvg;
}

export function escapeAttr(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

export function escapeHtml(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function initCosmicCanvas(canvasId = "cosmic-canvas") {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let width = 0;
  let height = 0;
  let stars = [];

  function resize() {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
    const count = Math.min(110, Math.max(45, Math.floor((width * height) / 16000)));
    stars = Array.from({ length: count }, (_, idx) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      r: 0.6 + (idx % 3) * 0.55,
      vx: (Math.random() - 0.5) * 0.14,
      vy: -0.05 - Math.random() * 0.18,
      alpha: 0.25 + Math.random() * 0.65,
      color: idx % 5 === 0 ? "#22d3ee" : idx % 7 === 0 ? "#c4b5fd" : "#f8fafc",
    }));
  }

  function draw() {
    ctx.clearRect(0, 0, width, height);
    for (const s of stars) {
      if (!prefersReduced) {
        s.x += s.vx;
        s.y += s.vy;
        if (s.y < -4) s.y = height + 4;
        if (s.x < -4) s.x = width + 4;
        if (s.x > width + 4) s.x = -4;
      }
      ctx.globalAlpha = s.alpha;
      ctx.fillStyle = s.color;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    if (!prefersReduced) {
      window.requestAnimationFrame(draw);
    }
  }

  resize();
  draw();
  window.addEventListener("resize", resize);
}
