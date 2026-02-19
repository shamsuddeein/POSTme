/**
 * Progressive enhancement for likes and comment form submission states.
 */

function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) return parts.pop().split(';').shift();
  return null;
}

function setThemeFromSettings() {
  const root = document.documentElement;
  const theme = root.dataset.theme || 'light';
  root.setAttribute('data-theme', theme);
}

function setLikeButtonVisualState(likeButton, liked) {
  likeButton.classList.toggle('btn-primary', liked);
  likeButton.classList.toggle('btn-outline-primary', !liked);
  likeButton.classList.remove('btn-danger');
}

function showLikeFeedback(likeButton, message, tone = 'danger') {
  const container = likeButton.parentElement;
  if (!container) return;

  let feedback = container.querySelector('[data-like-feedback]');
  if (!feedback) {
    feedback = document.createElement('div');
    feedback.setAttribute('data-like-feedback', '1');
    feedback.setAttribute('aria-live', 'polite');
    feedback.className = 'small mt-2';
    container.appendChild(feedback);
  }

  feedback.textContent = message || '';
  feedback.classList.remove('text-danger', 'text-success');
  if (message) {
    feedback.classList.add(tone === 'success' ? 'text-success' : 'text-danger');
  }
}

function bindLikeButton() {
  const likeButton = document.querySelector('[data-like-button]');
  if (!likeButton) return;

  likeButton.addEventListener('click', async (event) => {
    event.preventDefault();
    const url = likeButton.dataset.url;
    likeButton.classList.add('loading');

    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: {
          'X-CSRFToken': getCookie('csrftoken'),
          'X-Requested-With': 'XMLHttpRequest',
        },
      });

      if (!response.ok) {
        throw new Error('Failed to update like state');
      }

      const payload = await response.json();
      likeButton.dataset.liked = payload.liked ? '1' : '0';
      likeButton.querySelector('[data-like-count]').textContent = payload.total_likes;
      setLikeButtonVisualState(likeButton, payload.liked);
      showLikeFeedback(likeButton, '', 'success');
    } catch (err) {
      console.error(err);
      const originalMarkup = likeButton.innerHTML;
      const wasLiked = likeButton.dataset.liked === '1';
      likeButton.classList.remove('btn-primary', 'btn-outline-primary');
      likeButton.classList.add('btn-danger');
      likeButton.textContent = 'Failed';
      showLikeFeedback(likeButton, 'Could not update like. Check your network and retry.');

      window.setTimeout(() => {
        likeButton.innerHTML = originalMarkup;
        setLikeButtonVisualState(likeButton, wasLiked);
        showLikeFeedback(likeButton, '');
      }, 2000);
    } finally {
      likeButton.classList.remove('loading');
    }
  });
}

function bindCommentForms() {
  document.querySelectorAll('[data-comment-form]').forEach((form) => {
    form.addEventListener('submit', () => {
      const button = form.querySelector('button[type="submit"]');
      if (button) {
        button.disabled = true;
        button.innerText = 'Posting...';
      }
    });
  });
}

function bindAutoDismissAlerts() {
  document.querySelectorAll('.alert[data-auto-dismiss]').forEach((alertEl) => {
    const delay = Number(alertEl.dataset.autoDismiss || 3800);
    window.setTimeout(() => {
      // Use Bootstrap alert API when available to preserve fade animation.
      if (window.bootstrap?.Alert) {
        window.bootstrap.Alert.getOrCreateInstance(alertEl).close();
      } else {
        alertEl.remove();
      }
    }, delay);
  });
}

function bindPostTimezoneField() {
  const tzInput = document.querySelector('input[name="client_timezone"]');
  if (!tzInput) return;

  try {
    const timezoneName = Intl.DateTimeFormat().resolvedOptions().timeZone;
    if (timezoneName) {
      tzInput.value = timezoneName;
    }
  } catch (err) {
    console.error('Could not resolve browser timezone', err);
  }
}

function bindPostingModeHints() {
  const modeSelect = document.querySelector('select[name="content_mode"]');
  const bodyField = document.querySelector('textarea[name="body_markdown"]');
  const helper = document.querySelector('[data-content-mode-help]');
  if (!modeSelect || !bodyField || !helper) return;

  const syncModeHelp = () => {
    const isDocumentMode = modeSelect.value === 'document';
    if (isDocumentMode) {
      helper.textContent = 'Document mode: upload a PDF/DOCX and article text will be generated automatically.';
      bodyField.placeholder = 'Auto-generated from uploaded document.';
    } else {
      helper.textContent = 'Markdown mode: write and format your content manually.';
      bodyField.placeholder = 'Write Markdown content here...';
    }
  };

  modeSelect.addEventListener('change', syncModeHelp);
  syncModeHelp();
}

function bindSiteSettingsPreview() {
  const previewShell = document.querySelector('[data-site-preview]');
  if (!previewShell) return;

  const siteNameInput = document.querySelector('input[name="site_name"]');
  const colorInput = document.querySelector('input[name="primary_color"]');
  const themeInput = document.querySelector('select[name="default_theme"]');
  const footerInput = document.querySelector('input[name="footer_text"]');
  const heroInput = document.querySelector('textarea[name="hero_text"]');
  const logoInput = document.querySelector('input[name="logo"][type="file"]');

  const previewName = document.querySelector('[data-preview-site-name]');
  const previewHero = document.querySelector('[data-preview-hero-text]');
  const previewFooter = document.querySelector('[data-preview-footer]');
  const previewLogo = document.querySelector('[data-preview-logo]');
  const previewColorText = document.querySelector('[data-preview-color-text]');

  let activeLogoObjectUrl = null;

  const updateLogoPreview = () => {
    if (!previewLogo) return;

    if (logoInput?.files?.length) {
      if (activeLogoObjectUrl) {
        URL.revokeObjectURL(activeLogoObjectUrl);
      }
      activeLogoObjectUrl = URL.createObjectURL(logoInput.files[0]);
      previewLogo.innerHTML = `<img src="${activeLogoObjectUrl}" alt="Logo preview">`;
      return;
    }

    const fallbackName = (siteNameInput?.value || previewLogo.dataset.defaultInitial || 'P').trim();
    previewLogo.textContent = (fallbackName.slice(0, 1) || 'P').toUpperCase();
  };

  const syncPreview = () => {
    if (previewName) {
      previewName.textContent = (siteNameInput?.value || 'POSTme').trim() || 'POSTme';
    }
    if (previewHero) {
      previewHero.textContent = (heroInput?.value || '').trim() || 'Homepage hero text preview';
    }
    if (previewFooter) {
      previewFooter.textContent = (footerInput?.value || '').trim() || 'Built with POSTme';
    }

    const colorValue = colorInput?.value || '#0d6efd';
    previewShell.style.setProperty('--preview-brand', colorValue);
    if (previewColorText) {
      previewColorText.textContent = colorValue;
    }

    const selectedTheme = themeInput?.value === 'dark' ? 'dark' : 'light';
    previewShell.classList.toggle('preview-dark', selectedTheme === 'dark');
    previewShell.classList.toggle('preview-light', selectedTheme === 'light');

    updateLogoPreview();
  };

  [siteNameInput, colorInput, footerInput, heroInput].forEach((input) => {
    input?.addEventListener('input', syncPreview);
  });
  themeInput?.addEventListener('change', syncPreview);
  logoInput?.addEventListener('change', syncPreview);

  syncPreview();
}

window.addEventListener('DOMContentLoaded', () => {
  setThemeFromSettings();
  bindAutoDismissAlerts();
  bindLikeButton();
  bindCommentForms();
  bindPostTimezoneField();
  bindPostingModeHints();
  bindSiteSettingsPreview();
});
