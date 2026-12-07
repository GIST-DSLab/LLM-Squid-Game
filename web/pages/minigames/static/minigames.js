// minigames.html: a card shows its game's description below the cards (one open at a time; the address keeps it: #mines;
// with no game in the address the first one is open). The description's animation (an iframe of
// assets/games/anim/<game>.html) restarts when its card opens. A card plays its game's round over its picture while the
// pointer or the keyboard focus is on it (not with reduced motion, where the round would stand still anyway).
(function () {
  const cards = [...document.querySelectorAll(".mg-card")];

  function show(game) {
    const known = cards.some((c) => c.dataset.game === game);
    cards.forEach((c) => c.setAttribute("aria-expanded", String(c.dataset.game === game)));
    document.querySelectorAll(".mg-detail").forEach((d) => { d.hidden = d.id !== "mg-" + game; });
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
  show(location.hash.slice(1)) || show(cards[0].dataset.game);

  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    cards.forEach((c) => {
      const play = () => {
        if (c.querySelector("iframe")) return;
        const f = document.createElement("iframe");
        f.src = "assets/games/anim/" + c.dataset.game + ".html";
        f.title = "";
        f.tabIndex = -1;
        f.setAttribute("aria-hidden", "true");
        // an animation file that is not there leaves the still picture
        f.addEventListener("load", () => { if (!(f.contentDocument && f.contentDocument.querySelector("svg"))) f.remove(); });
        c.insertBefore(f, c.querySelector(".mg-name"));
      };
      const stop = () => { const f = c.querySelector("iframe"); if (f && !c.matches(":hover, :focus-visible")) f.remove(); };
      c.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") play(); });
      c.addEventListener("pointerleave", stop);
      c.addEventListener("focus", () => { if (c.matches(":focus-visible")) play(); });
      c.addEventListener("blur", stop);
    });
  }
})();
