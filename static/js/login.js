document.addEventListener('DOMContentLoaded', function () {
  var profileCards = document.querySelectorAll('.profile-card');
  var emailInput = document.getElementById('email');
  var activeProfileLabel = document.getElementById('activeProfileLabel');

  profileCards.forEach(function (card) {
    card.addEventListener('click', function () {
      profileCards.forEach(function (c) { c.classList.remove('selected'); });
      card.classList.add('selected');
      emailInput.value = card.getAttribute('data-email');
      activeProfileLabel.textContent = card.getAttribute('data-name') + ' (' + card.getAttribute('data-role') + ')';
    });
  });

  var togglePassword = document.getElementById('togglePassword');
  var passwordInput = document.getElementById('password');

  togglePassword.addEventListener('click', function () {
    var isHidden = passwordInput.type === 'password';
    passwordInput.type = isHidden ? 'text' : 'password';
    togglePassword.setAttribute('aria-label', isHidden ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi');
  });

  function comingSoon(e) {
    e.preventDefault();
    alert('Fitur ini belum tersedia di versi lokal ini.');
  }

  document.getElementById('forgotLink').addEventListener('click', comingSoon);
});
