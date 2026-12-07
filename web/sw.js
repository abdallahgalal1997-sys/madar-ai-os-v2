const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;

self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));

async function display(data) {
  const company = uuid.test(data.company || '') ? data.company : '';
  const id = /^\d{1,18}$/.test(data.event || '') ? data.event : '';
  const test = data.test;
  const diagnostic = uuid.test(test?.id || '') && /^[A-Za-z0-9_-]{43}$/.test(test?.token || '');
  await self.registration.showNotification('مدار', {
    body:diagnostic ? 'ده تنبيه تجريبي من مدار.' : 'عندك إشعار جديد. افتح مدار لعرضه.',
    tag:diagnostic ? 'madar-test-'+test.id : id ? 'madar-'+id : 'madar',
    data:{company,event:diagnostic ? '' : id}
  });
  if (diagnostic) {
    await fetch('/api/v1/push-tests/'+test.id+'/ack', {
      method:'POST',
      credentials:'omit',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({token:test.token})
    }).catch(() => {});
  }
}

self.addEventListener('push', event => {
  let data;
  try { data = event.data?.json() || {}; }
  catch { data = {}; }
  event.waitUntil(display(data));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const company = event.notification.data?.company;
  const id = event.notification.data?.event;
  const target = uuid.test(company || '') ? '/?inbox=' + company
    + (/^[0-9]{1,18}$/.test(id || '') ? '&event=' + id : '') : '/';
  event.waitUntil(self.clients.openWindow(target));
});
