document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
        const slides = Array.from(gallery.querySelectorAll("[data-gallery-image]"));
        const thumbs = Array.from(gallery.querySelectorAll("[data-gallery-thumb]"));
        const prev = gallery.querySelector("[data-gallery-prev]");
        const next = gallery.querySelector("[data-gallery-next]");

        if (slides.length <= 1) {
            return;
        }

        let currentIndex = slides.findIndex(function (slide) {
            return !slide.hidden;
        });

        if (currentIndex < 0) {
            currentIndex = 0;
        }

        const renderGallery = function (index) {
            currentIndex = (index + slides.length) % slides.length;

            slides.forEach(function (slide, slideIndex) {
                slide.hidden = slideIndex !== currentIndex;
            });

            thumbs.forEach(function (thumb, thumbIndex) {
                thumb.classList.toggle("is-active", thumbIndex === currentIndex);
            });
        };

        prev?.addEventListener("click", function () {
            renderGallery(currentIndex - 1);
        });

        next?.addEventListener("click", function () {
            renderGallery(currentIndex + 1);
        });

        thumbs.forEach(function (thumb) {
            thumb.addEventListener("click", function () {
                renderGallery(Number(thumb.dataset.galleryIndex || 0));
            });
        });

        renderGallery(currentIndex);
    });
});
