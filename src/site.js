// Small interactions: roll rocks away, load YouTube only when clicked.
document.addEventListener("click", (e) => {
  const rock = e.target.closest(".rock");
  if (rock) {
    rock.classList.add("moved");
    return;
  }
  const yt = e.target.closest(".yt");
  if (yt) {
    const f = document.createElement("iframe");
    f.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(yt.dataset.id)}?autoplay=1&rel=0`;
    f.title = yt.getAttribute("aria-label") || "Video";
    f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
    f.allowFullscreen = true;
    yt.replaceWith(f);
  }
});
