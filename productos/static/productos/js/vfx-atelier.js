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
       1. Golden Petal & Champagne Sparkle Canvas (0% CPU when idle)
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

    function spawnBurst(originX, originY, mode) {
        if (isConstrained) return;
        ensureCanvas();
        const count = mode === "checkout" ? 28 : 18;
        const palette = mode === "checkout" ? GOLD_COLORS : PETAL_COLORS;

        for (let i = 0; i < count; i += 1) {
            const angle = -Math.PI / 2 + (Math.random() - 0.5) * 1.95;
            const speed = 2.4 + Math.random() * (mode === "checkout" ? 5.8 : 4.6);
            const isSpark = i % 3 === 0;
            particles.push({
                x: originX,
                y: originY,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed - 1.3,
                size: isSpark ? 3.2 + Math.random() * 3.4 : 4.8 + Math.random() * 4.8,
                rot: Math.random() * Math.PI * 2,
                vRot: (Math.random() - 0.5) * 0.16,
                sway: Math.random() * Math.PI * 2,
                life: 1,
                decay: 0.012 + Math.random() * 0.012,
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
            pt.x += pt.vx + Math.sin(pt.sway) * 0.42;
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

    /* Track last clicked action button so particles burst from its exact center */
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

    /* Celebration burst when a valid WhatsApp checkout form is submitted */
    document.addEventListener("submit", (event) => {
        const form = event.target.closest(".js-whatsapp-checkout-form");
        if (!form || !form.checkValidity()) return;
        const button = event.submitter || form.querySelector(".js-whatsapp-checkout-button");
        if (!button) return;
        const rect = button.getBoundingClientRect();
        spawnBurst(rect.left + rect.width / 2, rect.top + rect.height / 2, "checkout");
    });

    /* ----------------------------------------------------------------------
       2. Scroll-triggered Stagger Reveals (below-the-fold only)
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
                    el.style.setProperty("--vfx-delay", `${Math.min(batchIndex * 55, 275)}ms`);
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
       3. Subtle Luxury 3D Tilt & Cursor Spotlight (desktop fine pointer only)
       ---------------------------------------------------------------------- */
    function initTiltCards() {
        if (!hasFinePointer || isConstrained) return;
        const maxDeg = 4.6;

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
       4. Gift Designer Palette Morph Pulse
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

    /* ----------------------------------------------------------------------
       5. Subtle Re-init after AJAX catalog updates
       ---------------------------------------------------------------------- */
    initScrollReveals();
    initTiltCards();
    initDesignerMorph();
})();
