// Reflow legacy prose only. Explicit Markdown blocks must retain indentation and line breaks.
export function formatReport(content: string) {
  if (/^ {0,3}(?:#{1,6} |~~~|```|> |\|)/m.test(content)) return content;
  // Keep list indentation and continuations intact in mixed Chinese/Markdown reports.
  if (/^ {0,3}(?:[-*+] |\d+[.)] )/m.test(content)) {
    return content.replace(/^[一二三四五六七八九十]{1,3}、([^：。！？；\r\n]{2,48})\r?$/gm, "## $1\n");
  }
  const lines = content.replace(/\r\n?/g, "\n")
    .replace(/。(?=(?:主要趋势|来源结构|核验说明|精读建议|研究进展|工程进展|局限性|值得关注)：)/g, "。\n")
    .replace(/([。！？；：])\s*(?=(?:第?[一二三四五六七八九十]{1,3}[、是，]|【主线))/g, "$1\n")
    .split("\n");
  return lines.map(line => {
    const text = line.trim();
    const bracket = /^【([^】]{1,65})】(.*)$/.exec(text);
    if (bracket) return "## " + bracket[1] + "\n\n" + paragraphs(bracket[2]);
    const section = /^[一二三四五六七八九十]{1,3}、([^：。！？；]{2,48})(?:：(.*))?$/.exec(text);
    if (section) return "## " + section[1] + "\n\n" + paragraphs(section[2] || "");
    if (/^第?[一二三四五六七八九十]{1,3}[是，]/.test(text)) {
      return paragraphs(text.replace(/^(第?[一二三四五六七八九十]{1,3}[是，])/, "**$1** "));
    }
    const label = /^([^，。！？；：]{2,28})：(.{80,}|)$/.exec(text);
    if (label && !/^(统计范围|本期|时间|覆盖|检索)/.test(text)) {
      return "## " + label[1] + "\n\n" + paragraphs(label[2]);
    }
    return paragraphs(text);
  }).join("\n\n");
}

export function issueTitle(title: string) {
  const match = /^(.{2,16}简报(?:\s*\d{4}-\d{2}-\d{2})?)[：｜](.{6,})$/.exec(title);
  return match ? {series:match[1], headline:match[2]} : {series:"", headline:title};
}

export function generatedAt(value: string, withTime = true) {
  const instant = new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value+"Z");
  return instant.toLocaleString("zh-CN", {timeZone:"Asia/Shanghai", dateStyle:"medium",
    timeStyle:withTime ? "short" : undefined});
}

function paragraphs(text: string) {
  if (text.length < 220) return text;
  let length = 0;
  return text.split(/(?<=[。！？])/).map(sentence => {
    const split = length >= 110 && sentence.trim();
    length = (split ? 0 : length) + sentence.length;
    return (split ? "\n\n" : "") + sentence;
  }).join("");
}

export function reportPreview(content: string) {
  const lines = content.trim().split(/\n+/).map(line => line.trim());
  const lead = lines.find(line => line && !/^(#{1,6} |统计范围|本期覆盖|本期检索窗口)/.test(line)) || lines[0];
  return lead.replace(/^(?:#{1,6}|[-*>])\s+/, "").replace(/\*\*|`/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").trim();
}
