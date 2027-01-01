// Never cache conversations, positions, instructions or API responses.
self.addEventListener("fetch", event => {
  if (event.request.mode !== "navigate") return;
  event.respondWith(fetch(event.request).catch(() =>
    new Response("VitaLinkAI hors ligne. Appelez les secours locaux. Le guidage est indisponible.",
      {headers: {"Content-Type": "text/plain; charset=utf-8"}})));
});
