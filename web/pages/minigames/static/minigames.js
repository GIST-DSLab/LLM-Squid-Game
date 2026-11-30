// minigames.html: a card shows its game's description below the cards (one open at a time; the address keeps it: #mines).
// The description's animation (an iframe of assets/games/anim/<game>.html) restarts when its card opens.
(function () {
  const cards = [...document.querySelectorAll(".mg-card")];
  const hint = document.getElementById("mg-hint");

  function show(game) {
    const known = cards.some((c) => c.dataset.game === game);
    cards.forEach((c) => c.setAttribute("aria-expanded", String(c.dataset.game === game)));
    document.querySelectorAll(".mg-detail").forEach((d) => { d.hidden = d.id !== "mg-" + game; });
    hint.hidden = known;
    // The game's animation starts its round again (one paused for reduced motion keeps its still frame).
    const anim = known && document.querySelector("#mg-" + game + " iframe").contentDocument;
    if (anim) anim.getAnimations().forEach((a) => { if (a.playState === "running") a.currentTime = 0; });
    return known;
  }

  // An animation file that is not there (the page it loads has no picture) leaves the still picture under it.
  document.querySelectorAll(".mg-anim iframe").forEach((f) => f.addEventListener("load", () => {
    f.hidden = !(f.contentDocument && f.contentDocument.querySelector("svg"));
  }));

  cards.forEach((c) => c.addEventListener("click", () => {
    history.replaceState(null, "", "#" + c.dataset.game);
    show(c.dataset.game);
    document.getElementById("mg-" + c.dataset.game).scrollIntoView({ behavior: "smooth", block: "nearest" });
  }));
  show(location.hash.slice(1));
})();
