// Hosted booking page. ?restaurant=dullboy&date=2027-02-14&party=2 preselects; ?embed=1 hides the heading for iframes.
const q = new URLSearchParams(location.search), w = document.createElement("table-booking");
for (const k of ["restaurant", "date", "party", "accent", "theme"]) if (q.get(k)) w.setAttribute(k, q.get(k));
w.setAttribute("radius", "0");
if (q.has("embed")) document.body.classList.add("embed");
document.getElementById("slot").append(w);
