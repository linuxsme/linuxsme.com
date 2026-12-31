"use strict";
(function () {
  const input = document.getElementById("archive-search");
  if (!input) return;
  const data = JSON.parse(document.getElementById("search-data").textContent);
  const results = document.getElementById("search-results");
  const count = document.getElementById("search-count");
  const controls = document.createElement("div");
  controls.id = "search-pagination";
  controls.setAttribute("role", "navigation");
  controls.setAttribute("aria-label", "Search result pages");
  results.after(controls);
  const previous = document.createElement("button"), next = document.createElement("button");
  previous.id = "search-previous"; previous.type = "button"; previous.textContent = "Previous";
  next.id = "search-next"; next.type = "button"; next.textContent = "Next";
  controls.append(previous, document.createTextNode(" "), next);
  const pageSize = 50;
  let page = 0, matches = [];
  function show() {
    results.replaceChildren();
    const start = page * pageSize, end = Math.min(start + pageSize, matches.length);
    for (const item of matches.slice(start, end)) {
      const li = document.createElement("li"), a = document.createElement("a");
      a.href = item.href; a.textContent = item.title; li.append(a); results.append(li);
    }
    count.textContent = matches.length + " matching articles/pages; " + (matches.length ? "showing " + (start + 1) + "-" + end + "; page " + (page + 1) + " of " + Math.ceil(matches.length / pageSize) : "no results");
    previous.disabled = page === 0;
    next.disabled = end >= matches.length;
    controls.hidden = matches.length <= pageSize;
  }
  function search() {
    const terms = input.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
    matches = data.filter(item => terms.every(term => item.text.includes(term)));
    page = 0; show();
  }
  previous.addEventListener("click", () => { if (page > 0) { page--; show(); } });
  next.addEventListener("click", () => { if ((page + 1) * pageSize < matches.length) { page++; show(); } });
  input.addEventListener("input", search);
  search();
})();