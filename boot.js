'use strict';
// Runs before the first paint, so a reload does not flash the overview (drafted by PERUN).
(() => {
    // Backup: if a reload arrives without the screen in the address, take the one this tab showed last.
    try {
        const reloaded = performance.getEntriesByType('navigation')[0]?.type === 'reload';
        const saved = sessionStorage.getItem('nexus-route');
        if (reloaded && saved && saved !== 'start' && (!location.hash || location.hash === '#detail')) {
            history.replaceState(null, '', location.pathname + location.search + '#' + saved);
        }
    } catch (e) { /* storage can be blocked; the address still works */ }
    const hash = window.location.hash;
    const shouldRestore = hash && hash !== '#start' && hash !== '#detail';
    if (!shouldRestore) return;

    const root = document.documentElement;
    root.classList.add('restoring');

    // Safety net: remove the class after 20 seconds if nothing else removed it
    const timeout = setTimeout(() => {
        if (root.classList.contains('restoring')) {
            root.classList.remove('restoring');
        }
    }, 20000);

    // Expose a small helper so the router can clear the flag early
    window.__restoreDone = () => {
        clearTimeout(timeout);
        root.classList.remove('restoring');
    };
})();
