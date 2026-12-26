// The app puts what went wrong after the # in this page's address.
function showProblem() {
  if (location.hash.length > 1) {
    document.getElementById("message").textContent = decodeURIComponent(location.hash.slice(1));
  }
}
addEventListener("hashchange", showProblem);
showProblem();
