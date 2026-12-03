/* Koululomat: AdSense (Branun päätös 2.12.2026, N53; claude/adsense-kaikille.md).
   Vain indeksoitavat kunta- ja lomasivut. Vain ei-personoidut mainokset (kävijöinä myös lapsia).
   Ikämerkintä (N74, 3.12.2026): jokaiseen mainospaikkaan data-tag-for-age-treatment="1" (lapsille suunnattu käsittely,
   https://support.google.com/adsense/answer/3248194). Mainospaikalle varattu korkeus CSS:ssä (.ads-on .ad, min-height), ettei sivu hypi.
   Ei ladata: muualla kuin koululomat.fi:ssä, Do Not Track / GPC -asetuksella eikä automaattiselaimissa (testit, seuranta). */
(function () {
  var n = navigator;
  if (location.hostname !== "koululomat.fi" || n.doNotTrack === "1" || n.globalPrivacyControl || n.webdriver) return;
  var a = (window.adsbygoogle = window.adsbygoogle || []);
  a.requestNonPersonalizedAds = 1;
  var s = document.createElement("script");
  s.async = true;
  s.crossOrigin = "anonymous";
  s.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1421922359984193";
  document.head.appendChild(s);
  var slots = document.querySelectorAll("ins.adsbygoogle");
  if (slots.length) document.documentElement.className += " ads-on";
  for (var i = 0; i < slots.length; i++) {
    slots[i].setAttribute("data-tag-for-age-treatment", "1");
    try { a.push({}); } catch (e) {}
  }
})();
