// Click counts: any element with data-click="<name>" reports {kind:"click", name} to the beacon
// URL in <body data-beacon>. The server ignores names outside its allow-list. No cookies, no ids.
(function () {
  "use strict";
  var url = document.body && document.body.dataset.beacon;
  if (!url || !navigator.sendBeacon) {
    return;
  }
  function report(name) {
    var body = new Blob([JSON.stringify({ kind: "click", name: name })], {
      type: "application/json",
    });
    navigator.sendBeacon(url, body);
  }
  document.addEventListener("click", function (event) {
    var el = event.target instanceof Element ? event.target.closest("[data-click]") : null;
    if (el && el.tagName !== "AUDIO" && el.tagName !== "VIDEO") {
      report(el.getAttribute("data-click"));
    }
  });
  document.addEventListener(
    "play",
    function (event) {
      var el = event.target;
      if (el instanceof Element && el.hasAttribute("data-click")) {
        report(el.getAttribute("data-click"));
      }
    },
    true
  );
})();

// Audio player (templates/_player.html): big buttons for a car or a phone. Without this script
// the browser's own <audio controls> stay. One sound plays at a time. The phone's lock screen and
// a car's media keys (play, pause, skip 15 s) work through the Media Session API.
(function () {
  "use strict";
  var SKIP = 15;
  var SPEEDS = [1, 1.25, 1.5, 2];

  function clock(seconds) {
    if (!isFinite(seconds) || seconds < 0) {
      return "0:00";
    }
    var s = Math.floor(seconds);
    var h = Math.floor(s / 3600);
    var m = Math.floor((s % 3600) / 60);
    var rest = String(s % 60).padStart(2, "0");
    return h > 0 ? h + ":" + String(m).padStart(2, "0") + ":" + rest : m + ":" + rest;
  }

  function setUp(root) {
    var audio = root.querySelector("audio");
    var bar = root.querySelector(".player-bar");
    if (!audio || !bar) {
      return;
    }
    audio.controls = false;
    audio.hidden = true;
    bar.hidden = false;
    var play = root.querySelector('[data-act="play"]');
    var seek = root.querySelector('[data-act="seek"]');
    var speed = root.querySelector('[data-act="speed"]');
    var current = root.querySelector("[data-current]");
    var duration = root.querySelector("[data-duration]");
    var dragging = false;

    function show() {
      current.textContent = clock(audio.currentTime);
      duration.textContent = clock(audio.duration);
      if (!dragging && audio.duration > 0) {
        seek.value = String(Math.round((audio.currentTime / audio.duration) * 1000));
      }
      var filled = audio.duration > 0 ? (audio.currentTime / audio.duration) * 100 : 0;
      seek.style.setProperty("--filled", filled + "%");
    }
    function jump(delta) {
      var end = isFinite(audio.duration) ? audio.duration : audio.currentTime + delta;
      audio.currentTime = Math.min(Math.max(0, audio.currentTime + delta), end);
      show();
    }
    function toggle() {
      if (audio.paused) {
        audio.play();
      } else {
        audio.pause();
      }
    }
    function mediaSession() {
      if (!("mediaSession" in navigator)) {
        return;
      }
      var art = root.dataset.artwork;
      navigator.mediaSession.metadata = new MediaMetadata({
        title: root.dataset.title || "",
        artist: root.dataset.artist || "",
        album: "CALMIH",
        artwork: art ? [{ src: art, sizes: "512x512" }] : [],
      });
      var actions = {
        play: function () { audio.play(); },
        pause: function () { audio.pause(); },
        seekbackward: function () { jump(-SKIP); },
        seekforward: function () { jump(SKIP); },
        previoustrack: function () { jump(-SKIP); },
        nexttrack: function () { jump(SKIP); },
      };
      Object.keys(actions).forEach(function (name) {
        try {
          navigator.mediaSession.setActionHandler(name, actions[name]);
        } catch (e) {
          /* this browser does not know that action */
        }
      });
    }

    play.addEventListener("click", toggle);
    root.querySelector('[data-act="back"]').addEventListener("click", function () { jump(-SKIP); });
    root.querySelector('[data-act="forward"]').addEventListener("click", function () { jump(SKIP); });
    speed.addEventListener("click", function () {
      var next = SPEEDS[(SPEEDS.indexOf(audio.playbackRate) + 1) % SPEEDS.length];
      audio.playbackRate = next;
      speed.textContent = String(next).replace(".", ",") + "x";
    });
    seek.addEventListener("input", function () {
      dragging = true;
      if (audio.duration > 0) {
        current.textContent = clock((Number(seek.value) / 1000) * audio.duration);
        seek.style.setProperty("--filled", Number(seek.value) / 10 + "%");
      }
    });
    seek.addEventListener("change", function () {
      if (audio.duration > 0) {
        audio.currentTime = (Number(seek.value) / 1000) * audio.duration;
      }
      dragging = false;
    });
    audio.addEventListener("play", function () {
      document.querySelectorAll("[data-player] audio").forEach(function (other) {
        if (other !== audio && !other.paused) {
          other.pause();
        }
      });
      root.classList.add("is-playing");
      play.setAttribute("aria-label", "Duraklat");
      mediaSession();
    });
    audio.addEventListener("pause", function () {
      root.classList.remove("is-playing");
      play.setAttribute("aria-label", "Oynat");
    });
    ["timeupdate", "loadedmetadata", "durationchange", "seeked"].forEach(function (name) {
      audio.addEventListener(name, show);
    });
    show();
  }

  document.querySelectorAll("[data-player]").forEach(setUp);
})();
