// Add-row buttons, live team-name suggestions for the match/player boxes, and jump-to-the-item for Edit buttons.
(function () {
  var form = document.getElementById("league-form");
  if (!form) return;
  form.querySelectorAll("[data-add]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var tpl = document.getElementById(btn.dataset.template);
      var node = tpl.content.firstElementChild.cloneNode(true);
      node.removeAttribute("id");
      document.getElementById(btn.dataset.add).appendChild(node);
      var first = node.querySelector("input:not([type=hidden])");
      if (first) first.focus();
    });
  });
  var list = document.getElementById("team-list");
  function syncTeams() {
    list.innerHTML = "";
    form.querySelectorAll("[data-team]").forEach(function (input) {
      if (input.value.trim()) { var o = document.createElement("option"); o.value = input.value.trim(); list.appendChild(o); }
    });
  }
  form.addEventListener("input", function (e) { if (e.target.hasAttribute("data-team")) syncTeams(); });
  var focus = form.dataset.focus;
  if (focus) {
    var el = document.getElementById(focus);
    if (el) {
      el.classList.add("flash");
      el.scrollIntoView({ block: "center" });
      var input = el.querySelector("input:not([type=hidden])");
      if (input) input.focus();
    }
  }
})();
