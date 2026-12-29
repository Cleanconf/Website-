(function () {
  "use strict";

  // OSO's WhatsApp number, digits only, UK country code, no plus sign or
  // spaces, exactly as the wa.me link format requires.
  var WHATSAPP_NUMBER = "447719172658";

  // Links to the app, wherever they appear, get intercepted and shown this
  // form instead. Matches cookie-consent.js's own list, so both scripts
  // agree on what counts as a "join the beta" link.
  var APP_HOSTS = ["app.osoorganised.co.uk", "osorganised.web.app"];

  var FIREBASE_CONFIG = {
    apiKey: "AIzaSyDqR71CNRHLIF959rRxJWAXEkDoy7dbif0",
    authDomain: "osorganised-prod.firebaseapp.com",
    projectId: "osorganised-prod",
    storageBucket: "osorganised-prod.firebasestorage.app",
    messagingSenderId: "503328963185",
    appId: "1:503328963185:web:82ab5261f4cf4b15b5f9d0"
  };

  // Best-effort save of the sign-up to Firestore. Never blocks or breaks the
  // WhatsApp handoff below if Firebase isn't loaded yet or the write fails.
  function saveSignup(name, email, mobile) {
    try {
      if (typeof firebase === "undefined") return;
      if (!firebase.apps.length) firebase.initializeApp(FIREBASE_CONFIG);
      firebase.firestore().collection("beta_signups").add({
        name: name,
        email: email,
        mobile: mobile,
        consent: true,
        createdAt: firebase.firestore.FieldValue.serverTimestamp()
      });
    } catch (e) {
      // Saving is a nice-to-have; the WhatsApp message is the real record.
    }
  }

  function isAppLink(link) {
    if (!link || !link.href) return false;
    var host = "";
    try {
      host = new URL(link.href, window.location.href).hostname;
    } catch (e) {
      return false;
    }
    return APP_HOSTS.indexOf(host) !== -1;
  }

  function buildDialog() {
    var dialog = document.createElement("dialog");
    dialog.className = "beta-dialog";
    dialog.setAttribute("aria-labelledby", "beta-dialog-heading");
    dialog.innerHTML =
      '<button type="button" class="beta-dialog__close" aria-label="Close">&times;</button>' +
      '<div class="beta-dialog__form">' +
      '<h2 id="beta-dialog-heading">Join the Beta</h2>' +
      '<p class="lead">Leave your details and we will message you on WhatsApp with your free lifetime beta code.</p>' +
      '<form class="signup" novalidate>' +
      '<div class="field">' +
      '<label for="beta-name">Name</label>' +
      '<input type="text" id="beta-name" name="name" autocomplete="name" required>' +
      "</div>" +
      '<div class="field">' +
      '<label for="beta-email">Email address</label>' +
      '<input type="email" id="beta-email" name="email" autocomplete="email" required>' +
      "</div>" +
      '<div class="field">' +
      '<label for="beta-mobile">Mobile number</label>' +
      '<input type="tel" id="beta-mobile" name="mobile" autocomplete="tel" inputmode="tel" pattern="[0-9+\\s\\(\\)\\-]{7,}" placeholder="07xxx xxxxxx" required>' +
      "</div>" +
      '<div class="beta-dialog__consent">' +
      '<input type="checkbox" id="beta-consent" name="consent" required>' +
      '<label for="beta-consent">I agree OSO Organised can contact me on WhatsApp about the beta</label>' +
      "</div>" +
      '<p class="beta-dialog__error" hidden></p>' +
      '<div class="btn-row">' +
      '<button type="submit" class="btn btn--accent">Send and continue</button>' +
      "</div>" +
      "</form>" +
      "</div>" +
      '<div class="beta-thanks" hidden>' +
      "<h2>Thanks, almost there</h2>" +
      '<p class="lead">Tap below to message us on WhatsApp. We will reply with your free lifetime beta code.</p>' +
      '<a href="#" class="btn btn--accent" target="_blank" rel="noopener">Message us on WhatsApp</a>' +
      "</div>";
    document.body.appendChild(dialog);
    return dialog;
  }

  function buildWhatsAppLink(name, email, mobile) {
    var message =
      "Hi OSO, I'm " +
      name +
      " (" +
      email +
      "), I've just signed up for the beta and agreed to be contacted on WhatsApp. My number: " +
      mobile;
    return "https://wa.me/" + WHATSAPP_NUMBER + "?text=" + encodeURIComponent(message);
  }

  function init() {
    var dialog = buildDialog();
    var formView = dialog.querySelector(".beta-dialog__form");
    var thanksView = dialog.querySelector(".beta-thanks");
    var form = dialog.querySelector("form");
    var errorNote = dialog.querySelector(".beta-dialog__error");
    var waButton = dialog.querySelector(".beta-thanks .btn");
    var closeBtn = dialog.querySelector(".beta-dialog__close");

    function resetToForm() {
      formView.hidden = false;
      thanksView.hidden = true;
      errorNote.hidden = true;
      form.reset();
    }

    function openDialog() {
      resetToForm();
      if (typeof dialog.showModal === "function") {
        dialog.showModal();
      } else {
        // No <dialog> support: fall back to letting the original link work.
        return false;
      }
      return true;
    }

    document.addEventListener("click", function (event) {
      var link = event.target.closest ? event.target.closest("a[href]") : null;
      if (!link || !isAppLink(link)) return;
      if (openDialog()) {
        event.preventDefault();
      }
    });

    closeBtn.addEventListener("click", function () {
      dialog.close();
    });

    // Clicking the backdrop area closes the dialog, same as Escape already does.
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (!form.reportValidity()) return;

      var name = form.name.value.trim();
      var email = form.email.value.trim();
      var mobile = form.mobile.value.trim();

      saveSignup(name, email, mobile);
      waButton.href = buildWhatsAppLink(name, email, mobile);
      formView.hidden = true;
      thanksView.hidden = false;
      waButton.focus();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
