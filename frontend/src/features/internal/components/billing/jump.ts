/** Takes the reader to a section of the page, and lands focus there. */
export const jumpTo = (id: string) => {
  const section = document.getElementById(id);
  if (!section) return;
  section.scrollIntoView({ behavior: 'smooth', block: 'start' });
  section.focus({ preventScroll: true });
};
