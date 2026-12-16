// src/llm/groq-adapter.js
// Groq API adapter with:
//   - dual API key rotation on daily-limit (TPD) exhaustion
//   - model selection: fast (20b) for classification, powerful (120b) for scoring/codegen

const GROQ_API = 'https://api.groq.com/openai/v1/chat/completions';

// Groq retired the Llama 3.x endpoints on 2026-08-17: every call started coming
// back as 404 model_not_found, classification found 0 candidates, and the daily
// review shipped "No new apps found today" for a week. These two are what the
// account can actually reach (GET /v1/models), so keep them in sync with it.
export const GROQ_MODEL_FAST    = 'openai/gpt-oss-20b';   // classification — ~3k tokens/call
export const GROQ_MODEL_POWERFUL = 'openai/gpt-oss-120b'; // scoring, codegen — ~8k tokens/call

// Los gpt-oss son modelos de razonamiento: los tokens que gastan pensando salen
// del mismo presupuesto que la respuesta. Con el presupuesto que pedía cada
// llamada (2048 para clasificar, 1024 para el resumen) el razonamiento se comía
// la mitad y el JSON llegaba cortado a media cadena. Se pide el mínimo esfuerzo
// de razonamiento y se le suma al presupuesto un margen para él, de forma que
// el `maxTokens` que pide quien llama siga siendo lo que cabe en la respuesta.
const REASONING_EFFORT = 'low';
const REASONING_HEADROOM = 1024;

// Track which key is currently active (index into KEYS array)
let activeKeyIndex = 0;

function getKeys() {
  const keys = [
    process.env.GROQ_API_KEY,
    process.env.GROQ_API_KEY_2,
  ].filter(Boolean);
  if (!keys.length) throw new Error('No GROQ_API_KEY defined in environment');
  return keys;
}

/**
 * Call Groq API with system + user prompt.
 * @param {string} systemPrompt
 * @param {string} userPrompt
 * @param {number} maxTokens
 * @param {string} model  — override default model (use GROQ_MODEL_FAST or GROQ_MODEL_POWERFUL)
 * @returns {string} raw text response
 */
export async function callGroq(systemPrompt, userPrompt, maxTokens = 4096, model = GROQ_MODEL_POWERFUL) {
  const messages = [];
  if (systemPrompt) messages.push({ role: 'system', content: systemPrompt });
  messages.push({ role: 'user', content: userPrompt });

  const MAX_RETRIES = 6;
  let attempt = 0;
  // El margen de razonamiento se recorta solo si el techo de tokens por minuto
  // no da para tanto: ver el 413 más abajo.
  let headroom = REASONING_HEADROOM;

  while (attempt <= MAX_RETRIES) {
    const keys = getKeys();
    const key  = keys[activeKeyIndex % keys.length];

    const res = await fetch(GROQ_API, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${key}`,
      },
      body: JSON.stringify({
        model,
        max_tokens: maxTokens + headroom,
        reasoning_effort: REASONING_EFFORT,
        messages,
      }),
    });

    if (res.ok) {
      const data = await res.json();
      return data.choices[0].message.content.trim();
    }

    const body = await res.text();

    // 413: el techo de tokens por minuto cuenta el prompt MÁS el max_tokens que
    // se pide, y Groq dice en el propio error por cuánto nos hemos pasado. Casi
    // siempre son unas decenas de tokens y el margen de razonamiento los absorbe
    // de sobra, así que se recorta ese margen y se vuelve a intentar en vez de
    // tirar la app entera. Si ni recortándolo del todo cabe, es que el prompt no
    // entra en el modelo y eso sí es un error de verdad.
    if (res.status === 413 && attempt < MAX_RETRIES) {
      const limites = body.match(/Limit (\d+), Requested (\d+)/i);
      if (limites) {
        const exceso = Number(limites[2]) - Number(limites[1]);
        if (exceso > 0 && headroom - exceso > 0) {
          headroom -= exceso;
          console.log(`[groq] Petición ${exceso} tokens por encima del techo de ${limites[1]} — margen de razonamiento a ${headroom}`);
          attempt++;
          continue;
        }
      }
    }

    if (res.status === 429) {
      // Check if this is a daily-limit (TPD) error vs rate-limit (TPM) error
      const isDailyLimit = body.includes('tokens per day') || body.includes('quota') || body.includes('daily');

      if (isDailyLimit && keys.length > 1) {
        // Switch to next key permanently for this session
        const nextIndex = (activeKeyIndex + 1) % keys.length;
        if (nextIndex !== activeKeyIndex) {
          console.log(`[groq] Daily limit on key #${activeKeyIndex + 1} — switching to key #${nextIndex + 1}`);
          activeKeyIndex = nextIndex;
          attempt++;
          continue;
        }
        // Both keys exhausted
        throw new Error(`Groq daily limit exhausted on all ${keys.length} API keys`);
      }

      if (attempt < MAX_RETRIES) {
        // TPM rate limit — parse wait time from error message ("try again in X.XXs")
        const match = body.match(/try again in (\d+(?:\.\d+)?)s/i);
        const waitMs = match ? Math.ceil(parseFloat(match[1]) * 1000) + 500 : (attempt + 1) * 8000;
        console.log(`[groq] Rate limited (key #${activeKeyIndex + 1}) — waiting ${(waitMs/1000).toFixed(1)}s (attempt ${attempt+1}/${MAX_RETRIES})`);
        await new Promise(r => setTimeout(r, waitMs));
        attempt++;
        continue;
      }
    }

    throw new Error(`Groq API error ${res.status}: ${body}`);
  }

  throw new Error('Groq: max retries exceeded');
}
