const MAX_BODY_BYTES = 12 * 1024;
const MAX_SUMMARY = 120;
const MAX_DETAILS = 5000;
const MAX_IMPROVEMENT = 3000;
const RATE_LIMIT = 5;
const RATE_WINDOW_SECONDS = 3600;

function response(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "access-control-allow-origin": "*",
      "access-control-allow-methods": "POST, OPTIONS",
      "access-control-allow-headers": "content-type",
      "cache-control": "no-store",
    },
  });
}

function cleanText(value, maxLength) {
  return typeof value === "string" ? value.trim().slice(0, maxLength) : "";
}

function markdownText(value) {
  return value.replace(/\r\n?/g, "\n").trim();
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return response({ ok: true });
    if (request.method !== "POST") return response({ error: "Method not allowed." }, 405);
    if (!env.GITHUB_TOKEN || !env.FEEDBACK_LIMITS) {
      return response({ error: "Feedback service is not configured." }, 503);
    }

    const ip = request.headers.get("CF-Connecting-IP") || "unknown";
    const rateKey = `feedback-rate:${ip}`;
    const currentCount = Number(await env.FEEDBACK_LIMITS.get(rateKey) || "0");
    if (currentCount >= RATE_LIMIT) {
      return response({ error: "Too many submissions. Please try again later." }, 429);
    }

    const declaredLength = Number(request.headers.get("content-length") || "0");
    if (declaredLength > MAX_BODY_BYTES) return response({ error: "Feedback is too large." }, 413);

    let input;
    try {
      const raw = await request.text();
      if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) {
        return response({ error: "Feedback is too large." }, 413);
      }
      input = JSON.parse(raw);
      if (!input || typeof input !== "object" || Array.isArray(input)) {
        return response({ error: "Invalid feedback request." }, 400);
      }
    } catch {
      return response({ error: "Invalid feedback request." }, 400);
    }

    const type = cleanText(input.type, 40);
    const summary = cleanText(input.summary, MAX_SUMMARY);
    const details = markdownText(cleanText(input.details, MAX_DETAILS));
    const improvement = markdownText(cleanText(input.improvement, MAX_IMPROVEMENT));
    const appVersion = cleanText(input.app_version, 32);

    if (!["Problem / bug report", "Improvement idea", "General feedback"].includes(type)) {
      return response({ error: "Choose a valid feedback type." }, 400);
    }
    if (!summary || (!details && !improvement)) {
      return response({ error: "A summary and some feedback details are required." }, 400);
    }

    const id = crypto.randomUUID();
    const submittedAt = new Date().toISOString();
    const markdown = [
      `# ${summary.replace(/[\r\n#]/g, " ")}`,
      "",
      `- Type: ${type}`,
      `- Submitted: ${submittedAt}`,
      `- VODRIFT version: ${appVersion || "Not supplied"}`,
      "",
      "## Problem / details",
      details || "_Not provided._",
      "",
      "## Suggested improvement",
      improvement || "_Not provided._",
      "",
    ].join("\n");
    const bytes = new TextEncoder().encode(markdown);
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    const content = btoa(binary);
    const path = `feedback/${submittedAt.slice(0, 10)}/${id}.md`;
    const owner = env.GITHUB_OWNER || "IGN1TE";
    const repo = env.GITHUB_REPO || "VODRIFT";
    const branch = env.GITHUB_BRANCH || "main";
    const apiUrl = `https://api.github.com/repos/${owner}/${repo}/contents/${path}`;

    await env.FEEDBACK_LIMITS.put(rateKey, String(currentCount + 1), {
      expirationTtl: RATE_WINDOW_SECONDS,
    });

    let githubResponse;
    try {
      githubResponse = await fetch(apiUrl, {
        method: "PUT",
        headers: {
          "authorization": `Bearer ${env.GITHUB_TOKEN}`,
          "accept": "application/vnd.github+json",
          "content-type": "application/json",
          "x-github-api-version": "2022-11-28",
          "user-agent": "VODRIFT-feedback-gateway",
        },
        body: JSON.stringify({
          message: `Add VODRIFT feedback ${id}`,
          content,
          branch,
        }),
      });
    } catch {
      return response({ error: "Could not reach GitHub. Please try again." }, 502);
    }

    if (!githubResponse.ok) {
      return response({ error: "GitHub could not save the feedback. Please try again later." }, 502);
    }

    return response({ ok: true, id }, 201);
  },
};
