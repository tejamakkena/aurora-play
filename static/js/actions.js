// Buttons say what they do in data-click instead of an onclick attribute, so
// the pages can refuse every inline script (see security_headers in app.py):
// injected markup then has no way to run.
//
//   <button data-click="joinRoom">              -> joinRoom()
//   <button data-click="selectTool" data-arg="pen"> -> selectTool('pen', button)
//   <button data-click="reload">                -> reloads the page
document.addEventListener('click', event => {
    const el = event.target.closest('[data-click]');
    if (!el || el.disabled) return;
    const name = el.dataset.click;
    if (name === 'reload') {
        location.reload();
        return;
    }
    const action = window[name];
    if (typeof action !== 'function') return;
    if (el.dataset.arg === undefined) action();
    else action(el.dataset.arg, el);
});
