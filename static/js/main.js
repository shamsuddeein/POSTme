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

function setBookmarkButtonVisualState(bookmarkButton, bookmarked) {
  bookmarkButton.classList.toggle('btn-primary', bookmarked);
  bookmarkButton.classList.toggle('btn-outline-primary', !bookmarked);
  bookmarkButton.textContent = bookmarked ? 'Saved' : 'Save';
}

function showBookmarkFeedback(bookmarkButton, message, tone = 'danger') {
  const container = bookmarkButton.parentElement;
  if (!container) return;

  let feedback = container.querySelector('[data-bookmark-feedback]');
  if (!feedback) {
    feedback = document.createElement('div');
    feedback.setAttribute('data-bookmark-feedback', '1');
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

function bindBookmarkButton() {
  const bookmarkButton = document.querySelector('[data-bookmark-button]');
  if (!bookmarkButton) return;

  bookmarkButton.addEventListener('click', async (event) => {
    event.preventDefault();
    const url = bookmarkButton.dataset.url;
    bookmarkButton.classList.add('loading');

    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: {
          'X-CSRFToken': getCookie('csrftoken'),
          'X-Requested-With': 'XMLHttpRequest',
        },
      });

      if (!response.ok) {
        throw new Error('Failed to update bookmark state');
      }

      const payload = await response.json();
      const bookmarked = Boolean(payload.bookmarked);
      bookmarkButton.dataset.bookmarked = bookmarked ? '1' : '0';
      setBookmarkButtonVisualState(bookmarkButton, bookmarked);
      showBookmarkFeedback(bookmarkButton, '', 'success');
    } catch (err) {
      console.error(err);
      const wasBookmarked = bookmarkButton.dataset.bookmarked === '1';
      setBookmarkButtonVisualState(bookmarkButton, wasBookmarked);
      showBookmarkFeedback(bookmarkButton, 'Could not update bookmark. Please retry.');
    } finally {
      bookmarkButton.classList.remove('loading');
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

function bindStepReader() {
  const controls = document.querySelector('[data-reader-controls]');
  const readerBody = document.querySelector('[data-reader-body]');
  if (!controls || !readerBody) return;
  if (controls.dataset.readerBound === '1') return;
  controls.dataset.readerBound = '1';

  const toggleButton = controls.querySelector('[data-reader-toggle]');
  const stopButton = controls.querySelector('[data-reader-stop]');
  const statusEl = controls.querySelector('[data-reader-status]');
  const voiceSelect = controls.querySelector('[data-reader-voice]');
  const rateSelect = controls.querySelector('[data-reader-rate]');
  if (!toggleButton || !stopButton || !statusEl || !voiceSelect || !rateSelect) return;

  const sanitizeText = (value) => value.replace(/\s+/g, ' ').trim();
  const isNoiseReaderToken = (value) => {
    if (!value) return true;
    if (/^[-–—*•·]+$/.test(value)) return true;
    if (/^\d+[.)]?$/.test(value)) return true;
    if (/^[ivxlcdm]+[.)]$/i.test(value)) return true;
    return false;
  };

  const ensureReaderHighlightStyles = () => {
    const styleId = 'reader-inline-highlight-style';
    if (document.getElementById(styleId)) return;

    const styleTag = document.createElement('style');
    styleTag.id = styleId;
    styleTag.textContent = `
      .reader-step-active {
        background: rgba(37, 99, 235, 0.12) !important;
        box-shadow: inset 4px 0 0 rgba(37, 99, 235, 0.95) !important;
        border-radius: 0.3rem !important;
      }
      .reader-sentence-active {
        background: rgba(255, 221, 87, 0.7) !important;
        box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.35) !important;
        border-radius: 0.25rem !important;
      }
      :root[data-theme="dark"] .reader-step-active {
        background: rgba(37, 99, 235, 0.2) !important;
      }
      :root[data-theme="dark"] .reader-sentence-active {
        background: rgba(251, 191, 36, 0.45) !important;
        box-shadow: 0 0 0 2px rgba(96, 165, 250, 0.55) !important;
      }
    `;
    document.head.appendChild(styleTag);
  };

  ensureReaderHighlightStyles();

  const stepSelector = 'h1, h2, h3, h4, h5, h6, p, li, blockquote';
  const steps = Array.from(readerBody.querySelectorAll(stepSelector))
    .filter((node) => {
      const text = sanitizeText(node.textContent || '');
      return text.length > 0 && !isNoiseReaderToken(text);
    });

  if (!steps.length) {
    toggleButton.disabled = true;
    stopButton.disabled = true;
    voiceSelect.disabled = true;
    rateSelect.disabled = true;
    statusEl.textContent = 'No readable text found for read aloud.';
    return;
  }

  const supportsSpeech = 'speechSynthesis' in window && typeof window.SpeechSynthesisUtterance !== 'undefined';
  if (!supportsSpeech) {
    toggleButton.disabled = true;
    stopButton.disabled = true;
    voiceSelect.disabled = true;
    rateSelect.disabled = true;
    statusEl.textContent = 'Read aloud is not supported in this browser.';
    return;
  }

  const splitSentenceText = (text) => {
    const matches = text.match(/[^.!?]+[.!?]+[\])"']*\s*|[^.!?]+$/g);
    return matches && matches.length ? matches : [text];
  };

  const ignoredTags = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'PRE', 'CODE', 'KBD', 'SAMP', 'TEXTAREA', 'SELECT', 'BUTTON']);

  const wrapStepSentences = (step) => {
    const textNodes = [];
    const walker = document.createTreeWalker(step, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const rawText = node.nodeValue || '';
        if (!rawText.trim()) return NodeFilter.FILTER_REJECT;

        const parent = node.parentElement;
        if (!parent) return NodeFilter.FILTER_REJECT;
        if (parent.closest('.reader-sentence')) return NodeFilter.FILTER_REJECT;

        let cursor = parent;
        while (cursor && cursor !== step) {
          if (ignoredTags.has(cursor.tagName)) {
            return NodeFilter.FILTER_REJECT;
          }
          cursor = cursor.parentElement;
        }

        return NodeFilter.FILTER_ACCEPT;
      },
    });

    let currentNode = walker.nextNode();
    while (currentNode) {
      textNodes.push(currentNode);
      currentNode = walker.nextNode();
    }

    textNodes.forEach((textNode) => {
      const rawText = textNode.nodeValue || '';
      const sentenceChunks = splitSentenceText(rawText);
      if (!sentenceChunks.length) return;

      const fragment = document.createDocumentFragment();
      sentenceChunks.forEach((chunk) => {
        const sentenceEl = document.createElement('span');
        sentenceEl.className = 'reader-sentence';
        sentenceEl.textContent = chunk;
        fragment.appendChild(sentenceEl);
      });

      textNode.parentNode?.replaceChild(fragment, textNode);
    });
  };

  steps.forEach((step) => {
    step.classList.add('reader-step');
    wrapStepSentences(step);
  });

  const synth = window.speechSynthesis;
  let voices = [];
  let selectedVoice = null;
  let playbackRate = Number(rateSelect.value) || 1;

  const preferredVoiceMatchers = [
    /google us english/i,
    /microsoft .*en-us/i,
    /samantha/i,
    /alex/i,
    /en[-_](us|gb)/i,
    /english/i,
  ];

  const choosePreferredVoice = (voiceList) => {
    if (!voiceList.length) return null;
    const voice = preferredVoiceMatchers
      .map((matcher) => voiceList.find((candidate) => matcher.test(candidate.name)))
      .find(Boolean);
    return voice || voiceList.find((candidate) => /^en([-_]|$)/i.test(candidate.lang)) || voiceList[0];
  };

  const renderVoiceChoices = () => {
    const previouslySelectedKey = selectedVoice ? `${selectedVoice.name}__${selectedVoice.lang}` : null;
    voices = synth.getVoices()
      .slice()
      .sort((left, right) => (
        left.lang.localeCompare(right.lang) || left.name.localeCompare(right.name)
      ));

    voiceSelect.innerHTML = '';

    if (!voices.length) {
      const option = document.createElement('option');
      option.value = '';
      option.textContent = 'Default voice';
      voiceSelect.appendChild(option);
      voiceSelect.disabled = true;
      selectedVoice = null;
      return;
    }

    voiceSelect.disabled = false;
    voices.forEach((voice, index) => {
      const option = document.createElement('option');
      option.value = String(index);
      option.textContent = `${voice.name} (${voice.lang})`;
      voiceSelect.appendChild(option);
    });

    selectedVoice = voices.find((voice) => `${voice.name}__${voice.lang}` === previouslySelectedKey)
      || selectedVoice
      || choosePreferredVoice(voices);

    const selectedIndex = voices.findIndex((voice) => voice === selectedVoice);
    voiceSelect.value = selectedIndex >= 0 ? String(selectedIndex) : '0';
  };

  const clampRate = (value) => {
    if (!Number.isFinite(value)) return 1;
    return Math.min(1.4, Math.max(0.75, value));
  };

  playbackRate = clampRate(playbackRate);
  rateSelect.value = String(playbackRate);

  const buildSegments = () => {
    const segments = [];

    steps.forEach((step, stepIndex) => {
      const sentenceNodes = Array.from(step.querySelectorAll('.reader-sentence'))
        .filter((node) => {
          const text = sanitizeText(node.textContent || '');
          return text.length > 0 && !isNoiseReaderToken(text);
        });

      if (sentenceNodes.length) {
        sentenceNodes.forEach((sentenceEl, sentenceIndex) => {
          const text = sanitizeText(sentenceEl.textContent || '');
          if (!text || isNoiseReaderToken(text)) return;
          segments.push({ stepIndex, sentenceIndex, sentenceEl, text });
        });
        return;
      }

      const fallbackText = sanitizeText(step.innerText || step.textContent || '');
      if (!fallbackText || isNoiseReaderToken(fallbackText)) return;
      segments.push({ stepIndex, sentenceIndex: 0, sentenceEl: null, text: fallbackText });
    });

    return segments;
  };

  renderVoiceChoices();
  const onVoicesChanged = () => renderVoiceChoices();
  if (typeof synth.addEventListener === 'function') {
    synth.addEventListener('voiceschanged', onVoicesChanged);
  } else {
    synth.onvoiceschanged = onVoicesChanged;
  }

  let segments = buildSegments();
  if (!segments.length) {
    toggleButton.disabled = true;
    stopButton.disabled = true;
    voiceSelect.disabled = true;
    rateSelect.disabled = true;
    statusEl.textContent = 'No readable text found for read aloud.';
    return;
  }

  let activeStepIndex = -1;
  let activeSegmentIndex = -1;
  let activeSentenceEl = null;
  let isReading = false;
  let isPaused = false;
  let playbackToken = 0;
  let safetyTimeoutId = null;

  const clearActiveSentence = () => {
    if (!activeSentenceEl) return;
    activeSentenceEl.classList.remove('reader-sentence-active');
    activeSentenceEl.style.backgroundColor = '';
    activeSentenceEl.style.boxShadow = '';
    activeSentenceEl.style.borderRadius = '';
    activeSentenceEl = null;
  };

  const setActiveSentence = (sentenceEl) => {
    if (!sentenceEl) {
      clearActiveSentence();
      return;
    }

    if (activeSentenceEl === sentenceEl) return;
    clearActiveSentence();
    sentenceEl.classList.add('reader-sentence-active');
    sentenceEl.style.backgroundColor = 'rgba(255, 221, 87, 0.7)';
    sentenceEl.style.boxShadow = '0 0 0 2px rgba(37, 99, 235, 0.35)';
    sentenceEl.style.borderRadius = '0.25rem';
    activeSentenceEl = sentenceEl;
  };

  const clearActiveStep = () => {
    if (activeStepIndex >= 0 && steps[activeStepIndex]) {
      steps[activeStepIndex].classList.remove('reader-step-active');
      steps[activeStepIndex].style.backgroundColor = '';
      steps[activeStepIndex].style.boxShadow = '';
      steps[activeStepIndex].style.borderRadius = '';
    }
    activeStepIndex = -1;
  };

  const setActiveStep = (index) => {
    if (activeStepIndex === index) return;
    clearActiveStep();
    const step = steps[index];
    if (!step) return;
    step.classList.add('reader-step-active');
    step.style.backgroundColor = 'rgba(37, 99, 235, 0.12)';
    step.style.boxShadow = 'inset 4px 0 0 rgba(37, 99, 235, 0.95)';
    step.style.borderRadius = '0.3rem';
    activeStepIndex = index;
    step.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  const clearSafetyTimeout = () => {
    if (safetyTimeoutId) {
      window.clearTimeout(safetyTimeoutId);
      safetyTimeoutId = null;
    }
  };

  const updateControls = () => {
    if (!isReading) {
      toggleButton.textContent = 'Read aloud';
      stopButton.disabled = true;
      return;
    }

    toggleButton.textContent = isPaused ? 'Resume' : 'Pause';
    stopButton.disabled = false;
  };

  const finishPlayback = (message, keepHighlight = false) => {
    playbackToken += 1;
    isReading = false;
    isPaused = false;
    activeSegmentIndex = -1;
    clearSafetyTimeout();
    synth.cancel();
    if (!keepHighlight) {
      clearActiveSentence();
      clearActiveStep();
    }
    updateControls();
    statusEl.textContent = message;
  };

  const scheduleSafetyTimeout = (segmentIndex, token, text) => {
    clearSafetyTimeout();

    const words = text.split(/\s+/).filter(Boolean).length;
    const timeoutMs = Math.max(
      10000,
      Math.min(48000, Math.round((words / (2.35 * playbackRate)) * 1000) + 7000)
    );

    safetyTimeoutId = window.setTimeout(() => {
      if (token !== playbackToken || !isReading || isPaused) return;
      synth.cancel();
      speakSegment(segmentIndex + 1, token);
    }, timeoutMs);
  };

  const speakSegment = (segmentIndex, token) => {
    if (token !== playbackToken || !isReading || isPaused) return;

    if (segmentIndex >= segments.length) {
      finishPlayback('Finished reading.');
      return;
    }

    activeSegmentIndex = segmentIndex;
    const segment = segments[segmentIndex];
    const segmentText = segment.text.trim();
    if (!segmentText) {
      speakSegment(segmentIndex + 1, token);
      return;
    }

    setActiveStep(segment.stepIndex);
    setActiveSentence(segment.sentenceEl);
    statusEl.textContent = `Reading sentence ${segmentIndex + 1} of ${segments.length}.`;

    const utterance = new window.SpeechSynthesisUtterance(segmentText);
    if (selectedVoice) {
      utterance.voice = selectedVoice;
    }
    utterance.lang = selectedVoice?.lang || document.documentElement.lang || navigator.language || 'en-US';
    utterance.rate = playbackRate;
    utterance.pitch = 1;
    utterance.volume = 1;

    scheduleSafetyTimeout(segmentIndex, token, segmentText);

    utterance.onend = () => {
      if (token !== playbackToken || !isReading || isPaused) return;
      clearSafetyTimeout();
      speakSegment(segmentIndex + 1, token);
    };

    utterance.onerror = (event) => {
      console.error('Read aloud error', event.error);
      finishPlayback('Audio playback failed. Try Read aloud again.', true);
    };

    synth.speak(utterance);
  };

  const startPlayback = () => {
    segments = buildSegments();
    if (!segments.length) {
      statusEl.textContent = 'No readable text found for read aloud.';
      return;
    }

    playbackToken += 1;
    clearSafetyTimeout();
    synth.cancel();
    if (!selectedVoice) {
      selectedVoice = choosePreferredVoice(voices);
    }
    isReading = true;
    isPaused = false;
    activeSegmentIndex = -1;
    updateControls();
    statusEl.textContent = 'Starting read aloud...';
    speakSegment(0, playbackToken);
  };

  const pausePlayback = () => {
    if (!isReading || isPaused) return;
    clearSafetyTimeout();
    synth.pause();
    isPaused = true;
    updateControls();
    statusEl.textContent = `Paused at sentence ${Math.max(activeSegmentIndex + 1, 1)} of ${segments.length}.`;
  };

  const resumePlayback = () => {
    if (!isReading || !isPaused) return;
    synth.resume();
    isPaused = false;
    updateControls();
    statusEl.textContent = `Reading sentence ${Math.max(activeSegmentIndex + 1, 1)} of ${segments.length}.`;

    // Firefox may lose paused utterances; continue from next segment when needed.
    if (!synth.speaking) {
      const resumeFrom = activeSegmentIndex >= 0 ? activeSegmentIndex : 0;
      speakSegment(resumeFrom, playbackToken);
      return;
    }

    if (activeSegmentIndex >= 0 && segments[activeSegmentIndex]) {
      scheduleSafetyTimeout(activeSegmentIndex, playbackToken, segments[activeSegmentIndex].text);
    }
  };

  toggleButton.addEventListener('click', () => {
    if (!isReading) {
      startPlayback();
      return;
    }

    if (isPaused) {
      resumePlayback();
      return;
    }

    pausePlayback();
  });

  stopButton.addEventListener('click', () => {
    if (!isReading) return;
    finishPlayback('Stopped reading.');
  });

  voiceSelect.addEventListener('change', () => {
    const selectedIndex = Number(voiceSelect.value);
    if (Number.isInteger(selectedIndex) && voices[selectedIndex]) {
      selectedVoice = voices[selectedIndex];
    }

    if (isReading) {
      statusEl.textContent = 'Voice updated. Change applies from the next sentence.';
    }
  });

  rateSelect.addEventListener('change', () => {
    playbackRate = clampRate(Number(rateSelect.value));
    rateSelect.value = String(playbackRate);

    if (isReading) {
      statusEl.textContent = `Speed set to ${playbackRate.toFixed(2)}x.`;
    }
  });

  window.addEventListener('beforeunload', () => {
    playbackToken += 1;
    clearSafetyTimeout();
    synth.cancel();
    if (typeof synth.removeEventListener === 'function') {
      synth.removeEventListener('voiceschanged', onVoicesChanged);
    }
  });

  updateControls();
}

window.addEventListener('DOMContentLoaded', () => {
  setThemeFromSettings();
  bindAutoDismissAlerts();
  bindLikeButton();
  bindBookmarkButton();
  bindCommentForms();
  bindPostTimezoneField();
  bindPostingModeHints();
  bindSiteSettingsPreview();
  bindStepReader();
});
