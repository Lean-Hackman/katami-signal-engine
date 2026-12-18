const body = document.body;
const navToggle = document.querySelector("[data-nav-toggle]");
const nav = document.querySelector("[data-site-nav]");
const modal = document.querySelector("[data-demo-modal]");
const openDemoButtons = document.querySelectorAll("[data-open-demo]");
const closeModalButtons = document.querySelectorAll("[data-close-modal]");
const demoForm = document.querySelector("[data-demo-form]");
const demoCard = document.querySelector("[data-demo-card]");
const demoPlayButton = document.querySelector("[data-demo-play]");
const demoStatus = document.querySelector("[data-demo-status]");
const demoConsole = document.querySelector("[data-demo-console]");
const phoneScreen = document.querySelector("[data-phone-screen]");
const phoneGuide = document.querySelector("[data-phone-guide]");
const demoSteps = document.querySelectorAll("[data-demo-step]");
const demoResetButton = document.querySelector("[data-demo-reset]");
const chatToggleButtons = document.querySelectorAll("[data-chat-toggle]");
const chatDrawer = document.querySelector("[data-chat-drawer]");
const yearNode = document.querySelector("[data-year]");
let demoTimer;
let demoStage = 0;
let demoSelectedSlot = "Tuesday, August 4 at 11:00 AM";
let demoSelectedReply = "Yes, I’d like to book";
const katamiAudio = new Audio("assets/katami-intro.mp3");
katamiAudio.preload = "auto";

function speakKatami() {
  katamiAudio.pause();
  katamiAudio.currentTime = 0;
  katamiAudio.play().then(() => {
    demoCard.classList.add("is-speaking");
    demoStatus.textContent = "Katami is speaking";
  }).catch(() => {
    demoCard.classList.remove("is-speaking");
    demoStatus.textContent = "Tap Replay";
    setPhoneGuide("Audio paused", "Your browser blocked playback. Tap “Replay” on the phone to hear Katami.");
  });
}

katamiAudio.addEventListener("ended", () => {
  demoCard.classList.remove("is-speaking");
  demoStatus.textContent = "Connected";
});

function updateDemoSteps(stage) {
  demoSteps.forEach((step, index) => {
    step.classList.toggle("is-current", index === stage);
    step.classList.toggle("is-complete", index < stage || stage >= 4);
  });
}

function setPhoneGuide(step, message) {
  if (!phoneGuide) return;
  phoneGuide.innerHTML = `<span>${step}</span><strong>${message}</strong>`;
}

function phoneButton(label, action, className = "phone-action") {
  return `<button class="${className}" type="button" data-phone-action="${action}">${label}</button>`;
}

function renderPhoneStage() {
  if (!phoneScreen) return;
  updateDemoSteps(demoStage);
  if (demoStage === -1) {
    demoStatus.textContent = "Connecting";
    phoneScreen.innerHTML = `<div class="katami-call-screen"><span class="phone-kicker">Katami Industries</span><div class="katami-call-avatar">K</div><h4>Katami AI</h4><p>AI Receptionist · connected</p><div class="call-wave" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="call-transcript">“Hi, I’m Katami, your AI receptionist…”</div><div class="voice-controls">${phoneButton("Replay", "replay", "voice-control")} ${phoneButton("Mute", "mute", "voice-control")} ${phoneButton("Continue", "continue", "voice-control voice-control--primary")}</div></div>`;
    setPhoneGuide("Voice introduction", "Listen to Katami’s overview. Replay or mute the voice, then tap “Continue” to see missed-call recovery.");
  } else if (demoStage === 0) {
    demoStatus.textContent = "Incoming call";
    phoneScreen.innerHTML = `<div class="incoming-screen"><span class="phone-kicker">Incoming call</span><div class="caller-avatar">JM</div><h4>Jordan Miller</h4><p>mobile</p><div class="incoming-actions">${phoneButton("Miss call", "miss", "phone-round phone-round--miss")} <button class="phone-round phone-round--answer" type="button" disabled aria-label="Answer unavailable in missed call demo">Answer</button></div></div>`;
    setPhoneGuide("Step 1 of 4", "Tap “Miss call” to see what happens when your team cannot answer.");
  } else if (demoStage === 1) {
    demoStatus.textContent = "Katami sent the follow-up";
    phoneScreen.innerHTML = `<div class="messages-screen"><div class="message-header"><span class="message-avatar">K</span><strong>Katami AI</strong><small>Automated follow-up</small></div><div class="message-thread"><span class="message-time">Today 9:41 AM</span><span class="message-sender">Sent by Katami</span><p class="bubble bubble--katami">Hi Jordan — sorry we missed your call to Bella Med Spa. I’m Katami, the automated assistant. Were you looking to book a consultation?</p><span class="message-delivery">Delivered</span></div><div class="quick-replies">${phoneButton("Reply: Yes, I’d like to book", "reply", "quick-reply")}</div></div>`;
    setPhoneGuide("Step 2 of 4", "Katami sends the follow-up text immediately. Tap a suggested reply to continue as Jordan.");
  } else if (demoStage === 2) {
    demoStatus.textContent = "Katami is replying";
    phoneScreen.innerHTML = `<div class="messages-screen"><div class="message-header"><span class="message-avatar">K</span><strong>Katami AI</strong><small>Replying to Jordan</small></div><div class="message-thread"><span class="message-time">Today 9:41 AM</span><p class="bubble bubble--katami">Hi Jordan — sorry we missed your call to Bella Med Spa. Were you looking to book a consultation?</p><p class="bubble bubble--lead">${demoSelectedReply}</p><div class="typing-bubble" aria-label="Katami is typing"><i></i><i></i><i></i></div></div></div>`;
    setPhoneGuide("Step 3 of 4", "Jordan replied. Katami is checking the calendar and preparing available times.");
    window.clearTimeout(demoTimer);
    demoTimer = window.setTimeout(() => {
      demoStage = 3;
      renderPhoneStage();
    }, 850);
  } else if (demoStage === 3) {
    demoStatus.textContent = "Choose a time";
    phoneScreen.innerHTML = `<div class="messages-screen"><div class="message-header"><span class="message-avatar">JM</span><strong>Jordan Miller</strong><small>Katami is replying…</small></div><div class="message-thread"><p class="bubble bubble--business">Perfect. I can reserve either of these consultation times for you:</p></div><div class="slot-cards">${phoneButton("Tue, Aug 4 · 11:00 AM", "book", "phone-slot")} ${phoneButton("Thu, Aug 6 · 2:30 PM", "book", "phone-slot")}</div></div>`;
    setPhoneGuide("Step 4 of 4", "Choose an available time. Katami will book it and update the CRM.");
  } else {
    demoStatus.textContent = "Lead recovered";
    phoneScreen.innerHTML = `<div class="success-screen"><div class="success-check">✓</div><span class="phone-kicker">Appointment confirmed</span><h4>Jordan is booked</h4><p>${demoSelectedSlot}</p><div class="automation-receipt"><span>✓ Calendar event created</span><span>✓ CRM contact updated</span><span>✓ Confirmation text sent</span></div></div>`;
    setPhoneGuide("Recovered automatically", "The missed call is now a confirmed appointment — without staff intervention.");
    demoPlayButton.textContent = "Demo Complete";
    demoPlayButton.disabled = true;
    demoResetButton.hidden = false;
    updateDemoSteps(4);
  }
}

function resetInteractiveDemo() {
  window.clearTimeout(demoTimer);
  katamiAudio.pause();
  katamiAudio.currentTime = 0;
  demoStage = 0;
  demoSelectedSlot = "Tuesday, August 4 at 11:00 AM";
  demoSelectedReply = "Yes, I’d like to book";
  demoCard.classList.remove("is-live", "is-thinking");
  demoStatus.textContent = "Ready";
  demoPlayButton.textContent = "Start Walkthrough";
  demoPlayButton.disabled = false;
  demoResetButton.hidden = true;
  demoConsole.hidden = true;
  if (phoneScreen) phoneScreen.replaceChildren();
  updateDemoSteps(0);
}

function getTargetElement(event) {
  if (event.target instanceof Element) {
    return event.target;
  }

  if (event.target && event.target.parentElement) {
    return event.target.parentElement;
  }

  return null;
}

function setNavState(open) {
  if (!navToggle || !nav) {
    return;
  }

  nav.classList.toggle("is-open", open);
  navToggle.setAttribute("aria-expanded", String(open));
}

function closeModal() {
  if (!modal) {
    return;
  }

  modal.hidden = true;
  body.classList.remove("modal-open");
}

function openModal() {
  if (!modal) {
    return;
  }

  modal.hidden = false;
  body.classList.add("modal-open");

  const firstInput = modal.querySelector("input, select, button");
  if (firstInput) {
    window.requestAnimationFrame(() => firstInput.focus());
  }
}

function setChatState(open) {
  if (!chatDrawer) {
    return;
  }

  chatDrawer.classList.toggle("is-open", open);
  chatDrawer.setAttribute("aria-hidden", String(!open));

  chatToggleButtons.forEach((toggle) => {
    toggle.setAttribute("aria-expanded", String(open));
  });
}

if (navToggle) {
  navToggle.addEventListener("click", () => {
    const nextOpen = !nav.classList.contains("is-open");
    setNavState(nextOpen);
  });
}

if (nav) {
  nav.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => setNavState(false));
  });
}

openDemoButtons.forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    openModal();
    setChatState(false);
    setNavState(false);
  });
});

closeModalButtons.forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    closeModal();
  });
});

chatToggleButtons.forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    const nextOpen = !chatDrawer || !chatDrawer.classList.contains("is-open");
    setChatState(nextOpen);
  });
});

document.addEventListener("click", (event) => {
  const target = getTargetElement(event);
  if (!target) {
    return;
  }

  if (modal && !modal.hidden && target === modal) {
    closeModal();
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") {
    return;
  }

  closeModal();
  setChatState(false);
  setNavState(false);
});

if (demoForm) {
  demoForm.addEventListener("submit", (event) => {
    event.preventDefault();

    const formData = new FormData(demoForm);
    const subject = encodeURIComponent("Katami Industries demo request");
    const message = encodeURIComponent([
      "Hello Katami Industries,",
      "",
      "I'd like to request a demo.",
      "",
      `Name: ${formData.get("name")}`,
      `Email: ${formData.get("email")}`,
      `Company: ${formData.get("company")}`,
      `Focus: ${formData.get("focus")}`,
    ].join("\n"));

    window.location.href = `mailto:anthony@katami.live?subject=${subject}&body=${message}`;
  });
}

if (demoPlayButton && demoCard && demoStatus) {
  demoPlayButton.addEventListener("click", () => {
    demoCard.classList.add("is-live");
    demoConsole.hidden = false;
    demoStage = -1;
    demoPlayButton.textContent = "Walkthrough in Progress";
    demoPlayButton.disabled = true;
    renderPhoneStage();
    speakKatami();
  });
}

if (phoneScreen) {
  phoneScreen.addEventListener("click", (event) => {
    const action = event.target.closest("[data-phone-action]");
    if (!action) return;
    const phoneAction = action.dataset.phoneAction;
    if (phoneAction === "replay") {
      speakKatami();
      return;
    }
    if (phoneAction === "mute") {
      katamiAudio.pause();
      demoCard.classList.remove("is-speaking");
      demoStatus.textContent = "Muted";
      action.textContent = "Muted";
      action.disabled = true;
      return;
    }
    if (phoneAction === "continue") {
      katamiAudio.pause();
      demoCard.classList.remove("is-speaking");
    }
    if (action.dataset.phoneAction === "book") {
      demoSelectedSlot = action.textContent.replace("Tue, Aug 4 ·", "Tuesday, August 4 at").replace("Thu, Aug 6 ·", "Thursday, August 6 at");
    }
    if (phoneAction === "reply") {
      demoSelectedReply = action.textContent.replace(/^Reply:\s*/, "");
    }
    demoCard.classList.add("is-thinking");
    action.disabled = true;
    window.clearTimeout(demoTimer);
    demoTimer = window.setTimeout(() => {
      demoStage += 1;
      demoCard.classList.remove("is-thinking");
      renderPhoneStage();
    }, action.dataset.phoneAction === "miss" ? 900 : 550);
  });
}

if (demoResetButton) {
  demoResetButton.addEventListener("click", resetInteractiveDemo);
}

const revealItems = document.querySelectorAll("[data-reveal]");

if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(
    (entries, currentObserver) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) {
          return;
        }

        entry.target.classList.add("is-visible");
        currentObserver.unobserve(entry.target);
      });
    },
    { threshold: 0.18 }
  );

  revealItems.forEach((item) => observer.observe(item));
} else {
  revealItems.forEach((item) => item.classList.add("is-visible"));
}

const counterItems = document.querySelectorAll("[data-count]");

function animateCount(node) {
  const target = Number(node.dataset.count || "0");
  const suffix = node.dataset.suffix || "";
  const start = performance.now();
  const duration = 1200;
  const decimals = Number.isInteger(target) ? 0 : 1;

  function step(timestamp) {
    const progress = Math.min((timestamp - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    const value = target * eased;
    node.textContent = `${value.toFixed(decimals)}${suffix}`;

    if (progress < 1) {
      window.requestAnimationFrame(step);
    }
  }

  window.requestAnimationFrame(step);
}

if ("IntersectionObserver" in window) {
  const counterObserver = new IntersectionObserver(
    (entries, currentObserver) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) {
          return;
        }

        animateCount(entry.target);
        currentObserver.unobserve(entry.target);
      });
    },
    { threshold: 0.7 }
  );

  counterItems.forEach((item) => counterObserver.observe(item));
} else {
  counterItems.forEach((item) => animateCount(item));
}

if (yearNode) {
  yearNode.textContent = String(new Date().getFullYear());
}
