const http = require("http");
const fs = require("fs");
const path = require("path");
const { URL } = require("url");
require("dotenv").config({ path: path.join(__dirname, "..", ".env") });

const PORT = Number(process.env.PORT) || 3000;
const HOST = process.env.HOST || "127.0.0.1";
const ROOT_DIR = path.join(__dirname, "..");
const FRONTEND_DIR = path.join(ROOT_DIR, "frontend");
const DATA_PATH = path.join(ROOT_DIR, "data.json");
const GEMINI_API_KEY = process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY || "";
const GEMINI_MODEL = process.env.GEMINI_MODEL || "gemini-2.0-flash";
const GEMINI_MODEL_CANDIDATES = [
    GEMINI_MODEL,
    "gemini-2.0-flash",
    "gemini-2.5-flash"
].filter((value, index, array) => value && array.indexOf(value) === index);
let lastAiError = null;

const MIME_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".webp": "image/webp"
};

function loadData() {
    const raw = fs.readFileSync(DATA_PATH, "utf8");
    return JSON.parse(raw);
}

function sendJson(res, statusCode, payload) {
    res.writeHead(statusCode, { "Content-Type": MIME_TYPES[".json"] });
    res.end(JSON.stringify(payload, null, 2));
}

function readJsonBody(req) {
    return new Promise((resolve, reject) => {
        let body = "";

        req.on("data", (chunk) => {
            body += chunk;
        });

        req.on("end", () => {
            if (!body) {
                resolve({});
                return;
            }

            try {
                resolve(JSON.parse(body));
            } catch (error) {
                reject(new Error("Invalid JSON body"));
            }
        });

        req.on("error", reject);
    });
}

async function safeReadJsonBody(req) {
    try {
        return await readJsonBody(req);
    } catch (_error) {
        return {};
    }
}

function sendFile(res, filePath) {
    fs.readFile(filePath, (error, content) => {
        if (error) {
            sendJson(res, 404, { error: "File not found" });
            return;
        }

        const ext = path.extname(filePath).toLowerCase();
        res.writeHead(200, { "Content-Type": MIME_TYPES[ext] || "application/octet-stream" });
        res.end(content);
    });
}

function normalizeText(value) {
    return String(value || "").trim().toLowerCase();
}

function matchesQuery(record, query) {
    if (!query) {
        return true;
    }

    const haystack = [
        record.program_name,
        record.host_university,
        record.local_university,
        record.degree,
        record.field_of_study,
        record.financial_coverage,
        record.deadline,
        record.requirements?.language,
        record.requirements?.other
    ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();

    return haystack.includes(query);
}

function applyCommonFilters(records, searchParams) {
    const query = normalizeText(searchParams.get("q"));
    const degree = normalizeText(searchParams.get("degree"));
    const country = normalizeText(searchParams.get("country"));
    const localUniversity = normalizeText(searchParams.get("local_university"));

    return records.filter((record) => {
        const matchesDegree = !degree || normalizeText(record.degree).includes(degree);
        const matchesCountry = !country || normalizeText(record.host_university).includes(country);
        const matchesUniversity = !localUniversity || normalizeText(record.local_university).includes(localUniversity);

        return matchesQuery(record, query) && matchesDegree && matchesCountry && matchesUniversity;
    });
}

function buildHomeStats(data) {
    const programs = data.affordable_eu_programs.length;
    const scholarships = data.government_scholarships.length;
    const erasmus = data.erasmus_partnerships.length;
    const countries = new Set(
        [...data.affordable_eu_programs, ...data.erasmus_partnerships, ...data.government_scholarships]
            .map((item) => item.host_university)
            .join(" | ")
            .split(",")
            .map((part) => part.trim())
            .filter(Boolean)
    );

    return {
        programs,
        scholarships,
        erasmus,
        countries: countries.size
    };
}

function getAllRecords() {
    const data = loadData();
    return [
        ...data.affordable_eu_programs,
        ...data.government_scholarships,
        ...data.erasmus_partnerships
    ];
}

function getRecordById(id) {
    return getAllRecords().find((item) => item.id === id) || null;
}

function getCollectionById(id) {
    if (id.startsWith("studyportals-eu-")) {
        return "program";
    }
    if (id.startsWith("gov-sch-")) {
        return "scholarship";
    }
    if (id.startsWith("erasmus-uni-")) {
        return "erasmus";
    }
    return "program";
}

function parseBudget(value) {
    const match = String(value || "").match(/(\d[\d,.]*)/);
    if (!match) {
        return Number.POSITIVE_INFINITY;
    }

    return Number(match[1].replaceAll(",", ""));
}

function extractTuitionAmount(text) {
    const normalized = String(text || "");

    if (/ödənişsiz|pulsuz|waiver/i.test(normalized)) {
        return 0;
    }

    const match = normalized.match(/(\d{3,5})\s*eur/i);
    return match ? Number(match[1]) : 0;
}

function scoreProgram(program, profile) {
    let score = 60;
    const countries = String(profile.targetCountries || "")
        .split(",")
        .map((item) => item.trim().toLowerCase())
        .filter(Boolean);
    const host = String(program.host_university || "").toLowerCase();
    const field = String(program.field_of_study || "").toLowerCase();
    const requestedField = String(profile.field || "").toLowerCase();
    const budget = parseBudget(profile.budget);
    const tuition = extractTuitionAmount(program.financial_coverage);

    if (countries.some((country) => host.includes(country))) {
        score += 18;
    }

    if (requestedField && (field.includes(requestedField) || requestedField.includes("kompüter") && field.includes("it"))) {
        score += 16;
    }

    if (tuition <= budget) {
        score += 10;
    }

    if (/ielts 7|7\.5|toefl/i.test(String(profile.language || ""))) {
        score += 8;
    }

    if (Number(profile.gpa) >= 85) {
        score += 8;
    }

    return Math.min(score, 98);
}

function getRecommendedPrograms(profile, limit = 3) {
    const data = loadData();
    return data.affordable_eu_programs
        .map((program) => ({ ...program, match_score: scoreProgram(program, profile) }))
        .sort((a, b) => b.match_score - a.match_score)
        .slice(0, limit);
}

function buildProgramContext(programs) {
    return programs
        .map((program, index) => {
            return `${index + 1}. ${program.program_name} | ${program.host_university} | ${program.degree} | ${program.field_of_study} | ${program.financial_coverage} | ${program.deadline} | Dil: ${program.requirements?.language || "Yoxdur"} | GPA: ${program.requirements?.min_gpa || "Yoxdur"}`;
        })
        .join("\n");
}

async function generateGeminiText(prompt) {
    if (!GEMINI_API_KEY) {
        throw new Error("GEMINI_API_KEY missing");
    }

    let lastError = null;

    for (const modelName of GEMINI_MODEL_CANDIDATES) {
        try {
            const response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${modelName}:generateContent?key=${GEMINI_API_KEY}`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    contents: [
                        {
                            parts: [
                                {
                                    text: prompt
                                }
                            ]
                        }
                    ]
                })
            });

            if (!response.ok) {
                const errorText = await response.text();
                throw new Error(`Gemini API error with ${modelName}: ${response.status} ${errorText}`);
            }

            const data = await response.json();
            const text = data.candidates?.[0]?.content?.parts?.map((part) => part.text || "").join("\n").trim() || "";

            if (!text) {
                throw new Error(`Gemini empty response with ${modelName}`);
            }

            lastAiError = null;
            return text;
        } catch (error) {
            lastError = error;
        }
    }

    lastAiError = {
        message: lastError?.message || "Unknown Gemini error",
        at: new Date().toISOString(),
        configuredModel: GEMINI_MODEL,
        attemptedModels: GEMINI_MODEL_CANDIDATES
    };
    throw lastError || new Error("Gemini request failed");
}

function buildFallbackRecommendationPayload(profile, recommendations) {
    const first = recommendations[0];
    return {
        summary: first
            ? `${first.host_university} və ${first.program_name} hazırkı profilinə ən uyğun görünür. GPA ${profile.gpa}, dil göstəricin ${profile.language} olduğu üçün bu istiqamətdə Almaniya və aşağı ödənişli Avropa proqramları yaxşı başlanğıcdır.`
            : "Profilinə əsasən uyğun proqramlar tapılıb, amma daha dəqiq sıralama üçün filtrləri daraltmaq faydalı olar.",
        advice: "Sənədləri erkən hazırla: CV, transcript, motivasiya məktubu və dil sertifikatı. Son tarixləri proqram-proqram ayrıca yoxla.",
        checklist: [
            "Rəsmi proqram səhifələrini shortlist et",
            "CV və transcript fayllarını hazırla",
            "Motivasiya məktubunun qaralamasını yaz",
            "Dil sertifikatı və deadline uyğunluğunu yoxla"
        ]
    };
}

async function buildAiRecommendations(profile) {
    const recommendations = getRecommendedPrograms(profile, 3);
    const fallback = buildFallbackRecommendationPayload(profile, recommendations);

    const prompt = [
        "Sən EduPath AZ üçün beynəlxalq təhsil mentorusan.",
        "İstifadəçinin profilinə əsasən qısa, praktik və səmimi analiz hazırla.",
        "Yalnız verilən proqram kontekstindən istifadə et, fakt uydurma.",
        "JSON formatında cavab ver: {\"summary\":\"...\",\"advice\":\"...\",\"checklist\":[\"...\"],\"recommended_ids\":[\"...\"]}",
        `Profil: GPA ${profile.gpa}, dil ${profile.language}, sahə ${profile.field}, hədəf ölkələr ${profile.targetCountries}, büdcə ${profile.budget}.`,
        "Top uyğun proqramlar:",
        buildProgramContext(recommendations)
    ].join("\n");

    try {
        const text = await generateGeminiText(prompt);
        const parsed = JSON.parse(text);
        return {
            ...fallback,
            ...parsed,
            recommendations
        };
    } catch (error) {
        console.error("AI recommendations fallback activated:", error.message);
        return {
            ...fallback,
            recommendations,
            source: "fallback"
        };
    }
}

async function buildAiChatAnswer(message, profile) {
    const recommendations = getRecommendedPrograms(profile, 5);
    const fallback = `Sualına lokal data əsasında qısa cavab: profilinə ən yaxın proqramlar ${recommendations.map((item) => `${item.host_university} - ${item.program_name}`).join(", ")}. İstəsən növbəti mesajda sənə sənəd siyahısı, deadline və ya təqaüd müqayisəsi verə bilərəm.`;

    const prompt = [
        "Sən EduPath AZ üçün AI təhsil köməkçisisən.",
        "İstifadəçiyə Azərbaycan dilində cavab ver.",
        "Yalnız verilən data kontekstinə söykən, bilmədiyini uydurma.",
        "Qısa, aydın və praktik cavab yaz.",
        `İstifadəçi profili: GPA ${profile.gpa}, dil ${profile.language}, sahə ${profile.field}, hədəf ölkələr ${profile.targetCountries}, büdcə ${profile.budget}.`,
        "Mövcud uyğun proqram konteksti:",
        buildProgramContext(recommendations),
        `İstifadəçi mesajı: ${message}`
    ].join("\n");

    try {
        const text = await generateGeminiText(prompt);
        return {
            answer: text || fallback,
            source: "live"
        };
    } catch (error) {
        console.error("AI chat fallback activated:", error.message);
        return {
            answer: fallback,
            source: "fallback"
        };
    }
}

async function buildProgramInsights(searchParams) {
    const data = loadData();
    const filtered = applyCommonFilters(data.affordable_eu_programs, searchParams).slice(0, 5);

    if (!filtered.length) {
        return {
            summary: "Hazırda seçilən filtrlərə uyğun proqram tapılmadı."
        };
    }

    const fallback = {
        summary: `${filtered[0].program_name} və ${filtered[0].host_university} seçilən filtrə görə ən güclü görünür. Siyahıda ən çox Almaniya, İtaliya və Litva üzrə aşağı xərcli magistr proqramları öndədir.`
    };

    const prompt = [
        "Sən EduPath AZ üçün qısa proqram analitikisisən.",
        "Azərbaycan dilində 2-3 cümləlik xülasə ver.",
        "Yalnız verilən proqram siyahısına əsaslan.",
        "Top proqramlar:",
        buildProgramContext(filtered)
    ].join("\n");

    try {
        const text = await generateGeminiText(prompt);
        return {
            summary: text || fallback.summary,
            source: "live"
        };
    } catch (error) {
        console.error("Program insights fallback activated:", error.message);
        return {
            ...fallback,
            source: "fallback"
        };
    }
}

async function handleApiRequest(req, res, pathname, searchParams) {
    const data = loadData();

    if (pathname === "/api/health") {
        sendJson(res, 200, { status: "ok" });
        return true;
    }

    if (pathname === "/api/ai/status") {
        sendJson(res, 200, {
            configured: Boolean(GEMINI_API_KEY),
            model: GEMINI_MODEL,
            attemptedModels: GEMINI_MODEL_CANDIDATES,
            lastError: lastAiError
        });
        return true;
    }

    if (pathname === "/api/data") {
        sendJson(res, 200, data);
        return true;
    }

    if (pathname === "/api/home") {
        sendJson(res, 200, buildHomeStats(data));
        return true;
    }

    if (pathname === "/api/scholarships") {
        sendJson(res, 200, applyCommonFilters(data.government_scholarships, searchParams));
        return true;
    }

    if (pathname === "/api/erasmus") {
        sendJson(res, 200, applyCommonFilters(data.erasmus_partnerships, searchParams));
        return true;
    }

    if (pathname === "/api/programs") {
        const maxTuition = Number(searchParams.get("max_tuition")) || null;
        const filtered = applyCommonFilters(data.affordable_eu_programs, searchParams).filter((record) => {
            if (!maxTuition) {
                return true;
            }

            const coverage = normalizeText(record.financial_coverage);

            if (coverage.includes("ödənişsiz") || coverage.includes("waiver")) {
                return true;
            }

            const amountMatch = record.financial_coverage.match(/(\d{3,5})\s*eur/i);
            if (!amountMatch) {
                return true;
            }

            return Number(amountMatch[1]) <= maxTuition;
        });

        sendJson(res, 200, filtered);
        return true;
    }

    if (pathname === "/api/detail") {
        const id = searchParams.get("id");
        const record = id ? getRecordById(id) : null;

        if (!record) {
            sendJson(res, 404, { error: "Record not found" });
            return true;
        }

        sendJson(res, 200, {
            item: record,
            type: getCollectionById(record.id)
        });
        return true;
    }

    if (pathname === "/api/ai/recommendations" && req.method === "POST") {
        const body = await safeReadJsonBody(req);
        const payload = await buildAiRecommendations(body.profile || {});
        sendJson(res, 200, payload);
        return true;
    }

    if (pathname === "/api/ai/chat" && req.method === "POST") {
        const body = await safeReadJsonBody(req);
        const payload = await buildAiChatAnswer(body.message || "", body.profile || {});
        sendJson(res, 200, payload);
        return true;
    }

    if (pathname === "/api/ai/program-insights") {
        const payload = await buildProgramInsights(searchParams);
        sendJson(res, 200, payload);
        return true;
    }

    return false;
}

function resolveStaticPath(pathname) {
    if (pathname === "/") {
        return path.join(FRONTEND_DIR, "index.html");
    }

    const requestedPath = pathname.replace(/^\/+/, "");
    const safePath = path.normalize(requestedPath).replace(/^(\.\.(\/|\\|$))+/, "");
    const frontendPath = path.join(FRONTEND_DIR, safePath);

    if (frontendPath.startsWith(FRONTEND_DIR) && fs.existsSync(frontendPath) && fs.statSync(frontendPath).isFile()) {
        return frontendPath;
    }

    const htmlFallback = path.join(FRONTEND_DIR, safePath.endsWith(".html") ? safePath : `${safePath}.html`);
    if (htmlFallback.startsWith(FRONTEND_DIR) && fs.existsSync(htmlFallback) && fs.statSync(htmlFallback).isFile()) {
        return htmlFallback;
    }

    return null;
}

const server = http.createServer(async (req, res) => {
    const requestUrl = new URL(req.url, `http://${req.headers.host}`);
    const { pathname, searchParams } = requestUrl;

    if (pathname.startsWith("/api/")) {
        if (!await handleApiRequest(req, res, pathname, searchParams)) {
            sendJson(res, 404, { error: "API endpoint not found" });
        }
        return;
    }

    const staticPath = resolveStaticPath(pathname);
    if (staticPath) {
        sendFile(res, staticPath);
        return;
    }

    sendJson(res, 404, { error: "Route not found" });
});

server.listen(PORT, HOST, () => {
    console.log(`EduPath AZ server running at http://${HOST}:${PORT}`);
});
