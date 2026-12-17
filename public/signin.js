// Runs in the sign-in pop-up: hands the result to the booking form that opened it, then closes.
const { origin, result } = document.body.dataset;
if (window.opener && origin) { window.opener.postMessage({ type: "banquette-sign-in", ...JSON.parse(result) }, origin); window.close(); }
