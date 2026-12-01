// Web: jump to an element by id (headings of a Markdown doc carry nativeID → id).
export function scrollToAnchor(id: string): void {
  globalThis.document?.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}
