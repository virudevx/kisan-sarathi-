/**
 * Merge speech-recognition segments into one clean transcript without
 * repeating Android Chrome's cumulative partial-result prefixes.
 */
export function combineSpeechSegments(segments) {
  let acc = "";
  for (const raw of segments || []) {
    const seg = String(raw || "").trim();
    if (!seg) continue;
    if (!acc) {
      acc = seg;
      continue;
    }
    const accLower = acc.toLowerCase();
    const segLower = seg.toLowerCase();
    if (segLower.startsWith(accLower)) {
      acc = seg;
    } else if (accLower === segLower || accLower.endsWith(` ${segLower}`) || accLower.endsWith(segLower)) {
      continue;
    } else {
      acc = `${acc} ${seg}`;
    }
  }
  return acc.trim();
}
