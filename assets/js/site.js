// Links such as /activities/#achievements open the right tab.
function openTab() {
  const tab = document.getElementById("tab-" + location.hash.slice(1));
  if (tab) tab.checked = true;
}
addEventListener("hashchange", openTab);
openTab();

// An event that ended after the site was last published moves to "Past" on its own.
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kuala_Lumpur" }).format(new Date());
const past = document.querySelector(".panel.past");
for (const event of document.querySelectorAll(".panel.upcoming [data-last-day]")) {
  if (event.dataset.lastDay >= today) continue;
  const year = event.dataset.lastDay.slice(0, 4);
  let section = past.querySelector(`[data-year="${year}"]`);
  if (!section) {
    section = document.createElement("details");
    section.className = "year";
    section.dataset.year = year;
    section.open = true;
    section.innerHTML = `<summary><h2>${year}</h2><span></span></summary><div class="year-events"></div>`;
    past.prepend(section);
  }
  event.querySelector("details").open = false;
  const list = section.querySelector(".year-events");
  list.prepend(event);
  const label = section.querySelector("summary span");
  const count = (parseInt(label.textContent) || 0) + 1;
  label.textContent = count === 1 ? "1 activity" : `${count} activities`;
}
if (past && !document.querySelector(".panel.upcoming [data-last-day]")) {
  document.querySelector(".empty").hidden = false;
}
