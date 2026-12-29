(() => {
    "use strict";

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        return;
    }

    const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
    const isConstrained =
        connection?.saveData === true ||
        (typeof navigator.hardwareConcurrency === "number" && navigator.hardwareConcurrency <= 2);
    const hasFinePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

    /* ----------------------------------------------------------------------
       1. Scroll Progress Laser-Silk Ribbon
       ---------------------------------------------------------------------- */
    function initScrollProgress() {
        const bar = document.createElement("div");
        bar.className = "vfx-scroll-progress";
        bar.setAttribute("aria-hidden", "true");
        document.body.appendChild(bar);

        let pending = false;
        const update = () => {
            pending = false;
            const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
            bar.style.setProperty("--vfx-scroll", Math.min(1, Math.max(0, window.scrollY / max)).toFixed(4));
        };

        window.addEventListener(
            "scroll",
            () => {
                if (pending) return;
                pending = true;
                window.requestAnimationFrame(update);
            },
            { passive: true },
        );
        update();
    }

    /* ----------------------------------------------------------------------
       2. Blender-Style 3-Layer Depth-of-Field Hero Stage
          - Far layer: soft blurred radial bokeh orbs
          - Mid layer: real 3D tumbling petals (yaw/pitch flip + shading)
          - Near layer: crisp additive champagne star flares
          - Mouse-driven camera parallax (desktop only), auto-pauses offscreen
       ---------------------------------------------------------------------- */
    function initHeroAmbient() {
        if (isConstrained) return;
        const desktopHero = document.querySelector(".desktop-store-intro");
        const mobileHero = document.querySelector(".home-hero.hero-card");
        const hero =
            desktopHero && getComputedStyle(desktopHero).display !== "none"
                ? desktopHero
                : mobileHero && getComputedStyle(mobileHero).display !== "none"
                  ? mobileHero
                  : null;
        if (!hero) return;

        const isMobile = window.matchMedia("(max-width: 767px)").matches;
        const grain = document.createElement("div");
        grain.className = "vfx-hero-grain";
        grain.setAttribute("aria-hidden", "true");
        hero.prepend(grain);

        const heroCanvas = document.createElement("canvas");
        heroCanvas.className = "vfx-hero-canvas";
        heroCanvas.setAttribute("aria-hidden", "true");
        hero.prepend(heroCanvas);

        const hctx = heroCanvas.getContext("2d");
        let width = 0;
        let height = 0;
        let running = false;
        let rafId = null;

        // Smooth camera parallax target (normalized -1..1)
        const cam = { tx: 0, ty: 0, x: 0, y: 0 };

        if (hasFinePointer) {
            hero.addEventListener(
                "pointermove",
                (event) => {
                    if (event.pointerType === "touch") return;
                    const rect = hero.getBoundingClientRect();
                    cam.tx = ((event.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
                    cam.ty = ((event.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
                },
                { passive: true },
            );
            hero.addEventListener(
                "pointerleave",
                () => {
                    cam.tx = 0;
                    cam.ty = 0;
                },
                { passive: true },
            );
        }

        const motes = [];
        const petalPalette = [
            { r: 249, g: 168, b: 199 },
            { r: 229, g: 82, b: 141 },
            { r: 244, g: 199, b: 106 },
            { r: 216, g: 180, b: 254 },
        ];

        const resize = () => {
            const rect = hero.getBoundingClientRect();
            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            width = rect.width;
            height = rect.height;
            heroCanvas.width = Math.max(1, Math.floor(width * dpr));
            heroCanvas.height = Math.max(1, Math.floor(height * dpr));
            hctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        };

        const seed = () => {
            motes.length = 0;
            const farCount = isMobile ? 4 : 6;
            const midCount = isMobile ? 6 : 9;
            const nearCount = isMobile ? 4 : 7;

            // Far DoF bokeh orbs
            for (let i = 0; i < farCount; i += 1) {
                const c = petalPalette[i % petalPalette.length];
                motes.push({
                    layer: 0,
                    kind: "bokeh",
                    x: Math.random() * Math.max(width, 320),
                    y: Math.random() * Math.max(height, 140),
                    vx: (Math.random() - 0.5) * 0.14,
                    vy: -0.06 - Math.random() * 0.12,
                    size: 16 + Math.random() * 22,
                    phase: Math.random() * Math.PI * 2,
                    alpha: 0.22 + Math.random() * 0.18,
                    rgb: c,
                });
            }

            // Mid 3D tumbling petals
            for (let i = 0; i < midCount; i += 1) {
                const c = petalPalette[i % petalPalette.length];
                motes.push({
                    layer: 1,
                    kind: "petal",
                    x: Math.random() * Math.max(width, 320),
                    y: Math.random() * Math.max(height, 140),
                    vx: (Math.random() - 0.5) * 0.28,
                    vy: -0.18 - Math.random() * 0.28,
                    size: 5 + Math.random() * 4.5,
                    rot: Math.random() * Math.PI * 2,
                    vRot: (Math.random() - 0.5) * 0.028,
                    flip: Math.random() * Math.PI * 2,
                    vFlip: 0.028 + Math.random() * 0.035,
                    phase: Math.random() * Math.PI * 2,
                    alpha: 0.52 + Math.random() * 0.34,
                    rgb: c,
                });
            }

            // Near additive champagne star glints
            for (let i = 0; i < nearCount; i += 1) {
                motes.push({
                    layer: 2,
                    kind: "spark",
                    x: Math.random() * Math.max(width, 320),
                    y: Math.random() * Math.max(height, 140),
                    vx: (Math.random() - 0.5) * 0.36,
                    vy: -0.22 - Math.random() * 0.32,
                    size: 4 + Math.random() * 4.2,
                    phase: Math.random() * Math.PI * 2,
                    alpha: 0.48 + Math.random() * 0.44,
                    rgb: i % 2 === 0 ? { r: 248, g: 222, b: 132 } : { r: 255, g: 210, b: 228 },
                });
            }
        };

        const drawMote = (m) => {
            const parallax = m.layer === 0 ? -4 : m.layer === 1 ? 8 : 16;
            const px = m.x + cam.x * parallax;
            const py = m.y + cam.y * (parallax * 0.55);
            const { r, g, b } = m.rgb;

            hctx.save();
            hctx.translate(px, py);

            if (m.kind === "bokeh") {
                const rad = hctx.createRadialGradient(0, 0, 0, 0, 0, m.size);
                rad.addColorStop(0, `rgba(${r},${g},${b},${m.alpha})`);
                rad.addColorStop(0.6, `rgba(${r},${g},${b},${m.alpha * 0.38})`);
                rad.addColorStop(1, `rgba(${r},${g},${b},0)`);
                hctx.fillStyle = rad;
                hctx.beginPath();
                hctx.arc(0, 0, m.size, 0, Math.PI * 2);
                hctx.fill();
            } else if (m.kind === "petal") {
                // Real 3D yaw flip via cosine scale + dynamic shading
                const flipScale = Math.cos(m.flip);
                const shade = 0.72 + Math.abs(flipScale) * 0.28;
                hctx.rotate(m.rot);
                hctx.scale(1, Math.max(0.18, Math.abs(flipScale)));
                const grad = hctx.createLinearGradient(-m.size, -m.size * 0.6, m.size, m.size * 0.6);
                grad.addColorStop(0, `rgba(${Math.min(255, Math.round(r * 1.12))},${Math.min(255, Math.round(g * 1.12))},${Math.min(255, Math.round(b * 1.12))},${m.alpha})`);
                grad.addColorStop(1, `rgba(${Math.round(r * shade)},${Math.round(g * shade)},${Math.round(b * shade)},${m.alpha * 0.85})`);
                hctx.fillStyle = grad;
                hctx.beginPath();
                hctx.moveTo(-m.size, 0);
                hctx.bezierCurveTo(-m.size * 0.5, -m.size * 0.85, m.size * 0.6, -m.size * 0.75, m.size, 0);
                hctx.bezierCurveTo(m.size * 0.55, m.size * 0.75, -m.size * 0.5, m.size * 0.7, -m.size, 0);
                hctx.closePath();
                hctx.fill();
            } else {
                const twinkle = 0.45 + 0.55 * Math.sin(m.phase * 2.1);
                const s = m.size * (0.85 + twinkle * 0.35);
                hctx.globalAlpha = m.alpha * twinkle;
                hctx.fillStyle = `rgb(${r},${g},${b})`;
                hctx.shadowColor = `rgba(${r},${g},${b},0.85)`;
                hctx.shadowBlur = 10;
                hctx.beginPath();
                hctx.moveTo(0, -s);
                hctx.lineTo(s * 0.22, -s * 0.22);
                hctx.lineTo(s, 0);
                hctx.lineTo(s * 0.22, s * 0.22);
                hctx.lineTo(0, s);
                hctx.lineTo(-s * 0.22, s * 0.22);
                hctx.lineTo(-s, 0);
                hctx.lineTo(-s * 0.22, -s * 0.22);
                hctx.closePath();
                hctx.fill();
            }
            hctx.restore();
        };

        const frame = () => {
            if (!running) {
                rafId = null;
                return;
            }
            cam.x += (cam.tx - cam.x) * 0.06;
            cam.y += (cam.ty - cam.y) * 0.06;
            hctx.clearRect(0, 0, width, height);

            for (let i = 0; i < motes.length; i += 1) {
                const m = motes[i];
                m.phase += 0.024;
                m.x += m.vx + Math.sin(m.phase) * (m.layer === 0 ? 0.12 : 0.28);
                m.y += m.vy;
                if (m.kind === "petal") {
                    m.rot += m.vRot;
                    m.flip += m.vFlip;
                }
                if (m.y < -36) {
                    m.y = height + 28;
                    m.x = Math.random() * width;
                }
                if (m.x < -36) m.x = width + 28;
                if (m.x > width + 36) m.x = -28;
                drawMote(m);
            }
            rafId = window.requestAnimationFrame(frame);
        };

        resize();
        seed();
        window.addEventListener("resize", resize, { passive: true });

        if ("IntersectionObserver" in window) {
            const obs = new IntersectionObserver(
                (entries) => {
                    running = entries[0]?.isIntersecting === true;
                    if (running && !rafId) rafId = window.requestAnimationFrame(frame);
                },
                { threshold: 0.04 },
            );
            obs.observe(hero);
        } else {
            running = true;
            rafId = window.requestAnimationFrame(frame);
        }
    }

    /* ----------------------------------------------------------------------
       3. Shaded 3D Tumbling Petal & Champagne Flare Burst (0% CPU when idle)
       ---------------------------------------------------------------------- */
    const PETAL_COLORS = [
        { r: 249, g: 168, b: 199 },
        { r: 215, g: 38, b: 109 },
        { r: 244, g: 199, b: 106 },
        { r: 255, g: 224, b: 238 },
        { r: 250, g: 226, b: 156 },
    ];
    const GOLD_COLORS = [
        { r: 244, g: 199, b: 106 },
        { r: 252, g: 232, b: 164 },
        { r: 217, g: 164, b: 65 },
        { r: 249, g: 168, b: 199 },
    ];
    let canvas = null;
    let ctx = null;
    let particles = [];
    let rafId = null;

    function ensureCanvas() {
        if (canvas) return canvas;
        canvas = document.createElement("canvas");
        canvas.className = "vfx-petal-canvas";
        canvas.setAttribute("aria-hidden", "true");
        document.body.appendChild(canvas);
        ctx = canvas.getContext("2d");
        resizeCanvas();
        window.addEventListener("resize", resizeCanvas, { passive: true });
        return canvas;
    }

    function resizeCanvas() {
        if (!canvas || !ctx) return;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.floor(window.innerWidth * dpr);
        canvas.height = Math.floor(window.innerHeight * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function spawnRipple(x, y) {
        const ring = document.createElement("span");
        ring.className = "vfx-ripple-ring";
        ring.style.left = `${x}px`;
        ring.style.top = `${y}px`;
        document.body.appendChild(ring);
        window.setTimeout(() => ring.remove(), 680);
    }

    function spawnBurst(originX, originY, mode) {
        if (isConstrained) return;
        ensureCanvas();
        spawnRipple(originX, originY);
        const isMobile = window.matchMedia("(max-width: 767px)").matches;
        const count = mode === "checkout" ? (isMobile ? 22 : 36) : isMobile ? 16 : 28;
        const palette = mode === "checkout" ? GOLD_COLORS : PETAL_COLORS;

        for (let i = 0; i < count; i += 1) {
            const angle = -Math.PI / 2 + (Math.random() - 0.5) * 2.15;
            const speed = 2.8 + Math.random() * (mode === "checkout" ? 6.6 : 5.6);
            const isSpark = i % 3 === 0;
            particles.push({
                x: originX,
                y: originY,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed - 1.6,
                size: isSpark ? 4 + Math.random() * 4 : 5.6 + Math.random() * 5.4,
                rot: Math.random() * Math.PI * 2,
                vRot: (Math.random() - 0.5) * 0.16,
                flip: Math.random() * Math.PI * 2,
                vFlip: 0.08 + Math.random() * 0.1,
                sway: Math.random() * Math.PI * 2,
                life: 1,
                decay: 0.01 + Math.random() * 0.011,
                rgb: palette[i % palette.length],
                isSpark,
            });
        }
        if (!rafId) {
            rafId = window.requestAnimationFrame(tick);
        }
    }

    function drawParticle(pt) {
        const { r, g, b } = pt.rgb;
        ctx.save();
        ctx.translate(pt.x, pt.y);
        ctx.globalAlpha = Math.max(0, pt.life);

        if (pt.isSpark) {
            const s = pt.size;
            ctx.rotate(pt.rot);
            ctx.fillStyle = `rgb(${r},${g},${b})`;
            ctx.shadowColor = `rgba(${r},${g},${b},0.9)`;
            ctx.shadowBlur = 12;
            ctx.beginPath();
            ctx.moveTo(0, -s);
            ctx.lineTo(s * 0.22, -s * 0.22);
            ctx.lineTo(s, 0);
            ctx.lineTo(s * 0.22, s * 0.22);
            ctx.lineTo(0, s);
            ctx.lineTo(-s * 0.22, s * 0.22);
            ctx.lineTo(-s, 0);
            ctx.lineTo(-s * 0.22, -s * 0.22);
            ctx.closePath();
            ctx.fill();
        } else {
            const flipScale = Math.cos(pt.flip);
            const shade = 0.68 + Math.abs(flipScale) * 0.32;
            ctx.rotate(pt.rot);
            ctx.scale(1, Math.max(0.18, Math.abs(flipScale)));
            const grad = ctx.createLinearGradient(-pt.size, -pt.size * 0.6, pt.size, pt.size * 0.6);
            grad.addColorStop(0, `rgb(${Math.min(255, Math.round(r * 1.12))},${Math.min(255, Math.round(g * 1.12))},${Math.min(255, Math.round(b * 1.12))})`);
            grad.addColorStop(1, `rgb(${Math.round(r * shade)},${Math.round(g * shade)},${Math.round(b * shade)})`);
            ctx.fillStyle = grad;
            ctx.beginPath();
            ctx.moveTo(-pt.size, 0);
            ctx.bezierCurveTo(-pt.size * 0.5, -pt.size * 0.85, pt.size * 0.6, -pt.size * 0.75, pt.size, 0);
            ctx.bezierCurveTo(pt.size * 0.55, pt.size * 0.75, -pt.size * 0.5, pt.size * 0.7, -pt.size, 0);
            ctx.closePath();
            ctx.fill();
        }
        ctx.restore();
    }

    function tick() {
        if (!ctx) return;
        ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

        const next = [];
        for (let i = 0; i < particles.length; i += 1) {
            const pt = particles[i];
            pt.sway += 0.08;
            pt.x += pt.vx + Math.sin(pt.sway) * 0.5;
            pt.y += pt.vy;
            pt.vy += 0.135;
            pt.vx *= 0.985;
            pt.rot += pt.vRot;
            pt.flip += pt.vFlip;
            pt.life -= pt.decay;
            if (pt.life > 0) {
                drawParticle(pt);
                next.push(pt);
            }
        }
        particles = next;

        if (particles.length) {
            rafId = window.requestAnimationFrame(tick);
        } else {
            rafId = null;
            ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
        }
    }

    function popCartCounters() {
        document.querySelectorAll(".cart-count").forEach((badge) => {
            badge.classList.remove("is-vfx-pop");
            void badge.offsetWidth;
            badge.classList.add("is-vfx-pop");
        });
    }

    let lastOrigin = null;
    document.addEventListener(
        "click",
        (event) => {
            const trigger = event.target.closest(".js-add-to-cart, .js-whatsapp-checkout-button");
            if (!trigger) return;
            const rect = trigger.getBoundingClientRect();
            lastOrigin = {
                x: rect.left + rect.width / 2,
                y: rect.top + rect.height / 2,
                at: Date.now(),
            };
        },
        true,
    );

    document.addEventListener("cart:updated", (event) => {
        const detail = event.detail || {};
        if (detail.ok !== true || detail.item_removed) return;
        popCartCounters();
        if (lastOrigin && Date.now() - lastOrigin.at < 4000) {
            spawnBurst(lastOrigin.x, lastOrigin.y, "cart");
            lastOrigin = null;
        }
    });

    document.addEventListener("submit", (event) => {
        const form = event.target.closest(".js-whatsapp-checkout-form");
        if (!form || !form.checkValidity()) return;
        const button = event.submitter || form.querySelector(".js-whatsapp-checkout-button");
        if (!button) return;
        const rect = button.getBoundingClientRect();
        spawnBurst(rect.left + rect.width / 2, rect.top + rect.height / 2, "checkout");
    });

    /* ----------------------------------------------------------------------
       4. Scroll-triggered Stagger Reveals (below-the-fold only)
       ---------------------------------------------------------------------- */
    function initScrollReveals() {
        if (!("IntersectionObserver" in window)) return;
        const targets = Array.from(
            document.querySelectorAll(
                ".product-card, .process-video-item, .section-card, .instagram-card, .step-card, .policy-card, .faq-item",
            ),
        );
        if (!targets.length) return;

        const foldY = window.innerHeight * 0.96;
        const observer = new IntersectionObserver(
            (entries, obs) => {
                let batchIndex = 0;
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    const el = entry.target;
                    el.style.setProperty("--vfx-delay", `${Math.min(batchIndex * 55, 275)}ms`);
                    el.classList.add("is-vfx-visible");
                    obs.unobserve(el);
                    batchIndex += 1;
                });
            },
            { threshold: 0.08, rootMargin: "0px 0px -20px 0px" },
        );

        targets.forEach((el) => {
            if (el.getBoundingClientRect().top > foldY) {
                el.classList.add("vfx-will-reveal");
                observer.observe(el);
            }
        });
    }

    /* ----------------------------------------------------------------------
       5. Blender Fresnel 3D Tilt & Softbox Spotlight (desktop fine pointer)
       ---------------------------------------------------------------------- */
    function initTiltCards() {
        if (!hasFinePointer || isConstrained) return;
        const maxDeg = 6.4;

        document.addEventListener(
            "pointermove",
            (event) => {
                if (event.pointerType === "touch") return;
                const card = event.target.closest(".product-card, .designer-preview-frame");
                if (!card) return;
                const rect = card.getBoundingClientRect();
                if (!rect.width || !rect.height) return;
                const px = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
                const py = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
                const rx = (0.5 - py) * maxDeg * 2;
                const ry = (px - 0.5) * maxDeg * 2;
                card.classList.add("is-vfx-tilting");
                card.style.setProperty("--vfx-tilt-x", `${rx.toFixed(2)}deg`);
                card.style.setProperty("--vfx-tilt-y", `${ry.toFixed(2)}deg`);
                card.style.setProperty("--vfx-spot-x", `${(px * 100).toFixed(1)}%`);
                card.style.setProperty("--vfx-spot-y", `${(py * 100).toFixed(1)}%`);
            },
            { passive: true },
        );

        document.addEventListener(
            "pointerout",
            (event) => {
                const card = event.target.closest(".product-card, .designer-preview-frame");
                if (!card || card.contains(event.relatedTarget)) return;
                card.classList.remove("is-vfx-tilting");
                card.style.setProperty("--vfx-tilt-x", "0deg");
                card.style.setProperty("--vfx-tilt-y", "0deg");
            },
            { passive: true },
        );
    }

    /* ----------------------------------------------------------------------
       6. Gift Designer Palette Morph Pulse
       ---------------------------------------------------------------------- */
    function initDesignerMorph() {
        const designer = document.querySelector("[data-gift-designer]");
        const frame = designer?.querySelector("[data-designer-preview-frame]");
        if (!designer || !frame) return;

        const pulse = () => {
            frame.classList.remove("is-vfx-morphing");
            void frame.offsetWidth;
            frame.classList.add("is-vfx-morphing");
        };

        designer.addEventListener("change", pulse);
        designer.querySelectorAll("[data-designer-product]").forEach((btn) => {
            btn.addEventListener("click", pulse);
        });
    }

    initScrollProgress();
    initHeroAmbient();
    initScrollReveals();
    initTiltCards();
    initDesignerMorph();
})();
