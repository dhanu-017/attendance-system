(() => {
  const eyeIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
  const eyeOffIcon = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="m3 3 18 18"></path><path d="M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a15.8 15.8 0 0 1-3.1 3.8"></path><path d="M6.2 6.2C3.5 8 2 12 2 12s3.6 7 10 7c1.2 0 2.3-.3 3.3-.7"></path><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"></path></svg>';

  function addPasswordToggle(input) {
    if (input.dataset.passwordToggleInitialized) return;

    const wrapper = document.createElement('span');
    wrapper.className = 'password-toggle-wrapper';
    input.parentNode.insertBefore(wrapper, input);
    wrapper.append(input);

    const button = document.createElement('button');
    button.className = 'password-toggle';
    button.type = 'button';
    button.setAttribute('aria-label', 'Show password');
    button.innerHTML = eyeIcon;
    button.addEventListener('click', () => {
      const isHidden = input.type === 'password';
      input.type = isHidden ? 'text' : 'password';
      button.setAttribute('aria-label', isHidden ? 'Hide password' : 'Show password');
      button.innerHTML = isHidden ? eyeOffIcon : eyeIcon;
    });

    wrapper.append(button);
    input.dataset.passwordToggleInitialized = 'true';
  }

  function enhancePasswordFields(root) {
    if (root instanceof HTMLInputElement && root.type === 'password') {
      addPasswordToggle(root);
    }
    root.querySelectorAll?.('input[type="password"]').forEach(addPasswordToggle);
  }

  enhancePasswordFields(document);

  new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      mutation.addedNodes.forEach((node) => {
        if (node instanceof Element) enhancePasswordFields(node);
      });
    }
  }).observe(document.documentElement, { childList: true, subtree: true });
})();