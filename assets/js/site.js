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
  let heading = [...past.querySelectorAll("h2")].find((h) => h.textContent === year);
  if (!heading) {
    heading = document.createElement("h2");
    heading.textContent = year;
    past.prepend(heading);
  }
  event.querySelector("details").open = false;
  heading.after(event);
}
if (past && !document.querySelector(".panel.upcoming [data-last-day]")) {
  document.querySelector(".empty").hidden = false;
}
