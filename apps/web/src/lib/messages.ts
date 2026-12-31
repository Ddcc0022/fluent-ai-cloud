import messages from "../messages";
export function dictionaryParity() {
  const vi = Object.keys(messages.vi).sort();
  const en = Object.keys(messages.en).sort();
  return vi.join(",") === en.join(",");
}
