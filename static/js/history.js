(function () {
  var dialog = document.getElementById('txDialog');
  if (!dialog) return;

  var form = document.getElementById('txForm');

  function formatThousands(value) {
    return String(value).replace(/\D/g, '').replace(/\B(?=(\d{3})+(?!\d))/g, '.');
  }

  document.querySelectorAll('[data-edit-tx]').forEach(function (button) {
    button.addEventListener('click', function () {
      form.action = button.dataset.action;
      form.elements.amount.value = formatThousands(button.dataset.amount);
      form.elements.date.value = button.dataset.date;
      form.elements.category.value = button.dataset.category;
      form.elements.note.value = button.dataset.note;
      dialog.showModal();
    });
  });

  document.getElementById('closeTxDialog').addEventListener('click', function () { dialog.close(); });
  dialog.addEventListener('click', function (event) {
    if (event.target === dialog) dialog.close();
  });
})();
