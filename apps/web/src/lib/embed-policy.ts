/** Only canonical YouTube embed URLs are allowed; never extract or proxy media. */
export function ytEmbedUrl(id: string): string | null {
  return /^[A-Za-z0-9_-]{11}$/.test(id) ? `https://www.youtube-nocookie.com/embed/${id}?rel=0&modestbranding=1&enablejsapi=1` : null;
}
