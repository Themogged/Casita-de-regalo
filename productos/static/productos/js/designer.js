(() => {
    "use strict";

    const designer = document.querySelector("[data-gift-designer]");
    if (!designer) return;

    const whatsappBase = (designer.dataset.whatsappUrl || "").split("?")[0];
    const catalogBaseUrl = designer.dataset.catalogUrl || "/catalogo/";
    const products = Array.from(designer.querySelectorAll("[data-designer-product]"));
    const previewFrame = designer.querySelector("[data-designer-preview-frame]");
    const previewImage = designer.querySelector("[data-designer-preview-image]");
    const previewTitle = designer.querySelector("[data-designer-title]");
    const previewSummary = designer.querySelector("[data-designer-summary]");
    const previewTags = designer.querySelector("[data-designer-tags]");
    const previewStatus = designer.querySelector("[data-designer-status]");
    const briefOccasion = designer.querySelector("[data-designer-brief-occasion]");
    const briefBudget = designer.querySelector("[data-designer-brief-budget]");
    const briefStyle = designer.querySelector("[data-designer-brief-style]");
    const briefColor = designer.querySelector("[data-designer-brief-color]");
    const briefElements = designer.querySelector("[data-designer-brief-elements]");
    const briefExtras = designer.querySelector("[data-designer-brief-extras]");
    const whatsappLinks = Array.from(document.querySelectorAll("[data-designer-whatsapp]"));
    const catalogLink = designer.querySelector("[data-designer-catalog]");
    const detailLink = designer.querySelector("[data-designer-detail-link]");
    const colorNameNode = designer.querySelector("[data-designer-color-name]");
    const mobileTitle = designer.querySelector("[data-designer-mobile-title]");
    const mobileMeta = designer.querySelector("[data-designer-mobile-meta]");
    const presetButtons = Array.from(designer.querySelectorAll("[data-designer-preset]"));
    const resetButton = designer.querySelector("[data-designer-reset]");
    const moreBasesButton = designer.querySelector("[data-designer-more-bases]");
    let manualProduct = null;

    const PRESETS = {
        cumple: {
            occasion: "cumpleanos",
            budget: "100000",
            style: "delicado",
            color: "#f9a8c7",
            elements: ["globos", "desayuno"],
            extras: ["mensaje", "topper"],
        },
        amor: {
            occasion: "amor",
            budget: "150000",
            style: "romantico",
            color: "#ef5f73",
            elements: ["flores", "luces"],
            extras: ["mensaje", "empaque"],
        },
        infantil: {
            occasion: "ninos",
            budget: "65000",
            style: "divertido",
            color: "#93c5fd",
            elements: ["globos", "peluche"],
            extras: ["mensaje", "topper"],
        },
        mama: {
            occasion: "mama",
            budget: "100000",
            style: "elegante",
            color: "#c4b5fd",
            elements: ["flores", "frutas"],
            extras: ["mensaje", "empaque"],
        },
    };

    const setRadio = (name, value) => {
        const input = designer.querySelector(`input[type="radio"][name="${name}"][value="${value}"]`);
        if (input) input.checked = true;
    };

    const setCheckboxes = (name, values) => {
        const target = new Set(values);
        designer.querySelectorAll(`input[type="checkbox"][name="${name}"]`).forEach((input) => {
            input.checked = target.has(input.value);
        });
    };

    const applyPreset = (presetKey) => {
        const preset = PRESETS[presetKey];
        if (!preset) return;
        setRadio("designer_occasion", preset.occasion);
        setRadio("designer_budget", preset.budget);
        setRadio("designer_style", preset.style);
        setRadio("designer_color", preset.color);
        setCheckboxes("designer_elements", preset.elements);
        setCheckboxes("designer_extras", preset.extras);
        manualProduct = null;
        presetButtons.forEach((btn) => {
            btn.classList.toggle("is-active", btn.dataset.designerPreset === presetKey);
        });
        updatePreview();
        designer.dispatchEvent(new Event("change", { bubbles: true }));
    };

    const checked = (name) => designer.querySelector(`[name="${name}"]:checked`);
    const checkedValues = (name) => Array.from(designer.querySelectorAll(`[name="${name}"]:checked`));
    const labelOf = (input) => input?.dataset.label || input?.value || "";
    const productTags = (product) => (product.dataset.tags || "").split(/\s+/).filter(Boolean);
    const productPrice = (product) => Number(product.dataset.price || 0);

    const priceRange = (budget) => {
        const value = Number(budget || 0);
        if (value <= 65000) return "menos_80";
        if (value <= 100000) return "80_120";
        if (value <= 150000) return "120_170";
        return "mas_170";
    };

    const scoreProduct = (product, state) => {
        const tags = productTags(product);
        let score = 0;
        if (tags.includes(state.occasion)) score += 5;
        state.elements.forEach((element) => {
            if (tags.includes(element.value)) score += 3;
        });
        if (productPrice(product) <= Number(state.budget?.value || 0)) score += 3;
        if (state.style === "elegante" && tags.includes("hombre")) score += 1;
        return score;
    };

    const currentState = () => {
        const occasion = checked("designer_occasion");
        const budget = checked("designer_budget");
        const style = checked("designer_style");
        const color = checked("designer_color");
        const elements = checkedValues("designer_elements");
        const extras = checkedValues("designer_extras");
        return {
            occasion: occasion?.value || "cumpleanos",
            occasionLabel: labelOf(occasion),
            budget,
            budgetLabel: labelOf(budget),
            style: style?.value || "delicado",
            styleLabel: labelOf(style),
            color: color?.value || "#f9a8c7",
            colorLabel: labelOf(color),
            elements,
            elementLabels: elements.map(labelOf),
            extras,
            extraLabels: extras.map(labelOf),
        };
    };

    const matchLabel = (product, activeProduct, score) => {
        if (manualProduct === product) return "Modelo elegido";
        if (product === activeProduct || score >= 8) return "Sugerido para tu idea";
        if (score >= 5) return "Buen ajuste";
        return product.dataset.guideLabel || "Referencia";
    };

    const setActiveProduct = (activeProduct, scores) => {
        products.forEach((product) => {
            product.classList.toggle("is-active", product === activeProduct);
            const score = scores.get(product) || 0;
            const scoreNode = product.querySelector("[data-match-score]");
            if (scoreNode) {
                scoreNode.textContent = matchLabel(product, activeProduct, score);
            }
        });
    };

    const updatePreview = () => {
        const state = currentState();
        const scores = new Map(products.map((product) => [product, scoreProduct(product, state)]));
        const availableProducts = products.filter((product) => !product.hidden);
        const recommendationPool = availableProducts.length ? availableProducts : products;
        const recommended = recommendationPool
            .slice()
            .sort((a, b) => (scores.get(b) || 0) - (scores.get(a) || 0) || productPrice(a) - productPrice(b))[0];
        const activeProduct = manualProduct || recommended;

        if (previewFrame) previewFrame.style.setProperty("--designer-color", state.color);
        setActiveProduct(activeProduct, scores);

        const productName = activeProduct?.dataset.name || "Detalle personalizado";
        const productCategory = activeProduct?.dataset.category || "Detalle personalizado";
        const productPriceLabel = activeProduct?.dataset.priceLabel || "valor inicial por confirmar";
        const imageUrl = activeProduct?.dataset.image || "";
        const elementText = state.elementLabels.length ? state.elementLabels.join(", ") : "acabados personalizados";
        const extrasText = state.extraLabels.length ? state.extraLabels.join(", ") : "acabados por definir";

        if (previewImage) {
            previewImage.replaceChildren();
            if (imageUrl) {
                const img = document.createElement("img");
                img.src = imageUrl;
                img.alt = productName;
                previewImage.append(img);
            } else {
                const empty = document.createElement("span");
                empty.className = "designer-preview-empty";
                empty.textContent = "Modelo visual pendiente de imagen";
                previewImage.append(empty);
            }
        }
        if (previewTitle) previewTitle.textContent = `${productName} personalizado`;
        if (previewSummary) {
            previewSummary.textContent = `Modelo inicial: ${productName}. Lo ajustamos para ${state.occasionLabel} con ${elementText}, estilo ${state.styleLabel}, tonos ${state.colorLabel} y valor desde ${productPriceLabel}.`;
        }
        if (previewTags) {
            const tags = [
                state.occasionLabel,
                state.budgetLabel,
                state.styleLabel,
                state.colorLabel,
                ...state.elementLabels,
                ...state.extraLabels,
                productCategory,
            ]
                .filter(Boolean)
                .slice(0, 9);
            const tagNodes = tags.map((tag) => {
                const span = document.createElement("span");
                span.className = "designer-tag";
                span.textContent = tag;
                return span;
            });
            previewTags.replaceChildren(...tagNodes);
        }
        if (previewStatus) previewStatus.textContent = activeProduct ? "Idea lista" : "Por armar";
        if (colorNameNode) {
            const label = state.colorLabel || "Rosa suave";
            colorNameNode.textContent = label.charAt(0).toUpperCase() + label.slice(1);
        }
        if (detailLink) {
            const productUrl = activeProduct?.dataset.url || "";
            detailLink.href = productUrl || catalogBaseUrl;
            detailLink.hidden = !productUrl;
        }
        if (mobileTitle) mobileTitle.textContent = productName;
        if (mobileMeta) mobileMeta.textContent = `${state.occasionLabel} · desde ${productPriceLabel}`;
        if (briefOccasion) briefOccasion.textContent = state.occasionLabel || "Por definir";
        if (briefBudget) briefBudget.textContent = state.budgetLabel || "Por definir";
        if (briefStyle) briefStyle.textContent = state.styleLabel || "Por definir";
        if (briefColor) briefColor.textContent = state.colorLabel || "Por definir";
        if (briefElements) briefElements.textContent = elementText;
        if (briefExtras) briefExtras.textContent = extrasText;

        if (whatsappLinks.length && whatsappBase) {
            const message = [
                "Hola, quiero cotizar esta idea de regalo personalizado.",
                `Ocasión: ${state.occasionLabel}.`,
                `Presupuesto: ${state.budgetLabel}.`,
                `Estilo: ${state.styleLabel}.`,
                `Color principal: ${state.colorLabel}.`,
                `Elementos: ${elementText}.`,
                `Acabados especiales: ${extrasText}.`,
                `Modelo inicial elegido: ${productName}.`,
                "Me gustaría confirmar disponibilidad, precio final y entrega.",
            ].join(" ");
            whatsappLinks.forEach((link) => {
                link.href = `${whatsappBase}?text=${encodeURIComponent(message)}`;
            });
        }
        if (catalogLink) {
            const params = new URLSearchParams();
            params.set("ocasion", state.occasion);
            params.set("presupuesto", priceRange(state.budget?.value));
            state.elements.forEach((element) => params.append("atributos", element.value));
            catalogLink.href = `${catalogBaseUrl}?${params.toString()}#catalogo`;
        }
    };

    designer.addEventListener("change", (event) => {
        if (!event.target?.matches?.("input")) return;
        manualProduct = null;
        presetButtons.forEach((btn) => btn.classList.remove("is-active"));
        updatePreview();
    });

    presetButtons.forEach((btn) => {
        btn.addEventListener("click", () => applyPreset(btn.dataset.designerPreset));
    });

    resetButton?.addEventListener("click", () => {
        applyPreset("cumple");
        presetButtons.forEach((btn) => btn.classList.remove("is-active"));
    });

    products.forEach((product) => {
        product.addEventListener("click", () => {
            manualProduct = product;
            updatePreview();
        });
    });

    if (moreBasesButton) {
        moreBasesButton.addEventListener("click", () => {
            designer.querySelectorAll("[data-designer-extra]").forEach((product) => {
                product.hidden = false;
            });
            moreBasesButton.hidden = true;
            updatePreview();
        });
    }

    updatePreview();
})();
