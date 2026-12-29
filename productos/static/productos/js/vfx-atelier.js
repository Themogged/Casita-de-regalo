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
       1. Scroll Progress Silk Ribbon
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
            const ratio = Math.min(1, Math.max(0, window.scrollY / max));
            bar.style.setProperty("--vfx-scroll", ratio.toFixed(4));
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
       2. Ambient Floating Petals & Gold Dust on Active Hero (Desktop + Mobile)
          (automatically pauses when hero scrolls out of view!)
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
        const moteCount = isMobile ? 10 : 14;

        const heroCanvas = document.createElement("canvas");
        heroCanvas.className = "vfx-hero-canvas";
        heroCanvas.setAttribute("aria-hidden", "true");
        hero.prepend(heroCanvas);

        const hctx = heroCanvas.getContext("2d");
        let width = 0;
        let height = 0;
        let running = false;
        let rafId = null;

        const motes = [];
        const colors = ["#f9a8c7", "#d7266d", "#f4c76a", "#fae29c", "#d8b4fe"];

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
            for (let i = 0; i < moteCount; i += 1) {
                const isSpark = i % 3 === 0;
                motes.push({
                    x: Math.random() * Math.max(width, 320),
                    y: Math.random() * Math.max(height, 180),
                    vx: (Math.random() - 0.5) * 0.25,
                    vy: -0.16 - Math.random() * 0.3,
                    size: isSpark ? 3 + Math.random() * 3 : 4.2 + Math.random() * 4.2,
                    rot: Math.random() * Math.PI * 2,
                    vRot: (Math.random() - 0.5) * 0.025,
                    phase: Math.random() * Math.PI * 2,
                    alpha: (isMobile ? 0.26 : 0.3) + Math.random() * 0.38,
                    color: colors[i % colors.length],
                    isSpark,
                });
            }
        };

        const drawMote = (m) => {
            hctx.save();
            hctx.translate(m.x, m.y);
            hctx.rotate(m.rot);
            hctx.globalAlpha = m.alpha;
            hctx.fillStyle = m.color;
            if (m.isSpark) {
                const s = m.size;
                hctx.beginPath();
                hctx.moveTo(0, -s);
                hctx.lineTo(s * 0.26, -s * 0.26);
                hctx.lineTo(s, 0);
                hctx.lineTo(s * 0.26, s * 0.26);
                hctx.lineTo(0, s);
                hctx.lineTo(-s * 0.26, s * 0.26);
                hctx.lineTo(-s, 0);
                hctx.lineTo(-s * 0.26, -s * 0.26);
                hctx.closePath();
                hctx.fill();
            } else {
                hctx.beginPath();
                hctx.ellipse(0, 0, m.size, m.size * 0.5, 0, 0, Math.PI * 2);
                hctx.fill();
            }
            hctx.restore();
        };

        const frame = () => {
            if (!running) {
                rafId = null;
                return;
            }
            hctx.clearRect(0, 0, width, height);
            for (let i = 0; i < motes.length; i += 1) {
                const m = motes[i];
                m.phase += 0.022;
                m.x += m.vx + Math.sin(m.phase) * 0.25;
                m.y += m.vy;
                m.rot += m.vRot;
                if (m.y < -18) {
                    m.y = height + 14;
                    m.x = Math.random() * width;
                }
                if (m.x < -18) m.x = width + 14;
                if (m.x > width + 18) m.x = -14;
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
                { threshold: 0.05 },
            );
            obs.observe(hero);
        } else {
            running = true;
            rafId = window.requestAnimationFrame(frame);
        }
    }

    /* ----------------------------------------------------------------------
       3. Golden Petal & Champagne Sparkle Burst Canvas (0% CPU when idle)
       ---------------------------------------------------------------------- */
    const PETAL_COLORS = ["#f9a8c7", "#d7266d", "#f4c76a", "#fff0f6", "#fae29c"];
    const GOLD_COLORS = ["#f4c76a", "#fae29c", "#d9a441", "#f9a8c7"];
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
        window.setTimeout(() => ring.remove(), 700);
    }

    function spawnBurst(originX, originY, mode) {
        if (isConstrained) return;
        ensureCanvas();
        spawnRipple(originX, originY);
        const isMobile = window.matchMedia("(max-width: 767px)").matches;
        const count =
            mode === "checkout" ? (isMobile ? 22 : 34) : isMobile ? 16 : 26;
        const palette = mode === "checkout" ? GOLD_COLORS : PETAL_COLORS;

        for (let i = 0; i < count; i += 1) {
            const angle = -Math.PI / 2 + (Math.random() - 0.5) * 2.15;
            const speed = 2.8 + Math.random() * (mode === "checkout" ? 6.4 : 5.4);
            const isSpark = i % 3 === 0;
            particles.push({
                x: originX,
                y: originY,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed - 1.5,
                size: isSpark ? 3.8 + Math.random() * 3.8 : 5.5 + Math.random() * 5.2,
                rot: Math.random() * Math.PI * 2,
                vRot: (Math.random() - 0.5) * 0.16,
                sway: Math.random() * Math.PI * 2,
                life: 1,
                decay: 0.01 + Math.random() * 0.011,
                color: palette[i % palette.length],
                isSpark,
            });
        }
        if (!rafId) {
            rafId = window.requestAnimationFrame(tick);
        }
    }

    function drawParticle(pt) {
        ctx.save();
        ctx.translate(pt.x, pt.y);
        ctx.rotate(pt.rot);
        ctx.globalAlpha = Math.max(0, pt.life);
        ctx.fillStyle = pt.color;

        if (pt.isSpark) {
            const s = pt.size;
            ctx.beginPath();
            ctx.moveTo(0, -s);
            ctx.lineTo(s * 0.28, -s * 0.28);
            ctx.lineTo(s, 0);
            ctx.lineTo(s * 0.28, s * 0.28);
            ctx.lineTo(0, s);
            ctx.lineTo(-s * 0.28, s * 0.28);
            ctx.lineTo(-s, 0);
            ctx.lineTo(-s * 0.28, -s * 0.28);
            ctx.closePath();
            ctx.fill();
        } else {
            ctx.beginPath();
            ctx.ellipse(0, 0, pt.size, pt.size * 0.52, 0, 0, Math.PI * 2);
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
            pt.x += pt.vx + Math.sin(pt.sway) * 0.48;
            pt.y += pt.vy;
            pt.vy += 0.14;
            pt.vx *= 0.985;
            pt.rot += pt.vRot;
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
            document.querySelectorAll(".product-card, .process-video-item, .step-card, .policy-card, .faq-item"),
        );
        if (!targets.length) return;

        const foldY = window.innerHeight * 0.96;
        const observer = new IntersectionObserver(
            (entries, obs) => {
                let batchIndex = 0;
                entries.forEach((entry) => {
                    if (!entry.isIntersecting) return;
                    const el = entry.target;
                    el.style.setProperty("--vfx-delay", `${Math.min(batchIndex * 60, 300)}ms`);
                    el.classList.add("is-vfx-visible");
                    obs.unobserve(el);
                    batchIndex += 1;
                });
            },
            { threshold: 0.08, rootMargin: "0px 0px -24px 0px" },
        );

        targets.forEach((el) => {
            if (el.getBoundingClientRect().top > foldY) {
                el.classList.add("vfx-will-reveal");
                observer.observe(el);
            }
        });
    }

    /* ----------------------------------------------------------------------
       5. Luxury 3D Tilt & Cursor Spotlight (desktop fine pointer only)
       ---------------------------------------------------------------------- */
    function initTiltCards() {
        if (!hasFinePointer || isConstrained) return;
        const maxDeg = 6.2;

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
