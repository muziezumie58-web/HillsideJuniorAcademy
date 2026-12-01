/**
 * Hillside Junior Academy — Lightweight Vanilla JS
 * Handles mobile navigation drawer, desktop dropdown menus, gallery lightbox,
 * tap-to-load campus map, cookie acknowledgement, alert dismissal, and forms.
 */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    // Rotate the decorative homepage hero backgrounds when motion is allowed.
    var heroImage = document.querySelector(".hero-bg-img");
    if (heroImage && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      var heroSlides = (heroImage.getAttribute("data-hero-slides") || "").split("|");
      if (heroSlides.length > 1) {
        var currentHeroSlide = 0;
        window.setInterval(function () {
          if (document.hidden) return;

          var nextHeroSlide = (currentHeroSlide + 1) % heroSlides.length;
          var preloadedImage = new Image();
          preloadedImage.onload = function () {
            heroImage.classList.add("is-transitioning");
            window.setTimeout(function () {
              heroImage.src = heroSlides[nextHeroSlide];
              heroImage.classList.remove("is-transitioning");
              currentHeroSlide = nextHeroSlide;
            }, 650);
          };
          preloadedImage.onerror = function () {
            console.error("Could not load homepage hero slide:", heroSlides[nextHeroSlide]);
          };
          preloadedImage.src = heroSlides[nextHeroSlide];
        }, 8000);
      }
    }

    // Preloader
    var preloader = document.getElementById("site-preloader");
    if (preloader) {
      var showPreloader = true;
      try {
        showPreloader = window.sessionStorage.getItem("hillside-preloader-shown") !== "true";
        if (showPreloader) {
          window.sessionStorage.setItem("hillside-preloader-shown", "true");
        }
      } catch (error) {
        console.warn("Could not read preloader session state; showing the preloader.", error);
      }

      if (!showPreloader) {
        preloader.remove();
        preloader = null;
      }
    }

    var preloaderClosed = false;
    var preloaderTimeout;

    function closePreloader() {
      if (!preloader || preloaderClosed) return;
      preloaderClosed = true;
      window.clearTimeout(preloaderTimeout);
      preloader.classList.add("is-hiding");
      preloader.classList.remove("is-visible");
      document.body.classList.remove("is-preloading");
      window.setTimeout(function () {
        preloader.remove();
      }, 350);
    }

    if (preloader) {
      document.body.classList.add("is-preloading");
      preloader.classList.add("is-visible");
      preloaderTimeout = window.setTimeout(closePreloader, 3000);
    }

    // 1. Mobile slide-out navigation drawer
    var drawer = document.getElementById("mobile-drawer");
    var openBtn = document.getElementById("mobile-menu-open");
    var closeBtn = document.getElementById("mobile-menu-close");
    var backdrop = document.getElementById("mobile-drawer-backdrop");

    function setDrawerOpen(isOpen) {
      if (!drawer) return;
      drawer.classList.toggle("is-open", isOpen);
      drawer.setAttribute("aria-hidden", isOpen ? "false" : "true");
      if (openBtn) {
        openBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
      }
      if (isOpen && closeBtn) {
        closeBtn.focus();
      } else if (!isOpen && openBtn) {
        openBtn.focus();
      }
    }

    if (openBtn) {
      openBtn.addEventListener("click", function () {
        setDrawerOpen(true);
      });
    }
    if (closeBtn) {
      closeBtn.addEventListener("click", function () {
        setDrawerOpen(false);
      });
    }
    if (backdrop) {
      backdrop.addEventListener("click", function () {
        setDrawerOpen(false);
      });
    }

    // 2. Desktop accessible dropdown toggles
    var dropdownTriggers = document.querySelectorAll("[data-dropdown-trigger]");
    dropdownTriggers.forEach(function (btn) {
      btn.addEventListener("click", function (event) {
        event.preventDefault();
        var parent = btn.closest(".nav-item");
        if (!parent) return;
        var willOpen = !parent.classList.contains("is-open");
        document.querySelectorAll(".nav-item.is-open").forEach(function (el) {
          el.classList.remove("is-open");
        });
        parent.classList.toggle("is-open", willOpen);
        btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
      });
    });

    document.addEventListener("click", function (event) {
      if (!event.target.closest(".nav-item")) {
        document.querySelectorAll(".nav-item.is-open").forEach(function (el) {
          el.classList.remove("is-open");
        });
      }
    });

    // 3. Dismissible alerts
    document.querySelectorAll("[data-dismiss-alert]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var alertEl = btn.closest(".alert");
        if (alertEl) alertEl.remove();
      });
    });

    // 4. Password visibility toggles
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
      if (input.dataset.toggleAttached === "true") return;
      input.dataset.toggleAttached = "true";

      var wrapper = document.createElement("div");
      wrapper.className = "password-wrapper";
      input.parentNode.insertBefore(wrapper, input);
      wrapper.appendChild(input);

      var toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "password-toggle-btn";
      toggleBtn.textContent = "Show";
      toggleBtn.setAttribute("aria-label", "Show password");

      toggleBtn.addEventListener("click", function () {
        var isHidden = input.type === "password";
        input.type = isHidden ? "text" : "password";
        toggleBtn.textContent = isHidden ? "Hide" : "Show";
        toggleBtn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
      });

      wrapper.appendChild(toggleBtn);
    });

    // 5. Prevent accidental double form submission
    document.querySelectorAll("form[data-prevent-double-submit]").forEach(function (form) {
      form.addEventListener("submit", function () {
        var submitBtn = form.querySelector('button[type="submit"]');
        if (submitBtn && !submitBtn.disabled) {
          submitBtn.disabled = true;
          submitBtn.textContent = "Please wait...";
        }
      });
    });

    // 6. Gallery Lightbox
    var lightbox = document.getElementById("gallery-lightbox");
    var lightboxImg = document.getElementById("lightbox-img");
    var lightboxCaption = document.getElementById("lightbox-caption");
    var lightboxClose = document.getElementById("lightbox-close");
    var lightboxPrev = document.getElementById("lightbox-prev");
    var lightboxNext = document.getElementById("lightbox-next");
    var photoButtons = Array.prototype.slice.call(document.querySelectorAll("[data-lightbox-src]"));
    var currentPhotoIndex = -1;

    function openLightbox(index) {
      if (!lightbox || !photoButtons.length) return;
      if (index < 0) index = photoButtons.length - 1;
      if (index >= photoButtons.length) index = 0;
      currentPhotoIndex = index;
      var btn = photoButtons[index];
      lightboxImg.src = btn.getAttribute("data-lightbox-src");
      lightboxImg.alt = btn.getAttribute("data-lightbox-caption") || "School gallery photo";
      lightboxCaption.textContent = btn.getAttribute("data-lightbox-caption") || "";
      lightbox.classList.add("is-open");
      lightbox.setAttribute("aria-hidden", "false");
      if (lightboxClose) lightboxClose.focus();
    }

    function closeLightbox() {
      if (!lightbox) return;
      lightbox.classList.remove("is-open");
      lightbox.setAttribute("aria-hidden", "true");
      if (currentPhotoIndex >= 0 && photoButtons[currentPhotoIndex]) {
        photoButtons[currentPhotoIndex].focus();
      }
    }

    photoButtons.forEach(function (btn, index) {
      btn.addEventListener("click", function () {
        openLightbox(index);
      });
    });

    if (lightboxClose) lightboxClose.addEventListener("click", closeLightbox);
    if (lightboxPrev) {
      lightboxPrev.addEventListener("click", function () {
        openLightbox(currentPhotoIndex - 1);
      });
    }
    if (lightboxNext) {
      lightboxNext.addEventListener("click", function () {
        openLightbox(currentPhotoIndex + 1);
      });
    }
    if (lightbox) {
      lightbox.addEventListener("click", function (event) {
        if (event.target === lightbox) closeLightbox();
      });
    }

    // Keyboard shortcuts (Escape / Lightbox arrows)
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        if (drawer && drawer.classList.contains("is-open")) setDrawerOpen(false);
        if (lightbox && lightbox.classList.contains("is-open")) closeLightbox();
        document.querySelectorAll(".nav-item.is-open").forEach(function (el) {
          el.classList.remove("is-open");
        });
      } else if (lightbox && lightbox.classList.contains("is-open")) {
        if (event.key === "ArrowLeft") openLightbox(currentPhotoIndex - 1);
        if (event.key === "ArrowRight") openLightbox(currentPhotoIndex + 1);
      }
    });

    // 7. Data-saving tap-to-load Campus Map
    var mapLoadBtn = document.getElementById("load-campus-map");
    var mapContainer = document.getElementById("campus-map-container");
    if (mapLoadBtn && mapContainer) {
      mapLoadBtn.addEventListener("click", function () {
        var iframe = document.createElement("iframe");
        iframe.src = mapLoadBtn.getAttribute("data-map-url");
        iframe.title = "Hillside Junior Academy Location Map";
        iframe.loading = "lazy";
        mapContainer.innerHTML = "";
        mapContainer.className = "embed-box";
        mapContainer.appendChild(iframe);
      });
    }

    // 8. Cookie Notice persistence
    var cookieBar = document.getElementById("cookie-notice-bar");
    var cookieBtn = document.getElementById("cookie-notice-accept");
    if (cookieBar && cookieBtn) {
      try {
        if (window.localStorage.getItem("hillside_cookie_ack") === "1") {
          cookieBar.classList.add("is-hidden");
        }
        cookieBtn.addEventListener("click", function () {
          window.localStorage.setItem("hillside_cookie_ack", "1");
          cookieBar.classList.add("is-hidden");
        });
      } catch (e) {
        cookieBtn.addEventListener("click", function () {
          cookieBar.classList.add("is-hidden");
        });
      }
    }
  });
})();
