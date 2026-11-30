document.querySelectorAll('[data-progress]').forEach(function (bar) {
  bar.style.width = bar.dataset.progress + '%';
});

(function () {
  var select = document.getElementById('category');
  var picks = document.querySelectorAll('.goal-pick');

  function highlight(goalId) {
    picks.forEach(function (pick) {
      var active = pick.dataset.goalId === goalId;
      pick.classList.toggle('selected', active);
      pick.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  // Pilih goals lewat kartu tanpa memuat ulang halaman, jadi isian form tidak hilang.
  picks.forEach(function (pick) {
    pick.addEventListener('click', function (event) {
      event.preventDefault();
      select.value = pick.dataset.goalId;
      highlight(select.value);
      document.getElementById('formSetoran').scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });
  select.addEventListener('change', function () { highlight(select.value); });

  var filter = document.getElementById('historyFilter');
  filter.querySelectorAll('select').forEach(function (field) {
    field.addEventListener('change', function () { filter.submit(); });
  });

  var selectedPick = document.querySelector('.goal-pick.selected');
  if (selectedPick) selectedPick.scrollIntoView({ block: 'nearest', inline: 'center' });
})();
