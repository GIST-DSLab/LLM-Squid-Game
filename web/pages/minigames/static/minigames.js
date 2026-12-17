// minigames.html: a card shows its game's description below the cards (one open at a time; the address keeps it: #mines;
// with no game in the address the first one is open; #compare is the table of the five games side by side, a card with
// no picture and no animation). The description's animation (an iframe of
// assets/games/anim/<game>.html) restarts when its card opens. A card plays its game's round over its picture while the
// pointer or the keyboard focus is on it (not with reduced motion, where the round would stand still anyway).
(function () {
  const cards = [...document.querySelectorAll(".mg-card")];

  function show(game) {
    const known = cards.some((c) => c.dataset.game === game);
    cards.forEach((c) => c.setAttribute("aria-expanded", String(c.dataset.game === game)));
    document.querySelectorAll(".mg-detail").forEach((d) => { d.hidden = d.id !== "mg-" + game; });
    // The game's animation starts its round again (one paused for reduced motion keeps its still frame).
    const frame = known && document.querySelector("#mg-" + game + " iframe");  // the comparison table has none
    const anim = frame && frame.contentDocument;
    if (anim) anim.getAnimations().forEach((a) => { if (a.playState === "running") a.currentTime = 0; });
    if (known) fit();
    return known;
  }

  // On a one-window screen the open panel has a fixed height: its text takes the largest size, 14 to 21px, at which it
  // still fits the panel (it scrolls inside the panel at 14px when even that is too long).
  const oneWindow = window.matchMedia("(min-width: 1000px)");
  function fit() {
    const d = document.querySelector(".mg-detail:not([hidden])");
    if (!d) return;
    d.style.removeProperty("--mg-fs");
    if (!document.body.classList.contains("one-screen") || !oneWindow.matches) return;
    let fs = 21;
    for (; fs > 14; fs -= 0.5) {
      d.style.setProperty("--mg-fs", fs + "px");
      if (d.scrollHeight <= d.clientHeight) break;
    }
    d.style.setProperty("--mg-fs", fs + "px");
  }
  let fitTimer = 0;
  window.addEventListener("resize", () => { clearTimeout(fitTimer); fitTimer = setTimeout(fit, 120); });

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
    cards.filter((c) => c.querySelector("img")).forEach((c) => {  // a card with no picture (the comparison table's) has no round to play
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
