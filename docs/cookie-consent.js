/* OSO Organised: cookie banner and PostHog analytics.

   How consent works:
   - Nothing from PostHog is downloaded, stored or sent until the visitor
     clicks "Accept" on the cookie banner.
   - If they click "Reject", or haven't chosen yet, PostHog stays off.
   - If they accept and later change their mind via "Cookie settings",
     tracking and recording stop straight away and PostHog's cookies are
     deleted.
   The choice is remembered in localStorage under STORAGE_KEY. */
(function () {
  "use strict";

  var STORAGE_KEY = "oso_site_analytics_consent";

  // Public project key for the "Website" PostHog project (EU hosted).
  // This key is designed to be public: it can only send data in, not read it.
  var POSTHOG_KEY = "phc_nb98BqnFQY4QBSovdrN54XBextYHzYbxXVfHUUbtnQG3";
  var POSTHOG_HOST = "https://eu.i.posthog.com";

  // Links to the app count as "beta" clicks, whatever their wording.
  var APP_HOSTS = ["app.osoorganised.co.uk", "osorganised.web.app"];

  var posthogLoaded = false;
  var trackingOn = false;

  function readConsent() {
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      var parsed = JSON.parse(raw);
      if (typeof parsed.analytics !== "boolean") return null;
      return parsed;
    } catch (e) {
      return null;
    }
  }

  function saveConsent(accepted) {
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ analytics: accepted, timestamp: new Date().toISOString() })
      );
    } catch (e) {
      /* localStorage unavailable, consent simply won't be remembered */
    }
  }

  /* ---------- PostHog on / off ---------- */

  function startPostHog() {
    trackingOn = true;
    if (posthogLoaded) {
      // Consent given again on the same page after a withdrawal.
      window.posthog.set_config({ disable_persistence: false });
      window.posthog.opt_in_capturing({ captureEventName: null });
      window.posthog.startSessionRecording();
      return;
    }
    posthogLoaded = true;

    // Official PostHog loader snippet (from the posthog-js package).
    // It downloads PostHog's script from its EU servers.
    !function(t,e){var o,n,p,r;e.__SV||(window.posthog=e,e._i=[],e.init=function(i,s,a){function g(t,e){var o=e.split(".");2==o.length&&(t=t[o[0]],e=o[1]),t[e]=function(){t.push([e].concat(Array.prototype.slice.call(arguments,0)))}}(p=t.createElement("script")).type="text/javascript",p.crossOrigin="anonymous",p.async=!0,p.src=s.api_host.replace(".i.posthog.com","-assets.i.posthog.com")+"/static/array.js",(r=t.getElementsByTagName("script")[0]).parentNode.insertBefore(p,r);var u=e;for(void 0!==a?u=e[a]=[]:a="posthog",u.people=u.people||[],Object.defineProperty(u,"toString",{configurable:!0,enumerable:!0,writable:!0,value:function(t){var e="posthog";return"posthog"!==a&&(e+="."+a),t||(e+=" (stub)"),e}}),Object.defineProperty(u.people,"toString",{configurable:!0,enumerable:!0,writable:!0,value:function(){return u.toString(1)+".people (stub)"}}),o="init capture register register_once register_for_session unregister unregister_for_session getFeatureFlag getFeatureFlagResult isFeatureEnabled reloadFeatureFlags updateEarlyAccessFeatureEnrollment getEarlyAccessFeatures on onFeatureFlags onSessionId getSurveys getActiveMatchingSurveys renderSurvey canRenderSurvey getNextSurveyStep identify setPersonProperties group resetGroups setPersonPropertiesForFlags resetPersonPropertiesForFlags setGroupPropertiesForFlags resetGroupPropertiesForFlags reset get_distinct_id getGroups get_session_id get_session_replay_url alias set_config startSessionRecording stopSessionRecording sessionRecordingStarted captureException loadToolbar get_property getSessionProperty createPersonProfile opt_in_capturing opt_out_capturing has_opted_in_capturing has_opted_out_capturing clear_opt_in_out_capturing debug".split(" "),n=0;n<o.length;n++)g(u,o[n]);e._i.push([i,s,a])},e.__SV=1)}(document,window.posthog||[]);

    window.posthog.init(POSTHOG_KEY, {
      api_host: POSTHOG_HOST,
      defaults: "2026-08-30",
      // Visitors are anonymous: no personal profiles are created.
      person_profiles: "identified_only",
      // Page views, clicks and UTM tags / referrers are captured automatically.
      capture_pageview: true,
      capture_pageleave: true,
      capture_heatmaps: true,
      // Session recordings: hide everything typed into any form field.
      session_recording: {
        maskAllInputs: true
      },
      enable_recording_console_log: false
    });
  }

  function deleteCookies(test) {
    var names = document.cookie.split(";").map(function (c) {
      return c.split("=")[0].trim();
    });
    // Cookies may be set on this host or on the whole osoorganised.co.uk
    // domain, so clear both.
    var host = window.location.hostname;
    var root = host.split(".").slice(-3).join(".");
    names.filter(test).forEach(function (name) {
      document.cookie = name + "=; Max-Age=-1; path=/;";
      document.cookie = name + "=; Max-Age=-1; path=/; domain=" + host + ";";
      document.cookie = name + "=; Max-Age=-1; path=/; domain=." + root + ";";
    });
  }

  function deleteLocalStorage(test) {
    try {
      var keys = [];
      for (var i = 0; i < window.localStorage.length; i++) {
        var k = window.localStorage.key(i);
        if (k && test(k)) keys.push(k);
      }
      keys.forEach(function (k) {
        window.localStorage.removeItem(k);
      });
    } catch (e) {
      /* nothing to clear */
    }
  }

  function isPostHogStorage(name) {
    return name.indexOf("ph_") === 0 || name.indexOf("__ph") === 0;
  }

  function stopPostHog() {
    trackingOn = false;
    if (posthogLoaded && window.posthog) {
      window.posthog.stopSessionRecording();
      window.posthog.opt_out_capturing();
      // Stop PostHog saving anything further and delete what it saved.
      window.posthog.set_config({ disable_persistence: true });
    }
    clearPostHogStorage();
    // PostHog can finish a pending save a moment later, so clear again.
    window.setTimeout(clearPostHogStorage, 1000);
  }

  function clearPostHogStorage() {
    deleteCookies(isPostHogStorage);
    deleteLocalStorage(isPostHogStorage);
  }

  // Google Analytics has been removed from the site. Tidy up any cookies it
  // left behind in visitors' browsers.
  function removeOldGoogleAnalyticsCookies() {
    deleteCookies(function (name) {
      return name.indexOf("_ga") === 0;
    });
  }

  function track(eventName, properties) {
    if (!trackingOn || !window.posthog) return;
    window.posthog.capture(eventName, properties);
  }

  /* ---------- Custom events ---------- */

  // Where on the page a link sits, in plain words.
  function linkPosition(link) {
    if (link.closest(".site-header")) return "header";
    if (link.closest(".cta-bar")) return "sticky bottom bar";
    if (link.closest(".site-footer")) return "footer";
    if (link.closest(".hero")) return "hero";
    return "page content";
  }

  function isBetaOrAppLink(link) {
    var text = (link.textContent || "").trim().toLowerCase();
    if (text.indexOf("join the beta") !== -1) return true;
    var host = "";
    try {
      host = new URL(link.href, window.location.href).hostname;
    } catch (e) {
      return false;
    }
    return APP_HOSTS.indexOf(host) !== -1;
  }

  // "Join the Beta" buttons and every link to the app.
  function watchBetaClicks() {
    document.addEventListener(
      "click",
      function (event) {
        var link = event.target.closest ? event.target.closest("a[href]") : null;
        if (!link || !isBetaOrAppLink(link)) return;
        if (!trackingOn || !window.posthog) return;
        window.posthog.capture(
          "beta_cta_clicked",
          {
            button_text: (link.textContent || "").trim(),
            button_label: link.getAttribute("aria-label") || null,
            button_position: linkPosition(link),
            link_url: link.href,
            page_path: window.location.pathname
          },
          // The visitor is leaving the page, so send this one straight away.
          { transport: "sendBeacon", send_instantly: true }
        );
      },
      true
    );
  }

  // Beta tester page reel: play, pause and finish.
  function watchBetaReel() {
    var videos = document.querySelectorAll('video source[src*="OSO_beta_reel"]');
    for (var i = 0; i < videos.length; i++) {
      attachReelEvents(videos[i].parentNode);
    }
  }

  function attachReelEvents(video) {
    var plays = 0;

    function details() {
      var duration = video.duration || 0;
      var seconds = Math.round(video.currentTime || 0);
      return {
        video_name: "OSO beta reel",
        seconds_watched: seconds,
        percent_watched: duration ? Math.round(((video.currentTime || 0) / duration) * 100) : null,
        page_path: window.location.pathname
      };
    }

    video.addEventListener("play", function () {
      plays += 1;
      var props = details();
      props.play_count = plays;
      track("beta_reel_played", props);
    });
    video.addEventListener("pause", function () {
      // The browser also fires "pause" when the video ends; count that as
      // "finished" only.
      if (video.ended) return;
      track("beta_reel_paused", details());
    });
    video.addEventListener("ended", function () {
      track("beta_reel_finished", details());
    });
  }

  /* ---------- Banner ---------- */

  function buildBanner() {
    var banner = document.createElement("div");
    banner.className = "cookie-banner";
    banner.setAttribute("role", "region");
    banner.setAttribute("aria-label", "Cookie choices");
    banner.hidden = true;
    banner.innerHTML =
      '<p>We use analytics cookies and session recordings to understand how people use our website, but only if you say yes. Anything you type is hidden. Read our <a href="/privacy/#cookies">Privacy Policy</a>.</p>' +
      '<div class="cookie-banner__actions">' +
      '<button type="button" class="btn" data-cookie-reject>Reject</button>' +
      '<button type="button" class="btn btn--accent" data-cookie-accept>Accept</button>' +
      "</div>";
    document.body.appendChild(banner);
    return banner;
  }

  function init() {
    removeOldGoogleAnalyticsCookies();
    watchBetaClicks();
    watchBetaReel();

    var banner = buildBanner();
    var acceptBtn = banner.querySelector("[data-cookie-accept]");
    var rejectBtn = banner.querySelector("[data-cookie-reject]");

    function showBanner() {
      banner.hidden = false;
    }
    function hideBanner() {
      banner.hidden = true;
    }

    acceptBtn.addEventListener("click", function () {
      saveConsent(true);
      hideBanner();
      startPostHog();
    });
    rejectBtn.addEventListener("click", function () {
      saveConsent(false);
      hideBanner();
      stopPostHog();
    });

    var consent = readConsent();
    if (consent === null) {
      showBanner();
    } else if (consent.analytics === true) {
      startPostHog();
    } else {
      stopPostHog();
    }

    var settingsButtons = document.querySelectorAll("[data-cookie-settings]");
    for (var i = 0; i < settingsButtons.length; i++) {
      settingsButtons[i].addEventListener("click", function (event) {
        event.preventDefault();
        showBanner();
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
