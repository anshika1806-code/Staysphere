document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.toast').forEach(t => new bootstrap.Toast(t, {delay: 5000}).show());
  const sb = document.getElementById('sidebar');
  document.getElementById('menuBtn')?.addEventListener('click', () => sb.classList.toggle('open'));
});
// Fill an edit modal from a button: <button data-edit='{json}' data-form="#editForm" data-action="/url" data-bs-toggle="modal" ...>
document.addEventListener('click', e => {
  const b = e.target.closest('[data-edit]');
  if (!b) return;
  const form = document.querySelector(b.dataset.form);
  form.action = b.dataset.action;
  Object.entries(JSON.parse(b.dataset.edit)).forEach(([k, v]) => {
    const el = form.elements[k];
    if (el) el.value = v ?? '';
  });
});
// <form data-confirm="Are you sure?">
document.addEventListener('submit', e => {
  const m = e.target.dataset.confirm;
  if (m && !confirm(m)) e.preventDefault();
});
