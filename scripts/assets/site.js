(() => {
  "use strict";

  const searchInput = document.getElementById("lesson-search");
  const collectionFilter = document.getElementById("collection-filter");
  const lessonGrid = document.getElementById("lesson-grid");
  const resultCount = document.getElementById("result-count");
  const emptyState = document.getElementById("empty-state");

  if (searchInput && lessonGrid) {
    const cards = Array.from(lessonGrid.querySelectorAll(".lesson-card"));
    const sections = Array.from(lessonGrid.querySelectorAll(".all-lessons-heading"));
    const filter = () => {
      const query = searchInput.value.trim().toLocaleLowerCase();
      const selected = collectionFilter?.value || "all";
      let visible = 0;
      const collectionCards = Array.from(lessonGrid.querySelectorAll(".collection-card"));
      for (const card of collectionCards) {
        const showCollections = !query && selected === "all";
        card.hidden = !showCollections;
      }
      for (const card of cards) {
        const matchesQuery = !query || card.dataset.search.includes(query);
        const collection = card.dataset.collection || "";
        const matchesCollection = selected === "all" || collection === selected;
        const show = matchesQuery && matchesCollection;
        card.hidden = !show;
        if (show) visible += 1;
      }
      for (const section of sections) section.hidden = Boolean(query || selected !== "all");
      if (resultCount) resultCount.textContent = `${visible} lesson${visible === 1 ? "" : "s"}`;
      if (emptyState) emptyState.hidden = visible !== 0;
    };
    searchInput.addEventListener("input", filter);
    collectionFilter?.addEventListener("change", filter);
    filter();
  }

  const completeButton = document.getElementById("complete-button");
  if (completeButton) {
    const key = `learning-progress:${location.pathname}`;
    const note = document.getElementById("progress-note");
    const update = (complete) => {
      completeButton.setAttribute("aria-pressed", String(complete));
      completeButton.textContent = complete ? "Lesson completed ✓" : "Mark lesson complete";
      if (note) note.textContent = complete ? "Saved in this browser." : "";
      try {
        if (complete) localStorage.setItem(key, "complete");
        else localStorage.removeItem(key);
      } catch {
        if (note) note.textContent = "Progress storage is unavailable in this browser.";
      }
    };
    let saved = false;
    try {
      saved = localStorage.getItem(key) === "complete";
    } catch {
      if (note) note.textContent = "Progress storage is unavailable in this browser.";
    }
    update(saved);
    completeButton.addEventListener("click", () => {
      update(completeButton.getAttribute("aria-pressed") !== "true");
    });
  }

  document.querySelectorAll("[data-jump]").forEach((button) => {
    button.addEventListener("click", () => {
      const target = document.getElementById(button.dataset.jump);
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      target.classList.add("learning-highlight");
      window.setTimeout(() => target.classList.remove("learning-highlight"), 1500);
    });
  });

  document.querySelectorAll(".source-content pre").forEach((pre) => {
    const code = pre.querySelector("code");
    if (!code) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy-code";
    button.textContent = "Copy";
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(code.innerText);
        button.textContent = "Copied";
        window.setTimeout(() => { button.textContent = "Copy"; }, 1200);
      } catch {
        button.textContent = "Select code";
      }
    });
    pre.append(button);
  });

  const imageDialog = document.getElementById("image-dialog");
  const dialogImage = imageDialog?.querySelector("img");
  if (imageDialog && dialogImage) {
    document.querySelectorAll(".source-content img").forEach((image) => {
      image.addEventListener("click", () => {
        dialogImage.src = image.currentSrc || image.src;
        dialogImage.alt = image.alt;
        imageDialog.showModal();
      });
    });
    imageDialog.querySelector(".dialog-close")?.addEventListener("click", () => imageDialog.close());
    imageDialog.addEventListener("click", (event) => {
      if (event.target === imageDialog) imageDialog.close();
    });
  }

  document.getElementById("print-page")?.addEventListener("click", () => window.print());
})();
