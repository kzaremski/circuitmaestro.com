// Makes room for the fixed "In Memoriam" bar: pads the page and pushes the
// original site's own fixed-position elements (banner, side nav) down.
(function () {
  var BAR_H = 44;

  function run() {
    var bar = document.getElementById("im-bar");
    if (!bar) return;

    // Inside a frame of a frameset page: the outer page already shows the bar,
    // unless this document IS the dedicated banner frame.
    if (window.top !== window.self && !document.body.classList.contains("im-frame")) {
      bar.parentNode.removeChild(bar);
      return;
    }
    if (document.body.classList.contains("im-frame")) return;

    var pad = parseFloat(getComputedStyle(document.body).paddingTop) || 0;
    document.body.style.paddingTop = pad + BAR_H + "px";

    var all = document.body.getElementsByTagName("*");
    for (var i = 0; i < all.length; i++) {
      var el = all[i];
      if (el === bar || bar.contains(el)) continue;
      var cs = getComputedStyle(el);
      if (cs.position === "fixed") {
        var top = parseFloat(cs.top);
        if (!isNaN(top)) el.style.top = top + BAR_H + "px";
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", run);
  } else {
    run();
  }
})();
