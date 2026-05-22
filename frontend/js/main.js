document.addEventListener("DOMContentLoaded", () => {
    const navbar = document.querySelector(".navbar");
    const mobileToggle = document.querySelector("[data-mobile-toggle]");

    if (mobileToggle && navbar) {
        mobileToggle.addEventListener("click", () => {
            navbar.classList.toggle("is-open");
        });
    }

    document.querySelectorAll("[data-chip-group]").forEach((group) => {
        group.querySelectorAll(".chip").forEach((chip) => {
            chip.addEventListener("click", () => {
                if (group.dataset.single === "true") {
                    group.querySelectorAll(".chip").forEach((item) => {
                        item.classList.remove("active", "is-filled");
                    });
                    chip.classList.add("active", "is-filled");
                } else {
                    chip.classList.toggle("active");
                }
            });
        });
    });

    document.querySelectorAll("[data-sort-pills]").forEach((wrap) => {
        wrap.querySelectorAll(".pill-button").forEach((button) => {
            button.addEventListener("click", () => {
                wrap.querySelectorAll(".pill-button").forEach((item) => item.classList.remove("active"));
                button.classList.add("active");
            });
        });
    });

    document.querySelectorAll("[data-range-output]").forEach((range) => {
        const outputId = range.getAttribute("data-range-output");
        const output = document.getElementById(outputId);

        const updateOutput = () => {
            if (output) {
                output.textContent = `${Number(range.value).toLocaleString("en-US")} EUR`;
            }
        };

        updateOutput();
        range.addEventListener("input", updateOutput);
    });

    const tabs = document.querySelectorAll("[data-tab-button]");
    const panels = document.querySelectorAll("[data-tab-panel]");

    tabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            const target = tab.getAttribute("data-tab-button");

            tabs.forEach((item) => item.classList.remove("active"));
            panels.forEach((panel) => panel.classList.remove("active"));

            tab.classList.add("active");
            document.querySelector(`[data-tab-panel="${target}"]`)?.classList.add("active");
        });
    });

    document.querySelectorAll("[data-suggestion]").forEach((button) => {
        button.addEventListener("click", () => {
            const input = document.querySelector("[data-chat-input]");
            if (input) {
                input.value = button.textContent.trim();
                input.focus();
            }
        });
    });

    document.querySelectorAll("[data-chat-send]").forEach((button) => {
        button.addEventListener("click", () => {
            sendAssistantMessage();
        });
    });

    document.querySelectorAll("[data-search-action]").forEach((button) => {
        button.addEventListener("click", () => {
            const input = document.querySelector("[data-search-input]");
            const query = input?.value.trim();
            const target = query ? `universities?q=${encodeURIComponent(query)}` : "universities";
            window.location.href = target;
        });
    });

    renderHomeStats();
    renderScholarships();
    renderErasmus();
    setupProgramsPage();
    setupAssistantPage();
    setupProgramDetailPage();
    checkAuthStatus();

    // Listen for language changes to refresh dynamic content
    window.addEventListener('languageChanged', () => {
        renderScholarships();
        renderErasmus();
        setupProgramsPage();
        setupAssistantPage();
    });
});

function getToken() {
    return localStorage.getItem("token");
}

function getAuthHeaders() {
    const token = getToken();
    return token ? { "Authorization": `Bearer ${token}` } : {};
}

async function checkAuthStatus() {
    const token = getToken();
    const header = document.querySelector(".site-header");
    if (!header) return;
    
    const navActions = header.querySelector(".nav-actions");
    if (!navActions) return;

    const signInBtn = navActions.querySelector('[data-i18n="nav_signin"]');
    const navDivider = navActions.querySelector(".nav-divider");
    const avatar = navActions.querySelector(".avatar");

    if (token) {
        try {
            const response = await fetch("/auth/me", { headers: getAuthHeaders() });
            if (response.ok) {
                const user = await response.json();
                
                // 1. Hide Login Button and Divider
                if (signInBtn) signInBtn.style.display = "none";
                if (navDivider) navDivider.style.display = "none";
                
                // 2. Show Avatar/Profile Icon
                if (avatar) {
                    avatar.style.display = "flex";
                    avatar.innerHTML = '<i class="fa-solid fa-user"></i>';
                    avatar.href = "assistant";
                }
                
                // 3. Add/Update Logout Button
                let authLinks = navActions.querySelector(".auth-links");
                if (!authLinks) {
                    authLinks = document.createElement("div");
                    authLinks.className = "auth-links";
                    navActions.insertBefore(authLinks, avatar || null);
                }
                
                authLinks.innerHTML = `
                    <a href="#" class="logout-link" data-i18n="nav_logout">Çıxış</a>
                `;
                
                const logoutBtn = authLinks.querySelector(".logout-link");
                logoutBtn.addEventListener("click", (e) => {
                    e.preventDefault();
                    localStorage.removeItem("token");
                    window.location.href = "index";
                });

                // Translate new elements
                 if (window.i18n) window.i18n.applyTranslations();

                // If we are in assistant page, update profile UI
                updateAssistantProfileUI(user.profile);
            } else {
                localStorage.removeItem("token");
                showGuestUI();
            }
        } catch (error) {
            console.error("Auth check failed", error);
            showGuestUI();
        }
    } else {
        showGuestUI();
    }
}

function showGuestUI() {
    const header = document.querySelector(".site-header");
    if (!header) return;
    
    const navActions = header.querySelector(".nav-actions");
    if (!navActions) return;

    const authLinks = navActions.querySelector(".auth-links");
    if (authLinks) authLinks.remove();

    const signInBtn = navActions.querySelector('[data-i18n="nav_signin"]');
    if (signInBtn) signInBtn.style.display = "inline-flex";
    
    const navDivider = navActions.querySelector(".nav-divider");
    if (navDivider) navDivider.style.display = "block";
    
    const avatar = navActions.querySelector(".avatar");
    if (avatar) avatar.style.display = "none";

    const assistantProfile = document.querySelector("[data-ai-profile]");
    if (assistantProfile) {
        assistantProfile.innerHTML = `
            <div class="panel" style="padding: 20px; text-align: center;">
                <h4 data-i18n="auth_required_title">AI Analiz üçün Giriş Edin</h4>
                <p class="muted" style="font-size: 13px; margin: 10px 0;" data-i18n="auth_required_desc">Profilinizə uyğun ən yaxşı universitetləri və təqaüdləri tapmaq üçün hesabınıza giriş edin.</p>
                <a href="login" class="btn btn-primary btn-md" style="width: 100%;" data-i18n="login_btn">Giriş Et</a>
            </div>
        `;
    }
}

function updateAssistantProfileUI(profile) {
    if (!profile) return;
    const profileRoot = document.querySelector("[data-ai-profile]");
    if (!profileRoot) return;

    // Check if profile is empty
    if (!profile.gpa && !profile.language && !profile.field) {
        profileRoot.innerHTML = `
            <div class="panel" style="padding: 20px;">
                <h4 data-i18n="profile_title">Profil Məlumatları</h4>
                <p class="muted" style="font-size: 13px; margin: 10px 0;">Zəhmət olmasa profil məlumatlarınızı doldurun ki, AI sizə uyğun proqramları tapa bilsin.</p>
                <form id="profile-update-form">
                    <div class="filter-group" style="margin-bottom: 10px;">
                        <label style="font-size: 12px;" data-i18n="profile_gpa">GPA</label>
                        <input type="number" step="0.01" min="0" max="100" name="gpa" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                    </div>
                    <div class="filter-group" style="margin-bottom: 10px;">
                        <label style="font-size: 12px;" data-i18n="profile_lang">Dil (IELTS/TOEFL)</label>
                        <input type="text" name="language" placeholder="məs. IELTS 7.5" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                    </div>
                    <div class="filter-group" style="margin-bottom: 10px;">
                        <label style="font-size: 12px;" data-i18n="profile_field">İxtisas</label>
                        <input type="text" name="field" placeholder="məs. Kompüter Elmləri" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                    </div>
                    <div class="filter-group" style="margin-bottom: 10px;">
                        <label style="font-size: 12px;" data-i18n="profile_countries">Hədəf Ölkələr</label>
                        <input type="text" name="targetCountries" placeholder="məs. Almaniya, İtaliya" style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                    </div>
                    <div class="filter-group" style="margin-bottom: 10px;">
                        <label style="font-size: 12px;" data-i18n="profile_budget">Maksimum Büdcə (EUR)</label>
                        <input type="text" name="budget" placeholder="məs. 5000" style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                    </div>
                    <button type="submit" class="btn btn-primary btn-md" style="width:100%;" data-i18n="profile_update_btn">Yadda Saxla</button>
                </form>
            </div>
        `;
        document.getElementById('profile-update-form').addEventListener('submit', handleProfileUpdate);
        return;
    }

    // Populate with data
    profileRoot.innerHTML = `
        <div class="profile-stat"><span><i class="fa-solid fa-graduation-cap"></i> <span data-i18n="profile_gpa">Akademik Ortalama (GPA)</span></span><strong data-profile-gpa>${profile.gpa || "-"}</strong></div>
        <div class="profile-stat"><span><i class="fa-solid fa-globe"></i> <span data-i18n="profile_lang">Dil Sertifikatı</span></span><strong data-profile-language>${profile.language || "-"}</strong></div>
        <div class="profile-stat"><span><i class="fa-regular fa-file-lines"></i> <span data-i18n="profile_field">İxtisas</span></span><strong data-profile-field>${profile.field || "-"}</strong></div>
        <div class="profile-stat"><span><i class="fa-solid fa-earth-europe"></i> <span data-i18n="profile_countries">Hədəf Ölkələr</span></span><strong data-profile-countries>${profile.targetCountries || "-"}</strong></div>
        <div class="profile-stat"><span><i class="fa-solid fa-wallet"></i> <span data-i18n="profile_budget">Maksimum Büdcə</span></span><strong data-profile-budget>${profile.budget || "-"}</strong></div>
        <button class="btn btn-soft btn-sm" style="width:100%; margin-top:10px;" onclick="showProfileEditForm()" data-i18n="edit">Düzəliş et</button>
    `;
    if (window.i18n) window.i18n.applyTranslations();
}

async function handleProfileUpdate(e) {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = {
        gpa: parseFloat(formData.get('gpa')),
        language: formData.get('language'),
        field: formData.get('field'),
        targetCountries: formData.get('targetCountries'),
        budget: formData.get('budget')
    };

    try {
        const response = await fetch('/auth/profile', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                ...getAuthHeaders()
            },
            body: JSON.stringify(payload)
        });

        if (response.ok) {
            showToast(window.i18n ? window.i18n.t("profile_updated") : "Profil yeniləndi!", "success");
            setTimeout(() => window.location.reload(), 1500);
        } else {
            showToast("Xəta baş verdi", "error");
        }
    } catch (error) {
        console.error("Profile update failed", error);
        showToast("Xəta baş verdi", "error");
    }
}

function showToast(message, type = "success") {
    // Remove existing toast if any
    const existing = document.querySelector(".toast-notification");
    if (existing) existing.remove();

    const toast = document.createElement("div");
    toast.className = `toast-notification ${type}`;
    toast.innerHTML = `
        <div class="toast-content">
            <i class="fa-solid ${type === 'success' ? 'fa-circle-check' : 'fa-circle-exclamation'}"></i>
            <span>${message}</span>
        </div>
    `;
    document.body.appendChild(toast);

    // Trigger animation
    setTimeout(() => toast.classList.add("show"), 10);

    // Auto remove
    setTimeout(() => {
        toast.classList.remove("show");
        setTimeout(() => toast.remove(), 300);
    }, 3000);
}

function showProfileEditForm() {
    // Logic to show form again with existing data
    const profileRoot = document.querySelector("[data-ai-profile]");
    const gpa = profileRoot.querySelector("[data-profile-gpa]").textContent;
    const lang = profileRoot.querySelector("[data-profile-language]").textContent;
    const field = profileRoot.querySelector("[data-profile-field]").textContent;
    const countries = profileRoot.querySelector("[data-profile-countries]").textContent;
    const budget = profileRoot.querySelector("[data-profile-budget]").textContent;

    profileRoot.innerHTML = `
        <div class="panel" style="padding: 20px;">
            <h4 data-i18n="profile_title">Profil Redaktəsi</h4>
            <form id="profile-update-form">
                <div class="filter-group" style="margin-bottom: 10px;">
                    <label style="font-size: 12px;" data-i18n="profile_gpa">GPA</label>
                    <input type="number" step="0.01" min="0" max="100" name="gpa" value="${gpa !== '-' ? gpa : ''}" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                </div>
                <div class="filter-group" style="margin-bottom: 10px;">
                    <label style="font-size: 12px;" data-i18n="profile_lang">Dil (IELTS/TOEFL)</label>
                    <input type="text" name="language" value="${lang !== '-' ? lang : ''}" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                </div>
                <div class="filter-group" style="margin-bottom: 10px;">
                    <label style="font-size: 12px;" data-i18n="profile_field">İxtisas</label>
                    <input type="text" name="field" value="${field !== '-' ? field : ''}" required style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                </div>
                <div class="filter-group" style="margin-bottom: 10px;">
                    <label style="font-size: 12px;" data-i18n="profile_countries">Hədəf Ölkələr</label>
                    <input type="text" name="targetCountries" value="${countries !== '-' ? countries : ''}" style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                </div>
                <div class="filter-group" style="margin-bottom: 10px;">
                    <label style="font-size: 12px;" data-i18n="profile_budget">Maksimum Büdcə (EUR)</label>
                    <input type="text" name="budget" value="${budget !== '-' ? budget : ''}" style="width:100%; padding:8px; border-radius:8px; border:1px solid var(--line);">
                </div>
                <button type="submit" class="btn btn-primary btn-md" style="width:100%;" data-i18n="profile_update_btn">Yadda Saxla</button>
            </form>
        </div>
    `;
    document.getElementById('profile-update-form').addEventListener('submit', handleProfileUpdate);
    if (window.i18n) window.i18n.applyTranslations();
}

async function fetchJson(url, options = {}) {
    const lang = localStorage.getItem("lang") || "az";
    const separator = url.includes("?") ? "&" : "?";
    // Avoid double lang param if already present
    const finalUrl = url.includes("lang=") ? url : `${url}${separator}lang=${lang}`;
    
    const fetchOptions = {
        ...options,
        headers: {
            ...options.headers
        }
    };

    const response = await fetch(finalUrl, fetchOptions);
    if (!response.ok) {
        throw new Error(`Request failed: ${response.status}`);
    }

    return response.json();
}

async function postJson(url, payload, options = {}) {
    const lang = localStorage.getItem("lang") || "az";
    const separator = url.includes("?") ? "&" : "?";
    const finalUrl = url.includes("lang=") ? url : `${url}${separator}lang=${lang}`;
    
    const response = await fetch(finalUrl, {
        method: "POST",
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        },
        body: JSON.stringify(payload)
    });

    if (!response.ok) {
        throw new Error(`Request failed: ${response.status}`);
    }

    return response.json();
}

function getScoreColor(score) {
    if (score >= 70) return "#22c55e"; // Yüksək uyğunluq - parlaq yaşıl
    if (score >= 40) return "#f59e0b"; // Orta uyğunluq - narıncı
    return "#fca5a5"; // Aşağı uyğunluq - açıq soft qırmızı
}

function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

function getDetailUrl(item) {
    // Include current search filters in the detail link to keep guest scoring consistent
    const currentParams = new URLSearchParams(window.location.search);
    currentParams.set("id", item.id);
    return `program-detail?${currentParams.toString()}`;
}

function formatAiText(text) {
    let formatted = String(text || "")
        .replace(/^\s*[-*•]\s*/gm, "")
        .replace(/\n{3,}/g, "\n\n")
        .trim();

    // Bold text: **text** -> <strong>text</strong>
    formatted = formatted.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");

    return formatted;
}

function extractLanguageSnippet(language = "") {
    // Extract main language name
    const langMatch = language.match(/English|German|Turkish|İngilis|Alman|Türk/i);
    return langMatch ? langMatch[0] : (i18n.lang === "az" ? "Məlumatsız" : "N/A");
}

function extractIELTSSnippet(language = "") {
    const match = language.match(/IELTS\s*(\d+(\.\d+)?)|(\d+(\.\d+)?)\s*IELTS/i);
    if (match) {
        return match[1] || match[3];
    }
    const toeflMatch = language.match(/TOEFL\s*(\d+)/i);
    if (toeflMatch) return `TOEFL ${toeflMatch[1]}`;
    
    return "N/A";
}

function createEmptyState(message) {
    return `
        <article class="panel empty-state">
            <h3>Nəticə tapılmadı</h3>
            <p>${escapeHtml(message)}</p>
        </article>
    `;
}

async function renderHomeStats() {
    const wrapper = document.querySelector("[data-home-stats]");
    if (!wrapper) {
        return;
    }

    try {
        const stats = await fetchJson("/api/home");
        wrapper.querySelector("[data-stat-programs]").textContent = `${stats.programs}+`;
        wrapper.querySelector("[data-stat-countries]").textContent = `${stats.countries}+`;
        wrapper.querySelector("[data-stat-scholarships]").textContent = `${stats.scholarships}+`;
        wrapper.querySelector("[data-stat-erasmus]").textContent = `${stats.erasmus}+`;
    } catch (error) {
        console.error("Failed to load home stats", error);
    }
}

function getAssistantProfile() {
    const profileRoot = document.querySelector("[data-ai-profile]");
    if (!profileRoot) {
        return null;
    }

    return {
        gpa: profileRoot.querySelector("[data-profile-gpa]")?.textContent.trim() || "",
        language: profileRoot.querySelector("[data-profile-language]")?.textContent.trim() || "",
        field: profileRoot.querySelector("[data-profile-field]")?.textContent.trim() || "",
        targetCountries: profileRoot.querySelector("[data-profile-countries]")?.textContent.trim() || "",
        budget: profileRoot.querySelector("[data-profile-budget]")?.textContent.trim() || ""
    };
}

function appendUserBubble(text) {
    const stream = document.querySelector("[data-chat-stream]");
    if (!stream) {
        return;
    }

    const row = document.createElement("div");
    row.className = "bubble-row user";
    row.innerHTML = `
        <div class="bubble user-bubble">${escapeHtml(text)}</div>
        <div class="bubble-avatar">
            <img src="https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&w=120&q=80" alt="User">
        </div>
    `;
    stream.appendChild(row);
}

function appendBotBubble(text) {
    const stream = document.querySelector("[data-chat-stream]");
    if (!stream) {
        return;
    }

    const row = document.createElement("div");
    row.className = "bubble-row";
    row.innerHTML = `
        <div class="bubble-avatar">
            <img src="https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=120&q=80" alt="Bot">
        </div>
        <div class="bubble">${formatAiText(text)}</div>
    `;
    stream.appendChild(row);
    row.scrollIntoView({ behavior: "smooth", block: "end" });
}

function renderAssistantRecommendations(payload) {
    const summary = document.querySelector("[data-ai-summary]");
    const advice = document.querySelector("[data-ai-advice]");
    const followup = document.querySelector("[data-ai-followup]");
    const recommendations = document.querySelector("[data-ai-recommendations]");
    const checklist = document.querySelector("[data-ai-checklist]");

    if (!summary || !advice || !followup || !recommendations || !checklist) {
        return;
    }

    summary.innerHTML = formatAiText(payload.summary || "AI analiz hazırlandı.");
    advice.innerHTML = formatAiText(payload.advice || "AI əlavə məsləhət hazırladı.");
    followup.innerHTML = formatAiText(payload.advice || "İstəsən sənədlər, təqaüd və deadline barədə ayrıca plan çıxara bilərəm.");

    recommendations.innerHTML = (payload.recommendations || [])
        .map((item) => {
            const score = item.match_score || 0;
            const scoreColor = getScoreColor(score);
            return `
                <article class="recommend-card panel horizontal-card">
                    <div class="card-thumb">${escapeHtml(item.host_university.slice(0, 2).toUpperCase())}</div>
                    <div class="card-content">
                        <div class="card-top">
                            <span class="match-badge" style="background: ${scoreColor}">${score}% Uyğunluq</span>
                        </div>
                        <h4>${escapeHtml(item.host_university.split(",")[0])}</h4>
                        <p class="program-name">${escapeHtml(item.program_name)}</p>
                        <div class="card-meta">
                            <span><i class="fa-solid fa-location-dot"></i> ${escapeHtml(item.host_university.split(',').slice(-1)[0])}</span>
                            <span><i class="fa-solid fa-wallet"></i> ${escapeHtml(item.financial_coverage)}</span>
                        </div>
                    </div>
                    <a class="card-link" href="${escapeHtml(getDetailUrl(item))}">Detallara bax <i class="fa-solid fa-chevron-right"></i></a>
                </article>
            `;
        })
        .join("");

    checklist.innerHTML = (payload.checklist || [])
        .map((item) => `<label class="check-item"><input type="checkbox"> ${escapeHtml(item)}</label>`)
        .join("");
}

function buildClientSideAssistantFallback(profile, message = "") {
    const countryHint = profile?.targetCountries || "Almaniya və Avropa";
    const fieldHint = profile?.field || "seçdiyin sahə";
    const messageHint = message ? `Sualın "${message}" üzrə` : "Hazırkı profilinə görə";

    return `${messageHint} lokal analiz belədir: ${countryHint} üzrə ${fieldHint} proqramlarını prioritetləşdir. Əvvəl CV, transcript, motivasiya məktubu və dil sertifikatını hazırla, sonra deadline-ları rəsmi linklərdən yoxlayıb müraciət et.`;
}

async function setupAssistantPage() {
    const stream = document.querySelector("[data-chat-stream]");
    if (!stream) return;

    const lang = localStorage.getItem("lang") || "az";
    let profile = null;
    const token = getToken();

    if (token) {
        try {
            const response = await fetch("/auth/me", { headers: getAuthHeaders() });
            if (response.ok) {
                const user = await response.json();
                profile = user.profile;
            }
        } catch (e) {
            console.error("Failed to fetch profile for assistant", e);
        }
    }

    if (!profile) {
        // Fallback or guest
        profile = getAssistantProfile() || {};
    }

    // Clear stream for fresh render (especially on language change)
    stream.innerHTML = "";

    // Add initial bot greeting
    appendBotBubble(window.i18n ? window.i18n.t("ai_summary_loading") : "Salam! Profilinə əsasən AI analiz hazırlanır...");

    if (!profile || (!profile.gpa && !profile.language)) {
        return;
    }

    try {
        const status = await fetchJson("/api/ai/status");
        if (status.lastError) {
            console.warn("AI status:", status.lastError.message);
        }
        const payload = await postJson(`/api/ai/recommendations?lang=${lang}`, { profile });
        renderAssistantRecommendations(payload);
    } catch (error) {
        console.error("Failed to load AI recommendations", error);
        renderAssistantRecommendations({
            summary: buildClientSideAssistantFallback(profile),
            advice: lang === "en" ? "System provides local recommendations when AI is unavailable." : "Server AI servisi əlçatan olmadıqda sistem lokal data əsasında tövsiyə verir.",
            checklist: lang === "en" ? 
                ["Select 3 matching programs", "Prepare CV and transcript", "Write motivation letter", "Check official deadlines"] :
                ["3 uyğun proqram seç", "CV və transcript hazırla", "Motivasiya məktubu yaz", "Rəsmi deadline-ları yoxla"],
            recommendations: []
        });
    }

    const input = document.querySelector("[data-chat-input]");
    input?.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
            event.preventDefault();
            sendAssistantMessage();
        }
    });

    document.querySelector("[data-chat-clear]")?.addEventListener("click", () => {
        const stream = document.querySelector("[data-chat-stream]");
        if (!stream) {
            return;
        }

        stream.innerHTML = `
            <div class="bubble-row">
                <div class="bubble-avatar">
                    <img src="https://images.unsplash.com/photo-1517841905240-472988babdf9?auto=format&fit=crop&w=120&q=80" alt="Bot">
                </div>
                <div class="bubble" data-ai-summary>Chat təmizləndi. Yenidən sual verə bilərsən.</div>
            </div>
        `;
    });
}

async function sendAssistantMessage() {
    const input = document.querySelector("[data-chat-input]");
    const stream = document.querySelector("[data-chat-stream]");
    const lang = localStorage.getItem("lang") || "az";
    const profile = getAssistantProfile();

    if (!input || !stream || !profile || !input.value.trim()) {
        return;
    }

    const message = input.value.trim();
    appendUserBubble(message);
    input.value = "";

    try {
        const payload = await postJson(`/api/ai/chat?lang=${lang}`, { message, profile });
        const answer = payload.answer || "Cavab hazırdır.";
        appendBotBubble(
            payload.source === "fallback"
                ? `${formatAiText(answer)}\n\nQeyd: bu cavab lokal fallback rejimində hazırlanıb.`
                : formatAiText(answer)
        );
    } catch (error) {
        console.error("Failed to send chat message", error);
        appendBotBubble(buildClientSideAssistantFallback(profile, message));
    }
}

async function renderScholarships() {
    const grid = document.querySelector("[data-scholarships-grid]");
    if (!grid) {
        return;
    }

    try {
        const scholarships = await fetchJson("/api/scholarships", { headers: getAuthHeaders() });
        grid.innerHTML = scholarships
            .map((item) => {
                const score = item.match_score || 85;
                const scoreColor = getScoreColor(score);
                return `
                    <article class="service-card panel compact-card">
                        <div class="program-card-top">
                            <div class="program-thumb program-thumb-icon"><i class="fa-solid fa-award"></i></div>
                            <div class="match-pill" style="background: ${scoreColor}; color: #101321; border: none;"><i class="fa-solid fa-award"></i> ${score}% Uyğunluq</div>
                        </div>
                        <div class="program-meta">
                            <span class="mini-pill"><i class="fa-solid fa-location-dot"></i> Beynəlxalq</span>
                            <span class="mini-pill"><i class="fa-solid fa-graduation-cap"></i> ${escapeHtml(item.degree)}</span>
                        </div>
                        <h3>${escapeHtml(item.program_name)}</h3>
                        <div class="program-stats">
                            <div class="stat-line"><span data-i18n="card_tuition">İllik ödəniş</span><strong>${escapeHtml(item.financial_coverage)}</strong></div>
                            <div class="stat-line"><span data-i18n="card_deadline">Son tarix</span><strong>${escapeHtml(item.deadline)}</strong></div>
                            <div class="stat-line"><span data-i18n="card_lang">Dillər</span><strong>${escapeHtml(extractLanguageSnippet(item.requirements?.language))}</strong></div>
                            <div class="stat-line"><span data-i18n="card_ielts">IELTS tələbi</span><strong>${escapeHtml(extractIELTSSnippet(item.requirements?.language))}</strong></div>
                        </div>
                        <a class="btn btn-dark btn-md" href="${escapeHtml(getDetailUrl(item))}" data-i18n="more_details">Ətraflı bax <i class="fa-solid fa-chevron-right fa-xs"></i></a>
                    </article>
                `;
            })
            .join("");
    } catch (error) {
        console.error("Failed to load scholarships", error);
        grid.innerHTML = createEmptyState("Təqaüd məlumatlarını yükləmək mümkün olmadı.");
    }
}

async function renderErasmus() {
    const grid = document.querySelector("[data-erasmus-grid]");
    if (!grid) {
        return;
    }

    try {
        const programs = await fetchJson("/api/erasmus", { headers: getAuthHeaders() });
        grid.innerHTML = programs
            .map((item, index) => {
                const score = item.match_score || 85;
                const scoreColor = score >= 90 ? "#cbff12" : score >= 80 ? "#f59e0b" : "#ff7675";
                return `
                    <article class="program-card panel compact-card">
                        <div class="program-card-top">
                            <div class="program-thumb program-thumb-icon"><i class="fa-solid fa-building-columns"></i></div>
                            <div class="match-pill" style="background: ${scoreColor}; color: #101321; border: none;"><i class="fa-solid fa-award"></i> ${score}% Uyğunluq</div>
                        </div>
                        <div class="program-meta">
                            <span class="mini-pill"><i class="fa-solid fa-location-dot"></i> Avropa</span>
                            <span class="mini-pill"><i class="fa-solid fa-graduation-cap"></i> ${escapeHtml(item.degree)}</span>
                        </div>
                        <h3>${escapeHtml(item.host_university.split(',')[0])}</h3>
                        <div class="program-stats">
                            <div class="stat-line"><span data-i18n="card_tuition">İllik ödəniş</span><strong>${escapeHtml(item.financial_coverage)}</strong></div>
                            <div class="stat-line"><span data-i18n="card_deadline">Son tarix</span><strong>${escapeHtml(item.deadline)}</strong></div>
                            <div class="stat-line"><span data-i18n="card_lang">Dillər</span><strong>${escapeHtml(extractLanguageSnippet(item.requirements?.language))}</strong></div>
                            <div class="stat-line"><span data-i18n="card_ielts">IELTS tələbi</span><strong>${escapeHtml(extractIELTSSnippet(item.requirements?.language))}</strong></div>
                        </div>
                        <a class="btn btn-dark btn-md" href="${escapeHtml(getDetailUrl(item))}" data-i18n="more_details">Ətraflı bax <i class="fa-solid fa-chevron-right fa-xs"></i></a>
                    </article>
                `;
            })
            .join("");
    } catch (error) {
        console.error("Failed to load Erasmus programs", error);
        grid.innerHTML = createEmptyState("Erasmus+ partnyorluqlarını yükləmək mümkün olmadı.");
    }
}

function buildProgramsSummary(programs) {
    if (!programs.length) {
        return "Seçilən filtrlərə uyğun proqram tapılmadı. Filtrləri yumşaldıb yenidən yoxla.";
    }

    const first = programs[0];
    return `${first.program_name} proqramı hazırda önə çıxır: ${first.host_university}. ${first.financial_coverage}. Dil tələbi: ${extractLanguageSnippet(first.requirements?.language)}.`;
}

function renderProgramsGrid(programs, options = {}) {
    const grid = document.querySelector("[data-program-grid]");
    const count = document.querySelector("[data-program-count]");
    const summary = document.querySelector("[data-program-summary]");
    const fallbackQuery = options.fallbackQuery;

    if (!grid || !count || !summary) {
        return;
    }

    count.textContent = String(programs.length);
    if (fallbackQuery) {
        summary.innerHTML = `<em>"${escapeHtml(`${fallbackQuery} üzrə birbaşa uyğun nəticə tapılmadı, ona görə filtrlərə uyğun ən yaxın proqramları göstərirəm.`)}"</em>`;
    } else {
        summary.innerHTML = `<em>"${escapeHtml(buildProgramsSummary(programs))}"</em>`;
    }

    if (!programs.length) {
        grid.innerHTML = createEmptyState("Axtarış və filtr kombinasiyasına uyğun proqram yoxdur.");
        return;
    }

    grid.innerHTML = programs
        .map((item) => {
            const score = item.match_score || 85;
            const scoreColor = score >= 90 ? "#cbff12" : score >= 80 ? "#f59e0b" : "#ff7675";
            return `
                <article class="program-card panel compact-card">
                    <div class="program-card-top">
                        <div class="program-thumb program-thumb-icon"><i class="fa-solid fa-graduation-cap"></i></div>
                        <div class="match-pill" style="background: ${scoreColor}; color: #101321; border: none;"><i class="fa-solid fa-award"></i> ${score}% Uyğunluq</div>
                    </div>
                    <div class="program-meta">
                        <span class="mini-pill"><i class="fa-solid fa-location-dot"></i> ${escapeHtml(item.host_university.split(',').slice(-1)[0])}</span>
                        <span class="mini-pill"><i class="fa-solid fa-graduation-cap"></i> ${escapeHtml(item.degree)}</span>
                    </div>
                    <h3>${escapeHtml(item.program_name)}</h3>
                    <div class="program-stats">
                        <div class="stat-line"><span data-i18n="card_tuition">İllik ödəniş</span><strong>${escapeHtml(item.financial_coverage)}</strong></div>
                        <div class="stat-line"><span data-i18n="card_deadline">Son tarix</span><strong>${escapeHtml(item.deadline)}</strong></div>
                        <div class="stat-line"><span data-i18n="card_lang">Dillər</span><strong>${escapeHtml(extractLanguageSnippet(item.requirements?.language))}</strong></div>
                        <div class="stat-line"><span data-i18n="card_ielts">IELTS tələbi</span><strong>${escapeHtml(extractIELTSSnippet(item.requirements?.language))}</strong></div>
                    </div>
                    <a class="btn btn-dark btn-md" href="${escapeHtml(getDetailUrl(item))}" data-i18n="more_details">Ətraflı bax <i class="fa-solid fa-chevron-right fa-xs"></i></a>
                </article>
            `;
        })
        .join("");
}

function renderDetailList(target, items, iconClass) {
    if (!target) {
        return;
    }

    target.innerHTML = items
        .map((item) => `<li><i class="${iconClass}"></i><span>${escapeHtml(item)}</span></li>`)
        .join("");
}

function buildDetailRequirements(item) {
    return [
        `Minimum GPA: ${item.requirements?.min_gpa || "Yoxdur"}`,
        `Dil tələbi: ${item.requirements?.language || "Rəsmi səhifəyə baxın"}`,
        item.requirements?.other || "Əlavə şərtlər rəsmi səhifədə verilir."
    ];
}

function buildDetailProcess(type) {
    if (type === "erasmus") {
        return [
            "Öz universitetinin beynəlxalq əlaqələr ofisinə müraciət et",
            "CV, transcript və motivasiya məktubunu hazırla",
            "Nomination və partner təsdiq mərhələsini tamamla",
            "Səyahət və yaşayış sənədlərini yekunlaşdır"
        ];
    }

    if (type === "scholarship") {
        return [
            "Uyğunluq və rəsmi tələbləri yoxla",
            "Akademik və dil sənədlərini hazırla",
            "Formanı deadline-dan əvvəl submit et",
            "Nəticə və əlavə sənəd tələbini izləyərək prosesi tamamla"
        ];
    }

    return [
        "Rəsmi proqram səhifəsində hesab yarat",
        "CV, transcript və dil sertifikatını yüklə",
        "Motivasiya məktubu və uyğunluq sənədlərini əlavə et",
        "Deadline və nəticə mərhələsini izləyərək müraciəti tamamla"
    ];
}

function buildFundingNotes(item, type) {
    if (type === "erasmus") {
        return [
            item.financial_coverage,
            "Yolpulu və aylıq qrant məbləği universitet razılaşmasına görə dəyişə bilər.",
            "Dəqiq şərtləri yerli universitet ofisindən yoxla."
        ];
    }

    if (type === "scholarship") {
        return [
            item.financial_coverage,
            "Əhatə və ödəniş qaydaları rəsmi proqram tərəfindən idarə olunur.",
            "Yenilənmiş maliyyə detallarını rəsmi linkdə təsdiqlə."
        ];
    }

    return [
        item.financial_coverage,
        "Waiver və əlavə təqaüd imkanlarını ayrıca yoxlamaq faydalıdır.",
        "Bəzi proqramlarda regional dəstək və yaşam təqaüdü mümkündür."
    ];
}

async function setupProgramDetailPage() {
    const titleNode = document.querySelector("[data-detail-title]");
    if (!titleNode) return;

    const params = new URLSearchParams(window.location.search);
    const id = params.get("id");
    const lang = localStorage.getItem("lang") || "az";
    if (!id) {
        titleNode.textContent = lang === 'en' ? "Details not found" : "Detallar tapılmadı";
        return;
    }

    try {
        // Pass current filters from URL to the detail API to ensure consistent guest scoring
        const payload = await fetchJson(`/api/detail?${params.toString()}`, {
            headers: getAuthHeaders()
        });
        const item = payload.item;
        const type = payload.type;
        const backendMatchScore = payload.match_score;
        const subScores = payload.sub_scores;

        document.title = `EduPath AZ | ${item.program_name}`;
        titleNode.textContent = item.program_name;
        
        document.querySelector("[data-detail-subline]").innerHTML = `
            <span><i class="fa-solid fa-location-dot"></i> ${escapeHtml(item.host_university)}</span>
            <span>•</span>
            <span>${escapeHtml(item.degree)} / ${escapeHtml(item.field_of_study)}</span>
        `;
        document.querySelector("[data-detail-breadcrumb]").innerHTML = `
            <a href="index">${window.i18n ? window.i18n.t("nav_home") : "Ana Səhifə"}</a>
            <i class="fa-solid fa-chevron-right fa-xs"></i>
            <a href="${type === "erasmus" ? "erasmus" : type === "scholarship" ? "scholarships" : "universities"}">${window.i18n ? window.i18n.t("nav_" + (type === "erasmus" ? "erasmus" : type === "scholarship" ? "scholarships" : "universities")) : type}</a>
            <i class="fa-solid fa-chevron-right fa-xs"></i>
            <span>${escapeHtml(item.program_name)}</span>
        `;
        document.querySelector("[data-detail-tags]").innerHTML = `
            <span class="mini-pill"><i class="fa-solid fa-graduation-cap"></i> ${escapeHtml(item.degree)}</span>
            <span class="mini-pill"><i class="fa-solid fa-book-open"></i> ${escapeHtml(item.field_of_study)}</span>
            <span class="mini-pill"><i class="fa-solid fa-calendar"></i> ${escapeHtml(item.deadline)}</span>
        `;
        document.querySelector("[data-detail-overview]").textContent = `${item.program_name}. Host: ${item.host_university}. ${item.financial_coverage}.`;
        
        renderDetailList(document.querySelector("[data-detail-highlights]"), [
            `Host: ${item.host_university}`,
            `${lang === 'en' ? 'Degree' : 'Səviyyə'}: ${item.degree}`,
            `${lang === 'en' ? 'Field' : 'Sahə'}: ${item.field_of_study}`
        ], "fa-solid fa-check");
        
        renderDetailList(document.querySelector("[data-detail-requirements]"), buildDetailRequirements(item), "fa-solid fa-circle-check");
        renderDetailList(document.querySelector("[data-detail-process]"), buildDetailProcess(type), "fa-solid fa-arrow-right");
        renderDetailList(document.querySelector("[data-detail-funding]"), buildFundingNotes(item, type), "fa-solid fa-wallet");
        renderDetailList(document.querySelector("[data-detail-notes]"), [
            `Deadline: ${item.deadline}`,
            lang === 'en' ? "Use the link on the right for official application" : "Rəsmi müraciət üçün sağ hissədəki keçiddən istifadə et",
            lang === 'en' ? "Re-check all terms on the official page before submitting" : "Submit etməzdən əvvəl bütün şərtləri rəsmi səhifədə yenidən yoxla"
        ], "fa-solid fa-note-sticky");

        // Match Score Display
        const scoreValue = backendMatchScore !== null ? backendMatchScore : (type === "erasmus" ? 86 : type === "scholarship" ? 91 : 89);
        
        let scoreLabel = "";
        let scoreColor = "";
        
        if (scoreValue >= 70) {
            scoreLabel = lang === 'en' ? "Strong match" : "Güclü uyğunluq";
            scoreColor = "#22c55e"; // Parlaq yaşıl (high >70%)
        } else if (scoreValue >= 40) {
            scoreLabel = lang === 'en' ? "Fair match" : "Orta uyğunluq";
            scoreColor = "#f59e0b"; // Narıncı (medium 40-70%)
        } else {
            scoreLabel = lang === 'en' ? "Low match" : "Aşağı uyğunluq";
            scoreColor = "#fca5a5"; // Soft açıq qırmızı (low <40%)
        }

        const scoreEl = document.querySelector("[data-detail-score]");
        const scoreLabelEl = document.querySelector("[data-detail-score-label]");
        
        if (scoreEl) {
            scoreEl.textContent = `${scoreValue}%`;
            scoreEl.style.color = scoreColor;
            scoreEl.style.fontWeight = "700";
        }
        if (scoreLabelEl) {
            scoreLabelEl.textContent = scoreLabel;
            scoreLabelEl.style.background = scoreColor;
            // Adjust text color for better contrast on green
            scoreLabelEl.style.color = (scoreColor === "#22c55e") ? "#fff" : "#fff";
            scoreLabelEl.style.fontWeight = "600";
        }

        // Quick Fit meters from backend or defaults
        const s = subScores || { academic: 85, language: 80, budget: 90 };
        
        const updateMeter = (id, val) => {
            const label = document.querySelector(`[data-meter-${id}-label]`);
            const bar = document.querySelector(`[data-meter-${id}]`);
            if (label && bar) {
                label.textContent = `${val}%`;
                bar.style.width = `${val}%`;
                
                // Dynamic color for bars - yeni rəng sistemi
                let barColor = "#22c55e"; // Yaşıl (>=70)
                if (val < 40) barColor = "#fca5a5"; // Soft qırmızı
                else if (val < 70) barColor = "#f59e0b"; // Narıncı
                
                bar.style.background = barColor;
            }
        };

        updateMeter("academic", s.academic);
        updateMeter("language", s.language);
        updateMeter("budget", s.budget);
        
        document.querySelector("[data-detail-deadline]").textContent = item.deadline;
        document.querySelector("[data-detail-degree]").textContent = item.degree;
        document.querySelector("[data-detail-field]").textContent = item.field_of_study;
        document.querySelector("[data-detail-finance]").textContent = item.financial_coverage;
        document.querySelector("[data-detail-official-link]").href = item.official_link || "#";
        document.querySelector("[data-detail-note]").textContent = item.requirements?.language || (lang === 'en' ? "Official application rules apply." : "Rəsmi səhifədə bütün müraciət qaydaları verilir.");
        document.querySelector("[data-detail-fit-note]").textContent = `${item.program_name}. ${lang === 'en' ? 'Requirements' : 'Tələblər'}: ${item.requirements?.min_gpa || "GPA N/A"} & ${item.requirements?.language || "Language N/A"}.`;
    } catch (error) {
        console.error("Failed to load program detail", error);
        titleNode.textContent = lang === 'en' ? "Failed to load" : "Yüklənmədi";
    }
}

function calculateDetailedMatchScores(program, profile) {
    let acad = 70;
    let lang = 75;
    let budget = 80;

    // Academic Fit (Field + GPA)
    const pField = String(profile.field || "").toLowerCase();
    const rField = String(program.field_of_study || "").toLowerCase();
    if (pField && rField && (pField.includes(rField) || rField.includes(pField))) acad += 20;
    
    const pGpa = parseFloat(profile.gpa || 0);
    if (pGpa >= 90) acad += 8;
    else if (pGpa >= 80) acad += 4;

    // Language Fit (Language sertifikatı)
    const pLang = String(profile.language || "").toLowerCase();
    if (pLang.includes("ielts") || pLang.includes("toefl")) lang += 15;
    if (pLang.includes("7") || pLang.includes("8")) lang += 8;

    // Budget Fit
    const pBudget = String(profile.budget || "").toLowerCase();
    if (pBudget.includes("15000") || pBudget.includes("20000")) budget += 15;
    
    return {
        academic: Math.min(98, acad),
        language: Math.min(98, lang),
        budget: Math.min(98, budget)
    };
}

async function updateProgramsInsight(query) {
    const summary = document.querySelector("[data-program-summary]");
    if (!summary) {
        return;
    }

    try {
        const insight = await fetchJson(`/api/ai/program-insights?${query.toString()}`);
        if (insight.summary) {
            summary.innerHTML = `<em>"${escapeHtml(insight.summary)}"</em>`;
        }
    } catch (error) {
        console.error("Failed to load AI program insight", error);
    }
}

async function setupProgramsPage() {
    const grid = document.querySelector("[data-program-grid]");
    if (!grid) {
        return;
    }

    const params = new URLSearchParams(window.location.search);
    const searchInput = document.querySelector("[data-program-search]");
    const feeRange = document.querySelector("[data-fee-filter]");
    const degreeInputs = [...document.querySelectorAll("[data-degree-filter]")];
    const countryInputs = [...document.querySelectorAll("[data-country-filter]")];
    const clearButton = document.querySelector("[data-clear-filters]");

    if (searchInput && params.get("q")) {
        searchInput.value = params.get("q");
    }

    const updatePrograms = async () => {
        const query = new URLSearchParams();
        const searchValue = searchInput?.value.trim();
        const selectedDegree = degreeInputs.find((input) => input.checked)?.value;
        const selectedCountry = countryInputs.find((input) => input.checked)?.value;
        const maxTuition = feeRange?.value;

        if (searchValue) {
            query.set("q", searchValue);
        }
        if (selectedDegree) {
            query.set("degree", selectedDegree);
        }
        if (selectedCountry) {
            query.set("country", selectedCountry);
        }
        if (maxTuition) {
            query.set("max_tuition", maxTuition);
        }

        try {
            let programs = await fetchJson(`/api/programs?${query.toString()}`, { headers: getAuthHeaders() });
            let fallbackQuery = "";

            if (!programs.length && searchValue) {
                const relaxedQuery = new URLSearchParams(query);
                relaxedQuery.delete("q");
                programs = await fetchJson(`/api/programs?${relaxedQuery.toString()}`, { headers: getAuthHeaders() });
                fallbackQuery = searchValue;
            }

            renderProgramsGrid(programs, { fallbackQuery });
            if (!fallbackQuery) {
                updateProgramsInsight(query);
            }
        } catch (error) {
            console.error("Failed to load programs", error);
            grid.innerHTML = createEmptyState("Proqram məlumatlarını yükləmək mümkün olmadı.");
        }
    };

    searchInput?.addEventListener("input", updatePrograms);
    feeRange?.addEventListener("input", updatePrograms);
    countryInputs.forEach((input) => {
        input.addEventListener("change", () => {
            if (input.checked) {
                countryInputs.forEach((other) => {
                    if (other !== input) {
                        other.checked = false;
                    }
                });
            }
            updatePrograms();
        });
    });
    degreeInputs.forEach((input) => {
        input.addEventListener("change", () => {
            if (input.checked) {
                degreeInputs.forEach((other) => {
                    if (other !== input) {
                        other.checked = false;
                    }
                });
            }
            updatePrograms();
        });
    });

    clearButton?.addEventListener("click", (event) => {
        event.preventDefault();
        if (searchInput) {
            searchInput.value = "";
        }
        if (feeRange) {
            feeRange.value = "2000";
            document.getElementById("fee-output").textContent = "2,000 EUR";
        }
        degreeInputs.forEach((input) => {
            input.checked = false;
        });
        countryInputs.forEach((input) => {
            input.checked = false;
        });
        updatePrograms();
    });

    updatePrograms();
}
