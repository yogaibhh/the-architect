// Waits until the page has stopped changing, for at most two seconds.
() => new Promise((done) => {
  const QUIET = 250;
  const watch = new MutationObserver(() => {
    clearTimeout(quiet);
    quiet = setTimeout(finish, QUIET);
  });
  const finish = () => {
    watch.disconnect();
    clearTimeout(quiet);
    clearTimeout(end);
    done(true);
  };
  let quiet = setTimeout(finish, QUIET);
  const end = setTimeout(finish, 2000);
  watch.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
});
