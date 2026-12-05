// Ana ekrana ekleme için gereken servis çalışanı. Önbellek tutmaz; her açılışta güncel veri gelir.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
