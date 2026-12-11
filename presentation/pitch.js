"use strict";
(() => {
  const slides = Array.from(document.querySelectorAll(".stage > .slide"));
  const sceneLinks = Array.from(document.querySelectorAll(".index a"));
  const count = document.querySelector("[data-count]");
  const previous = document.querySelector("[data-prev]");
  const next = document.querySelector("[data-next]");
  const hint = document.querySelector("[data-key-hint]");
  const announcement = document.querySelector("[data-announcement]");
  const video = document.querySelector("video");
  if (slides.length < 2 || sceneLinks.length !== slides.length ||
      !count || !previous || !next || !announcement || !hint) return;

  let active = 0;
  const label = n => String(n).padStart(2, "0");
  const sceneIndex = () => slides.findIndex(slide => "#" + slide.id === location.hash);

  const setControl = (control, requested) => {
    const enabled = requested >= 0 && requested < slides.length;
    control.setAttribute("aria-disabled", enabled ? "false" : "true");
    if (enabled) control.href = "#" + slides[requested].id;
    else control.removeAttribute("href");
  };

  const render = (focus, announce = false) => {
    const known = sceneIndex();
    if (known >= 0) active = known;
    const heading = slides[active].querySelector("[tabindex='-1']");
    const wasInsideHiddenSlide = slides.some((slide, i) =>
      i !== active && slide.contains(document.activeElement));
    slides.forEach((slide, i) => {
      slide.hidden = i !== active;
      if (i !== active && video && slide.contains(video) && !video.paused) video.pause();
    });
    sceneLinks.forEach((link, i) => {
      if (i === active) link.setAttribute("aria-current", "step");
      else link.removeAttribute("aria-current");
    });
    setControl(previous, active - 1);
    setControl(next, active + 1);
    count.textContent = label(active + 1) + " / " + label(slides.length);
    if ((focus || wasInsideHiddenSlide) && heading) {
      heading.focus({preventScroll: true});
      document.getElementById("presentation").scrollIntoView({block: "start", behavior: "instant"});
    }
    if (announce && heading && !focus && !wasInsideHiddenSlide)
      announcement.textContent = "Scene " + (active + 1) + ": " + heading.textContent.trim();
  };

  [count, hint, previous, next].forEach(node => { node.hidden = false; });
  render(false);
  window.addEventListener("hashchange", () => {
    if (location.hash === "#presentation") return;
    render(true, true);
  });
  [...sceneLinks, previous, next, document.querySelector(".mark")].forEach(link => {
    if (!link) return;
    link.addEventListener("click", event => {
      if (link.getAttribute("aria-disabled") === "true") {
        event.preventDefault();
        return;
      }
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const href = link.getAttribute("href");
      if (!href || !href.startsWith("#")) return;
      event.preventDefault();
      if (location.hash === href) render(true);
      else location.hash = href;
    });
  });
  document.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.metaKey || event.altKey || event.ctrlKey ||
        event.shiftKey || event.repeat || event.target.closest(
          "video,audio,input,textarea,select,[contenteditable],[role='slider'],[role='textbox']"
        )) return;
    if (window.getSelection().toString()) return;
    let target = active;
    if (event.key === "ArrowLeft") target = active - 1;
    else if (event.key === "ArrowRight") target = active + 1;
    else return;
    if (target < 0 || target >= slides.length) return;
    event.preventDefault();
    location.hash = "#" + slides[target].id;
  });
})();
