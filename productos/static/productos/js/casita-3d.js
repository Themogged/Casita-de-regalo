/**
 * Casita de Regalos — 3D Studio Engine (Blender Cycles-inspired PBR)
 * Powered by local Three.js ES module (strict CSP: script-src 'self').
 *
 * Features:
 *  - Synthetic softbox PMREM studio environment (key rose, fill champagne, rim lavender)
 *  - ACES Filmic tone mapping for cinematic highlights without blown bloom
 *  - Procedural 3D gift boxes with fitted lids, satin ribbons & sculpted bows
 *  - Beveled glossy hearts, pearl spheres & champagne gold stars
 *  - Featured product circular 3D pedestal using real Django product photo
 *  - Smooth intro choreography, gentle camera parallax, IntersectionObserver pause
 *  - Automatic mobile quality scaling, WebGL fallback & prefers-reduced-motion respect
 */

const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
const saveData = connection?.saveData === true;
const isMobileViewport = () => window.matchMedia("(max-width: 767px)").matches;
const isLowPower =
    saveData ||
    (typeof navigator.hardwareConcurrency === "number" && navigator.hardwareConcurrency <= 2) ||
    (typeof navigator.deviceMemory === "number" && navigator.deviceMemory <= 2);

const scriptEl = document.currentScript || document.querySelector("script[data-casita-3d-entry]");
const THREE_URL = scriptEl?.dataset.threeUrl || "/static/productos/js/vendor/three.module.min.js";

function hasWebGL() {
    try {
        const testCanvas = document.createElement("canvas");
        if (!window.WebGLRenderingContext) return false;
        const context = testCanvas.getContext("webgl2") || testCanvas.getContext("webgl");
        if (!context) return false;
        context.getExtension("WEBGL_lose_context")?.loseContext();
        return true;
    } catch {
        return false;
    }
}

function observeElementResize(element, callback) {
    if (typeof ResizeObserver !== "undefined") {
        try {
            const observer = new ResizeObserver(callback);
            observer.observe(element);
            return () => observer.disconnect();
        } catch {
            // Keep a window-resize fallback for browsers with partial support.
        }
    }

    window.addEventListener("resize", callback, { passive: true });
    return () => window.removeEventListener("resize", callback);
}

let threePromise = null;
function loadThree() {
    if (!threePromise) {
        threePromise = import(THREE_URL);
    }
    return threePromise;
}

/* --------------------------------------------------------------------------
   Synthetic Blender-style Softbox HDR Studio Environment via PMREMGenerator
   -------------------------------------------------------------------------- */
function buildStudioEnvironment(THREE, renderer) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();

    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0xf9eef2);

    const panelGeo = new THREE.PlaneGeometry(1, 1);

    const addSoftbox = (color, intensity, pos, scale, lookAt = [0, 0, 0]) => {
        const mat = new THREE.MeshBasicMaterial({
            color: new THREE.Color(color).multiplyScalar(intensity),
            side: THREE.DoubleSide,
        });
        const mesh = new THREE.Mesh(panelGeo, mat);
        mesh.position.set(...pos);
        mesh.scale.set(...scale);
        mesh.lookAt(...lookAt);
        envScene.add(mesh);
    };

    // Key softbox (warm rose-white top-left)
    addSoftbox(0xfff1f6, 3.2, [-6, 6, 5], [7, 5, 1]);
    // Fill softbox (champagne gold right)
    addSoftbox(0xffe9ba, 2.1, [7, 3, 4], [6, 4.5, 1]);
    // Petal-tinted rim strip
    addSoftbox(0xf2d5de, 2.2, [0, 5, -7], [10, 2.5, 1]);
    // Cream bounce floor
    addSoftbox(0xfff7f0, 1.35, [0, -6, 0], [18, 18, 1]);
    // Overhead diffuse ceiling
    addSoftbox(0xffffff, 1.6, [0, 9, 0], [14, 14, 1]);

    const envTarget = pmrem.fromScene(envScene, 0.045);
    panelGeo.dispose();
    envScene.traverse((obj) => {
        if (obj.material) obj.material.dispose();
    });
    pmrem.dispose();
    return envTarget.texture;
}

/* --------------------------------------------------------------------------
   Shared PBR Material Library (Blender Principled BSDF equivalents)
   -------------------------------------------------------------------------- */
function createMaterials(THREE) {
    return {
        boxRose: new THREE.MeshPhysicalMaterial({
            color: 0xf7b9d1,
            roughness: 0.42,
            metalness: 0.02,
            clearcoat: 0.25,
            clearcoatRoughness: 0.35,
            sheen: 0.35,
            sheenColor: new THREE.Color(0xffeaf2),
        }),
        boxCream: new THREE.MeshPhysicalMaterial({
            color: 0xfff4eb,
            roughness: 0.38,
            metalness: 0.02,
            clearcoat: 0.35,
            clearcoatRoughness: 0.3,
        }),
        boxPetal: new THREE.MeshPhysicalMaterial({
            color: 0xf0d9e1,
            roughness: 0.42,
            metalness: 0.02,
            clearcoat: 0.28,
            sheen: 0.3,
            sheenColor: new THREE.Color(0xfff2f5),
        }),
        satinRose: new THREE.MeshPhysicalMaterial({
            color: 0xd7467e,
            roughness: 0.26,
            metalness: 0.14,
            sheen: 0.9,
            sheenRoughness: 0.32,
            sheenColor: new THREE.Color(0xffb5d1),
            clearcoat: 0.45,
        }),
        champagneGold: new THREE.MeshPhysicalMaterial({
            color: 0xe6be70,
            roughness: 0.18,
            metalness: 0.92,
            clearcoat: 0.35,
            clearcoatRoughness: 0.14,
        }),
        pearl: new THREE.MeshPhysicalMaterial({
            color: 0xfff7f4,
            roughness: 0.14,
            metalness: 0.08,
            clearcoat: 1.0,
            clearcoatRoughness: 0.08,
            iridescence: 0.65,
            iridescenceIOR: 1.32,
        }),
        roseCrystal: new THREE.MeshPhysicalMaterial({
            color: 0xf599bc,
            roughness: 0.1,
            metalness: 0.05,
            clearcoat: 1.0,
            clearcoatRoughness: 0.06,
            transmission: 0.35,
            thickness: 0.6,
            ior: 1.48,
        }),
        marblePedestal: new THREE.MeshPhysicalMaterial({
            color: 0xfef8f4,
            roughness: 0.22,
            metalness: 0.04,
            clearcoat: 0.65,
            clearcoatRoughness: 0.18,
        }),
    };
}

/* --------------------------------------------------------------------------
   Procedural 3D Geometry Builders
   -------------------------------------------------------------------------- */
function buildRoundedBoxGeometry(THREE, w, h, d, radius = 0.08, bevel = 0.03) {
    const rw = w / 2 - radius;
    const rd = d / 2 - radius;
    const shape = new THREE.Shape();
    shape.moveTo(-rw, -rd - radius);
    shape.lineTo(rw, -rd - radius);
    shape.quadraticCurveTo(rw + radius, -rd - radius, rw + radius, -rd);
    shape.lineTo(rw + radius, rd);
    shape.quadraticCurveTo(rw + radius, rd + radius, rw, rd + radius);
    shape.lineTo(-rw, rd + radius);
    shape.quadraticCurveTo(-rw - radius, rd + radius, -rw - radius, rd);
    shape.lineTo(-rw - radius, -rd);
    shape.quadraticCurveTo(-rw - radius, -rd - radius, -rw, -rd - radius);

    const geo = new THREE.ExtrudeGeometry(shape, {
        depth: h,
        bevelEnabled: true,
        bevelThickness: bevel,
        bevelSize: bevel,
        bevelSegments: 4,
        curveSegments: 8,
    });
    geo.rotateX(-Math.PI / 2);
    geo.center();
    return geo;
}

function buildGiftBox(THREE, boxMat, ribbonMat, knotMat, size = 1.0) {
    const group = new THREE.Group();
    const bodyW = 0.95 * size;
    const bodyH = 0.68 * size;
    const lidH = 0.2 * size;

    const body = new THREE.Mesh(
        buildRoundedBoxGeometry(THREE, bodyW, bodyH, bodyW, 0.07 * size, 0.028 * size),
        boxMat,
    );
    body.position.y = -0.06 * size;
    group.add(body);

    const lid = new THREE.Mesh(
        buildRoundedBoxGeometry(THREE, bodyW * 1.07, lidH, bodyW * 1.07, 0.075 * size, 0.028 * size),
        boxMat,
    );
    lid.position.y = bodyH * 0.44;
    group.add(lid);

    // Crossed satin ribbons
    const ribThickness = 0.16 * size;
    const rib1 = new THREE.Mesh(
        new THREE.BoxGeometry(ribThickness, bodyH + lidH + 0.08 * size, bodyW * 1.14),
        ribbonMat,
    );
    rib1.position.y = 0.05 * size;
    group.add(rib1);

    const rib2 = new THREE.Mesh(
        new THREE.BoxGeometry(bodyW * 1.14, bodyH + lidH + 0.08 * size, ribThickness),
        ribbonMat,
    );
    rib2.position.y = 0.05 * size;
    group.add(rib2);

    // Sculpted 3D satin bow loops (4 petals via CatmullRomCurve3)
    const bowY = bodyH * 0.44 + lidH * 0.68;
    const bowGroup = new THREE.Group();
    bowGroup.position.y = bowY;

    for (let i = 0; i < 4; i += 1) {
        const angle = (i * Math.PI) / 2 + Math.PI / 4;
        const curve = new THREE.CatmullRomCurve3([
            new THREE.Vector3(0, 0, 0),
            new THREE.Vector3(0.2 * size, 0.24 * size, 0.06 * size),
            new THREE.Vector3(0.36 * size, 0.1 * size, 0),
            new THREE.Vector3(0.14 * size, -0.02 * size, -0.04 * size),
            new THREE.Vector3(0, 0, 0),
        ]);
        const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 20, 0.055 * size, 10, false), ribbonMat);
        tube.rotation.y = angle;
        tube.scale.y = 0.92;
        bowGroup.add(tube);
    }

    const knot = new THREE.Mesh(new THREE.SphereGeometry(0.11 * size, 18, 18), knotMat);
    knot.scale.set(1, 0.78, 1);
    knot.position.y = 0.04 * size;
    bowGroup.add(knot);

    group.add(bowGroup);
    return group;
}

function buildHeartGeometry(THREE, scale = 0.42) {
    const s = new THREE.Shape();
    s.moveTo(0, 0.35 * scale);
    s.bezierCurveTo(0, 0.58 * scale, -0.35 * scale, 0.78 * scale, -0.58 * scale, 0.52 * scale);
    s.bezierCurveTo(-0.82 * scale, 0.22 * scale, -0.55 * scale, -0.22 * scale, 0, -0.62 * scale);
    s.bezierCurveTo(0.55 * scale, -0.22 * scale, 0.82 * scale, 0.22 * scale, 0.58 * scale, 0.52 * scale);
    s.bezierCurveTo(0.35 * scale, 0.78 * scale, 0, 0.58 * scale, 0, 0.35 * scale);

    const geo = new THREE.ExtrudeGeometry(s, {
        depth: 0.24 * scale,
        bevelEnabled: true,
        bevelSegments: 5,
        steps: 1,
        bevelSize: 0.1 * scale,
        bevelThickness: 0.12 * scale,
        curveSegments: 16,
    });
    geo.center();
    return geo;
}

function buildStarGeometry(THREE, outerR = 0.18, innerR = 0.055, depth = 0.04) {
    const shape = new THREE.Shape();
    for (let i = 0; i < 8; i += 1) {
        const r = i % 2 === 0 ? outerR : innerR;
        const a = (i * Math.PI) / 4;
        const x = Math.cos(a) * r;
        const y = Math.sin(a) * r;
        if (i === 0) shape.moveTo(x, y);
        else shape.lineTo(x, y);
    }
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, {
        depth,
        bevelEnabled: true,
        bevelSize: depth * 0.45,
        bevelThickness: depth * 0.45,
        bevelSegments: 2,
    });
    geo.center();
    return geo;
}

function createStudioLights(THREE, scene) {
    const ambient = new THREE.HemisphereLight(0xfff5f9, 0xf2e1d5, 0.85);
    scene.add(ambient);

    const key = new THREE.DirectionalLight(0xfff0f5, 1.85);
    key.position.set(-4.5, 5.5, 6);
    scene.add(key);

    const fill = new THREE.DirectionalLight(0xffe7b8, 1.15);
    fill.position.set(5, 2.5, 4);
    scene.add(fill);

    const rim = new THREE.DirectionalLight(0xdcc8ff, 1.25);
    rim.position.set(0, 3, -5);
    scene.add(rim);
}

function createSoftGlowTexture(THREE) {
    const size = 64;
    const texCanvas = document.createElement("canvas");
    texCanvas.width = size;
    texCanvas.height = size;
    const ctx = texCanvas.getContext("2d");
    const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.28, "rgba(255,244,248,0.85)");
    grad.addColorStop(0.65, "rgba(255,220,235,0.22)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const texture = new THREE.CanvasTexture(texCanvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
}

function createContactShadowTexture(THREE) {
    const size = 128;
    const texCanvas = document.createElement("canvas");
    texCanvas.width = size;
    texCanvas.height = size;
    const ctx = texCanvas.getContext("2d");
    const grad = ctx.createRadialGradient(size / 2, size / 2, size * 0.08, size / 2, size / 2, size * 0.5);
    grad.addColorStop(0, "rgba(132,18,68,0.24)");
    grad.addColorStop(0.48, "rgba(132,18,68,0.11)");
    grad.addColorStop(1, "rgba(132,18,68,0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
    const texture = new THREE.CanvasTexture(texCanvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    return texture;
}

function disposeSceneResources(scene) {
    const geometries = new Set();
    const materials = new Set();
    const textures = new Set();
    scene.traverse((obj) => {
        if (obj.geometry) geometries.add(obj.geometry);
        if (obj.material) {
            const list = Array.isArray(obj.material) ? obj.material : [obj.material];
            list.forEach((mat) => {
                materials.add(mat);
                if (mat.map) textures.add(mat.map);
            });
        }
    });
    geometries.forEach((g) => g.dispose());
    textures.forEach((t) => t.dispose());
    materials.forEach((m) => m.dispose());
}

/* --------------------------------------------------------------------------
   Scene 1: Centered Vintage Hero 3D Studio (flanks text cleanly on desktop!)
   -------------------------------------------------------------------------- */
function mountHero3D(THREE) {
    const desktopHero = document.querySelector(".desktop-store-intro");
    const mobileHero = document.querySelector(".home-hero.hero-card");
    const host =
        desktopHero && getComputedStyle(desktopHero).display !== "none"
            ? desktopHero
            : mobileHero && getComputedStyle(mobileHero).display !== "none"
              ? mobileHero
              : null;
    if (!host || host.dataset.casita3dMounted === "true") return null;
    host.dataset.casita3dMounted = "true";

    const isMobile = isMobileViewport();
    const canvas = document.createElement("canvas");
    canvas.className = "casita-3d-hero-canvas";
    canvas.setAttribute("aria-hidden", "true");
    host.prepend(canvas);

    let renderer;
    try {
        renderer = new THREE.WebGLRenderer({
            canvas,
            alpha: true,
            antialias: !isMobile,
            powerPreference: "high-performance",
        });
    } catch {
        canvas.remove();
        return null;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1.5 : 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.06;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    host.classList.add("has-casita-3d");
    let contextLost = false;
    let rafId = null;

    const scene = new THREE.Scene();
    const envTex = buildStudioEnvironment(THREE, renderer);
    scene.environment = envTex;
    createStudioLights(THREE, scene);

    const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 40);
    camera.position.set(0, 0.28, 7.2);

    const mats = createMaterials(THREE);
    const items = [];

    // Winged groups keep the centered vintage typography crystal-clear at any width
    const leftWing = new THREE.Group();
    const rightWing = new THREE.Group();
    scene.add(leftWing, rightWing);

    // Left & Right procedural gift boxes with sculpted satin bows
    const leftBox = buildGiftBox(THREE, mats.boxRose, mats.satinRose, mats.champagneGold, isMobile ? 0.62 : 0.96);
    leftBox.position.set(isMobile ? 0 : -0.15, isMobile ? 0.1 : -0.22, -0.25);
    leftBox.rotation.set(0.24, 0.52, -0.09);
    leftWing.add(leftBox);
    items.push({ obj: leftBox, baseY: leftBox.position.y, rotY: 0.52, speed: 0.85, amp: 0.11, phase: 0 });

    const rightBox = buildGiftBox(THREE, mats.boxCream, mats.champagneGold, mats.satinRose, isMobile ? 0.58 : 0.92);
    rightBox.position.set(isMobile ? 0 : 0.15, isMobile ? -0.1 : -0.18, -0.15);
    rightBox.rotation.set(0.18, -0.56, 0.08);
    rightWing.add(rightBox);
    items.push({ obj: rightBox, baseY: rightBox.position.y, rotY: -0.56, speed: 0.78, amp: 0.12, phase: 2.1 });

    // Beveled glossy rose crystal heart + champagne gold heart
    const heartGeo = buildHeartGeometry(THREE, isMobile ? 0.34 : 0.48);
    const heartLeft = new THREE.Mesh(heartGeo, mats.roseCrystal);
    heartLeft.position.set(isMobile ? 0.45 : 1.08, isMobile ? -0.68 : 0.62, 0.55);
    heartLeft.rotation.set(0.15, 0.4, -0.16);
    leftWing.add(heartLeft);
    items.push({ obj: heartLeft, baseY: heartLeft.position.y, rotY: 0.4, speed: 1.15, amp: 0.12, phase: 1.2 });

    const heartRight = new THREE.Mesh(heartGeo, mats.champagneGold);
    heartRight.scale.setScalar(0.72);
    heartRight.position.set(isMobile ? -0.45 : -1.04, isMobile ? 0.66 : 0.68, 0.42);
    heartRight.rotation.set(-0.1, -0.35, 0.18);
    rightWing.add(heartRight);
    items.push({ obj: heartRight, baseY: heartRight.position.y, rotY: -0.35, speed: 1.05, amp: 0.11, phase: 3.4 });

    // Decorative pearls & lavender mini spheres
    const pearlGeo = new THREE.SphereGeometry(0.16, 20, 20);
    const sphereSpecs = isMobile
        ? [
              [leftWing, 0.25, -0.35, 0.75, mats.pearl, 0.85],
              [rightWing, -0.25, 0.32, 0.68, mats.boxPetal, 0.9],
          ]
        : [
              [leftWing, 0.95, -0.68, 0.7, mats.pearl, 1.05],
              [leftWing, -1.02, 0.72, -0.5, mats.boxPetal, 1.28],
              [rightWing, -0.92, -0.68, 0.74, mats.champagneGold, 0.76],
              [rightWing, 1.02, 0.76, -0.65, mats.pearl, 1.25],
          ];
    sphereSpecs.forEach(([parent, x, y, z, mat, sc], idx) => {
        const sp = new THREE.Mesh(pearlGeo, mat);
        sp.position.set(x, y, z);
        sp.scale.setScalar(sc);
        parent.add(sp);
        items.push({ obj: sp, baseY: y, rotY: 0, speed: 1.1 + idx * 0.12, amp: 0.09, phase: idx * 1.4 });
    });

    // Champagne 4-point floating stars
    const starGeo = buildStarGeometry(THREE, 0.15, 0.045, 0.032);
    const starSpecs = isMobile
        ? [
              [leftWing, 0.55, 0.76, 0.4],
              [rightWing, -0.55, -0.78, 0.4],
          ]
        : [
              [leftWing, 1.42, -0.02, 0.65],
              [leftWing, -1.18, -0.46, 0.25],
              [rightWing, -1.36, 0.08, 0.75],
              [rightWing, 1.18, -0.38, 0.2],
          ];
    starSpecs.forEach(([parent, x, y, z], idx) => {
        const star = new THREE.Mesh(starGeo, mats.champagneGold);
        star.position.set(x, y, z);
        parent.add(star);
        items.push({ obj: star, baseY: y, rotY: idx * 0.7, speed: 1.45, amp: 0.08, phase: idx * 1.7 });
    });

    // Soft glowing radial bokeh dust particles
    const glowTex = createSoftGlowTexture(THREE);
    const particleCount = isMobile ? 22 : 48;
    const positions = new Float32Array(particleCount * 3);
    const pColors = new Float32Array(particleCount * 3);
    const cList = [new THREE.Color(0xf9a8c7), new THREE.Color(0xffe096), new THREE.Color(0xffffff), new THREE.Color(0xdcccf8)];
    for (let i = 0; i < particleCount; i += 1) {
        positions[i * 3] = (Math.random() - 0.5) * 14;
        positions[i * 3 + 1] = (Math.random() - 0.5) * 3.1;
        positions[i * 3 + 2] = (Math.random() - 0.5) * 3.8;
        const c = cList[i % cList.length];
        pColors[i * 3] = c.r;
        pColors[i * 3 + 1] = c.g;
        pColors[i * 3 + 2] = c.b;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    pGeo.setAttribute("color", new THREE.BufferAttribute(pColors, 3));
    const pMat = new THREE.PointsMaterial({
        size: isMobile ? 0.16 : 0.19,
        map: glowTex,
        vertexColors: true,
        transparent: true,
        opacity: 0.82,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
    });
    const dust = new THREE.Points(pGeo, pMat);
    scene.add(dust);

    // Camera pointer parallax
    const camTarget = { x: 0, y: 0.28 };
    const onPointer = (event) => {
        if (event.pointerType === "touch") return;
        const rect = host.getBoundingClientRect();
        const nx = (event.clientX - rect.left) / Math.max(1, rect.width) - 0.5;
        const ny = (event.clientY - rect.top) / Math.max(1, rect.height) - 0.5;
        camTarget.x = nx * 0.65;
        camTarget.y = 0.28 - ny * 0.24;
    };
    const onLeave = () => {
        camTarget.x = 0;
        camTarget.y = 0.28;
    };
    if (!isMobile) {
        host.addEventListener("pointermove", onPointer, { passive: true });
        host.addEventListener("pointerleave", onLeave, { passive: true });
    }

    const resize = () => {
        const rect = host.getBoundingClientRect();
        if (rect.width < 1 || rect.height < 1 || contextLost) return;
        const w = rect.width;
        const h = rect.height;
        renderer.setSize(w, h, false);
        const aspect = w / h;
        camera.aspect = aspect;
        // Dynamically compute frustum so 3D wings frame centered copy cleanly
        camera.position.z = aspect > 4 ? 6.1 : aspect > 2.5 ? 6.8 : 8.4;
        camera.updateProjectionMatrix();

        const halfH = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.position.z;
        const halfW = halfH * aspect;
        if (aspect < 1.2) {
            leftWing.position.set(-Math.max(1.3, halfW * 0.78), halfH * 0.42, -0.3);
            rightWing.position.set(Math.max(1.3, halfW * 0.78), -halfH * 0.36, -0.3);
            leftWing.scale.setScalar(0.86);
            rightWing.scale.setScalar(0.86);
        } else {
            const wingX = Math.max(4.4, Math.min(halfW * 0.73, 7.1));
            const wingScale = Math.min(1.08, Math.max(0.82, halfH / 1.85));
            leftWing.position.set(-wingX, 0, 0);
            rightWing.position.set(wingX, 0, 0);
            leftWing.scale.setScalar(wingScale);
            rightWing.scale.setScalar(wingScale);
        }
    };
    resize();
    const stopResizeObservation = observeElementResize(host, resize);

    let visible = true;
    const startTime = performance.now();
    const onContextLost = () => {
        contextLost = true;
        host.classList.remove("has-casita-3d");
        host.classList.add("casita-3d-context-lost");
        if (rafId !== null) cancelAnimationFrame(rafId);
        rafId = null;
    };
    canvas.addEventListener("webglcontextlost", onContextLost, { once: true });

    const animate = (now) => {
        if (!visible || document.hidden || contextLost) {
            rafId = null;
            return;
        }
        const elapsed = (now - startTime) * 0.001;
        // Cinematic ease-out entrance over first 1.2s
        const intro = Math.min(1, elapsed / 1.15);
        const ease = 1 - Math.pow(1 - intro, 3);

        camera.position.x += (camTarget.x - camera.position.x) * 0.05;
        camera.position.y += (camTarget.y - camera.position.y) * 0.05;
        camera.lookAt(0, 0, 0);

        for (let i = 0; i < items.length; i += 1) {
            const it = items[i];
            const itemScale = it.obj.userData.baseScale ?? 1;
            it.obj.position.y = it.baseY + Math.sin(elapsed * it.speed + it.phase) * it.amp - (1 - ease) * 0.45;
            it.obj.rotation.y = it.rotY + Math.sin(elapsed * 0.55 + it.phase) * 0.24;
            if (intro < 1) {
                it.obj.scale.setScalar(itemScale * (0.2 + 0.8 * ease));
            }
        }
        dust.rotation.y = elapsed * 0.035;
        dust.position.y = Math.sin(elapsed * 0.4) * 0.08;

        renderer.render(scene, camera);
        rafId = window.requestAnimationFrame(animate);
    };

    // Save natural scales for entrance choreography
    items.forEach((it) => {
        it.obj.userData.baseScale = it.obj.scale.x;
    });

    const start = () => {
        if (rafId === null && visible && !document.hidden && !contextLost) {
            rafId = window.requestAnimationFrame(animate);
        }
    };

    const io = new IntersectionObserver(
        (entries) => {
            visible = entries[0]?.isIntersecting === true;
            if (visible) start();
        },
        { threshold: 0.02 },
    );
    io.observe(host);
    document.addEventListener("visibilitychange", start);
    start();

    return () => {
        io.disconnect();
        if (rafId !== null) cancelAnimationFrame(rafId);
        stopResizeObservation();
        canvas.removeEventListener("webglcontextlost", onContextLost);
        host.removeEventListener("pointermove", onPointer);
        host.removeEventListener("pointerleave", onLeave);
        document.removeEventListener("visibilitychange", start);
        host.classList.remove("has-casita-3d");
        host.classList.remove("casita-3d-context-lost");
        delete host.dataset.casita3dMounted;
        disposeSceneResources(scene);
        envTex.dispose();
        renderer.dispose();
    };
}

/* --------------------------------------------------------------------------
   Scene 2: Featured Product 3D Circular Studio Pedestal
   -------------------------------------------------------------------------- */
function mountSpotlightPedestal(THREE) {
    const stage = document.querySelector("[data-casita-3d-spotlight]");
    if (!stage || stage.dataset.casita3dMounted === "true") return null;
    stage.dataset.casita3dMounted = "true";

    const imageUrl = stage.dataset.productImage || "";
    if (!imageUrl) return null;

    const canvas = stage.querySelector("[data-spotlight-canvas]");
    if (!canvas) return null;

    let renderer;
    try {
        renderer = new THREE.WebGLRenderer({
            canvas,
            alpha: true,
            antialias: true,
            powerPreference: "high-performance",
        });
    } catch {
        stage.classList.add("is-fallback");
        return null;
    }

    const isMobile = isMobileViewport();
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile ? 1.5 : 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    let renderUnavailable = false;
    let visible = false;
    let rafId = null;
    const onContextLost = () => {
        renderUnavailable = true;
        stage.classList.remove("is-3d-ready");
        stage.classList.add("is-fallback");
        if (rafId !== null) cancelAnimationFrame(rafId);
        rafId = null;
    };
    canvas.addEventListener("webglcontextlost", onContextLost, { once: true });

    const scene = new THREE.Scene();
    const envTex = buildStudioEnvironment(THREE, renderer);
    scene.environment = envTex;
    createStudioLights(THREE, scene);

    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 30);
    camera.position.set(0, 1.15, 5.2);
    camera.lookAt(0, 0.25, 0);

    const mats = createMaterials(THREE);
    const turntable = new THREE.Group();
    scene.add(turntable);

    // Tiered circular marble studio pedestal with champagne gold trim rings
    const baseDisc = new THREE.Mesh(new THREE.CylinderGeometry(1.45, 1.58, 0.2, 48), mats.marblePedestal);
    baseDisc.position.y = -0.78;
    turntable.add(baseDisc);

    const midDisc = new THREE.Mesh(new THREE.CylinderGeometry(1.16, 1.24, 0.14, 48), mats.boxRose);
    midDisc.position.y = -0.62;
    turntable.add(midDisc);

    const goldRing = new THREE.Mesh(new THREE.TorusGeometry(1.2, 0.032, 16, 64), mats.champagneGold);
    goldRing.rotation.x = Math.PI / 2;
    goldRing.position.y = -0.56;
    turntable.add(goldRing);

    const lowerRing = new THREE.Mesh(new THREE.TorusGeometry(1.52, 0.022, 14, 64), mats.champagneGold);
    lowerRing.rotation.x = Math.PI / 2;
    lowerRing.position.y = -0.69;
    turntable.add(lowerRing);

    // Soft grounded contact shadow beneath circular pedestal
    const shadowDisc = new THREE.Mesh(
        new THREE.CircleGeometry(2.15, 48),
        new THREE.MeshBasicMaterial({
            map: createContactShadowTexture(THREE),
            transparent: true,
            depthWrite: false,
        }),
    );
    shadowDisc.rotation.x = -Math.PI / 2;
    shadowDisc.position.y = -0.9;
    scene.add(shadowDisc);

    // Real Django product photograph mounted in a floating beveled glass showcase frame
    const loader = new THREE.TextureLoader();
    const frameGroup = new THREE.Group();
    frameGroup.position.y = 0.34;
    turntable.add(frameGroup);

    const goldFrame = new THREE.Mesh(
        buildRoundedBoxGeometry(THREE, 1.68, 1.68, 0.07, 0.12, 0.025),
        mats.champagneGold,
    );
    frameGroup.add(goldFrame);

    const backing = new THREE.Mesh(
        buildRoundedBoxGeometry(THREE, 1.56, 1.56, 0.085, 0.1, 0.015),
        mats.boxCream,
    );
    frameGroup.add(backing);

    loader.load(
        imageUrl,
        (tex) => {
            tex.colorSpace = THREE.SRGBColorSpace;
            tex.anisotropy = Math.min(4, renderer.capabilities.getMaxAnisotropy());
            const imgAspect = tex.image && tex.image.height ? tex.image.width / tex.image.height : 1;
            const maxDim = 1.44;
            const planeW = imgAspect >= 1 ? maxDim : maxDim * imgAspect;
            const planeH = imgAspect >= 1 ? maxDim / imgAspect : maxDim;
            const photoGeo = new THREE.PlaneGeometry(planeW, planeH);
            const photoMat = new THREE.MeshStandardMaterial({
                map: tex,
                roughness: 0.35,
                metalness: 0.04,
            });
            const frontPhoto = new THREE.Mesh(photoGeo, photoMat);
            frontPhoto.position.z = 0.062;
            frameGroup.add(frontPhoto);

            const backPhoto = new THREE.Mesh(photoGeo, photoMat);
            backPhoto.rotation.y = Math.PI;
            backPhoto.position.z = -0.062;
            frameGroup.add(backPhoto);
            stage.classList.add("is-3d-ready");
        },
        undefined,
        () => {
            renderUnavailable = true;
            stage.classList.remove("is-3d-ready");
            stage.classList.add("is-fallback");
            if (rafId !== null) cancelAnimationFrame(rafId);
            rafId = null;
        },
    );

    // Orbiting luxury accents (mini crystal heart, pearl & gold stars)
    const orbitGroup = new THREE.Group();
    scene.add(orbitGroup);

    const heartMesh = new THREE.Mesh(buildHeartGeometry(THREE, 0.24), mats.roseCrystal);
    heartMesh.position.set(1.52, 0.22, 0.55);
    orbitGroup.add(heartMesh);

    const pearlMesh = new THREE.Mesh(new THREE.SphereGeometry(0.14, 22, 22), mats.pearl);
    pearlMesh.position.set(-1.45, -0.05, 0.65);
    orbitGroup.add(pearlMesh);

    const starGeo = buildStarGeometry(THREE, 0.12, 0.036, 0.025);
    const star1 = new THREE.Mesh(starGeo, mats.champagneGold);
    star1.position.set(-1.25, 0.92, 0.3);
    orbitGroup.add(star1);

    const star2 = new THREE.Mesh(starGeo, mats.champagneGold);
    star2.position.set(1.28, 0.98, -0.35);
    orbitGroup.add(star2);

    // Ambient glowing bokeh sparkles orbiting the pedestal
    const sGlowTex = createSoftGlowTexture(THREE);
    const sCount = isMobile ? 16 : 28;
    const sPos = new Float32Array(sCount * 3);
    const sCol = new Float32Array(sCount * 3);
    const sPalette = [new THREE.Color(0xf9a8c7), new THREE.Color(0xffe096), new THREE.Color(0xffffff)];
    for (let i = 0; i < sCount; i += 1) {
        const radius = 1.45 + Math.random() * 0.95;
        const angle = (i / sCount) * Math.PI * 2;
        sPos[i * 3] = Math.cos(angle) * radius;
        sPos[i * 3 + 1] = -0.5 + Math.random() * 1.9;
        sPos[i * 3 + 2] = Math.sin(angle) * radius;
        const c = sPalette[i % sPalette.length];
        sCol[i * 3] = c.r;
        sCol[i * 3 + 1] = c.g;
        sCol[i * 3 + 2] = c.b;
    }
    const sGeo = new THREE.BufferGeometry();
    sGeo.setAttribute("position", new THREE.BufferAttribute(sPos, 3));
    sGeo.setAttribute("color", new THREE.BufferAttribute(sCol, 3));
    const sMat = new THREE.PointsMaterial({
        size: isMobile ? 0.14 : 0.17,
        map: sGlowTex,
        vertexColors: true,
        transparent: true,
        opacity: 0.78,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
    });
    const sparkleRing = new THREE.Points(sGeo, sMat);
    orbitGroup.add(sparkleRing);

    // Interactive gentle pointer orbit
    let targetRotY = 0;
    let pointerActive = false;
    const onMove = (e) => {
        if (e.pointerType === "touch") return;
        const rect = stage.getBoundingClientRect();
        const nx = (e.clientX - rect.left) / Math.max(1, rect.width) - 0.5;
        targetRotY = nx * 1.1;
        pointerActive = true;
    };
    const onLeave = () => {
        pointerActive = false;
    };
    stage.addEventListener("pointermove", onMove, { passive: true });
    stage.addEventListener("pointerleave", onLeave, { passive: true });

    const resize = () => {
        const rect = canvas.parentElement.getBoundingClientRect();
        if (rect.width < 1 || rect.height < 1 || renderUnavailable) return;
        const w = rect.width;
        const h = rect.height;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
    };
    resize();
    const stopResizeObservation = observeElementResize(canvas.parentElement, resize);

    const startTime = performance.now();

    const animate = (now) => {
        if (!visible || document.hidden || renderUnavailable) {
            rafId = null;
            return;
        }
        const elapsed = (now - startTime) * 0.001;
        if (pointerActive) {
            turntable.rotation.y += (targetRotY - turntable.rotation.y) * 0.08;
        } else {
            turntable.rotation.y = Math.sin(elapsed * 0.52) * 0.48;
        }
        frameGroup.position.y = 0.34 + Math.sin(elapsed * 1.15) * 0.075;
        orbitGroup.rotation.y = elapsed * 0.38;
        heartMesh.position.y = 0.22 + Math.sin(elapsed * 1.5) * 0.1;
        pearlMesh.position.y = -0.05 + Math.cos(elapsed * 1.2) * 0.09;
        star1.rotation.z = elapsed * 0.7;
        star2.rotation.z = -elapsed * 0.6;

        renderer.render(scene, camera);
        rafId = window.requestAnimationFrame(animate);
    };

    const start = () => {
        if (rafId === null && visible && !document.hidden && !renderUnavailable) {
            rafId = window.requestAnimationFrame(animate);
        }
    };

    const io = new IntersectionObserver(
        (entries) => {
            visible = entries[0]?.isIntersecting === true;
            if (visible) start();
        },
        { threshold: 0.08 },
    );
    io.observe(stage);
    document.addEventListener("visibilitychange", start);

    return () => {
        io.disconnect();
        if (rafId !== null) cancelAnimationFrame(rafId);
        stopResizeObservation();
        canvas.removeEventListener("webglcontextlost", onContextLost);
        stage.removeEventListener("pointermove", onMove);
        stage.removeEventListener("pointerleave", onLeave);
        document.removeEventListener("visibilitychange", start);
        delete stage.dataset.casita3dMounted;
        disposeSceneResources(scene);
        envTex.dispose();
        renderer.dispose();
    };
}

/* --------------------------------------------------------------------------
   Lazy Bootstrap (never blocks LCP or initial paint)
   -------------------------------------------------------------------------- */
function bootstrap() {
    if (prefersReducedMotion || isLowPower || !hasWebGL()) {
        document.querySelectorAll("[data-casita-3d-spotlight]").forEach((el) => {
            el.classList.add("is-fallback");
        });
        return;
    }
    const needs3D =
        document.querySelector(".desktop-store-intro, .home-hero.hero-card, [data-casita-3d-spotlight]");
    if (!needs3D) return;

    const cleanups = [];
    const run = async () => {
        try {
            const THREE = await loadThree();
            const heroCleanup = mountHero3D(THREE);
            const spotlightCleanup = mountSpotlightPedestal(THREE);
            if (heroCleanup) cleanups.push(heroCleanup);
            if (spotlightCleanup) cleanups.push(spotlightCleanup);
        } catch {
            document.querySelectorAll("[data-casita-3d-spotlight]").forEach((el) => {
                el.classList.add("is-fallback");
            });
        }
    };

    if ("requestIdleCallback" in window) {
        window.requestIdleCallback(run, { timeout: 900 });
    } else {
        window.setTimeout(run, 180);
    }

    window.addEventListener("pagehide", () => {
        cleanups.forEach((fn) => fn());
    });
}

bootstrap();
