document.querySelectorAll('[data-progress]').forEach(function (bar) {
  bar.style.width = bar.dataset.progress + '%';
});
