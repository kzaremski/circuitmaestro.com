// Makes room for the fixed "In Memoriam" bar: pads the page and pushes the
// original site's own fixed-position elements (banner, side nav) down.
(function () {
  // Derek's old email links (rewritten by the build) explain instead of
  // opening a mail client.
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("[data-im-email]");
    if (!a) return;
    e.preventDefault();
    alert(
      "Derek's email address is no longer active.\n\n" +
        "This is an archived memorial copy of his site."
    );
  });

  function run() {
    var bar = document.getElementById("im-bar");
    if (!bar) return;
    var isBarFrame = document.body.classList.contains("im-frame");

    // Inside a frame of a frameset page: the outer page already shows the bar,
    // unless this document IS the dedicated banner frame.
    if (window.top !== window.self && !isBarFrame) {
      bar.parentNode.removeChild(bar);
      return;
    }

    var barH = bar.offsetHeight;

    if (isBarFrame) {
      // Size the banner row of the wrapping frameset to the bar.
      var fs = window.frameElement && window.frameElement.parentNode;
      if (fs && fs.tagName === "FRAMESET") fs.rows = barH + ",*";
      return;
    }

    var pad = parseFloat(getComputedStyle(document.body).paddingTop) || 0;
    document.body.style.paddingTop = pad + barH + "px";

    var all = document.body.getElementsByTagName("*");
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el === bar || bar.contains(el)) continue;
      var cs = getComputedStyle(el);
      if (cs.position === "fixed") {
        var top = parseFloat(cs.top);
        if (!isNaN(top)) el.style.top = top + barH + "px";
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", run);
  } else {
    run();
  }
})();
