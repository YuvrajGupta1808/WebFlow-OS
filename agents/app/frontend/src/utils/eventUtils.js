/** Remove duplicated content (e.g. "A" + "A" -> "A") when the same block appears twice */
export function dedupeContent(text) {
  if (typeof text !== 'string' || text.length < 40) return text;
  const half = Math.floor(text.length / 2);
  if (text.slice(0, half) === text.slice(half)) return text.slice(0, half);
  return text;
}

/** Parse **bold** segments and return array of { type: 'text'|'bold', content: string } for safe rendering */
export function parseBold(text) {
  if (typeof text !== 'string') return [{ type: 'text', content: String(text ?? '') }];
  const parts = [];
  let rest = text;
  while (rest.length > 0) {
    const open = rest.indexOf('**');
    if (open === -1) {
      parts.push({ type: 'text', content: rest });
      break;
    }
    if (open > 0) parts.push({ type: 'text', content: rest.slice(0, open) });
    rest = rest.slice(open + 2);
    const close = rest.indexOf('**');
    if (close === -1) {
      parts.push({ type: 'text', content: '**' + rest });
      break;
    }
    parts.push({ type: 'bold', content: rest.slice(0, close) });
    rest = rest.slice(close + 2);
  }
  return parts;
}

export function sanitizeEventForDisplay(event) {
  const sanitized = JSON.parse(JSON.stringify(event));
  if (sanitized.content?.parts) {
    sanitized.content.parts = sanitized.content.parts.map((part) => {
      if (part.inlineData?.data) {
        const byteSize = Math.floor(part.inlineData.data.length * 0.75);
        return {
          ...part,
          inlineData: { ...part.inlineData, data: `(${byteSize.toLocaleString()} bytes)` },
        };
      }
      return part;
    });
  }
  return sanitized;
}

export function formatTimestamp() {
  const now = new Date();
  return now.toLocaleTimeString('en-US', {
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    fractionalSecondDigits: 3,
  });
}

export function base64ToArray(base64) {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

const CJK_PATTERN = /[\u3000-\u303f\u3040-\u309f\u30a0-\u30ff\u4e00-\u9faf\uff00-\uffef]/;
export function cleanCJKSpaces(text) {
  return text.replace(/(\S)\s+(?=\S)/g, (match, char1) => {
    const escapedChar1 = char1.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const nextCharMatch = text.match(new RegExp(escapedChar1 + '\\s+(.)', 'g'));
    if (nextCharMatch?.length) {
      const char2 = nextCharMatch[0].slice(-1);
      if (CJK_PATTERN.test(char1) && CJK_PATTERN.test(char2)) return char1;
    }
    return match;
  });
}
