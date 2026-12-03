// Shared same-origin CSRF transport for existing controllers.
function escapeHTML(value) { return String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }
const nativeFetch = window.fetch.bind(window);
window.fetch = async function(resource, options = {}) {
  const url = new URL(resource instanceof Request ? resource.url : resource, location.href);
  const method = (options.method || (resource instanceof Request ? resource.method : 'GET')).toUpperCase();
  if (url.origin === location.origin && url.pathname.startsWith('/api/') && ['POST','PUT','PATCH','DELETE'].includes(method)) {
    const res = await nativeFetch('/api/csrf', {credentials:'same-origin', cache:'no-store'});
    if (!res.ok) throw new Error('CSRF initialization failed');
    const data = await res.json();
    const headers = new Headers(options.headers || (resource instanceof Request ? resource.headers : undefined));
    headers.set('X-CSRF-Token', data.csrf_token);
    options = {...options, headers, credentials:'same-origin'};
  }
  return nativeFetch(resource, options);
};
