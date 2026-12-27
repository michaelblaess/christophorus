// YouTube erst nach dem Klick laden, vorher geht keine Anfrage dorthin. Ohne JavaScript bleibt der Link.
document.querySelectorAll("a[data-video]").forEach(function (link) {
  link.addEventListener("click", function (e) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    var sprache = link.dataset.lang;
    var frame = document.createElement("iframe");
    frame.className = "video-frame";
    frame.src = "https://www.youtube-nocookie.com/embed/" + link.dataset.video + "?autoplay=1&rel=0" +
      (sprache === "en" ? "&cc_load_policy=1&cc_lang_pref=en" : "");
    frame.title = "Christophorus";
    frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    frame.referrerPolicy = "strict-origin-when-cross-origin";
    link.replaceWith(frame);
  });
});
