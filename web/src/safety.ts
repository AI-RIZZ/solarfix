export type DangerCatalog = Record<string, string[]>;

function phraseText(text: string): string {
  const normalized = text.normalize('NFKC').replace(/\p{Cf}/gu, '').toLowerCase();
  return ` ${normalized.replace(/[^\p{L}\p{N}]+/gu, ' ').trim()} `;
}

export function detectDanger(catalog: DangerCatalog, fields: string[]): string[] {
  const parts = fields.map(phraseText);
  return Object.entries(catalog)
    .filter(([, phrases]) => phrases.some(phrase => parts.some(part => part.includes(phraseText(phrase)))))
    .map(([concern]) => concern);
}

function maskIdentifiers(text: string): string {
  return text
    .replace(/(?<!\d)\d{6}[-–\s]\d{2}[-–\s]\d{4}(?!\d)/g, '[redacted]')
    .replace(/[\p{L}\p{N}._+%-]+@[\p{L}\p{N}.-]+\.[\p{L}]{2,}/gu, '[redacted]')
    .replace(/(?<!\w)(?:\(?0|(?:\+?60|0060)[ .-]*(?:\(0\)[ .-]*)?)(?:1\d\)?[ .-]*\d{3,4}[ .-]*\d{4}|3\)?[ .-]*\d{4}[ .-]*\d{4}|[4-9]\d\)?[ .-]*\d{3}[ .-]*\d{3}|[4-9]\)?[ .-]*\d{3}[ .-]*\d{4})(?!\w)/g, '[redacted]');
}

export function redactDisplay(text: string): string {
  const verbatim = maskIdentifiers(text.trim());
  const screened = maskIdentifiers(text.normalize('NFKC').replace(/\p{Cf}/gu, '').trim());
  const omissions = (value: string) => value.match(/\[redacted\]/g)?.length ?? 0;
  return omissions(screened) > omissions(verbatim) ? screened : verbatim;
}
