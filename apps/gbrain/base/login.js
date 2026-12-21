async function openDashboard() {
  const session = await fetch('/admin/api/stats');
  if (session.status === 401) {
    const login = await fetch('/admin/login', { method: 'POST' });
    if (!login.ok) throw new Error(login.status);
  } else if (!session.ok) {
    throw new Error(session.status);
  }
  location.replace('/admin/');
}
openDashboard().catch(() => {
  document.getElementById('status').textContent =
    'Nie udało się otworzyć panelu GBrain. Odśwież stronę, aby spróbować ponownie.';
});
